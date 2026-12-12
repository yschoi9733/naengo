# 이 레포에서 워크트리를 지울 때 함께 지워도 되는 것으로 치는 무시 대상의 판정. 실행하지 않고 scripts/ignored-check.sh 가
# source 한다. 레포마다 따로 쓰는 파일이다(SKILL.md "이 스킬을 고칠 때") — 어느 레포에나 있는 자리(.DS_Store·최상위
# .idea·하네스 설정·/issue 의 기록 파일·빈 디렉터리)는 ignored-check.sh 가 판정하므로 여기 적지 않는다.
#
# repo_regenerable <슬래시를 뗀 워크트리 기준 상대경로> 가 참이면 지워도 되는 것으로 친다. 이 파일에서 쓸 수 있는 것은
# ignored-check.sh 의 plain_file·plain_dir(링크가 아닌 일반 파일·디렉터리)·ide_local_only(.idea 안에 사람이 남기려고
# 만드는 것이 없다)와 임시 파일 "$probe" 다. 아무것도 지우지 않고 출력도 내지 않는다.
#
# 여기서 참으로 치는 것은 /issue 3단계 게이트(CLAUDE.md `빌드 / 실행` 절 — backend 의 ./gradlew build, ai 의 uv run ruff·
# pytest, frontend 의 npm ci·npm run lint·npm test·npm run build·npm run format:check)와 IDE 가 만드는 자리(다시 만들 수
# 있다)뿐이다:
#   - frontend/node_modules 디렉터리(npm ci 가 package-lock.json 대로 통째로 다시 만든다. 개발 서버·Vitest 의 캐시
#     node_modules/.vite·타입 검사의 node_modules/.tmp 도 그 안이다)
#   - frontend/dist 디렉터리(게이트의 npm run build 가 만든다. vite build 는 빌드마다 dist 를 비우고 다시 쓰는 산출물
#     자리라 사람이 무엇을 둘 곳이 아니다)
#   - backend/build·backend/.gradle 디렉터리(./gradlew build 가 만드는 산출물과 Gradle 의 프로젝트 캐시)
#   - ai/.venv 디렉터리(uv run 이 uv.lock 대로 만든다)와 ai/.pytest_cache·ai/.ruff_cache 디렉터리(pytest·ruff
#     의 캐시), ai/ 아래 어느 깊이든 __pycache__ 디렉터리(파이썬이 import 할 때 쓰는 컴파일 캐시)
#   이것들은 게이트가 매번 만들어서, 사람이 보게 하면 머지 정리가 매번 멈춘다. 대신 안에 손으로 둔 것(node_modules·
#   .venv 안을 고친 디버깅 패치, dist·build 에 둔 비교용 파일)은 지켜 주지 않는다 — 남길 패치는 레포에 둔다.
#   - backend·ai·frontend 바로 아래의 .idea 디렉터리(개발자가 그 폴더만 JetBrains IDE 로 열면 생긴다). 최상위 .idea 처럼
#     사람이 남기려고 만드는 것이 들었으면 사람이 본다. WebStorm 에서 사람이 켜는 설정(File Watchers 의 watcherTasks.xml,
#     Prettier 의 prettier.xml, 린터의 jsLinters/)은 WebStorm 이 스스로도 쓰는지 재 보지 않아 남기려는 것으로 치지 않는다 —
#     치면 열기만 해도 정리가 매번 멈출 수 있다
# 그 밖은 사람이 본다 — 비밀 값 파일(어느 폴더든 .env·.env.*·application-local.*, frontend 의 *.local), 수집한 데이터
# ai/data/·맨 위 /data/, 편집기 설정 .vscode/ 안의 파일(extensions.json 밖), 로그 frontend/logs/·*.log, frontend/dist-ssr/
# 같은 것이다. 게이트가 늘 만든다고 실측한 자리만 이 목록에 더한다 — .gitignore 에 걸려 사람이 둔 스크립트·메모가 추적
# 밖에 숨을 수 있다(이전 리뷰에서 나온 기준이다).
# 이름만으로 넘기지 않는다. 같은 이름이 다른 자리에 있으면 사람이 만든 것일 수 있다 — 엉뚱한 자리의 node_modules·dist·
# .idea·.venv·__pycache__(.gitignore 가 어느 깊이든 무시한다).

repo_regenerable() {
  local q=$1
  case "$q" in
    frontend/node_modules | frontend/dist | backend/build | backend/.gradle | ai/.venv | ai/.pytest_cache | ai/.ruff_cache)
      plain_dir "$q"
      return
      ;;
    ai/*/__pycache__ | ai/__pycache__)
      plain_dir "$q"
      return
      ;;
    backend/.idea | ai/.idea | frontend/.idea)
      plain_dir "$q" && ide_local_only "$q"
      return
      ;;
  esac
  return 1
}
