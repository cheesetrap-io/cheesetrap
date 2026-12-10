# 백업과 격리 복구 테스트

[릴리스 절차](release.md)의 고정된 소스, 도구, 이미지를 사용하세요. 프로젝트의 MIT
라이선스와 [서드파티 고지](../../THIRD_PARTY_NOTICES.md)도 함께 확인합니다.

백업만으로는 스냅샷 이후 SMTP가 수락한 메일이 있는지 알 수 없습니다. 복구된 `queued`
작업을 발송 가능 상태로 취급하면 과거 발송이 중복될 수 있습니다. 복구는 반드시 새 로컬
PostgreSQL 컨테이너에서 먼저 테스트하고, 운영 환경을 덮어쓰거나 복구 테스트에 외부
SMTP·센서를 연결하지 마세요.

## 백업

Python 3, 로컬 Unix 소켓 Docker 컨텍스트, 원본 PostgreSQL 컨테이너에 대한 관리 권한이
필요합니다. 백업 도구는 해당 컨테이너 이미지의 `pg_dump`를 씁니다. 현재 로컬에서 검증된
조합은 PostgreSQL 17.11, 앱 스키마 31, River 모듈 v0.49.0, River 스키마 8입니다.
`--app-version`에는 실행 중인 이미지의 실제 Git 커밋을 넣으세요(체크아웃 HEAD와 다를 수
있습니다). 복구는 앱 스키마 14~31을 허용하며 매니페스트와 복구된 DB 버전이 정확히
일치해야 합니다. 구버전 스키마를 복구하더라도 현재 바이너리를 실행하기 전에 마이그레이션은
별도로 거쳐야 합니다.

### 공용 관리자 Bash 세션 준비

저장소 루트에서 Bash를 열고 배포 기록의 값을 설정합니다. `INSTALL_ROOT`는 root 소유
`0700` 설치 디렉터리, `POSTGRES_CONTAINER`는 원본 DB 컨테이너 이름,
`DEPLOYED_GIT_COMMIT`은 실행 중인 이미지 커밋입니다. `NEW_BACKUP_DIR`과
`NEW_RESTORE_DIR`은 상위 디렉터리가 이미 root 전용으로 제한된 새 절대 경로여야 합니다.
`DEPLOYMENT_DOCKER_CONTEXT`는 배포용 로컬 컨텍스트입니다. `docker` 그룹 권한만으로는
root 전용 파일에 접근할 수 없으므로 파일 작업에도 `sudo`를 씁니다. `sudo`, Python 3,
Docker CLI가 설치되어 있어야 합니다.

```bash
# ops: recovery-context
set -euo pipefail
: "${DEPLOYMENT_DOCKER_CONTEXT:?set deployment context}"
: "${INSTALL_ROOT:?set absolute install root}"
: "${POSTGRES_CONTAINER:?set source database container name}"
: "${DEPLOYED_GIT_COMMIT:?set deployed image commit}"
: "${NEW_BACKUP_DIR:?set new absolute backup directory}"
: "${NEW_RESTORE_DIR:?set new absolute restore directory}"
REPO_ROOT="$PWD"
LOCAL_DOCKER_ENDPOINT=$(env -u DOCKER_HOST -u DOCKER_CONTEXT docker \
  --context "$DEPLOYMENT_DOCKER_CONTEXT" context inspect "$DEPLOYMENT_DOCKER_CONTEXT" \
  --format '{{.Endpoints.docker.Host}}')
case "$LOCAL_DOCKER_ENDPOINT" in unix:///*) ;; *) echo 'local Unix socket required' >&2; exit 1;; esac
OPS_DOCKER_CONFIG=$(sudo mktemp -d /tmp/cheesetrap-ops-docker.XXXXXXXX)
sudo chmod 700 "$OPS_DOCKER_CONFIG"
ops_docker() {
  sudo env -u DOCKER_HOST -u DOCKER_CONTEXT DOCKER_CONFIG="$OPS_DOCKER_CONFIG" \
    docker --context ops-local "$@"
}
sudo env -u DOCKER_HOST -u DOCKER_CONTEXT DOCKER_CONFIG="$OPS_DOCKER_CONFIG" \
  docker context create ops-local --docker "host=$LOCAL_DOCKER_ENDPOINT"
sudo env -u DOCKER_HOST -u DOCKER_CONTEXT DOCKER_CONFIG="$OPS_DOCKER_CONFIG" \
  docker context use ops-local
ops_docker inspect --format '{{.Name}} {{.Config.Image}}' "$POSTGRES_CONTAINER"
```

출력된 DB 식별 정보를 배포 기록과 대조하세요. 이 전용 Docker 설정은 사용자나 root의
기본 컨텍스트를 바꾸지 않습니다. 스크립트 내부의 `docker_local()`은 `DOCKER_HOST`와
`DOCKER_CONTEXT`가 설정되어 있으면 거부하고 선택된 컨텍스트를 검증합니다. 아래 두
스크립트 모두 해당 변수를 해제한 채 같은 `DOCKER_CONFIG`를 써야 합니다. 레지스트리
인증이 필요한 이미지는 별도 배포 절차로 준비하세요.

```bash
sudo env -u DOCKER_HOST -u DOCKER_CONTEXT DOCKER_CONFIG="$OPS_DOCKER_CONFIG" \
  "$REPO_ROOT/scripts/backup.sh" --container "$POSTGRES_CONTAINER" --database cheesetrap \
  --install-root "$INSTALL_ROOT" --output "$NEW_BACKUP_DIR" \
  --app-version "$DEPLOYED_GIT_COMMIT"
BACKUP_DIR="$NEW_BACKUP_DIR"
sudo stat "$BACKUP_DIR/manifest.json"
```

### 외부 PostgreSQL 백업

`database` 설정으로 외부 DB를 쓰는 경우 `--container` 대신 `--external`을 사용합니다.
위와 같은 전용 Docker 컨텍스트와 제한된 출력 경로를 준비하되, `POSTGRES_CONTAINER`
설정과 컨테이너 검사는 생략합니다. 제공자 엔드포인트는 기존 `database_egress`
네트워크에서 도달할 수 있어야 하며, 호스트 가드는 유지하고 앱 마이그레이션은 중지된
상태여야 합니다.

```bash
sudo env -u DOCKER_HOST -u DOCKER_CONTEXT DOCKER_CONFIG="$OPS_DOCKER_CONFIG" \
  "$REPO_ROOT/scripts/backup.sh" --external --database cheesetrap \
  --install-root "$INSTALL_ROOT" --output "$NEW_BACKUP_DIR" \
  --app-version "$DEPLOYED_GIT_COMMIT"
```

도구는 DB 네트워크 소유권을 검증한 뒤 고정된 PostgreSQL 17.11 이미지로 일회용
`docker run --rm` 컨테이너를 띄워 백업합니다. 마이그레이션 URL과 제공자 CA를 읽기
전용으로 마운트하고, 컨테이너 안에서 URL 파일을 읽어 `pg_dump`와 스키마 버전 조회를
수행하므로 호스트 명령 인자나 출력에 URL·비밀번호가 남지 않습니다. 마이그레이션 역할이
두 앱 스키마를 소유하므로 제공자 관리자 자격 증명은 필요 없습니다. 고정된 `pg_dump`보다
메이저 버전이 높은 서버는 거부합니다. 매니페스트 필드는 동일하게 기록하며 시크릿과
부트스트랩 SQL은 제외합니다. 제공자 CA는 아카이브에 포함되지 않으므로 재연결을 위해
따로 보관하세요. 복구 테스트는 아래 절차대로 로컬에서 새 자격 증명으로 진행합니다.

출력 디렉터리는 반드시 새 경로여야 하며, 디렉터리는 `0700`, 파일은 `0600` 권한으로
만듭니다. 커스텀 형식 전체 DB 덤프에는 설정, 규칙, 엔진 등록, 큐, 승인, 날짜별 수집
공백 사건, 누적 공백 횟수, 과거 발송 이력이 포함됩니다. 비시크릿 파일 허용 목록은
`install.json`, `compose.env`, Cowrie 설정·userdb, OpenCanary 설정, 공개 인증서,
수집기 소스 목록입니다. 이 파일들에는 자격 증명이 들어가면 안 되므로 백업 전에 사용자
지정 설정을 점검하세요. 심볼릭 링크는 거부되며 TLS `key.pem`, 시크릿, 부트스트랩 SQL,
SMTP 파일, 전체 환경 변수는 제외됩니다. 매니페스트에는 커밋, DB·River 버전, 완료 시각,
파일 SHA-256만 기록하며 URL, 비밀번호, 이메일 주소, 호스트명은 남기지 않습니다.

DB 덤프에는 관리자 비밀번호 해시, 개인정보, 보고서 본문이 들어 있으므로 민감 데이터로
다루세요. 백업을 암호화해 별도의 제한된 저장소에 보관하고 보관 정책에 따라 폐기합니다.
체크섬은 손상 여부만 확인할 뿐 진위를 보증하지 않으므로 신뢰할 수 있는 백업만 복구하세요.

`pg_dump`는 일관된 DB 스냅샷을 만들지만 파일 시스템까지 함께 잠그지는 않습니다. 백업
중에는 설정 편집과 마이그레이션을 멈추고, 업그레이드 전이라면 앱과 센서 입력을 먼저
중지하세요. 온라인 백업 완료 시각은 SMTP 수락 경계나 정확한 스냅샷 시작 시각이
아닙니다. 원본 센서 로그와 상태 디렉터리가 필요하면 별도로 파일 백업을 수행하세요.

복구용 시크릿은 별도 인가된 암호화 시크릿 저장소에 보관하고, DB 역할 자격 증명, 레거시
SMTP JSON, TLS 개인키, 조회 토큰, 부트스트랩 데이터를 표준 출력·셸 인자·일반 매니페스트에
노출하지 마세요. 복구 테스트는 새 DB 자격 증명을 생성하므로 기존 시크릿이 필요 없습니다.
운영 전환 시점에만 담당 운영자가 필요한 시크릿을 `0600` 파일로 배치하고 역할별 소유권을
확인하세요. 복구 환경에는 SMTP 시크릿을 넣지 마세요.

## 복구 테스트

같은 관리자 Bash 세션에서 진행합니다. 기존 아카이브를 검증하려면 `BACKUP_DIR`을 인가된
root 전용 절대 경로로 지정하고 아카이브 권한은 넓히지 마세요.

```bash
TARGET="cheesetrap-restore-$(openssl rand -hex 16)"
sudo env -u DOCKER_HOST -u DOCKER_CONTEXT DOCKER_CONFIG="$OPS_DOCKER_CONFIG" \
  "$REPO_ROOT/scripts/restore-check.sh" --backup "$BACKUP_DIR" --target "$TARGET" \
  --output "$NEW_RESTORE_DIR"
```

대상 컨테이너 이름은 위 접두사와 소문자 16진수 16~32자 형식이어야 합니다. 기존 컨테이너,
기존 출력 디렉터리, 임의 DB URL은 거부됩니다. 고정된 PostgreSQL 이미지로 새 컨테이너와
볼륨을 만들고 임시 루프백 포트만 열므로 운영 컨테이너·볼륨·DB에는 손대지 않습니다. 새
출력 디렉터리의 `bootstrap-password`만 `ro,Z`로 읽기 전용 마운트하며, SELinux 환경에서는
Docker가 이 파일에만 컨테이너 전용 레이블을 부여합니다. 출력 디렉터리는 `0700`, 비밀번호
파일은 `0600`을 유지하고 아카이브와 상위 디렉터리 레이블은 변경하지 않습니다. 호스트
정책과 컨테이너 레이블 격리는 그대로 유지됩니다.

실패 시 도구는 자신이 만든 컨테이너와 볼륨만 제거합니다. 아래 검토를 모두 마친 뒤 성공한
테스트 컨테이너를 정리하되, 검토를 이어 가야 한다면 유지하세요. 출력 디렉터리에는 새
자격 증명이 들어 있으므로 시크릿으로 다룹니다.

```bash
ops_docker rm -f -v "$TARGET"
```

이 명령은 테스트 컨테이너와 익명 볼륨만 삭제합니다. root 전용 아카이브와 복구 출력은
보관 정책에 따라 권한 있는 파일 작업으로 관리하고, 운영 검토가 끝나면
`sudo rm -r -- "$OPS_DOCKER_CONFIG"`로 전용 컨텍스트만 삭제하세요.

앱이 연결되기 전에 복구 도구는 `ALTER DATABASE cheesetrap SET
cheesetrap.delivery_disabled='true'`를 설정합니다. 이는 구버전 아카이브를 보호하는
보수적 표식입니다. 현재 바이너리에는 보고서 발송기나 SMTP 테스트 발송기가 없으므로 이
표식을 해제해도 발송이 활성화되지 않습니다. 구버전 워커는 절대 연결하지 마세요. 수집,
탐지, 초안 검토, 정리 큐는 정상 동작합니다.

복구 시 자동 승인은 비활성화되고 모든 승인은 무효화됩니다. 스냅샷 시점에 이미 `sent`,
`rejected`, `closed_unconfirmed`였던 보고서는 종료 상태를 유지합니다. 나머지 보고서는
`sending`과 기존 `unknown`이 `unknown`으로, 기존 `held`는 `held`로, 그 외는
`needs_review`로 바뀌며 모두 `delivery_uncertain=true`가 설정됩니다.
`cheesetrap.restore_review`에는 원래 상태, `post_backup_delivery_unknown`, 분류 시각이
남습니다. 복구 도구는 SMTP 수락을 임의로 추정하지 않으며, 진행 중이던 발송 시도와 SMTP
테스트는 `smtp_interrupted`(unknown)로 마감됩니다. 이미 완료된 시도 결과는 유지되고,
대기 중이던 연락처 갱신은 복구된 검토 상태를 덮어쓰지 못하도록 `superseded` 처리됩니다.
스냅샷의 `sent` 기록은 SMTP 수락을 뜻할 뿐 수신함 도착을 증명하지 않으며, 스냅샷 이후에
생성된 보고서는 백업에 없으므로 외부 증거와 별도로 대조해야 합니다.

복구된 미종료 보고서와 과거 발송 시도가 있는 보고서는 읽기 전용 `archived`로 표시됩니다.
이미 발송되었을 수 있으므로 외부 도구로 신고하기 전에 외부 기록과 반드시 대조하세요.
복구된 초안과 증거를 검토하되 발송 재개 절차는 없습니다. 레거시 분류와 DB 보류 표식은
보수적 아카이브 처리를 위한 것이며, 현재 바이너리는 이 표식과 무관하게 이메일을 보내지
않습니다. 복구 환경에 구버전 워커를 띄우거나 SMTP 시크릿을 마운트하지 마세요.

## 검증

```sh
scripts/test-integration.sh ./tests/acceptance -run TestRestoreDrafts
```

이 격리 테스트는 증거 복사본, 리비전, 콘텐츠 해시, 시크릿 제외를 확인합니다. 운영 복구
절차나 Linux 센서 격리는 검증하지 않습니다.
