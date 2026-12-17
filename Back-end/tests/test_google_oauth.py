import httpx
import pytest

from app.routers.auth import settings

PATH = "/api/v1/auth/oauth/google"
BODY = {"code": "synthetic-code", "code_verifier": "v" * 64}


def test_desktop_config_and_validation(client):
    assert client.get(PATH).json() == {"supabase_url": settings.supabase_url}
    assert client.post(PATH + "?code=invalid").status_code == 422
    assert client.post(PATH, json={**BODY, "code_verifier": "short"}).status_code == 422


def test_pkce_exchange(client, monkeypatch):
    async def exchange(self, url, *, headers, json):
        assert url.endswith("/auth/v1/token?grant_type=pkce")
        assert headers["apikey"] == settings.supabase_publishable_key
        assert json == {"auth_code": BODY["code"], "code_verifier": BODY["code_verifier"]}
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "user": {"email": "example@example.org"}, "access_token": "synthetic",
            "refresh_token": "omitted", "provider_token": "omitted",
        })

    monkeypatch.setattr(httpx.AsyncClient, "post", exchange)
    assert client.post(PATH, json=BODY).json() == {
        "email": "example@example.org", "access_token": "synthetic",
    }


@pytest.mark.parametrize("status, expected", [(400, 400), (500, 502), (200, 502)])
def test_rejected_or_incomplete_exchange(client, monkeypatch, status, expected):
    async def exchange(self, url, **kwargs):
        return httpx.Response(status, request=httpx.Request("POST", url),
                              json={"error": "private upstream detail"})

    monkeypatch.setattr(httpx.AsyncClient, "post", exchange)
    response = client.post(PATH, json=BODY)
    assert response.status_code == expected
    assert "private upstream detail" not in response.text
