import httpx2
import pytest
from fake_claude import ALLERGENS, TOKEN, FakeBackend, ingredient
from pydantic import ValidationError

from naengo_ai.collect.backend import BackendSettings, BackendUnavailable, load_backend_settings
from naengo_ai.settings import SettingsError

pytestmark = pytest.mark.anyio


async def test_목록을_받고_토큰은_내부_API에만_싣는다():
    backend = FakeBackend([ingredient(1, "가짜대파", aliases=["가짜파"], allergens=["EGG"])])
    client = backend.client()

    [received] = await client.ingredients()
    allergens = await client.allergens()

    assert received.model_dump() == {"id": 1, "name": "가짜대파", "aliases": ["가짜파"], "allergens": ["EGG"]}
    assert [allergen.model_dump() for allergen in allergens] == ALLERGENS
    assert [(r.method, r.url.path, r.headers.get("X-Internal-Token")) for r in backend.requests] == [
        ("GET", "/internal/v1/ingredients", TOKEN),
        ("GET", "/api/v1/allergens", None),
    ]


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        (httpx2.Response(401), "INTERNAL_API_TOKEN"),
        (httpx2.Response(302, headers={"Location": "https://other.example"}), "HTTP 302"),
        (httpx2.Response(500), "HTTP 500"),
        (httpx2.Response(200, json=[{"id": 1}]), "정한 모양이 아니다"),
        (httpx2.Response(200, text="<html>"), "정한 모양이 아니다"),
        (httpx2.ConnectError("가짜 연결 거절"), "가짜 연결 거절"),
    ],
    ids=["401", "302", "500", "칸이 빠짐", "JSON이 아님", "연결 실패"],
)
async def test_목록을_받지_못하면_이유를_알리고_토큰은_적지_않는다(reply, message):
    with pytest.raises(BackendUnavailable, match=message) as raised:
        await FakeBackend(ingredients_reply=reply).client().ingredients()
    assert TOKEN not in str(raised.value)


@pytest.mark.parametrize("token", ["가짜토큰", "fake\ntoken", "fake-token "])
async def test_헤더에_실을_수_없는_토큰은_값을_보이지_않고_거절한다(token, monkeypatch):
    monkeypatch.setenv("INTERNAL_API_TOKEN", token)

    with pytest.raises(SettingsError, match="INTERNAL_API_TOKEN: .*영문, 숫자, 기호만") as raised:
        load_backend_settings(env_file=None)
    assert token not in str(raised.value)


async def test_토큰이_없으면_설정을_만들지_못한다(monkeypatch):
    monkeypatch.delenv("INTERNAL_API_TOKEN", raising=False)

    with pytest.raises(ValidationError):
        BackendSettings()
