# 로컬 릴리스 재현

선택한 Git 리비전에서 생성 코드, 내장 UI, 바이너리, Docker 이미지를 다시 빌드하는
절차입니다. 버전, 체크섬, 다이제스트를 고정해도 비트 단위로 동일한 이미지가 보장되지는
않으므로 빌더, 플랫폼, 타임스탬프, 이미지 메타데이터 차이는 따로 기록하세요. 입력
고정은 레지스트리·모듈 서버 신뢰, 공급망 검토, 취약점 점검을 대신하지 않습니다. 이
절차는 이미지를 게시하거나 운영 환경에 배포하거나 신고를 발송하지 않습니다.

## Actions 역할과 실행 이름

| 파일 및 표시 이름 | 역할 |
| --- | --- |
| `ci.yml`, `CI - checks (auto/manual)` | GitHub 호스팅 `ubuntu-24.04` 러너에서 master 자동 푸시, PR·머지 큐 검증, 수동 검증을 실행합니다. 실행 이름에 이벤트와 브랜치가 포함됩니다. |
| `arm64-image.yml`, `ARM64 image (manual)` | 수동 전용. GitHub 호스팅 x86_64 러너의 QEMU 환경에서 ARM64 런타임 이미지를 빌드하고 CLI 스모크 테스트를 실행합니다. `ci.yml` 통과에는 이 검증이 포함되지 않습니다. |

자동 푸시 실행은 `master`에만 적용되며 PR과 수동 실행은 계속 사용할 수 있습니다.
같은 워크플로·이벤트·PR 번호의 새 실행만 이전 실행을 취소하며, master 푸시·머지
큐·수동 실행은 실행별 그룹을 써서 서로 취소하지 않습니다. 머지 큐, master 푸시, 수동
이벤트는 이미지 빌드와 엔진 테스트를 포함한 전체 스위트를 실행합니다. base-to-head
전체 변경이 `docs/` 아래 일반 Markdown 파일이나 루트 `README.md`/`README.en.md`뿐인
PR만 운영 문서 회귀, 상대 링크 검사, 릴리스 메타데이터 검사로 축소 실행됩니다. 시크릿
스캔과 의존성 취약점 검사는 모든 PR에서 필수입니다. 지침 파일, 비일반 파일,
코드·설정·락파일 변경, 빈 diff, 비교 불가 diff는 모두 전체 스위트를 선택하며, 이름
변경은 삭제된 경로와 추가된 경로를 모두 검사합니다.

이 조직 소유 저장소는 기본 브랜치(`master`)에 GitHub 네이티브 머지 큐를 요구합니다.
목표 정책은 [`merge-queue.ruleset.json`](../../.github/merge-queue.ruleset.json)에
기록되어 있으며(우회 행위자 없음, GitHub Actions 필수 체크 3종, 후보 1건씩 처리,
`ALLGREEN` 그룹화), 머지 전 최신 결합 후보를 검증합니다. PR 체크는 새 master 커밋마다
추가 리베이스를 요구하지 않으며, 큐의 45분 응답 마감 시간이 개별 테스트나 잡 타임아웃을
늘리지도 않습니다. 워크플로는 범위 선택기가 축소 범위를 돌려주더라도 `pull_request`
외 이벤트에서는 독립적으로 전체 커버리지를 강제합니다. 문서 전용 PR 결과는 별도로
표시되며 `PASS_AUTOMATED`나 머지 큐 후보 수용을 주장하지 않습니다.

JSON 파일은 설정 기록일 뿐이므로 파일만 고쳐서는 GitHub 규칙이 바뀌지 않습니다.
활성화된 [저장소 규칙 세트](https://github.com/cheesetrap-io/cheesetrap/rules)와
실제 `merge_group` 실행을 확인하세요. PR 체크 통과가 머지 큐 후보 통과를 뜻하지는
않습니다. 필수 체크는 `Secret scan`, `Dependency vulnerabilities`, `automated`이며
필수 작업이 건너뛰어지면 통과로 인정하지 않습니다.

`scripts/test-acceptance.py`는 SQL·OpenAPI·UI 타입 생성, 계약 및 생성물 diff 검사,
UI 빌드를 담당합니다. CI는 소스, 전체 Go 통합, 브라우저 컴포넌트를 명시적
`release-check.sh --component-results` 게이트로 검증합니다. 필수 `automated` 판정은
소스, 브라우저, 통합, 라이브 Testcontainers, 엔진 잡이 모두 성공해야 통과합니다.
컴포넌트 결과만으로는 로컬 전체 수용 게이트를 통과할 수 없으며,
`release-check.sh --acceptance-results`는 `--component` 없이 실행한 전체 수용 결과를
요구합니다. `Build pinned images`는 AMD64 앱 이미지와 고정 센서를 빌드하며,
`scripts/test-e2e.sh`는 독립 로컬 러너로 유지됩니다. 실패 시 해당 잡, 단계 로그, 요약을
확인하세요.

## 소스 전용 공개 릴리스

초기 릴리스는 MIT 라이선스의 자체 소스와 각 원본 라이선스·저작권을 유지하는 서드파티
구성 요소로 이루어집니다. 아래 이미지·바이너리 빌드는 재현성을 확인하기 위한 것이며
레지스트리 업로드나 배포 아티팩트 게시를 수행하지 않습니다. Cowrie의 JA4+ FoxIO
조건은 소스 설치에도 그대로 적용됩니다.

선택한 공개 커밋에서 `Secret scan`, `Dependency vulnerabilities`, `automated` 잡이
모두 성공해야 합니다. 푸시 전에 `.gitleaks.toml`과 `.gitleaksignore`로 Gitleaks를
실행하고 탐지 결과를 우회하지 마세요. 대상 저장소는
[cheesetrap-io/cheesetrap](https://github.com/cheesetrap-io/cheesetrap)입니다.
의존성 검토와 전체 후보 수용 검증은 별도 릴리스 게이트로 유지합니다.

`Dependency vulnerabilities`는 라이프사이클 스크립트 없이 npm 락 그래프를 감사하며,
`web/npm-audit-exceptions.json`에 기록된 검토 완료 개발 전용 권고만 예외로 허용합니다.
Go 호출 경로는 고정된 govulncheck v1.9.0으로 Linux AMD64와 ARM64에서 점검합니다.
평문 Go 출력에서 취약점이 탐지되거나 DB 조회 오류가 나면 0이 아닌 코드로 실패합니다.
도달 불가능하다고 판단된 권고도 별도 검토가 필요하며, 이 검사를 통과했다고 컨테이너
OS나 Python 패키지에 취약점이 없다는 뜻은 아닙니다.

## 도구와 입력

`deploy/toolchain.lock.json`은 Go 1.27.5, Node 22.23.1, npm 10.9.8, sqlc 1.31.1,
Orval 8.46.0을 고정합니다. `GOTOOLCHAIN=local`로 Go 버전 자동 전환을 막고, Node는
`.nvmrc`와 맞춥니다. Python 3 표준 라이브러리, Docker Compose, BuildKit도 필요합니다.
완전한 밀폐(hermetic) 빌드가 아니므로 호스트 도구와 OS 정보를 따로 기록하세요. 지원되는
배포 백엔드는 [기준 배포 가이드](reference-deployments.md)를 따릅니다.

`deploy/images.lock.json`은 Node, Go, Debian, PostgreSQL, 센서 베이스 다이제스트를
고정하고, `sensors/images.lock`은 엔진 소스와 패치 해시를 연결합니다. Compose의
`:local` 앱·웹 태그는 이 체크아웃에서 빌드한 로컬 이름이지 원격 `latest`가 아닙니다.
실제 이미지 ID를 기록하세요. 유동 `latest` 태그와 다이제스트 없는 외부 운영 이미지는
금지합니다.

## 새 체크아웃에서 빌드하기

다른 체크아웃의 생성물이나 `node_modules`를 복사하지 마세요. `RELEASE_REVISION`에는
선택한 커밋을, `SOURCE_REPOSITORY`에는 `https://github.com/cheesetrap-io/cheesetrap.git`
또는 로컬 저장소 경로 등 접근 가능한 저장소를 지정합니다. 이 절차는 푸시하지 않습니다.

```sh
# Set SOURCE_REPOSITORY and RELEASE_REVISION to the selected repository and commit.
git clone --no-local "$SOURCE_REPOSITORY" cheesetrap-release
cd cheesetrap-release
git checkout --detach "$RELEASE_REVISION"
export GOTOOLCHAIN=local GOENV=off GOWORK=off
test "$(go env GOVERSION)" = go1.27.5
test "$(node --version)" = v22.23.1
test "$(npm --version)" = 10.9.8
scripts/release-check.sh --metadata-only

# Initial setup requires package-server and registry access.
go mod download
go mod verify
npm --prefix web ci --no-audit --no-fund

# Generate SQL, OpenAPI, TypeScript, UI assets, and the binary in that order.
scripts/generate-sql.sh
go run ./cmd/cheesetrap api-schema --out api/openapi.json
npm --prefix web run generate:api
npm --prefix web run test:api
git diff --exit-code -- internal/store/db api/openapi.json web/src/api/schema.d.ts web/src/api/generated
test -z "$(git ls-files --others --exclude-standard -- internal/store/db api/openapi.json web/src/api/schema.d.ts web/src/api/generated)"
npm --prefix web run build
mkdir -p bin
CGO_ENABLED=0 go build -trimpath -buildvcs=false -tags=release -ldflags='-s -w' -o bin/cheesetrap ./cmd/cheesetrap

# Docker also builds the UI from locked dependencies and embeds it for release.
docker build -f deploy/Dockerfile -t cheesetrap:release-check .
docker build --target patched -t cheesetrap-web:release-check sensors/web
python3 -B scripts/test-python.py image --image cheesetrap-web:release-check
docker image inspect cheesetrap:release-check cheesetrap-web:release-check --format '{{.Id}}'
```

UI 에셋이 없으면 Go `-tags=release` 빌드가 실패합니다. 비릴리스 플레이스홀더 바이너리는
배포하지 마세요. 로컬과 Docker 빌드 모두 `-buildvcs=false`를 쓰므로 리비전과 소스
해시는 별도로 기록합니다. Docker 컨텍스트에서는 시크릿, 원본 로그, `.git`,
`node_modules`, 로컬 바이너리가 제외되며 빌드된 이미지에는 필수 라이선스 파일이
포함됩니다.

## 자동 검증과 외부 검증

통합·브라우저 수집 테스트는 임시 로그가 놓인 실제 파일시스템 사용량을 측정합니다.
`TMPDIR` 사용률이 90% 이상이면 수집이 일시 중지되고 테스트가 타임아웃될 수 있으며,
설치 사전 점검도 최소 10 GiB 여유 공간이 필요합니다. 여유 공간이 충분한 전용 테스트
파일시스템을 `TMPDIR`로 지정하세요(같은 파일시스템 안의 다른 디렉터리로는 해결되지
않습니다). 90% 임계값이나 용량 검사를 끄지 말고, 파일시스템·최초 실패·새 체크아웃
재시도 결과를 함께 기록하세요.

Docker Desktop은 새 마운트 경로를 자동으로 공유하지 않을 수 있습니다. 복구 테스트의
바인드 입력은 `.local/restore` 아래 고유 디렉터리를 쓰고 테스트 후 해당 디렉터리만
삭제합니다. 로컬 Docker가 체크아웃 경로를 읽을 수 있으면 전역 Docker 설정을 바꾸거나
기존 서비스를 재시작할 필요가 없습니다.

```sh
# Prepare Chromium and system libraries first. Network access is required.
(cd web && npx --no-install playwright install --with-deps --only-shell chromium)
scripts/test-acceptance.sh --automated-only
# Use the actual path printed by the runner, not this placeholder.
scripts/release-check.sh --acceptance-results .local/acceptance/ACTUAL_RUN/results.json
```

CI는 동일한 도구와 생성기로 픽스처 기반 Go 단위 테스트, `vet`, Python 회귀, 격리
PostgreSQL 통합 테스트, Chromium E2E, UI 테스트·빌드를 실행합니다. 오프라인 픽스처는
운영 네트워크나 실제 SMTP를 쓰지 않는다는 뜻이지, 최초 모듈·브라우저·이미지 다운로드에
네트워크가 필요 없다는 뜻이 아닙니다. CI Linux와 DB 컨테이너는 실제 호스트 경계 수용
검증을 대신하지 못합니다.

`python3 -B scripts/test-python.py regression`은 러너 동작, 백업·복구, 원본 보관,
용량·성능 계산, 운영 문서, 엔진 네트워크 정책·정리·로테이션 테스트를 실행합니다.
`--list`로 선택된 파일 목록을 볼 수 있으며, 빈 수집, 필수 건너뛰기, 실패, 파일당
180초 초과는 모두 실패 처리됩니다. 설치 Python 테스트는 Go 수용 테스트에서 간접
호출되며, 호환 키 `runner-tests`가 이제 회귀 스위트 전체를 포괄합니다.

센서 이미지를 빌드한 뒤에는 별도의 필수 이미지 테스트를 실행합니다. 러너는 로컬 태그를
이미지 ID로 해석해 출력하고 필요한 테스트만 읽기 전용으로 마운트한 채 `--network none`,
읽기 전용 루트 파일시스템, 임시 `/tmp`, `CHEESETRAP_REQUIRE_TWISTED_TESTS=1`로
실행합니다. 요청 증거 단위 테스트에 이어 별도 컨테이너에서 직접 리액터 스크립트를
돌리며 각 컨테이너 기본 제한 시간은 120초입니다. 실패·타임아웃·중단 시 자신이 만든
컨테이너만 정리합니다. CI 로그에 `PASS_PYTHON_IMAGE`와 이미지 ID가 출력되므로 후보
커밋을 해당 워크플로 실행과 대조하세요. 이미지 빌드나 `PASS_AUTOMATED`만으로는 이
검증을 대체할 수 없으며 두 게이트 모두 통과해야 합니다.

Testcontainers 경계 회귀 테스트는 `python3 -B scripts/test-testcontainers.py`입니다.
CI의 `Verify Testcontainers loopback ports and locked Ryuk image` 단계가 실제 바인딩,
이미지, 정리를 확인하며 Go 단위 테스트는 빈 호스트 주소나 IPv6 와일드카드 같은 우회를
거부합니다. 같은 CI 단계에서 도달 불가 소켓으로 데몬 폴백이 없음을 검증합니다. 순차
생성·정리 테스트는 이전 Ryuk 종료를 기다리지 않고 다음 배치를 시작해 세션 분리와
리소스 소유권을 확인하며, 중첩 리스 회귀 테스트는 라이브 스택 3개의 리소스 상한,
데이터 독립성, 정리를 검증합니다. 전체 통합 실행은 측정된 패키지 소요 시간을 바탕으로
메모리, jobs/retention, 나머지 패키지, store 4개 배치를 균형 배치합니다. 앞선 3개를
먼저 시작하고 빈 슬롯이 생기면 store를 실행해 각 스택의 리소스 상한과 패키지 직렬
실행을 유지합니다. 새 패키지는 나머지 패키지 배치에 들어가며 필수 격리 그룹이 누락되면
실행 전에 실패합니다. 선택된 모든 배치가 통과해야 하며, 한 배치의 실패가 나머지 선택
테스트를 취소하지 않습니다. 중단 시 활성 배치가 자체 리소스를 해제할 때까지 기다리며
공개 단계 타이밍은 원래 배치 순서를 유지합니다. 시작·테스트 실패와 정리 실패가 겹치면
원래 오류를 주 오류로 유지하고 공개 출력에 고정된 정제 범주를 덧붙입니다.

네트워크 정책, 엔진, 입력 경계가 바뀌면 영향받는 경계에 대해 새 수용 검증을 수행해야
합니다. 과거 Linux 증거에 현재 소스 해시만 덧붙이는 것은 재검증이 아닙니다. 과거 유한
부하 측정 결과는 무제한 운영이나 최소 하드웨어 사양을 보장하지 않으므로 실제 유입량과
[보관 가이드](retention.md)를 기준으로 보호 데이터, 보고서 복사본, WAL, 백업·복구
공간을 산정하세요.

## 공개 진단 정보

통합 및 E2E `CI_CHECK` 요약은 명령당 최대 20개 단계 타이밍(PostgreSQL 시작,
부트스트랩, 마이그레이션, 테스트, 정리)을 공개합니다. 여기에는 고정된 단계 이름과
제한된 밀리초 정수만 들어가며 DB URL, 자격 증명, 컨테이너 식별자, 명령어, 런타임
출력은 포함되지 않습니다. 타이밍은 진단용일 뿐 합불 판정에 영향을 주지 않습니다.

요약에는 검증된 비공개 배치 로그에서 추출한 최대 64개 패키지 타이밍도 투영됩니다.
각 행은 배치 순번, 추적 중인 Go 소스 디렉터리에서 도출한 패키지명, 밀리초 단위로
반올림한 경과 시간(최대 20분)을 담습니다. 테스트·서브테스트 이벤트, 알 수 없는 패키지,
형식 오류, 모호한 중복 패키지 결과, `.local` 외부 경로는 제외되며 원본 이벤트와
런타임 출력은 비공개로 유지됩니다. 패키지 시간은 동시 배치 간 합산 벽시계 시간이 아닌
개별 관측치이며 합불 상태를 바꾸지 않습니다.

통합 요약은 고정된 11개 메모리 회귀 단계(자식 빌드, 픽스처 준비, 탐지·재생, 초안
점검, 리비전, 대형 규칙 증명 등)도 투영합니다. 각 단계는 제한된 밀리초 정수를 가지며
자식 빌드 행에는 비공개 Go `-x` 추적에서 얻은 제한된 컴파일러 액션 수가 함께 들어갑니다.
알 수 없는 필드, 형식 오류, 모호한 중복 단계는 제외됩니다. 원본 컴파일러 명령, 페이로드,
DB 세부 정보, 자식 출력은 비공개이며 타이밍이나 횟수가 수용 판정을 바꾸지 않습니다.

증명 쓰기는 서명된 각 파트의 정확한 바이트, 순서, 항목 경계를 유지하면서 SQL 요청을
32개 파트·1 MiB 단위(또는 초과하는 단일 파트 전체)로 묶어 처리합니다. 라이터는 봉인
전에 잔여분을 플러시하며 쓰기 오류가 나면 봉인을 막고 호출자가 트랜잭션을 롤백할
때까지 오류를 유지합니다. 라이브 회귀 테스트는 저장된 바이트, 기존 PostgreSQL 증명
해시, 후속 배치 실패 후 롤백을 검증하며 전체 메모리 회귀는 기존 픽스처와 cgroup 제한을
유지합니다.

증거 소유권 복사는 커서 페이지에 걸쳐 문당 1,000행·인코딩된 JSON 1 MiB 단위(또는
초과하는 단일 행 전체)로 묶어 처리하되 서명된 증거 파트 경계는 바꾸지 않습니다. 모든
소유권 복사가 끝나야 증명을 봉인하며 후속 복사 실패 시 보고서, 복사본, 증명을 모두
롤백합니다. 라이브 공유 청크 회귀 테스트는 전체 복사 내용, 원본 서명 증거 해시, 최종
복사 순서, 후속 배치 실패 후 롤백을 검증합니다.

자동 수용 러너는 명령별 `CI_CHECK` 상태와 소스 정의 실패 테스트명, 파일, 줄 번호,
고정 범주를 출력하며 프로세스 종료 코드와 보고서 유효성을 따로 보고합니다. 동적
서브테스트명, 런타임 오류 본문, 환경 변수, 원본 JSONL·로그는 공개하지 않습니다. UI
테스트 식별자는 런타임 이름이 아니라 검증된 `web/src/file.test.tsx::test@line` 선언을
쓰며 최대 8 MiB 이하의 일반 UI 보고서 파일만 읽습니다. 공개 `files`, `locations`,
`tests`는 각각 최대 40개 항목으로 제한됩니다. Go 타임아웃으로 종료 테스트 이벤트가
누락되면 실패 패키지의 소스에서 미완료 테스트를 식별합니다. 원본 보고서와 아티팩트는
비공개로 보관하세요.

## 배포 전 확인

`release-check.sh --metadata-only`는 필수 문서, MIT 라이선스 문구, 복사된 고지,
의존성 입력 해시, 도구·이미지 락, T01~T13 커버리지를 검사해 `PASS_METADATA`만
반환합니다. `--acceptance-results`는 현재 Git 리비전, 운영 소스 해시, 모든 필수
자동 명령, 자동 T01~T13 테스트와 일치하는 `PASS` 또는 `PASS_AUTOMATED` 결과만
수락합니다. 누락, 실패, 건너뛰기, 오래된 증거는 모두 실패합니다.

자동 게이트는 추적·비추적 변경이 전혀 없는 깨끗한 체크아웃을 요구합니다. 테스트 시작
시점에 `checkout_clean=true`와 빈 추적 diff의 SHA-256이 기록되어야 하므로, 테스트나
러너를 수정해 실행한 뒤 원복하는 방식으로는 통과할 수 없습니다. 일반 수용 테스트는
작업 중인 체크아웃에서도 실행할 수 있으며 그 상태가 기록됩니다. `PASS_AUTOMATED_GATE`는
현재 Linux 재검증이나 이미지 빌드 성공을 증명하지 않으며, 결과 JSON은 운영자가 관리하는
증거이지 암호학적 서명이나 위변조 탐지기가 아닙니다.

게이트 결과, 새 체크아웃 이미지 빌드, Python 이미지 테스트, 별도 범위의 Linux·부하
증거를 함께 검토하세요. 비공개 `.local` 로그, 주소, 자격 증명은 Git이나 CI 아티팩트에
올리지 마세요. 배포 시 [MIT 라이선스](../../LICENSE)와 Cowrie 내장 JA4+ FoxIO 조건 및
업스트림 이미지 재배포 의무를 포함한 [서드파티 고지](../../THIRD_PARTY_NOTICES.md)를
함께 포함해야 합니다.

이후 [설치](install.md), [보관](retention.md), [백업과 복구](backup-restore.md),
[업그레이드](upgrade.md) 가이드를 따릅니다. 번들 PostgreSQL을 이 릴리스로 업그레이드할
때는 Compose로 PostgreSQL을 중지한 뒤 기존 `<project>_postgres-data` 볼륨의 실제
마운트포인트에 `sudo -n chown -R 999:999`를 한 번 실행하세요. 마이그레이션 전에
[번들 PostgreSQL 볼륨 소유권 설정](install.md#번들-postgresql-볼륨-소유권-1회-설정)
단계를 반드시 거칩니다. 복구된 초안과 증거를 검토하세요. 이 바이너리는 이메일을 보내지
않으므로 구버전 워커를 함께 실행하지 마세요.
