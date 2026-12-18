from pathlib import Path

import httpx2
from pydantic import BaseModel, TypeAdapter, ValidationError

from naengo_ai.settings import REPO_ENV_FILE, HeaderSecret, LocalSettings, load_settings

INTERNAL_TOKEN_HEADER = "X-Internal-Token"


class BackendSettings(LocalSettings):
    backend_url: str = "http://localhost:8080"
    internal_api_token: HeaderSecret


def load_backend_settings(env_file: Path | None = REPO_ENV_FILE) -> BackendSettings:
    return load_settings(
        BackendSettings,
        "백엔드 접속 설정을 읽지 못했다 — INTERNAL_API_TOKEN을 환경변수나 레포 맨 위 .env(.env.example 참고)에 둔다",
        env_file,
    )


class Ingredient(BaseModel):
    id: int
    name: str
    aliases: list[str]
    allergens: list[str]


class Allergen(BaseModel):
    code: str
    name: str


class BackendUnavailable(Exception):
    """Spring에서 목록을 받지 못했다."""


class BackendClient:
    """Spring에서 재료 표준 사전과 알레르기 코드 목록을 받는다. GET만 보낸다."""

    def __init__(self, http: httpx2.AsyncClient, settings: BackendSettings) -> None:
        self._http = http
        self._base_url = settings.backend_url.rstrip("/")
        self._token = settings.internal_api_token.get_secret_value()

    async def ingredients(self) -> list[Ingredient]:
        headers = {INTERNAL_TOKEN_HEADER: self._token}
        return await self._get("/internal/v1/ingredients", list[Ingredient], headers)

    async def allergens(self) -> list[Allergen]:
        return await self._get("/api/v1/allergens", list[Allergen], {})

    async def _get[T](self, path: str, kind: type[T], headers: dict[str, str]) -> T:
        url = f"{self._base_url}{path}"
        try:
            response = await self._http.get(url, headers={"Accept": "application/json", **headers})
        except (httpx2.HTTPError, httpx2.InvalidURL) as e:
            raise BackendUnavailable(f"{url}: {e!r}") from e
        if response.status_code == 401 and INTERNAL_TOKEN_HEADER in headers:
            raise BackendUnavailable(f"{url}: HTTP 401 — INTERNAL_API_TOKEN이 백엔드가 쓰는 값과 같은지 본다")
        if response.status_code != 200:
            raise BackendUnavailable(f"{url}: HTTP {response.status_code}")
        try:
            return TypeAdapter(kind).validate_json(response.content)
        except ValidationError as e:
            raise BackendUnavailable(f"{url}: 응답이 정한 모양이 아니다\n{e}") from e
