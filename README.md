# 냉고

냉장고 재고를 중심에 둔 레시피 추천 AI입니다. 캡스톤 디자인에서 만든 옛 냉고 AI 서버([캡스톤 팀 레포](https://github.com/2026-UOS-Capstone-Design-Team-4/naengo-ai))를 기획부터 다시 만들고 있습니다.

있는 재료와 알레르기를 말해 주면 Gemini 같은 범용 AI도 레시피를 잘 추천합니다. 다만 무엇을 언제 샀는지는 물어볼 때마다 사용자가 챙겨서 말해야 하고, 알레르기를 거르는 일은 LLM의 판단에 맡기게 됩니다. 그래서 냉고는 추천 자체보다 다음 두 가지에 집중해 설계했습니다. 아직 만드는 중이고, 재고 관리는 채팅 다음에 만듭니다.

- **냉장고 재고 관리:** 재료와 산 날을 한 번 넣어 두면, 보관 기간이 얼마 남지 않은 재료부터 추천에 씁니다. 요리할 때마다 재고를 고칠 필요는 없습니다. 보관 기간이 지난 재료는 추천에서 빠집니다(남아 있으면 되돌릴 수 있습니다). 레시피 카드에 나온 재고 가운데 실제로 없는 재료를 눌러서 빼면, 재고에서도 빠지고 남은 재료로 다시 추천합니다.
- **알레르기 거르기:** LLM이 답변을 만들기 전에, 알레르기 재료가 든 레시피를 재료 표준 사전의 알레르기 코드로 걸러 냅니다.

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

DB 비밀번호 같은 로컬 값은 레포 맨 위 `.env` 하나에 두고, docker compose와 백엔드(`./gradlew bootRun`)가 같이 읽습니다. 처음 한 번 레포 맨 위에서 만듭니다.

```bash
[ -f .env ] || cp .env.example .env   # 이미 있으면 덮어쓰지 않는다
```

> 예전 안내대로 `backend/.env`를 만들어 두었다면, 이제 그 파일을 읽는 곳이 없고, 읽지 않는다는 오류도 나지 않습니다. 레포 맨 위로 옮깁니다(`mv backend/.env .env`, 맨 위 `.env`가 이미 있으면 값을 옮겨 적고 `backend/.env`는 지웁니다). 예전처럼 `backend/`에서 `docker compose up -d --wait`를 치면 위 폴더의 compose.yaml을 찾아 세 서비스를 모두 띄우니(backend 컨테이너가 8080을 잡아 bootRun이 뜨지 않습니다), DB만 띄울 때는 아래처럼 `mysql`을 붙입니다.

띄우는 방법은 두 가지입니다. 서버 코드를 고칠 때는 DB만 Docker로 띄우고 서버는 로컬에서 실행합니다. 세 서버를 한 번에 확인할 때는 backend·ai·MySQL을 compose 명령 한 줄로 띄웁니다. 웹 화면(프론트엔드)은 어느 쪽이든 따로 띄웁니다.

### 개발할 때: DB만 Docker로

필요한 것: Docker, Java 21, [uv](https://docs.astral.sh/uv/). 백엔드와 AI 서버는 끝나지 않고 터미널을 잡고 있으니, 각각 새 터미널을 열어 레포 맨 위에서 시작합니다.

MySQL

```bash
docker compose up -d --wait mysql
```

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

### 한 번에 띄울 때: backend·ai·MySQL을 Docker로

필요한 것: Docker. 레포 맨 위에서 칩니다. 이미지를 빌드하고 세 서비스가 준비될 때까지 기다립니다.

```bash
docker compose up -d --build --wait
```

백엔드는 http://localhost:8080에 뜹니다. AI 서버는 호스트에 포트를 열지 않고, 백엔드 컨테이너만 compose 안에서 `http://ai:8000`으로 닿습니다.

로컬 `./gradlew bootRun`과 백엔드 컨테이너는 둘 다 8080을 씁니다. 한 번에 띄우기 전에는 bootRun을 끄고, 개발할 때로 돌아갈 때는 서버 컨테이너만 멈춥니다(MySQL은 그대로 둡니다).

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
