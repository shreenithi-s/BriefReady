import os

def production_mode():
    return os.getenv("BRIEFREADY_ENV", "development").strip().lower() == "production"


def cors_origins():
    from urllib.parse import urlsplit

    raw = os.getenv("BRIEFREADY_CORS_ORIGINS", "").strip()
    if not raw:
        if production_mode():
            raise RuntimeError("Production frontend origins must be configured.")
        return ["http://localhost:3000", "http://127.0.0.1:3000"]

    origins = list(dict.fromkeys(
        value.strip().rstrip("/")
        for value in raw.split(",") if value.strip()
    ))

    if not origins:
        raise RuntimeError("No frontend origins configured.")

    for origin in origins:
        parsed = urlsplit(origin)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path
            or parsed.query
            or parsed.fragment
            or "*" in origin
        ):
            raise RuntimeError("Invalid frontend origin configuration.")

        if production_mode() and parsed.scheme != "https":
            raise RuntimeError("Production frontend origins require HTTPS.")

    return origins
