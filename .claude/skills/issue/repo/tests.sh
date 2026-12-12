# 이 레포의 게이트가 만드는 자리를 판정하는 repo/ignored.sh 의 테스트. 실행하지 않고 tests/run.sh 가 source 한다 — 그 파일의
# run·check·has·hasnt·ok·bad·setup_fail 과, 이 레포 맨 위 .gitignore 를 그대로 둔 시험용 워크트리 "$IG"("$R" 은 그 레포)를 쓴다.
# 레포마다 따로 쓰는 파일이다(SKILL.md "이 스킬을 고칠 때"). 만든 것은 다 치워 "$IG" 를 CLEAN 으로 돌려준다.

# 이 레포는 frontend/ 에 .gitignore 가 따로 있다 — 그것도 그대로 쓴다.
mkdir -p "$IG/frontend" || setup_fail "ignored frontend 폴더"
cat "$HERE/../../../../frontend/.gitignore" > "$IG/frontend/.gitignore" || setup_fail "레포 frontend/.gitignore 복사"
# 게이트(backend 의 ./gradlew build, ai 의 uv run ruff·pytest, frontend 의 npm ci·npm run build)·JetBrains IDE 가
# 만드는 자리는 다시 만들 수 있다 — frontend/node_modules·frontend/dist, backend/build·backend/.gradle, ai/.venv·
# ai/.pytest_cache·ai/.ruff_cache·ai 아래의 __pycache__, 폴더 바로 아래의 .idea.
# node_modules 안의 개발 서버·Vitest 캐시(.vite)와 타입 검사 기록(.tmp)도 그 안이라 함께 넘어간다.
mkdir -p "$IG/frontend/src" "$IG/frontend/node_modules/react/cjs" "$IG/frontend/node_modules/.vite/vitest" "$IG/frontend/node_modules/.tmp" \
  "$IG/frontend/dist/assets" "$IG/backend/build/classes/java/main" "$IG/backend/.gradle/9.8.2" "$IG/ai/.venv/bin" \
  "$IG/ai/.pytest_cache/v" "$IG/ai/.ruff_cache/0.17.6" "$IG/ai/src/naengo_ai/__pycache__" \
  "$IG/ai/tests/__pycache__" "$IG/backend/.idea" "$IG/ai/.idea" "$IG/frontend/.idea"
touch "$IG/frontend/node_modules/react/cjs/react.development.js" "$IG/frontend/node_modules/.vite/vitest/results.json" \
  "$IG/frontend/node_modules/.tmp/tsconfig.app.tsbuildinfo" "$IG/frontend/dist/index.html" "$IG/frontend/dist/assets/index-abc123.js" \
  "$IG/backend/build/classes/java/main/App.class" "$IG/backend/.gradle/9.8.2/gc.properties" "$IG/ai/.venv/bin/python" \
  "$IG/ai/.pytest_cache/v/lastfailed" "$IG/ai/.ruff_cache/0.17.6/123" \
  "$IG/ai/src/naengo_ai/__pycache__/main.cpython-313.pyc" "$IG/ai/tests/__pycache__/test_health.cpython-313.pyc" \
  "$IG/backend/.idea/workspace.xml" "$IG/ai/.idea/workspace.xml" \
  "$IG/frontend/.idea/workspace.xml" "$IG/frontend/.DS_Store"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: 게이트·JetBrains IDE 가 만드는 자리뿐" CLEAN
# 이름이 맞아도 디렉터리가 아니거나 링크면 사람이 본다.
mv "$IG/frontend/dist" "$T/ign-dist" || setup_fail "ignored dist 옮기기"
printf 'x\n' > "$IG/frontend/dist"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: 파일인 dist" KEEP
has "ignored: 파일인 dist 줄" "keep frontend/dist"
rm -f "$IG/frontend/dist"
ln -s "$T/ign-dist" "$IG/frontend/dist" || setup_fail "ignored dist 링크"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: 링크인 dist" KEEP
has "ignored: 링크인 dist 줄" "keep frontend/dist"
rm -f "$IG/frontend/dist"
mv "$T/ign-dist" "$IG/frontend/dist" || setup_fail "ignored dist 되돌리기"
# 폴더마다 두는 비밀 값 파일(맨 위 .env 는 tests/run.sh 가 본다)도 사람이 본다.
mkdir -p "$IG/backend"
printf 'DB_PASSWORD=y\n' > "$IG/backend/.env"
printf 'API_PROXY_TARGET=y\n' > "$IG/frontend/.env.local"
mkdir -p "$IG/backend/src/main/resources"
printf 'x: y\n' > "$IG/backend/src/main/resources/application-local.yml"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: 폴더 안의 비밀 값 파일" KEEP
has "ignored: backend/.env 줄" "keep backend/.env"
has "ignored: frontend/.env.local 줄" "keep frontend/.env.local"
has "ignored: application-local 줄" "keep backend/src/main/resources/application-local.yml"
rm -rf "$IG/backend/.env" "$IG/frontend/.env.local" "$IG/backend/src"
# 수집한 데이터는 레포에 없다(공개 레포라 커밋하지 않는다) — 사람이 본다.
mkdir -p "$IG/data/raw" "$IG/ai/data/raw"
printf '{}\n' > "$IG/data/raw/recipes.json"
printf '{}\n' > "$IG/ai/data/raw/recipes.json"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: 수집한 데이터" KEEP
has "ignored: data 줄" "keep data/"
has "ignored: ai/data 줄" "keep ai/data/"
rm -rf "$IG/data" "$IG/ai/data"
# 사람이 만든 무시 대상은 다른 곳에 없을 수 있다 — remove 가 묻지 않고 지우므로 사람이 본다. 편집기 설정, 로그,
# 게이트가 만들지 않는 빌드 폴더(dist-ssr)가 그렇다. 그때도 게이트가 만든 자리는 목록에 넣지 않는다.
mkdir -p "$IG/frontend/.vscode"
printf '{}\n' > "$IG/frontend/.vscode/settings.json"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: 편집기 설정" KEEP
has "ignored: 편집기 설정 줄" "keep frontend/.vscode/settings.json"
rm -rf "$IG/frontend/.vscode"
mkdir -p "$IG/frontend/logs" "$IG/frontend/dist-ssr"
touch "$IG/frontend/logs/dev.txt" "$IG/frontend/npm-debug.log.1" "$IG/frontend/dist-ssr/entry-server.js"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: 로그·dist-ssr" KEEP
has "ignored: 로그 폴더 줄" "keep frontend/logs/"
has "ignored: 로그 파일 줄" "keep frontend/npm-debug.log.1"
has "ignored: dist-ssr 줄" "keep frontend/dist-ssr/"
hasnt "ignored: node_modules 는 목록에 없다" "keep frontend/node_modules/"
hasnt "ignored: dist 는 목록에 없다" "keep frontend/dist/"
hasnt "ignored: build 는 목록에 없다" "keep backend/build/"
hasnt "ignored: .venv 는 목록에 없다" "keep ai/.venv/"
hasnt "ignored: __pycache__ 는 목록에 없다" "__pycache__"
rm -rf "$IG/frontend/logs" "$IG/frontend/npm-debug.log.1" "$IG/frontend/dist-ssr"
# 폴더 바로 아래의 .idea(backend·ai·frontend 를 IDE 로 따로 열었을 때)도 같다 — 남기는 폴더가 있으면 사람이 본다.
for sub in backend ai frontend; do
  mkdir -p "$IG/$sub/.idea/runConfigurations"
  touch "$IG/$sub/.idea/runConfigurations/dev.xml"
  run "$R" "$S/ignored-check.sh" "$IG"
  check "ignored: 실행 구성이 든 $sub/.idea" KEEP
  has "ignored: $sub/.idea 줄" "keep $sub/.idea/"
  rm -rf "$IG/$sub/.idea/runConfigurations"
done
# 이름만으로 넘기지 않는다 — node_modules·dist·.venv·__pycache__ 는 어느 깊이든 무시된다. 게이트·IDE 가 만드는
# 자리가 아니면 사람이 본다.
mkdir -p "$IG/frontend/tools/node_modules/x" "$IG/frontend/src/pages/dist" "$IG/tools/.venv/bin" \
  "$IG/tools/__pycache__"
touch "$IG/frontend/tools/node_modules/x/index.js" "$IG/frontend/src/pages/dist/out.js" \
  "$IG/tools/.venv/bin/python" "$IG/tools/__pycache__/x.cpython-313.pyc"
run "$R" "$S/ignored-check.sh" "$IG"
check "ignored: 엉뚱한 자리의 node_modules·dist·.venv·__pycache__" KEEP
has "ignored: 깊은 node_modules 줄" "keep frontend/tools/node_modules/"
has "ignored: 깊은 dist 줄" "keep frontend/src/pages/dist/"
has "ignored: 엉뚱한 .venv 줄" "keep tools/.venv/"
has "ignored: ai 밖의 __pycache__ 줄" "keep tools/__pycache__/"
rm -rf "$IG/tools" "$IG/frontend/tools" "$IG/frontend/src/pages"
# 만든 것을 치운다.
rm -rf "$IG/frontend" "$IG/backend" "$IG/ai"
REPO_TESTS_DONE=yes
