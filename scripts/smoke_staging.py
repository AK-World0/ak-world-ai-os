from __future__ import annotations

import json
import os
import ssl
import sys
from http.cookiejar import CookieJar
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import HTTPCookieProcessor, HTTPSHandler, Request, build_opener


def request(opener, base_url: str, path: str, *, method: str = "GET", payload: dict | None = None) -> tuple[int, bytes]:
    url = urljoin(base_url.rstrip("/") + "/", path.lstrip("/"))
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Accept": "application/json", "User-Agent": "ak-world-staging-smoke/1.0"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
        headers["Origin"] = base_url.rstrip("/")
    req = Request(url, data=data, method=method, headers=headers)
    try:
        with opener.open(req, timeout=20) as response:
            return response.status, response.read()
    except HTTPError as exc:
        return exc.code, exc.read()


def assert_status(label: str, status: int, expected: set[int], body: bytes) -> None:
    if status not in expected:
        preview = body.decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"{label} returned HTTP {status}; expected {sorted(expected)}; body={preview}")
    print(f"PASS {label}: HTTP {status}")


def main() -> int:
    base_url = os.getenv("AK_STAGING_BASE_URL", "").strip().rstrip("/")
    if not base_url:
        print("AK_STAGING_BASE_URL is required", file=sys.stderr)
        return 2
    if not base_url.startswith("https://") and os.getenv("AK_ALLOW_INSECURE_SMOKE") != "true":
        print("Smoke tests require HTTPS unless AK_ALLOW_INSECURE_SMOKE=true", file=sys.stderr)
        return 2

    context = ssl.create_default_context()
    opener = build_opener(HTTPSHandler(context=context), HTTPCookieProcessor(CookieJar()))

    try:
        status, body = request(opener, base_url, "/_health/api/live")
        assert_status("API liveness", status, {200}, body)
        status, body = request(opener, base_url, "/_health/api")
        assert_status("API readiness", status, {200}, body)
        status, body = request(opener, base_url, "/_health/web")
        assert_status("Web readiness", status, {200}, body)
        status, body = request(opener, base_url, "/login")
        assert_status("Login page", status, {200}, body)

        email = os.getenv("AK_SMOKE_EMAIL", "").strip()
        password = os.getenv("AK_SMOKE_PASSWORD", "").strip()
        if email and password:
            status, body = request(opener, base_url, "/api/session/login", method="POST", payload={"email": email, "password": password})
            assert_status("Authenticated login", status, {200}, body)
            status, body = request(opener, base_url, "/api/session/me")
            assert_status("Session endpoint", status, {200}, body)
            status, body = request(opener, base_url, "/app/ak-world/home")
            assert_status("Command Center", status, {200}, body)
            status, body = request(opener, base_url, "/api/session/logout", method="POST", payload={})
            assert_status("Logout", status, {200}, body)
        else:
            print("SKIP authenticated smoke: AK_SMOKE_EMAIL/AK_SMOKE_PASSWORD not set")
    except (RuntimeError, URLError, TimeoutError) as exc:
        print(f"Staging smoke: FAIL - {exc}", file=sys.stderr)
        return 1

    print("Staging smoke: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
