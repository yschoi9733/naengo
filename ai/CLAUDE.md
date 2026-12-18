# ai/CLAUDE.md

레포 맨 위 CLAUDE.md(서버 사이 규칙·게이트·Git·라벨)를 먼저 따른다. 여기는 `ai/`에만 해당하는 규칙이다.

## 프로젝트

- **Naengo AI** — 냉고의 AI 서버. 밖에 열지 않고 Spring에서만 호출을 받는 내부 서버로, 채팅 답변(RAG — LangGraph 에이전트), 레시피 검색 색인, 레시피 수집, 평가, 나중에 붙일 재료 인식을 맡는다. 배포 이름 `naengo-ai`(pyproject)는 옛 캡스톤 레포 이름과 같지만 이 레포의 `ai/`를 가리킨다.
- Python 3.13 / uv / FastAPI / Postgres(SQLAlchemy async·asyncpg, 마이그레이션은 Alembic). LLM은 Claude API(`anthropic` SDK)를 들였고, LangGraph·Gemini API·pgvector 확장은 처음 쓰는 PR에서 더한다. 명령은 모두 `ai/`에서 `uv run ...`으로 친다(compose 명령은 레포 맨 위에서 친다).
- 코드는 `src/naengo_ai/` 아래에 기능별 패키지로 둔다 — `api`(Spring이 부르는 내부 HTTP) · `graph`(LangGraph 흐름) · `search`(색인·검색) · `collect`(수집) · `eval`(평가). 처음 쓰는 PR에서 만든다.
- LLM은 일에 따라 나눠 쓴다 — 글 정리는 Claude API, 영상이 드는 일(재료 인식·유튜브 수집)은 Gemini API로 하고, 채팅 답변 모델은 평가 점수를 보고 정한다.

## 코딩 규칙

- 요청을 처리하는 길의 입출력은 모두 async로 부른다. 동기 라이브러리(동기 DB 드라이버·동기 SDK)는 `asyncio.to_thread`로 감싸고, async 함수 안에서 끝날 때까지 막고 기다리는 호출(PydanticAI `run_sync`·`asyncio.run`)을 부르지 않는다. SQLAlchemy `AsyncConnection.run_sync`는 막지 않으니 쓴다.
- 예외를 삼키지 않는다. 실패는 로그에 남기고 Spring에 실패로 돌려준다.
- 설정과 비밀 값은 `pydantic-settings`로 환경변수에서 읽는다. 로컬 명령(마이그레이션·수집·초안 만들기·맞추기)은 레포 맨 위 `.env`도 읽고, 테스트는 읽지 않는다.
- DB 스키마는 Alembic(`migrations/versions/`)으로만 바꾼다. 머지된 마이그레이션은 고치지 않고 새로 더한다.
- DB가 필요한 테스트는 `postgres_url`·`engine` 픽스처(Testcontainers)를 쓴다. Docker가 없으면 건너뛰고, CI는 건너뛴 테스트가 있으면 실패한다.
- 주고받는 데이터는 Pydantic 모델로 쓰고, 함수에는 타입 힌트를 단다(테스트 함수는 빼도 된다).
- 테스트는 pytest로 쓰고, LLM·임베딩 호출은 가짜로 바꿔 네트워크와 비용 없이 돌게 한다. 실제 모델로 재는 평가는 `eval` 패키지에 두고 `tests/`에는 넣지 않는다.
- 프롬프트·모델·검색 방식을 바꾸는 PR에는 평가를 돌린 전후 점수를 적는다(평가 도구를 만든 뒤부터).
- 수집기는 robots.txt를 지키고 요청 사이에 간격을 둔다. 로그인하지 않고, 사진·영상 파일은 요청하지 않는다. 수집 결과는 `ai/data/`(.gitignore에 있다)나 DB에만 둔다.
- 서식과 린트는 ruff(`pyproject.toml`)가 정한다. 고친 뒤 `uv run ruff format .`으로 맞춘다.
