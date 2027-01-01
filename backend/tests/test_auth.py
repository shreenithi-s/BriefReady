from time import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app import auth, main
from app.database import get_db
from app.models.project import ClientResponse, Project
from app.routes import blueprints, briefs, clarifications, projects
from test_briefs import analysis


ISSUER = "https://briefready-test.example/auth/v1"
REV = "0" * 64
REV_PARAMS = {"expected_source_revision": REV, "expected_edit_revision": REV}
CREATE = {"title": "Private archive", "original_request": "Restore the private archive."}


def signing_key():
    return ec.generate_private_key(ec.SECP256R1())


def public_jwk(key):
    algorithm = jwt.algorithms.ECAlgorithm if isinstance(key, ec.EllipticCurvePrivateKey) else jwt.algorithms.RSAAlgorithm
    return algorithm.to_jwk(key.public_key(), as_dict=True)


def token(key, *, kid="first", algorithm="ES256", **overrides):
    claims = {
        "iss": ISSUER, "aud": "authenticated", "sub": "owner-a",
        "exp": int(time()) + 300, "role": "authenticated",
        **overrides,
    }
    return jwt.encode(claims, key, algorithm=algorithm, headers={"kid": kid})


def authorization(value):
    return {"Authorization": f"Bearer {value}"}


@pytest.fixture
def jwks(monkeypatch):
    monkeypatch.setenv("AUTH_ISSUER", ISSUER)
    monkeypatch.setenv("AUTH_AUDIENCE", "authenticated")
    monkeypatch.setenv("AUTH_SIGNING_ALGORITHM", "ES256")
    auth.verifier.cache_clear()
    keys = {"first": signing_key()}
    requests = []

    def respond(request):
        requests.append(str(request.url))
        assert request.url == ISSUER + "/.well-known/jwks.json"
        return httpx.Response(200, json={"keys": [
            {"kid": kid, "use": "sig", **public_jwk(key)}
            for kid, key in keys.items()
        ]})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        def stream(method, url, *, trust_env, **options):
            assert trust_env is False and options == {"timeout": 3, "follow_redirects": False}
            return client.stream(method, url, **options)

        monkeypatch.setattr(auth.httpx, "stream", stream)
        yield keys, requests
    auth.verifier.cache_clear()


@pytest.fixture
def api(tmp_path, monkeypatch, jwks):
    engine = create_engine(f"sqlite:///{(tmp_path / 'auth.sqlite').as_posix()}")
    factory = sessionmaker(engine)
    monkeypatch.setattr(main, "engine", engine)

    def database():
        with factory() as db:
            yield db

    monkeypatch.setitem(main.app.dependency_overrides, get_db, database)

    def forbidden(*args, **kwargs):
        pytest.fail("Unauthorized operation invoked AI or PDF rendering")

    monkeypatch.setattr(projects, "analyze_request", forbidden)
    monkeypatch.setattr(blueprints, "generate_blueprint", forbidden)
    monkeypatch.setattr(clarifications, "reanalyze", forbidden)
    monkeypatch.setattr(briefs, "render_brief_pdf", forbidden)
    try:
        with TestClient(main.app) as client:
            yield client, factory, jwks[0]["first"]
    finally:
        engine.dispose()


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_collection_requires_authentication(api, method):
    client, _, _ = api
    response = client.request(method, "/api/projects", json=CREATE if method == "POST" else None)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.headers["Cache-Control"] == "no-store"


def test_liveness_is_public(api):
    client, _, _ = api
    assert client.get("/").status_code == 200
    assert client.get("/api/health").status_code == 200


@pytest.mark.parametrize("claims", [
    {"exp": 1}, {"exp": None}, {"iss": "https://other.example/auth/v1"},
    {"aud": "other"}, {"sub": ""}, {"sub": "  "}, {"sub": 123},
    {"role": "service_role"}, {"role": "anon"}, {"is_anonymous": True},
])
def test_rejects_invalid_claims(api, claims):
    client, _, key = api
    assert client.get("/api/projects", headers=authorization(token(key, **claims))).status_code == 401


def test_rejects_missing_subject(api):
    client, _, key = api
    value = jwt.encode(
        {"iss": ISSUER, "aud": "authenticated", "role": "authenticated", "exp": int(time()) + 60},
        key, algorithm="ES256", headers={"kid": "first"},
    )
    assert client.get("/api/projects", headers=authorization(value)).status_code == 401


@pytest.mark.parametrize("kind", ["malformed", "wrong-signature", "hmac", "rsa", "unsigned"])
def test_rejects_untrusted_tokens(api, kind):
    client, _, _ = api
    if kind == "malformed":
        value = "malformed.token"
    elif kind == "wrong-signature":
        value = token(signing_key())
    elif kind == "hmac":
        value = token(b"test-only-key" * 3, algorithm="HS256")
    elif kind == "rsa":
        value = token(rsa.generate_private_key(public_exponent=65537, key_size=2048), algorithm="RS256")
    else:
        value = token(None, algorithm="none")
    assert client.get("/api/projects", headers=authorization(value)).status_code == 401


def test_fetch_failure_and_unconfigured_issuer_fail_closed(api, monkeypatch):
    client, _, key = api
    headers = authorization(token(key))
    monkeypatch.delenv("AUTH_ISSUER")
    assert client.get("/api/projects", headers=headers).status_code == 503
    monkeypatch.setenv("AUTH_ISSUER", ISSUER)

    def unavailable(*args, **kwargs):
        raise httpx.ConnectTimeout("private network detail")

    monkeypatch.setattr(auth.httpx, "stream", unavailable)
    response = client.get("/api/projects", headers=headers)
    assert response.status_code == 503
    assert response.json() == {"detail": "Authentication unavailable"}


def test_jwks_cache_rotation_and_expiry(jwks, monkeypatch):
    keys, requests = jwks
    now = 100.0
    monkeypatch.setattr(auth, "monotonic", lambda: now)
    verifier = auth.verifier()
    first = token(keys["first"])
    first_owner = verifier.owner_for(first)
    assert verifier.owner_for(first) == first_owner
    keys["next"] = signing_key()
    next_token = token(keys["next"], kid="next")
    with pytest.raises(jwt.InvalidTokenError):
        verifier.owner_for(next_token)
    assert len(requests) == 1
    now += 31
    assert verifier.owner_for(next_token) == first_owner
    assert len(requests) == 2
    del keys["first"]
    now += 301
    with pytest.raises(jwt.InvalidTokenError):
        verifier.owner_for(first)
    assert len(requests) == 3


def test_configured_rsa_keys_are_supported(jwks, monkeypatch):
    keys, requests = jwks
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    keys["first"] = key
    monkeypatch.setenv("AUTH_SIGNING_ALGORITHM", "RS256")
    assert auth.verifier().owner_for(token(key, algorithm="RS256"))
    assert requests == [ISSUER + "/.well-known/jwks.json"]


def test_owner_from_identity_and_listing_isolation(api):
    client, factory, key = api
    alice = authorization(token(key))
    bob = authorization(token(key, sub="owner-b"))
    created = client.post("/api/projects", headers=alice, json={**CREATE, "owner_id": "owner-b"})
    assert created.status_code == 201
    project_id = created.json()["id"]
    assert "owner_id" not in created.json()
    with factory.begin() as db:
        assert db.get(Project, project_id).owner_id == auth.verifier().owner_for(token(key))
        db.add(Project(title="Legacy", original_request="Legacy text."))
    assert [row["id"] for row in client.get("/api/projects", headers=alice).json()] == [project_id]
    assert client.get("/api/projects", headers=bob).json() == []
    assert client.get(f"/api/projects/{project_id}", headers=alice).status_code == 200


PROJECT_ROUTES = [
    ("GET", "", {}),
    ("POST", "/analyze", {}),
    ("GET", "/radar", {}),
    ("GET", "/readiness", {}),
    ("GET", "/clarifications", {}),
    ("GET", "/responses", {}),
    ("POST", "/responses", {"json": {"idempotency_key": "sample-key", "form_revision": REV}}),
    ("POST", "/reanalyze", {}),
    ("GET", "/confirmation", {}),
    ("POST", "/confirmation", {"json": {"revision": REV, "confirmed": True}}),
    ("GET", "/blueprint", {}),
    ("POST", "/blueprint", {"json": {"revision": REV}}),
    ("GET", "/brief", {}),
    ("POST", "/brief", {"json": {**REV_PARAMS, "expected_edit_revision": None}}),
    ("PATCH", "/brief", {"json": {**REV_PARAMS, "narrative": {"overview_notes": "Denied edit"}}}),
    ("GET", "/brief/pdf", {"params": REV_PARAMS}),
]


def test_authorization_cases_cover_all_project_detail_routes():
    prefix = "/api/projects/{project_id}"
    registered = {
        (method.upper(), path.removeprefix(prefix))
        for path, operations in main.app.openapi()["paths"].items()
        if path.startswith(prefix)
        for method in operations
    }
    assert registered == {(method, suffix) for method, suffix, _ in PROJECT_ROUTES}


@pytest.mark.parametrize("method,suffix,options", PROJECT_ROUTES)
def test_project_routes_hide_cross_owner_unowned_and_missing_rows(api, method, suffix, options):
    client, factory, key = api
    alice = authorization(token(key))
    bob = authorization(token(key, sub="owner-b"))
    created = client.post("/api/projects", headers=alice, json=CREATE)
    assert created.status_code == 201
    project_id = created.json()["id"]
    with factory.begin() as db:
        db.add(Project(id="legacy", title="Legacy", original_request="Legacy text."))

    base = "/api/projects/"
    anonymous = client.request(method, base + project_id + suffix, **options)
    assert anonymous.status_code == 401
    for candidate in (project_id, "legacy", "missing"):
        response = client.request(method, base + candidate + suffix, headers=bob, **options)
        assert response.status_code == 404, response.text
        assert response.json() == {"detail": "Project not found"}
    assert client.get(base + project_id, headers=alice).json() == created.json()
    with factory() as db:
        saved = db.get(Project, project_id)
        assert saved.analysis is None and saved.blueprint is None and saved.brief is None
        assert db.scalars(select(ClientResponse)).all() == []


def test_analysis_rechecks_owner_after_external_call(api, monkeypatch):
    client, factory, key = api
    alice = authorization(token(key))
    project_id = client.post("/api/projects", headers=alice, json=CREATE).json()["id"]

    def change_owner(_):
        with factory.begin() as db:
            db.get(Project, project_id).owner_id = None
        return analysis()

    monkeypatch.setattr(projects, "analyze_request", change_owner)
    assert client.post(f"/api/projects/{project_id}/analyze", headers=alice).status_code == 404
    with factory() as db:
        assert db.get(Project, project_id).analysis is None
