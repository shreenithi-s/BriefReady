import json
import os
from functools import lru_cache
from hashlib import sha256
from threading import Lock
from time import monotonic
from typing import Annotated
from urllib.parse import urlsplit

import httpx
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


bearer = HTTPBearer(auto_error=False)
ALLOWED_ALGORITHMS = {"ES256", "RS256"}


class AuthenticationUnavailable(Exception):
    pass


class TokenVerifier:
    def __init__(self, issuer: str, audience: str, algorithm: str):
        url = urlsplit(issuer)
        if (
            url.scheme != "https" or not url.hostname
            or url.username is not None or url.password is not None
            or url.path != "/auth/v1" or url.query or url.fragment
            or not audience or algorithm not in ALLOWED_ALGORITHMS
        ):
            raise ValueError("Invalid authentication configuration")
        self.issuer = issuer
        self.audience = audience
        self.algorithm = algorithm
        self.jwks_url = f"{issuer}/.well-known/jwks.json"
        self._keys: dict[str, jwt.PyJWK] = {}
        self._expires = float("-inf")
        self._refresh_after = float("-inf")
        self._lock = Lock()

    def _fetch_keys(self) -> dict[str, jwt.PyJWK]:
        try:
            with httpx.stream("GET", self.jwks_url, timeout=3, follow_redirects=False, trust_env=False) as response:
                response.raise_for_status()
                body = bytearray()
                for chunk in response.iter_bytes(chunk_size=8192):
                    body.extend(chunk)
                    if len(body) > 64 * 1024:
                        raise ValueError("JWKS response exceeds size limit")
            document = json.loads(body)
            if not isinstance(document, dict) or not isinstance(document.get("keys"), list):
                raise ValueError("Invalid JWKS")
            keys = {}
            for entry in document["keys"]:
                if not isinstance(entry, dict):
                    raise ValueError("Invalid JWK")
                kid = entry.get("kid")
                if (
                    not isinstance(kid, str) or not kid
                    or entry.get("use", "sig") != "sig"
                    or entry.get("alg", self.algorithm) != self.algorithm
                    or entry.get("kty") != {"ES256": "EC", "RS256": "RSA"}[self.algorithm]
                ):
                    continue
                if kid in keys:
                    raise ValueError("Duplicate signing key ID")
                keys[kid] = jwt.PyJWK.from_dict(entry, algorithm=self.algorithm)
            if not keys:
                raise ValueError("No usable signing keys")
        except (httpx.HTTPError, ValueError, TypeError, jwt.PyJWTError) as exc:
            raise AuthenticationUnavailable from exc
        return keys

    def _signing_key(self, kid: str) -> jwt.PyJWK:
        with self._lock:
            now = monotonic()
            if now < self._expires and kid in self._keys:
                return self._keys[kid]
            if now >= self._refresh_after:
                self._refresh_after = now + 30
                self._keys = self._fetch_keys()
                self._expires = monotonic() + 300
            if monotonic() >= self._expires:
                raise AuthenticationUnavailable
            if kid not in self._keys:
                raise jwt.InvalidTokenError("Unknown signing key")
            return self._keys[kid]

    def owner_for(self, token: str) -> str:
        if len(token) > 8192 or token.count(".") != 2:
            raise jwt.InvalidTokenError("Invalid bearer token")
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")
        if header.get("alg") != self.algorithm or not isinstance(kid, str) or not 0 < len(kid) <= 128:
            raise jwt.InvalidTokenError("Invalid signing parameters")
        claims = jwt.decode(
            token,
            self._signing_key(kid),
            algorithms=[self.algorithm],
            issuer=self.issuer,
            audience=self.audience,
            options={"require": ["exp", "iss", "aud", "sub", "role"]},
        )
        subject = claims["sub"]
        if (
            claims["role"] != "authenticated"
            or claims.get("is_anonymous", False) is not False
            or not subject.strip()
            or len(subject) > 255
        ):
            raise jwt.InvalidTokenError("User identity required")
        identity = json.dumps([self.issuer, subject], separators=(",", ":"))
        return sha256(identity.encode("ascii")).hexdigest()


@lru_cache(maxsize=1)
def verifier() -> TokenVerifier:
    try:
        return TokenVerifier(
            os.getenv("AUTH_ISSUER", ""),
            os.getenv("AUTH_AUDIENCE", "authenticated"),
            os.getenv("AUTH_SIGNING_ALGORITHM", "ES256"),
        )
    except ValueError as exc:
        raise AuthenticationUnavailable from exc


def require_owner(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> str:
    if credentials is not None:
        try:
            return verifier().owner_for(credentials.credentials)
        except AuthenticationUnavailable:
            raise HTTPException(status_code=503, detail="Authentication unavailable") from None
        except jwt.PyJWTError:
            pass
    raise HTTPException(
        status_code=401,
        detail="Valid bearer token required",
        headers={"WWW-Authenticate": "Bearer"},
    )
