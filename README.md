# 냉고

냉장고 재고를 중심에 둔 레시피 추천 AI입니다. 캡스톤 디자인에서 만든 옛 냉고 AI 서버([캡스톤 팀 레포](https://github.com/2026-UOS-Capstone-Design-Team-4/naengo-ai))를 기획부터 다시 만들고 있습니다.

범용 요리 챗봇으로는 Gemini 같은 범용 AI를 이기기 어렵습니다. 그래서 냉고는 범용 AI가 모르는 **내 냉장고 재고**와, 알레르기 재료를 절대 내보내지 않는 추천에 집중합니다.

## 구조

| 폴더 | 맡은 일 | 스택 |
| --- | --- | --- |
| [`backend/`](backend) | 웹이 부르는 API 전부(회원, 재고, 레시피, 채팅 저장과 중계) | Spring Boot 4, Java 21, MySQL |
| [`ai/`](ai) | 채팅 답변(RAG), 레시피 검색 색인, 수집, 평가 | Python, FastAPI, LangGraph, Postgres(pgvector) |
| [`frontend/`](frontend) | 웹 화면 | React, TypeScript, Vite, Tailwind CSS |
| [`docs/`](docs) | 설계 문서 | |

서버를 왜 둘로 나눴는지, DB 테이블마다 어느 서버가 주인인지는 [docs/architecture.md](docs/architecture.md)에 있습니다.

## 캡스톤에서 바꾸는 것

캡스톤 AI 서버 코드를 다시 읽고 찾은 문제와, 새 설계에서 피하는 방법입니다.

| 캡스톤에서 | 새 설계에서 |
| --- | --- |
| 두 서버가 DB 하나를 같이 쓰고, 레시피·좋아요·채팅 API가 양쪽에 겹쳤다. | DB 테이블마다 주인 서버를 하나로 두고, 웹은 Spring만 부른다. |
| 답변을 끝까지 모아 검증한 뒤 한 번에 보내서, 첫 글자까지 LLM 호출을 여러 번 차례로 기다렸다. | 답변을 만드는 대로 흘려보낸다. |
| 검색이 동기 호출이라, 워커 하나짜리 서버에서 한 사람의 검색이 다른 요청까지 막는 구조였다. | 입출력은 모두 비동기로 부르고, AI 서버는 따로 둔다. |
| 알레르기를 이름 문자열로 비교해서 "갑각류"는 아무것도 못 걸렀고, "게"는 "맛있게"에도 걸렸다. | 재료에 알레르기 코드를 붙이고 코드로 거른다. |
| 사용자와 AI 메시지를 답변이 끝난 뒤 한꺼번에 저장해서, 실패하면 질문까지 사라졌다. | 사용자 메시지를 먼저 저장하고, 답변 중인 방은 409로 막는다. |
| 평가 도구가 미완성이었다. | 평가 케이스를 구현보다 먼저 쓴다. |

## 로컬 실행

DB 비밀번호 같은 로컬 값은 레포 맨 위 `.env` 하나에 두고, docker compose, 백엔드(`./gradlew bootRun`), AI 서버의 로컬 명령(마이그레이션·수집)이 같이 읽습니다. 처음 한 번 레포 맨 위에서 만듭니다.

```bash
[ -f .env ] || cp .env.example .env   # 이미 있으면 덮어쓰지 않는다
```

> `.env`를 이미 만들어 두었다면 `.env.example`에 새로 생긴 `POSTGRES_PASSWORD` 줄을 `.env`에 옮겨 적습니다. 이 줄이 없으면 Postgres를 띄우지 않는 compose 명령(`docker compose up -d --wait mysql` 등)도 모두 멈춥니다.

> 예전 안내대로 `backend/.env`를 만들어 두었다면, 이제 그 파일을 읽는 곳이 없고, 읽지 않는다는 오류도 나지 않습니다. 레포 맨 위로 옮깁니다(`mv backend/.env .env`, 맨 위 `.env`가 이미 있으면 값을 옮겨 적고 `backend/.env`는 지웁니다). 예전처럼 `backend/`에서 `docker compose up -d --wait`를 치면 위 폴더의 compose.yaml을 찾아 모든 서비스를 띄우니(backend 컨테이너가 8080을 잡아 bootRun이 뜨지 않습니다), DB만 띄울 때는 아래처럼 `mysql postgres`를 붙입니다.

띄우는 방법은 두 가지입니다. 서버 코드를 고칠 때는 DB만 Docker로 띄우고 서버는 로컬에서 실행합니다. 서버를 한 번에 확인할 때는 backend·ai·MySQL·Postgres를 compose 명령 한 줄로 띄웁니다. 웹 화면(프론트엔드)은 어느 쪽이든 따로 띄웁니다.

### 개발할 때: DB만 Docker로

필요한 것: Docker, Java 21, [uv](https://docs.astral.sh/uv/). 백엔드와 AI 서버는 끝나지 않고 터미널을 잡고 있으니, 각각 새 터미널을 열어 레포 맨 위에서 시작합니다.

MySQL(백엔드의 DB)과 Postgres(AI 서버의 DB)

```bash
docker compose up -d --wait mysql postgres
```

호스트에서 이미 5432를 쓰고 있으면(로컬에 설치한 Postgres 등) `.env`에 `POSTGRES_PORT=15432`처럼 다른 포트를 적습니다. AI 서버의 명령도 같은 값으로 붙습니다.

백엔드 (http://localhost:8080)

```bash
cd backend
./gradlew bootRun
```

AI 서버 (http://localhost:8000)

```bash
cd ai
uv run uvicorn naengo_ai.main:app --reload --port 8000
```

레시피 수집. Postgres를 띄운 뒤 `ai/`에서 칩니다. 첫 줄은 테이블을 만들고 바꾸는 마이그레이션으로, 처음 한 번과 마이그레이션이 더해졌을 때 칩니다.

```bash
cd ai
uv run alembic upgrade head
uv run python -m naengo_ai.collect 10000recipe --limit 300
```

만개의레시피 추천순 목록을 넘기며, 아직 저장하지 않은 레시피 페이지를 300개까지 받아 Postgres의 수집 원본 테이블에 넣습니다. 요청 사이에 1~2초를 쉬어서 300개면 10분쯤 걸립니다.

끝나면 저장한 수, 실패한 수, 목록을 몇 장까지 봤는지 출력합니다. 같은 명령을 다시 치면 목록을 1장부터 다시 넘기되, 저장한 레시피는 요청하지 않고 건너뜁니다. 많이 모은 뒤에는 출력의 "목록은 N장까지 봤다"를 보고 `--start-page N`을 붙이면 앞 장 목록을 다시 받지 않습니다. 대신 앞 장에서 실패했거나 저장하지 않은 레시피도 다시 받지 않으니, 그것까지 받으려면 `--start-page` 없이 돌립니다.

실패가 있었거나, 도중에 멈췄거나, limit을 채우기 전에 목록 끝에 닿았거나, 구조 정보를 하나도 꺼내지 못했으면 0이 아닌 종료 코드로 끝납니다. 목록 장이 차단 안내로 바뀌어도 목록 끝처럼 보이니, 목록 끝에 닿았다고 나오면 마지막 목록 장을 열어 봅니다. 도중에 멈추는 때는 사이트가 429(요청이 너무 많음)를 돌려줬을 때, 목록 페이지를 읽지 못했을 때, 구조 정보를 꺼낸 페이지 없이 구조 정보가 없는 페이지(구조 정보 없음, 404·410)가 5번 왔을 때, 구조 정보를 꺼낸 페이지 없이 레시피 페이지가 20번 실패했을 때(넘겨주기, 5xx, 시간 초과, 읽지 못한 구조 정보 등)입니다.

구조 정보가 없는 페이지는 저장하고 실패는 저장하지 않습니다. 그래서 구조 정보가 없는 페이지 때문에 멈췄으면 다시 돌릴 때 그다음 레시피부터 받지만, 실패한 페이지는 다시 돌릴 때 또 받습니다. 실패가 20개 이상 쌓여 같은 자리에서 멈추면 `--start-page`로 넘어갑니다.

구조 정보가 없는 페이지 때문에 멈췄거나, 출력에 "끝나기 직전에 구조 정보 없는 페이지 N개를 저장했다"가 나왔으면 로그에 나온 주소를 열어 봅니다. 차단 안내가 온 것이면 그 줄을 지워야 다시 받습니다. 시간을 두고 다시 돌립니다. 괄호 안에는 로그에 따옴표째 나온 주소 목록을 그대로 붙입니다.

```bash
docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
DELETE FROM raw_recipe_pages WHERE status <> 'extracted' AND url IN ('<주소 1>', '<주소 2>');
SQL
```

### 한 번에 띄울 때: backend·ai·MySQL·Postgres를 Docker로

필요한 것: Docker. 레포 맨 위에서 칩니다. 이미지를 빌드하고 네 서비스가 준비될 때까지 기다립니다.

```bash
docker compose up -d --build --wait
```

백엔드는 http://localhost:8080에 뜹니다. AI 서버는 호스트에 포트를 열지 않고, 백엔드 컨테이너만 compose 안에서 `http://ai:8000`으로 닿습니다.

로컬 `./gradlew bootRun`과 백엔드 컨테이너는 둘 다 8080을 씁니다. 한 번에 띄우기 전에는 bootRun을 끄고, 개발할 때로 돌아갈 때는 서버 컨테이너만 멈춥니다(MySQL과 Postgres는 그대로 둡니다).

```bash
docker compose stop backend ai
```

### 프론트엔드 (두 방법 모두)

필요한 것: Node 22. http://localhost:5173에 뜨고, `/api` 요청은 8080으로 넘깁니다.

```bash
cd frontend
npm ci
npm run dev
```

## 라이선스

이 레포의 코드와 문서는 [MIT](LICENSE)입니다. 냉고가 수집하는 레시피 원문과 사진은 원저작자에게 권리가 있어서, 이 레포에 올리지 않고 MIT도 적용되지 않습니다.
