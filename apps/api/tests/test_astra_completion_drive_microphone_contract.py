from __future__ import annotations

from pathlib import Path

from app.services.google_drive_import import GOOGLE_NATIVE_EXPORTS

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[1]


def read_api(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def read_repo(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


def test_microphone_permissions_policy_allows_same_origin() -> None:
    next_config = read_repo("apps/web/next.config.mjs")
    caddy = read_repo("infra/caddy/Caddyfile")
    assert 'microphone=(self)' in next_config
    assert 'microphone=(self)' in caddy
    assert 'microphone=()' not in next_config
    assert 'microphone=()' not in caddy


def test_registered_astra_responses_auto_continue_as_one_customer_turn() -> None:
    intelligence = read_api("app/services/research_intelligence.py")
    quotas = read_api("app/services/quotas.py")
    assert "_complete_astra_answer" in intelligence
    assert '"internal_continuation": True' in intelligence
    assert '"billable_credit": False' in intelligence
    assert '"manual_continuation_required": manual_resume_required' in intelligence
    assert 'execution_metadata["internal_continuation"]' in quotas


def test_google_drive_picker_is_real_and_token_is_not_persisted() -> None:
    route = read_api("app/api/routes/astra.py")
    service = read_api("app/services/google_drive_import.py")
    chat = read_repo("apps/web/components/astra/astra-chat.tsx")
    proxy = read_repo("apps/web/app/api/backend/[...path]/route.ts")
    assert '/attachments/google-drive' in route
    assert "download_google_drive_file" in route
    assert '"oauth_token_persisted": False' in service
    assert 'X-Goog-Drive-Resource-Keys' in service
    assert 'X-Astra-Google-Drive-Token' in proxy
    assert 'access_token: token' not in chat
    assert "google.picker.PickerBuilder" in chat
    assert "https://www.googleapis.com/auth/drive.file" in chat
    assert "OneDrive / SharePoint" not in chat
    assert GOOGLE_NATIVE_EXPORTS["application/vnd.google-apps.document"] == ("application/pdf", ".pdf")
    assert GOOGLE_NATIVE_EXPORTS["application/vnd.google-apps.spreadsheet"] == ("text/csv", ".csv")


def test_company_brain_is_entitlement_gated() -> None:
    route = read_api("app/api/routes/intelligence.py")
    access = read_api("app/services/astra_access.py")
    chat = read_repo("apps/web/components/astra/astra-chat.tsx")
    assert 'module_key="company_brain"' in route
    assert '"brain.retrieve"' in access
    assert "canUseCompanyBrain" in chat
    assert "use_company_brain: companyBrainSelected" in chat


def test_google_drive_import_uses_actual_media_plan_limit(monkeypatch) -> None:
    from types import SimpleNamespace

    from app.services import google_drive_import as drive

    class Response:
        def __init__(self, *, payload=None, chunks=(), status_code=200):
            self._payload = payload
            self._chunks = list(chunks)
            self.status_code = status_code

        @property
        def is_error(self) -> bool:
            return self.status_code >= 400

        def json(self):
            return self._payload

        def iter_bytes(self):
            yield from self._chunks

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    class Client:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def get(self, _url, *, headers, params):
            assert headers["Authorization"] == "Bearer token-abcdefghijklmnopqrstuvwxyz"
            assert headers["X-Goog-Drive-Resource-Keys"] == "file_12345678/key_1234"
            assert params["supportsAllDrives"] == "true"
            return Response(payload={
                "id": "file_12345678",
                "name": "poster.png",
                "mimeType": "image/png",
                "size": "6",
                "trashed": False,
            })

        def stream(self, _method, _url, *, headers, params):
            assert headers["Authorization"] == "Bearer token-abcdefghijklmnopqrstuvwxyz"
            assert params["alt"] == "media"
            return Response(chunks=[b"abc", b"def"])

    monkeypatch.setattr(drive, "get_settings", lambda: SimpleNamespace(
        astra_google_drive_enabled=True,
        astra_google_drive_api_base_url="https://www.googleapis.com/drive/v3",
        astra_google_drive_request_timeout_seconds=30,
    ))
    monkeypatch.setattr(drive.httpx, "Client", Client)

    result = drive.download_google_drive_file(
        access_token="token-abcdefghijklmnopqrstuvwxyz",
        file_id="file_12345678",
        requested_name="ignored.png",
        requested_mime_type="image/png",
        resource_key="key_1234",
        image_max_bytes=6,
        document_max_bytes=100,
    )
    assert result.filename == "poster.png"
    assert result.media_type == "image/png"
    assert result.data == b"abcdef"
    assert result.metadata["oauth_token_persisted"] is False
