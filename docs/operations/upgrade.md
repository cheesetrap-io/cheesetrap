# 업그레이드와 River 유지보수

[릴리스 절차](release.md)의 고정된 소스, 도구, 이미지를 사용하세요. 프로젝트의 MIT
라이선스와 [서드파티 고지](../../THIRD_PARTY_NOTICES.md)도 함께 확인합니다.

현재 로컬 검증 조합은 PostgreSQL 17.11, 앱 스키마 31, River 모듈 v0.49.0, River
스키마 8입니다. 이 버전들과 배포된 이미지의 Git 커밋·다이제스트를 기록하세요. 새
릴리스의 지원 조합과 스키마 호환성을 확인한 뒤 같은 조합으로 격리 복구 테스트를
통과해야 합니다. `restore-check.sh`는 앱 스키마 14~31을 허용하며 매니페스트와 실제
DB 버전이 일치해야 합니다. 구버전 스키마를 복구하더라도 최신 앱을 띄우기 전에
마이그레이션은 거쳐야 합니다. 지원되지 않는 조합은 강제 우회 없이 실패합니다.

## 제품 이름 변경 시 설치 식별 정보 유지

기존 설치는 이름에 이전 마일스톤 명칭이 남아 있더라도 원래 프로젝트 이름을 그대로
유지합니다. 기존 `compose.env`, `install.json`, 설치 루트, PostgreSQL 볼륨, 센서
UUID, 시크릿, 외부 센서 네트워크를 유지하고 새 예시 파일에서 식별 필드를 복사하지
마세요. 이 업그레이드 중에 `install-prepare.py`는 `--refresh-sources`로만 실행합니다.
이 모드는 수집기 매니페스트의 `archive_paths`만 갱신하고 센서 UUID, 엔드포인트 매핑,
시크릿, 설치 설정을 보존합니다. 업그레이드 도중 `down -v`, DB 볼륨 재생성, 방화벽
리소스 이름 변경은 하지 마세요. `ctm1-` 센서 브리지 접두사, 파생된 `ctma-` API
브리지, `ctm1_` 호스트 가드 테이블은 기존 설치와 그대로 호환됩니다.

1. 배포된 리비전의 저장소 루트에서 [공용 관리자 Bash 세션](backup-restore.md#공용-관리자-bash-세션-준비)을
   엽니다. 다른 배포의 Compose 보간 환경 변수가 없는 셸을 쓰고, 비공개 배포 기록의
   기존 프로젝트 이름과 외부 설정 파일 경로를 지정합니다. 현재 활성화된 서비스와 원본
   보관 타이머를 기록해 두고, 모든 단계가 끝날 때까지 이 셸과 전용 Docker 컨텍스트를
   유지하세요(백업 가이드의 컨텍스트 정리는 업그레이드 검토가 끝난 뒤로 미룹니다).

```bash
: "${INSTALL_ROOT:?set existing install root}"
: "${COMPOSE_PROJECT_NAME:?set existing deployment project}"
: "${INSTALL_CONFIG:?set existing external install config path}"
ops_compose() {
  sudo env -u DOCKER_HOST -u DOCKER_CONTEXT DOCKER_CONFIG="$OPS_DOCKER_CONFIG" \
    INSTALL_ROOT="$INSTALL_ROOT" COMPOSE_PROJECT_NAME="$COMPOSE_PROJECT_NAME" \
    docker --context ops-local compose --env-file "$INSTALL_ROOT/compose.env" \
    --project-name "$COMPOSE_PROJECT_NAME" -f deploy/compose.yaml "$@"
}
ops_compose --profile worker ps -a
UPGRADE_PROOF_DIR=$(sudo mktemp -d /tmp/cheesetrap-upgrade.XXXXXXXX)
sudo chmod 700 "$UPGRADE_PROOF_DIR"
```

2. 실행 중인 DB의 Compose 레이블·볼륨 마운트를 렌더링된 설정과 대조하고, `compose.env`와
   셸 프로젝트 이름을 비교합니다. 프로젝트·볼륨·설치 루트가 어긋나면 헬퍼가 실패합니다.
   같은 이름으로 교체된 경우를 잡아내기 위해 DB 볼륨 생성 시각과 외부 센서 네트워크의
   실제 Docker ID도 함께 기록합니다. 이 증거는 비공개로 보관하세요.

```bash
upgrade_identity() {
	local pg_project pg_service pg_volume volume_project volume_key volume_created sensor_network network_id
	sudo grep -Fqx -- "COMPOSE_PROJECT_NAME=$COMPOSE_PROJECT_NAME" "$INSTALL_ROOT/compose.env" || return 1
	pg_project=$(ops_docker inspect --format '{{index .Config.Labels "com.docker.compose.project"}}' "$POSTGRES_CONTAINER") || return 1
	pg_service=$(ops_docker inspect --format '{{index .Config.Labels "com.docker.compose.service"}}' "$POSTGRES_CONTAINER") || return 1
	test "$pg_project" = "$COMPOSE_PROJECT_NAME" || return 1
	test "$pg_service" = postgres || return 1
	pg_volume=$(ops_docker inspect --format '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}' "$POSTGRES_CONTAINER") || return 1
	test -n "$pg_volume" || return 1
	volume_project=$(ops_docker volume inspect --format '{{index .Labels "com.docker.compose.project"}}' "$pg_volume") || return 1
	test "$volume_project" = "$COMPOSE_PROJECT_NAME" || return 1
	volume_key=$(ops_docker volume inspect --format '{{index .Labels "com.docker.compose.volume"}}' "$pg_volume") || return 1
	test "$volume_key" = postgres-data || return 1
	volume_created=$(ops_docker volume inspect --format '{{.CreatedAt}}' "$pg_volume") || return 1
	test -n "$volume_created" || return 1
	sensor_network=$(set -o pipefail; ops_compose --profile worker config --format json | python3 -c '
import json, sys
from pathlib import Path
c = json.load(sys.stdin)
project, volume, root = sys.argv[1:]
assert c["name"] == project
assert c["volumes"]["postgres-data"]["name"] == volume
mounts = c["services"]["postgres"]["volumes"]
assert any(m["type"] == "volume" and m["source"] == "postgres-data" and m["target"] == "/var/lib/postgresql/data" for m in mounts)
assert any(m["type"] == "bind" and Path(m["source"]) == Path(root) / "secrets/bootstrap-password" for m in mounts)
assert c["networks"]["sensor"]["external"] is True
print(c["networks"]["sensor"]["name"])
' "$COMPOSE_PROJECT_NAME" "$pg_volume" "$INSTALL_ROOT") || return 1
	test -n "$sensor_network" || return 1
	network_id=$(ops_docker network inspect --format '{{.Id}}' "$sensor_network") || return 1
	test -n "$network_id" || return 1
	printf '%s\n' "$pg_project" "$pg_volume" "$INSTALL_ROOT" "$sensor_network" "$volume_created" "$network_id"
}
upgrade_sources() {
	sudo python3 -c '
import json, sys
from pathlib import Path
sources = json.loads((Path(sys.argv[1]) / "config/collector/sources.json").read_text())
identity = [{k: v for k, v in source.items() if k != "archive_paths"} for source in sources]
print(json.dumps(sorted(identity, key=lambda source: source["sensor_id"]), sort_keys=True))
' "$INSTALL_ROOT"
}
upgrade_files() {
	sudo bash -o pipefail -c 'cd "$1" && find install.json compose.env config secrets bootstrap -type f -exec sha256sum {} + | LC_ALL=C sort' sh "$INSTALL_ROOT"
}
upgrade_identity | sudo tee "$UPGRADE_PROOF_DIR/identity.before" >/dev/null
```

DB 마운트는 반드시 기존 `<project>_postgres-data` 볼륨을 써야 합니다. Compose에는
최상위 프로젝트 이름이 없고 `postgres-data` 키를 유지하므로, 원래 env 파일과 명시적
프로젝트 이름을 쓰면 새 예시 이름 때문에 새 DB 볼륨이 생기는 일을 막을 수 있습니다.
비교가 실패하면 서비스를 멈춘 상태에서 원인을 먼저 확인하세요.

3. 활성화된 원본 보관 타이머, 모든 앱 역할, 센서, 다른 호스트의 구버전 워커를 모두
   중지합니다. 진행 중인 정리가 끝나기를 기다린 뒤 설치 파일 해시를 기록하세요.

```bash
ops_compose --profile worker stop api worker collector cowrie web
upgrade_files | sudo tee "$UPGRADE_PROOF_DIR/files.before.sha256" >/dev/null
upgrade_sources | sudo tee "$UPGRADE_PROOF_DIR/sources.before.json" >/dev/null
```

계속 진행하기 전에 DB와 설정을 백업하고 [격리 복구 테스트](backup-restore.md)를
통과하세요. 원본 로그, 센서 상태, 시크릿도 기존 접근 제어 아래에서 별도로 백업합니다.

4. 이 체크아웃을 선택한 고정 릴리스로 전환합니다. 기존 설치 루트와 env 파일은 유지하고,
   아래 안내에 따라 폐기된 SMTP 오버라이드를 제거합니다. 실행 중인 DB 및 저장된 식별
   정보와 새 Compose 설정을 대조한 뒤 두 로컬 이미지를 빌드하세요.

```bash
: "${RELEASE_REVISION:?set selected pinned release}"
git checkout --detach "$RELEASE_REVISION"
REPO_ROOT="$PWD"
upgrade_identity | sudo tee "$UPGRADE_PROOF_DIR/identity.candidate" >/dev/null
sudo cmp "$UPGRADE_PROOF_DIR/identity.before" "$UPGRADE_PROOF_DIR/identity.candidate"
ops_compose build api web
```

새 앱·웹 태그는 `:local`로 끝나지만 리포지토리 이름은 기존 프로젝트 이름을 그대로
씁니다. Cowrie 바인드 마운트와 웹 빌드는 이제 `sensors/`를 사용하므로, 앱이나 센서를
재개하기 전에 새 체크아웃에서 두 이미지를 모두 빌드해야 합니다.

이전에 `:m1` 태그를 썼다면 로컬 `<project>:m1`과 `<project>-web:m1` 이미지가 남아
있습니다. 업그레이드를 확정하기 전까지는 유지하세요(승인된 롤백 시 이전 체크아웃에서
이 이미지를 씁니다. 롤백 전에는 DB 호환성과 구버전 워커의 발송 동작을 반드시 검토해야
합니다). 업그레이드를 확정해 롤백 이미지가 더 이상 필요 없을 때만 정확한 구 태그만
삭제하세요. Docker가 컨테이너 참조를 보고하면 해당 중지 컨테이너를 확인한 뒤 정리하고,
강제 삭제나 광범위한 `image prune`은 쓰지 마세요.

```bash
ops_docker image rm "${COMPOSE_PROJECT_NAME}:m1" "${COMPOSE_PROJECT_NAME}-web:m1"
```

5. PostgreSQL을 UID/GID 999로 처음 실행하는 릴리스로 올리는 경우, 1회성
   [번들 PostgreSQL 볼륨 소유권 설정](install.md#번들-postgresql-볼륨-소유권-1회-설정)을
   먼저 적용합니다. 그다음 마이그레이션 역할로 순방향 마이그레이션을 실행하고, 호스트
   가드 점검을 통과한 뒤 이전에 실행 중이던 서비스만 재생성합니다. `RESUME_SERVICES`에는
   사전에 기록한 `api collector cowrie web worker`의 부분집합을 넣으세요. PostgreSQL과
   볼륨은 그대로 유지합니다. 설치 파일 해시를 먼저 대조한 뒤 수집기 아카이브 경로를
   갱신합니다.

```bash
ops_compose run --rm --no-deps migrate
upgrade_files | sudo tee "$UPGRADE_PROOF_DIR/files.after.sha256" >/dev/null
sudo cmp "$UPGRADE_PROOF_DIR/files.before.sha256" "$UPGRADE_PROOF_DIR/files.after.sha256"
sudo -n python3 scripts/install-prepare.py --refresh-sources \
	--config "$INSTALL_CONFIG" --output "$INSTALL_ROOT"
upgrade_sources | sudo tee "$UPGRADE_PROOF_DIR/sources.after.json" >/dev/null
sudo cmp "$UPGRADE_PROOF_DIR/sources.before.json" "$UPGRADE_PROOF_DIR/sources.after.json"
sudo -n python3 scripts/install-firewall.py check \
	--config "$INSTALL_CONFIG" --output "$INSTALL_ROOT"
: "${RESUME_SERVICES:?set previously active services}"
for service in $RESUME_SERVICES; do
	case "$service" in api|collector|cowrie|web|worker) ;; *) exit 1 ;; esac
done
for service in $RESUME_SERVICES; do
	ops_compose --profile worker up -d --no-deps --force-recreate "$service"
done
upgrade_identity | sudo tee "$UPGRADE_PROOF_DIR/identity.after" >/dev/null
sudo cmp "$UPGRADE_PROOF_DIR/identity.before" "$UPGRADE_PROOF_DIR/identity.after"
ops_compose --profile worker ps -a
```

첫 번째 파일 비교는 아카이브 경로 갱신 전에 수집기 매니페스트의 센서 UUID, 설치 설정,
TLS 파일, 시크릿 바이트를 검증합니다. 갱신은 UUID와 매핑을 유지한 채 `archive_paths`만
바꾸며, 두 번째 비교는 서비스 재개 전에 `archive_paths`를 제외한 `sensor_id`·`endpoints`
등 모든 매니페스트 필드를 다시 확인합니다. 이후 API 준비 상태와 로그인, 업그레이드 전
이벤트·보고서 리비전 열람, 원본-이벤트 수집 진행, 체크포인트, 워커 큐를 확인하고,
모두 정상이면 이전에 활성 상태였던 보관 타이머만 재개하세요. 전후 비교 증거는 복구
검토용으로 비공개 보관합니다.

불일치나 마이그레이션 실패가 발생하면 앱과 센서를 중지한 채 원인을 조사하세요.
`--refresh-sources` 없이 준비 스크립트를 돌리거나 볼륨을 재생성하거나 구버전 워커를
임시방편으로 띄우지 마세요. 렌더링된 설정 비교는 실제 DB 업그레이드 테스트를 대신하지
못합니다.

## 신고 초안 전용 바이너리로 전환

위의 관리자 세션과 `ops_compose()` 헬퍼를 사용합니다. 제품 이름 변경이 함께 포함된
릴리스라면 위의 식별 정보 유지 절차 전체를 따르세요.

1. [백업과 복구 관리자 세션](backup-restore.md)으로 Docker 컨텍스트, 프로젝트, env
   파일을 확인하고 API, 워커, 수집기, 센서, 다른 호스트의 구버전 프로세스를 모두
   중지합니다. 원본 보관 타이머도 멈추고 진행 중인 정리가 끝나기를 기다립니다.
2. DB와 설정을 백업하고 격리 복구 테스트를 검증합니다. 레거시 발송·승인·SMTP 테스트
   데이터와 시크릿은 보존하되, 저장된 SMTP 시크릿을 새 워커에 마운트하지 마세요.
3. Compose 설정을 교체하고 `deploy/smtp.compose.yaml`, SMTP 테스트 주소,
   `CHEESETRAP_SMTP_SECRET_FILE`을 제거합니다. 다른 오버라이드 파일도 함께 점검하세요.
4. 마이그레이션 역할로 순방향 마이그레이션을 적용하고 앱 스키마 31과 River 8을
   확인합니다.
5. 새 바이너리로 API와 워커만 재생성하고, 설치 매니페스트와 호스트 가드를 점검한 뒤
   이전에 실행 중이던 센서와 수집기만 재개합니다.

```bash
ops_compose run --rm --no-deps migrate
ops_compose --profile worker up -d --no-deps --force-recreate api worker
```

초안 전용 전환 자체에는 새 마이그레이션이 필요하지 않습니다. 기존 자동 승인 설정이
남아 있더라도 초안만 생성되며, 대기 중인 `deliver_report`·`smtp_test` River 작업은
소비되거나 복구되지 않습니다. 과거 발송 보고서는 발송·편집 액션 없는 `archived`로
표시됩니다. 구버전 워커는 큐에 남은 과거 작업을 발송할 수 있으므로 자동 롤백하지
마세요. 실패 시 모든 앱을 멈춘 채 원인을 파악해 순방향 수정으로 해결합니다.

## River REINDEX

런타임 워커는 `ReindexerIndexNames: []string{}`으로 자동 REINDEX만 비활성화하고
나머지 River 유지보수는 계속 실행합니다. 워커나 API에 소유권, `MAINTAIN`, 슈퍼유저
권한을 주지 마세요. River 스키마와 인덱스는 마이그레이션 역할이 소유하므로, 유지보수는
마이그레이션 역할이나 별도 인가된 DBA가 수행합니다.

DB 크기, 인덱스 비대화(bloat), 잠금을 모니터링하고 필요하면 점검 창 동안 워커를
중지하세요. 소유권을 확인한 뒤 autocommit `psql` 연결에서 실행합니다(`CONCURRENTLY`는
트랜잭션 블록 안에서 실행할 수 없습니다). 실패 후 무효 인덱스가 생기면 DBA가 점검해야
하며, 완료 후 `indisvalid`, 워커 재시작, 큐 처리를 확인합니다.

```sql
SELECT c.relname, pg_get_userbyid(c.relowner) AS owner
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname='cheesetrap_river' AND c.relkind='i';
REINDEX TABLE CONCURRENTLY cheesetrap_river.river_job;
SELECT i.indexrelid::regclass, i.indisvalid
FROM pg_index i WHERE i.indrelid='cheesetrap_river.river_job'::regclass;
```

REINDEX는 자동 앱 시작이나 마이그레이션에 포함되지 않습니다.

## 인그레스 및 워커 네트워크 변경

이 배포 경계 변경은 스키마 24, 탐지, 증거, 레거시 형식을 그대로 보존합니다. 인그레스
키를 생략하면 `/32`가 유지되며, 새 운영 배포에서는 `public_ipv4`를 명시적으로 선택해야
합니다. 기존 운영 식별 정보의 정책을 바꿀 때는 [센서 인그레스 정책](install.md#센서-인그레스-정책)
절차를 따르세요. 테스트 센서의 `is_test`를 뒤집어 과거 데이터를 운영 데이터로 재분류하지
마세요.

구버전 워커는 현재 기본 Compose 설정으로 재생성해야 레지스트리 조회용 아웃바운드
네트워크가 연결됩니다. SMTP 오버라이드와 관련 변수는 제거하세요. 이 아웃바운드
네트워크는 워커에만 연결하며 API, 수집기, 센서, DB에는 수동으로 붙이지 마세요.

## 보관 정책과 이벤트 결과 (스키마 25~26)

앱과 호스트 보관 스크립트를 함께 업데이트합니다. 마이그레이션 25·26을 적용하기 전에
표준 절차대로 워커, 수집기, API를 중지하세요. 마이그레이션 25는 정리 함수가 검증된
정책을 읽고 누락된 구 필드에 기본값을 쓰도록 바꾸며, 마이그레이션 26은 남아 있는
보고서 복사본과 이벤트로 소규모 증거 이력 테이블을 만들고 페이지 무효화 상태를 추가합니다.
탐지 내용, 증거 복사본, 불변 리비전, 해시는 수정하지 않으며 원본과 레거시·청크 읽기도
유지됩니다.

보관 기간을 줄이면 기존 데이터에 바로 영향을 줄 수 있으므로 줄이기 전에 목적과 백업을
확인하세요. 변경하지 않은 설정은 기본값을 유지하며, 성공한 PATCH 응답 재전송 시 새
필드에는 기본값이 채워집니다. 복구는 스키마 14~31을 인식하지만 앱 실행 전 최신
마이그레이션이 필요하며 자동 다운그레이드는 지원하지 않습니다. 큰 운영 DB에서는
마이그레이션 소요 시간을 따로 확인하세요.

## 이벤트 탐지 조회 (스키마 27)

마이그레이션 27은 `event_detection_result` 조회 순서만 바꿉니다. 이벤트의 실제
레거시·청크 멤버십을 먼저 확정한 뒤 연결된 참조와 탐지를 읽습니다. 결과, 증거 집합,
복사본, 리비전, 보관 이력, 목록 스냅샷 의미는 그대로이며 마이그레이션 26은 수정하지
않습니다. 표준 중지·백업·마이그레이션·복구 테스트 절차를 따르세요. 소유권, 권한,
함수 설정, 리소스 제한, 타임아웃은 유지되며 다운그레이드는 지원하지 않습니다.

## 스트리밍 증거와 연락처 출처 (스키마 28~30)

표준 중지·백업·마이그레이션 절차를 따릅니다. 마이그레이션 28은 새 탐지용 스트리밍 해시,
처리 투영 테이블, 임시 적재 테이블을 추가하고, 마이그레이션 29는 봉인된 보고서 증거
파트를 추가하며, 마이그레이션 30은 제한된 보관 정리를 연결합니다. 기존 증거, 해시,
리비전은 일괄 변환하지 않으며 이전 리비전을 편집할 때 새 리비전에만 파트가 적용됩니다.

연락처 출처는 초안 검토 데이터로 유지됩니다. 큰 집계는 무제한 앱 메모리 대신 DB 작업
공간과 처리 시간을 쓰므로 디스크 여유 공간과 커서 진행을 모니터링하세요. 종료 취소와
스토리지 가드는 유지됩니다. 형식, 호환성, 검증 범위는
[스트리밍 증거 저장 결정](../decisions/0002-streamed-evidence.md)을 참고하세요.

레거시 SMTP 환경 변수가 남아 있으면 `smtp_configuration_removed` 오류로 시작이 차단됩니다.

## 날짜별 수집 공백 (스키마 31)

마이그레이션 31은 누적 공백 요약을 보존하면서 요약당 레거시 사유의 날짜별 사건 1건을
채워 넣습니다. 사건은 시간 범위와 사유를 영구 유지합니다. 센서 상태는 현재 수집
건전성을 나타내며 보류 중인 공백 없이 커밋되면 활성 상태로 복귀합니다. 새 초안 증거에는
보고서 윈도우와 겹치는 사건만 포함되며 기존 리비전과 저장된 이벤트 품질 플래그는
바뀌지 않습니다. 원본 보관 삭제는 여전히 잠재적 공백으로 다루므로 영수증 형식과 단조
증가 카운터를 유지하세요. 표준 중지 백업과 순방향 마이그레이션 절차를 따르며 복구는
스키마 31 매니페스트를 허용합니다.
