from pathlib import Path
from typing import Annotated

from pydantic import AfterValidator, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

# 레포 맨 위 .env(ai/src/naengo_ai/settings.py에서 세 칸 위). 작업 폴더가 아니라 이 파일 자리로 잡아, ai/ 밖에서 쳐도
# 같은 파일을 읽는다. 개발 설치(uv sync)에서만 레포를 가리키고, 이미지처럼 패키지로 설치하면 없는 경로가 되어 읽지
# 않는다
REPO_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class SettingsError(RuntimeError):
    pass


def _header_safe(value: SecretStr) -> SecretStr:
    secret = value.get_secret_value()
    if not (secret.isascii() and secret.isprintable() and secret == secret.strip()):
        raise ValueError("영문, 숫자, 기호만 쓸 수 있고 앞뒤에 공백이 없어야 한다")
    return value


# HTTP 헤더에 싣는 비밀 값. 헤더에 실을 수 없는 값이면 HTTP 클라이언트가 그 값을 담은 오류를 내서, 읽을 때 막는다
HeaderSecret = Annotated[SecretStr, AfterValidator(_header_safe)]


class LocalSettings(BaseSettings):
    # .env에는 MySQL 값(DB_PASSWORD 등)도 들어 있어서 모르는 이름은 넘긴다. 빈 값은 compose(${...:-기본값})처럼 없는
    # 것으로 본다. .env는 한국어 주석이 든 UTF-8 파일이다
    model_config = SettingsConfigDict(
        extra="ignore", env_ignore_empty=True, env_file_encoding="utf-8", hide_input_in_errors=True
    )


def load_settings[T: LocalSettings](kind: type[T], hint: str, env_file: Path | None = REPO_ENV_FILE) -> T:
    """로컬 명령이 쓴다. 환경변수를 먼저 보고, 없는 값은 env_file에서 읽는다. 읽지 못하면 hint를 앞세운 오류를 낸다."""
    try:
        return kind(_env_file=env_file)
    except ValidationError as e:
        # pydantic 오류를 그대로 찍으면 .env의 다른 비밀 값까지 나와서, 항목 이름과 이유만 옮긴다
        problems = "\n".join(
            f"{str(error['loc'][0]).upper()}: {error['msg']}" for error in e.errors(include_input=False)
        )
        raise SettingsError(f"{hint}\n{problems}") from None
