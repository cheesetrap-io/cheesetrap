# 단일 Linux 서버 설치

[릴리스 절차](release.md)의 고정된 소스 리비전과 도구를 사용하세요. 프로젝트의 MIT
라이선스와 [서드파티 고지](../../THIRD_PARTY_NOTICES.md)도 함께 확인합니다.

호스트에는 Linux, 공인 IPv4, Docker Engine 28 이상(Compose 플러그인과 `iptables`
백엔드 포함), Python 3, nftables, `iptables`, OpenSSL, `sudo`가 필요합니다. 자세한
조건은 [요구 사항과 기준 배포](reference-deployments.md)를 참고하세요. 모든 명령은
관리용 SSH 세션의 체크아웃 루트에서 실행합니다. 운영자 계정은 권한 명령에 대한
비대화형 `sudo` 권한이 있어야 하며 `sudo -n`은 비밀번호를 묻지 않고 실패합니다.
cheesetrap 설치를 위해 Docker 데몬 설정을 바꾸거나 기존 서비스를 멈추지 마세요.
기존 배포를 올릴 때는 [업그레이드 가이드](upgrade.md)를 따르고, 설치 전에
[리소스 제한과 용량](#리소스-제한과-용량)을 확인하세요.

API는 `127.0.0.1:8080`에만 열리며 번들 DB는 포트를 게시하지 않습니다. 호스트
nftables의 `inet`·`bridge` 필터가 센서의 새 연결을 차단합니다. Compose 네트워크만으로는
DB, 관리용 SSH, 메타데이터, 콜백을 막을 수 없습니다. 선택 항목인 워커는 탐지, 집계
윈도우 봉인·복구, 증거 복사, 신고 초안 생성, 연락처 갱신을 수행하며 이메일은 보내지
않습니다.

## 관리용 SSH 유지 및 설정 준비

현재 SSH 연결을 열어 둔 채 다른 터미널에서 새 관리 연결이 열리는지 확인한 뒤 포트를
변경하세요. 기본 포트는 관리용 SSH 22, 디코이 SSH 2222, HTTP 18080, HTTPS 18443입니다.
기본 `single_client` 테스트 정책에서는 상위 방화벽에서도 이 세 디코이 포트를 같은
신뢰 클라이언트 IPv4 `/32`로만 제한하세요. 서버의 공인 IPv4와 테스트에 쓸 클라이언트의
IPv4 `/32`를 입력합니다.

디코이 SSH를 호스트 22번 포트에 열려면 먼저 관리용 SSH를 다른 포트로 직접 옮기세요.
현재 연결을 닫지 않은 상태에서 새 관리 허용 규칙과 리스너를 추가하고, `sshd -t`와 새
포트로의 연결을 확인한 뒤에만 이전 규칙과 리스너를 제거합니다. 실패하면 기존 세션을
통해 자신이 바꾼 내용만 되돌리세요. 설치 스크립트는 SSH 설정, 관리 포트, 기존 방화벽
체인을 변경하지 않습니다.

외부 포트와 호스트 포트가 다른 로드밸런서 구성은
[네트워크 로드밸런서 예시](reference-deployments.md#네트워크-로드밸런서-예시)를
참고하세요.

`deploy/config.example.yaml`은 YAML 1.2의 JSON 부분집합을 씁니다. 별도 YAML
라이브러리 없이 알 수 없는 키, 잘못된 값, 중복 키를 거부하기 위해 도구는 JSON 표기만
허용합니다. 예시 주소를 실제 공인 IP와 클라이언트 `/32`로 바꾸고, 기존 Docker
네트워크나 호스트 라우트와 겹치지 않는 고유한 프로젝트·네트워크·브리지·센서 서브넷
이름을 지정하세요. `is_test: true`는 테스트 입력을 뜻합니다. 운영용은 새 배포에서
`is_test: false`로 별도 식별자를 만들어야 하며, 기존 센서 UUID를 바꾸거나 과거
이벤트의 테스트 상태를 재분류하지 마세요.

```sh
mkdir -p .local
chmod 700 .local
cp deploy/config.example.yaml .local/install-config.yaml
chmod 600 .local/install-config.yaml
```

### 센서 인그레스 정책

`ingress_policy`는 이벤트의 테스트 상태와 별개인 설치 설정입니다.

| 값 | 동작 |
| --- | --- |
| 생략 또는 `single_client` | 센서 포트에서 단일 IPv4 `/32`인 `allowed_client_cidr`만 허용합니다. `is_test: false`만으로는 센서가 외부에 열리지 않습니다. |
| `public_ipv4` | 명시적 선택과 `is_test: false`가 모두 필요합니다. 지정된 센서 TCP 포트에서 출발지 제한 없이 IPv4 연결을 받습니다. |

두 정책 모두 유효한 `allowed_client_cidr` `/32`가 필요합니다. `public_ipv4` 모드에서도
IPv6 센서 인그레스, 센서에서 호스트·다른 센서·관리망·인터넷으로 향하는 새 연결, API의
새 아웃바운드 연결은 계속 차단되며 관리용 SSH·API·DB 노출 범위도 넓어지지 않습니다.
상위 방화벽이나 다른 호스트 규칙이 도달성을 추가로 제한할 수 있으며 설치 스크립트는
이를 열지 않습니다. 테스트 배포는 `/32`로 유지하고, 운영은 별도 배포에서 정책과 세
센서 포트만 선택하세요.

정책 키를 생략하면 기존 호스트 가드 출력과 해시가 그대로 유지됩니다. 기존 운영 배포의
정책을 바꾸려면 API와 센서 컨테이너를 중지·삭제한 뒤 이전 설정으로
`install-firewall.py remove`를 실행합니다. 그다음 외부 설정 파일과 설치 디렉터리의
`install.json` 모두에서 인그레스 정책만 수정하고, 새 설정으로 `apply`와 `check`를
실행한 뒤 컨테이너를 다시 만듭니다. 원본 파일, 볼륨, UUID, 시크릿은 그대로 둡니다.
`check`는 적용 후 설정이 바뀌면 거부하며 `apply`는 API나 센서 컨테이너가 붙어 있으면
거부합니다. `single_client`로 되돌리면 `is_test`나 과거 증거를 건드리지 않고
인그레스만 좁힙니다. 테스트 식별자에서 운영 식별자로 전환할 때는 새 배포를 만드세요.

설정을 편집할 때 [센서 인그레스 정책](#센서-인그레스-정책)도 함께 지정하세요. 준비
단계가 이를 저장하며 이후 단계에서는 변경된 설정을 거부합니다. 번들 PostgreSQL 준비는
root 권한이 필요하므로 아래처럼 `sudo -n`으로 실행합니다.

```sh
# Set addresses, management port, ingress policy, and unique project/network/bridge/subnet in an editor.
INSTALL_CONFIG="$PWD/.local/install-config.yaml"
INSTALL_ROOT="$PWD/.local/install"
sudo -n python3 scripts/install-prepare.py --config "$INSTALL_CONFIG" --output "$INSTALL_ROOT"
```

준비 스크립트는 새 디렉터리만 허용하며, 재실행으로 기존 UUID나 DB 비밀번호를 덮어쓰지
않습니다. 중간에 멈춘 디렉터리는 원인을 확인한 뒤 새 이름으로 다시 시도하세요. 각 앱
역할은 무작위 DSN 파일과 별도 DB 사용자를 받으며 런타임 역할에는 슈퍼유저 DSN을 주지
않습니다. 부트스트랩 SQL, 비밀번호, DSN은 `0600` 권한을 쓰고 앱 UID는 10001,
PostgreSQL 부트스트랩 파일은 UID 999입니다. 설치 루트는 `0700`이며 Docker는 각 역할에
필요한 파일만 바인드합니다. `compose.env`에는 경로·포트·네트워크 이름만 들어가며
시크릿은 포함되지 않습니다. 예시 프로젝트 이름은 `cheesetrap-example`, 외부 센서
네트워크는 `cheesetrap-example-sensor`이며 Compose는 `cheesetrap-example:local`과
`cheesetrap-example-web:local`을 빌드합니다. 프로젝트 이름을 바꾸면 두 이미지 이름도
함께 바뀝니다. 기존 설치의 이름과 파일은
[업그레이드 절차](upgrade.md#제품-이름-변경-시-설치-식별-정보-유지)에 따라 유지하세요.

신규 설치 시 UID/GID 999의 빈 `cowrie.json`과 UID/GID 65534의 빈 `events.jsonl`을
모두 `0644` 권한으로 배타적 생성합니다. 이는 첫 입력 전의 정상 빈 로그와 원본 데이터
누락을 구분하고 수집기 UID 10001이 읽을 수 있게 하기 위함입니다. 기존 활성 파일은
절대 자르지 않습니다.

수집기의 `/config`는 운영자 소유의 `config/collector` 디렉터리만 읽기 전용으로
마운트합니다. 센서에는 매니페스트, DB·관리자 시크릿, Docker 소켓을 주지 않습니다.
공인 매핑은 고정 소켓 IP와 운영자가 검증한 설정으로만 결정되며 `Forwarded`나
`X-Forwarded-For`는 출발지 근거로 쓰지 않습니다.

디코이 전용 HTTPS 키와 인증서를 생성하세요. 업무용 키나 인증서를 복사하지 마세요.
아래 인증서는 테스트용이므로 입력 검증 시 명시적으로 신뢰하도록 지정합니다.

```sh
sudo -n openssl req -x509 -newkey rsa:2048 -nodes -days 30 \
  -subj /CN=cheesetrap-decoy \
  -keyout "$INSTALL_ROOT/config/web/key.pem" \
  -out "$INSTALL_ROOT/config/web/cert.pem"
sudo -n chown 65534:65534 "$INSTALL_ROOT/config/web/key.pem" "$INSTALL_ROOT/config/web/cert.pem"
sudo -n chmod 600 "$INSTALL_ROOT/config/web/key.pem"
sudo -n chmod 644 "$INSTALL_ROOT/config/web/cert.pem"
```

IP나 DNS 검증을 하려면 인증서 SAN에 실제 대상을 넣거나 신뢰하는 검증용 인증서를
제공하세요. 인증서 검증을 전역으로 끄지 마세요.

## 외부 PostgreSQL 사용

`database` 항목을 생략하면 번들 PostgreSQL 컨테이너를 씁니다. 외부 DB를 쓰려면
[외부 DB 설정 예시](../../deploy/config.external-db.example.yaml)에서 시작하세요
(예시에는 플레이스홀더 값만 들어 있으며 실행 중인 서비스를 가리키지 않습니다).

앱을 시작하기 전에 다음 조건을 먼저 준비하세요.

1. 사설 IPv4 엔드포인트가 있는 PostgreSQL 17을 준비하고 호스트에서 라우팅되도록 합니다.
   직접 엔드포인트나 세션 모드 풀링만 사용하세요. 마이그레이션은 세션 어드바이저리
   잠금을 쓰고 앱 풀은 시작 파라미터를 설정하므로 트랜잭션 모드 풀링은 지원하지 않습니다.
2. `cheesetrap` 데이터베이스를 만듭니다. 제공자 관리자가 이 DB를 소유하고 `CREATEROLE`
   권한을 가져야 합니다. 이 계정은 부트스트랩 SQL 실행에만 쓰며 런타임 계정은 제한된
   상태로 둡니다.
3. 제공자 CA 번들을 앱 UID 10001이 읽을 수 있는 일반 파일(심볼릭 링크 불가)로
   설치합니다. 경로는 영문자·숫자·밑줄·점·하이픈·슬래시만 포함하는 정규화된 절대
   경로여야 하며 업그레이드 내내 유지해야 합니다.
4. 설치 설정에 `database.host`, `port`, `ca_file`, `quota_gib`, `allowed_cidr`을
   입력합니다. `host`는 소문자 DNS 이름이나 사설 IPv4 리터럴이어야 하며, 사전 점검은
   해석된 모든 주소가 `allowed_cidr` 안에 들어 있는지 확인합니다. `allowed_cidr`은
   `10/8`, `172.16/12`, `192.168/16`, `100.64/10` 범위 안의 `/16` 이상 접두사여야
   하며 센서 서브넷과 겹치지 않아야 합니다. 공인 엔드포인트, `localhost`, 번들
   호스트명 `postgres`는 거부됩니다.
5. `quota_gib`은 제공자 가용 용량보다 작은 `1`~`1,000,000` GiB 사이로 설정합니다.
   이는 제공자 스토리지 제한이 아니라 수집 가드 예산이므로 WAL, 유지보수, 백업, 다른
   DB를 위한 여유를 남겨 두세요([디스크 가드와 복구](retention.md#디스크-가드와-복구)).

외부 모드는 오버라이드 태그와 명시적 게이트웨이 선택을 위해 Docker Compose 2.33.1
이상이 필요합니다. 준비 스크립트는 TLS 검증이 켜진 역할별 URL과 `0600` 권한의
`bootstrap/10-roles.sql`을 생성하며 부트스트랩 비밀번호는 만들지 않습니다. 이 SQL
파일은 PostgreSQL UID 999가 아니라 준비를 실행한 운영자 소유로 남습니다. 제공자
관리자 권한으로 빈 DB에 `psql`로 한 번만 실행하세요. 보호된 서비스 파일이나 비밀번호
프롬프트를 쓰고, 명령 인자나 로그에는 자격 증명을 남기지 마세요. 로컬에
`cheesetrap-provider-admin` 서비스를 설정했다면 다음과 같이 실행합니다.

```sh
sudo -n psql 'service=cheesetrap-provider-admin' -X -v ON_ERROR_STOP=1 \
  --single-transaction -f "$INSTALL_ROOT/bootstrap/10-roles.sql"
```

이 SQL은 PostgreSQL 16 이상에서 마이그레이션 역할 소유로 스키마를 만들 수 있도록
관리자에게 상속 없는 `SET` 권한으로 마이그레이션 역할을 일시 부여한 뒤, 그 역할로
전환해 스키마 권한을 설정하고 다시 역할을 되돌려 멤버십을 회수합니다. 기존 설치 위에서
부트스트랩을 다시 실행하지 말고, 트랜잭션이 실패하면 원인을 확인·복구한 뒤 재시도하세요.

외부 모드에서는 빌드, 시작, 관리자 생성, 마이그레이션, 업그레이드, 복구 등 모든
Compose 명령에 아래 순서대로 두 파일을 함께 지정합니다.

```sh
dc() {
  sudo -n docker compose --env-file "$INSTALL_ROOT/compose.env" \
    -f deploy/compose.yaml -f deploy/compose.external-db.yaml "$@"
}
dc config --quiet
dc build api web
```

오버라이드는 번들 `postgres` 서비스를 끄고 마이그레이션 의존성과 데이터 마운트를
제거합니다. 대신 각 앱에 CA를 마운트하고 DB 쿼터와 함께 `/logs`를 측정합니다. 센서는
기존 센서 네트워크에 남습니다. 설치 전용 `database_egress` 네트워크는 `ctmd-` 브리지
접두사를 쓰며, 호스트 가드는 이 브리지에서 설정된 목적지 CIDR·TCP 포트와 응답만
허용하고 호스트로 향하는 새 접근은 차단합니다. 식별 정보와 연결 컨테이너 검증은 API
브리지와 동일합니다. 앱 서비스를 시작하기 전에 호스트 가드를 적용하고, 제공자 방화벽도
호스트에서 사설 엔드포인트로 가는 연결을 허용하도록 설정하세요(설치 스크립트는 제공자
규칙이나 호스트 라우트를 바꾸지 않습니다).

`api`, `migrate`, `collector`, `admin`은 이 브리지를 기본 게이트웨이로 씁니다. 워커는
기존 `worker_egress` 레지스트리 조회 게이트웨이를 유지하며 DB 연결도 그 경로로
나가므로, 아웃바운드 범위가 DB 전용 브리지 규칙보다 넓습니다. `database_egress`에는
앱 서비스만 참여합니다. 역할 URL은 `sslmode=verify-full`, 마운트된 CA, 5초 연결
타임아웃을 요구하며 DB 이름은 `cheesetrap`으로 유지됩니다. `check`는 파일, DNS 주소,
Compose 렌더링만 검증하며 제공자 인증이나 라우팅은 확인하지 않습니다.

외부 모드는 실제 제공자 DB에 대해 검증되지 않았습니다. DNS 질의가 DB 전용 브리지로
나가면 앱 컨테이너에서 DB 호스트명 해석이 실패할 수 있으므로, 최초 배포 시 `migrate`
연결을 반드시 확인하세요.

재부팅 및 보관 복구 시에는 복구 블록을 실행하기 전에 같은 두 파일로 `rdc`를 다시
정의하고, `dc exec postgres`나 PostgreSQL 볼륨 점검 같은 번들 전용 명령은 건너뛰세요.
DB 관리는 제공자 관리자가 별도의 보호된 연결로 수행합니다.

## 사전 점검 및 빌드

```sh
sudo -n env SSH_CONNECTION="$SSH_CONNECTION" scripts/install-check.sh \
  --config "$INSTALL_CONFIG" --output "$INSTALL_ROOT"
docker compose -f deploy/compose.yaml config --quiet
sudo -n docker compose --env-file "$INSTALL_ROOT/compose.env" \
  -f deploy/compose.yaml build api web
```

사전 점검은 Linux 환경, 현재 SSH 관리 포트, IPv4·인그레스 정책, 폴백 `/32`, 포트
충돌, 최소 여유 공간, 시크릿, TLS 파일, Compose 렌더링, Docker 버전과 백엔드를
확인합니다. Docker 네이티브 nftables 백엔드, 직접 라우팅, 방화벽 비활성화, 미검증
데몬 옵션은 지원하지 않습니다. 포트 점검은 신규 설치 기준이므로 이미 실행 중인 배포
위에서는 실패하는 것이 정상입니다. 사전 점검은 새 외부 SSH 연결이나 공인 도달성은
확인하지 않습니다.

앱 빌드는 고정된 Node 22.23.1에서 `npm ci`와 UI 빌드를 실행한 뒤, Go 1.27.5
`-tags=release`로 실제 UI 에셋을 내장합니다. 모든 Go 역할이 같은 이미지를 씁니다.
센서는 Cowrie 3.1.2, OpenCanary 0.9.10 및 확장을 고정하며 운영 설정은 엔진 픽스처를
건드리지 않고 `deploy`에 둡니다. Cowrie 에뮬레이션 명령 레지스트리에서 다운로드, DNS,
네트워크 명령은 제외되었고 SSH 포워딩, SFTP, telnet은 꺼져 있습니다. 공개 디코이
비밀번호를 관리 비밀번호로 재사용하지 마세요.

## 센서 브리지와 호스트 가드 생성

설정한 값을 그대로 사용하세요. 아래 명령은 기본값 예시이며, 별도 배포에서는 모든
이름과 서브넷을 고유한 값으로 바꿔야 합니다. 기존 네트워크를 재사용하지 마세요.

```sh
sudo -n docker network create --driver bridge \
  --label com.cheesetrap.install=cheesetrap-example \
  --opt com.docker.network.bridge.name=ctm1-sensor \
  --subnet 172.30.91.0/24 --gateway 172.30.91.1 cheesetrap-example-sensor
sudo -n python3 scripts/install-firewall.py render \
  --config "$INSTALL_CONFIG" --output "$INSTALL_ROOT"
sudo -n python3 scripts/install-firewall.py apply \
  --config "$INSTALL_CONFIG" --output "$INSTALL_ROOT"
sudo -n python3 scripts/install-firewall.py check \
  --config "$INSTALL_CONFIG" --output "$INSTALL_ROOT"
```

`ctm1` 접두사는 신규·업그레이드 설치 모두에 쓰는 고정 식별자이며 버전 번호가 아닙니다.
`sensor_network.bridge`는 `ctm1-` 뒤에 소문자·숫자·하이픈 1~10자를 붙여야 하며,
그래야 API 브리지 이름이 Linux 인터페이스 길이 제한(15자) 안에 들어옵니다.

호스트 가드는 프로젝트에서 파생된 `ctm1_<hash>` 테이블만 소유합니다. 적용 전에
네트워크 레이블, 드라이버, 실제 브리지, 서브넷, 게이트웨이, IPv6 비활성화를 먼저
확인합니다. API는 센서 브리지의 `ctm1-`을 `ctma-`로 바꾼 별도 브리지를 쓰며, 준비
단계가 이를 `compose.env`의 `API_BRIDGE`에 기록합니다. Docker가 API 네트워크를 만들기
전에 같은 이름의 호스트 인터페이스가 이미 있으면 사전 점검과 가드 적용이 거부됩니다.
API 네트워크도 센서 네트워크와 같은 소유권 레이블을 가집니다. `apply`와 `remove`는
센서·API 게시 네트워크에 연결된 컨테이너가 하나도 없어야 진행되므로, 중지된 컨테이너가
붙어 있다면 먼저 제거하세요. 도구는 두 테이블을 단일 트랜잭션으로 설치하기 전에
`nft -c`로 검증하며, 같은 이름의 기존 테이블이나 센서 컨테이너가 있으면 거부합니다.

- `inet prerouting -310`은 `fib daddr type local`로 호스트 로컬 목적지를 선택해 센서 포트의 IPv6 트래픽과 `single_client` 모드에서 허용 `/32` 밖의 IPv4 트래픽을 차단합니다. 다른 컨테이너의 일반 포워딩은 이 인그레스 규칙 대상이 아닙니다.
- 센서 브리지 `inet input/forward -10`은 새 IP 흐름을 막고 들어온 연결의 응답(`ct direction reply`)만 허용합니다.
- API 브리지 `inet input/forward`도 응답만 허용하며 API–DB 통신은 내부 `management` Compose 네트워크를 씁니다.
- `bridge forward -10`은 `br_netfilter` 활성화를 가정하지 않고도 같은 브리지의 다른 컨테이너로 가는 새 IP 흐름을 막습니다.

conntrack `established` 상태만으로는 센서에서 시작한 연결이 허용되지 않습니다. 설치
도구는 Docker·VPN·제공자 소유 테이블을 비우거나 호스트 라우트·기존 서비스 규칙을
바꾸지 않습니다. `check`는 현재 규칙을 적용 직후 스냅샷과 비교하므로 테이블 존재
여부만으로는 통과하지 않습니다. 컨테이너는 VM이 아닙니다.

호스트 가드 점검을 통과한 뒤에만 서비스를 시작하세요.

```sh
dc() { sudo -n docker compose --env-file "$INSTALL_ROOT/compose.env" -f deploy/compose.yaml "$@"; }
dc up -d api collector cowrie web
dc ps -a
curl --fail http://127.0.0.1:8080/api/v1/health/ready
dc run --rm admin
```

DB 초기화가 끝나면 제한된 마이그레이션 계정이 내장 마이그레이션을 적용한 뒤 API와
수집기가 시작됩니다. API는 컨테이너 내부에서만 `CHEESETRAP_API_CONTAINER_LISTENER=true`와
`0.0.0.0:8080`을 씁니다. Docker는 내부 전용 네트워크에만 붙은 컨테이너의 포트를 게시할
수 없으므로 API만 `api_host` 브리지에 함께 참여합니다(DB, 수집기 등 다른 역할은
참여하지 않으며 DB 통신은 내부 `management` 네트워크를 씁니다). 단독 CLI의 루프백
제한도 유지됩니다.

기본 브라우저 Host·Origin 검증은 정확히 `http://127.0.0.1:8080`만 허용합니다.
와일드카드는 넣지 마세요. 선택 항목인 `api_origin`을 쓰면 호스트 게시는 루프백에 둔
채 `compose.env`에 단일 HTTPS 오리진을 설정할 수 있습니다([HTTPS 접속 가이드](https-access.md)).
HTTPS 모드에서는 루프백 헬스 체크에도 `Host` 헤더에 설정된 호스트를 넣어야 합니다.

`admin` 명령은 터미널에서 사용자명과 숨김 비밀번호를 입력받습니다. 비밀번호는
12~1024바이트여야 하며 관리자는 1명만 생성할 수 있습니다. 자동 입력이 필요하면
`0600` 파일에 `username LF password LF` 형식으로 넣고
`dc run --rm -T admin < protected-file`로 실행한 뒤 보관 정책에 따라 파일을 처리하세요.
CLI 인자, 셸 기록, 공개 로그에는 비밀번호를 남기지 마세요.

로컬 머신의 새 터미널에서 관리용 SSH 터널을 엽니다(`MANAGEMENT_PORT`는 실제 관리용
SSH 포트로 바꾸세요).

```sh
ssh -N -L 127.0.0.1:8080:127.0.0.1:8080 -p MANAGEMENT_PORT operator@management-host
```

`http://127.0.0.1:8080`으로 로그인하세요(`localhost`나 다른 포트는 설정된 오리진과
일치하지 않습니다). 외부 클라이언트에서 인가된 SSH·HTTP·HTTPS 테스트 입력을 보내고,
UI의 피어 IP, 공인 목적지, 시각, 서비스, 테스트 상태를 원본 로그 및 DB와 대조하세요.
컨테이너 기동이나 HTTP 200 응답만으로는 정상 수집을 증명하지 못합니다.

## 워커 시작과 기존 DB 업그레이드

신규 부트스트랩은 제한된 마이그레이션 계정이 소유하는 `cheesetrap`과
`cheesetrap_river` 스키마를 생성하고, `migrate`가 Goose 및 고정된 공식 River
마이그레이션을 적용합니다. 성공 후 워커를 시작합니다.

```sh
dc --profile worker up -d worker
dc logs --tail=50 worker
```

워커는 다른 역할의 시크릿 없이 자신의 DB 시크릿만 받습니다. 시작 시와 매분 누락된
집계 윈도우를 복구하며, 탐지 커서가 봉인 경계에 도달해야 윈도우가 `ready`가 됩니다.
이후 초안 작업이 가장 오래된 미완료 윈도우를 IP당 하나씩 처리해 증거를 복사하고
리비전을 만듭니다. 윈도우 준비 완료와 초안 생성 완료는 별개 상태입니다. 초안은
사유와 함께 `needs_review` 또는 `held`로 남으며 이메일은 발송하지 않습니다.

인증된 관리 API가 일정, 회신 주소, 반복 규칙, 보고서 조회, 연락처 선택, 거부, 연락처
갱신을 처리합니다. 연락처 갱신은 내구성 큐 등록 후 202를 반환하며 실행 중인 워커가
필요합니다. 워커에는 인덱스 유지보수 권한이 없으므로 자동 River REINDEX는 꺼져
있습니다([River REINDEX](upgrade.md#river-reindex)).

이미 River 스키마가 있는 기존 DB는 스키마를 다시 만들지 마세요. API와 워커를 중지하고
새 이미지를 빌드한 뒤 `migrate`를 실행합니다. Goose 마이그레이션 8에서 검토·설정
버전과 연락처 갱신 요청이 추가되었고, API 큐 등록 권한은 공식 River 마이그레이션을
따릅니다. 기존 일정, 회신 주소, 불변 리비전은 보존됩니다. 번들 DB를 이 릴리스로
마이그레이션하기 전에 [번들 PostgreSQL 볼륨 소유권 1회 설정](#번들-postgresql-볼륨-소유권-1회-설정)을
먼저 적용하세요.

```sh
dc stop api worker
dc build api
dc run --rm migrate
dc up -d --force-recreate api
dc --profile worker up -d --force-recreate worker
```

마이그레이션이 실패하면 API와 워커를 멈춘 상태로 두고 볼륨을 보존하세요. 런타임
계정에 스키마 소유권을 주지 마세요. Goose Down은 검토·멱등성·설정 이력을 지우고
최신 상태에서 실패할 수 있으므로 운영 복구 절차가 아닙니다. 구버전 앱으로 되돌릴 때는
버전이 맞는 DB 백업과 이미지만 사용하세요.

회신 주소가 없는 초안은 `reply_to_missing` 사유로 유지됩니다. 레지스트리 조회 실패,
연락처 누락·모호함, 증거 품질 공백, 72시간이 지난 증거도 증거를 버리지 않고 초안을
보류합니다. 워커는 전용 `worker_egress` 네트워크로 레지스트리를 조회하고 내부
`management` 네트워크로 DB에 붙습니다. 센서는 센서 네트워크에 두고, 앱의 외부 DB
네트워킹은 [외부 PostgreSQL 사용](#외부-postgresql-사용) 오버라이드로만 추가하세요.

River 스키마가 없는 아주 오래된 설치에서만 아래 명령으로 스키마를 만듭니다(이미
존재하는 DB에서는 실행하지 마세요).

```sh
dc stop collector
dc exec -T postgres psql -U postgres -d cheesetrap -v ON_ERROR_STOP=1 <<'SQL'
BEGIN;
CREATE SCHEMA cheesetrap_river AUTHORIZATION cheesetrap_migration;
REVOKE ALL ON SCHEMA cheesetrap_river FROM PUBLIC;
COMMIT;
SQL
dc build api
dc run --rm migrate
```

워커를 시작하기 전에 마이그레이션 오류를 모두 해결하세요. DB 시계가 뒤로 밀려도 새
이벤트가 이미 봉인된 보고서 윈도우에 끼어들지 않도록(수집 시각이 봉인된 윈도우 종료
시각 이상이 되도록) 구버전 수집기 이미지를 교체합니다. 아래 로그 교체 계약에 따라
매니페스트를 갱신하고 `dc up -d --force-recreate collector`를 실행한 뒤 워커를
시작하세요. 볼륨을 보존하고 일반 런타임 계정에 DB 전역 스키마 생성 권한을 주지 마세요.

API 클라이언트와 버전 기반 상태 변경 규칙은 [OpenAPI 스키마](../../api/openapi.json)를
참고하세요.

### 번들 PostgreSQL 볼륨 소유권 1회 설정

이 릴리스는 번들 PostgreSQL을 UID/GID 999로 실행합니다.
[업그레이드 절차](upgrade.md#제품-이름-변경-시-설치-식별-정보-유지)의 백업 및 볼륨
식별 검증을 마친 뒤, 앱 서비스가 중지된 상태에서 마이그레이션 전에 한 번만 실행하세요.
해당 절차의 `ops_compose`와 `ops_docker` 헬퍼를 사용합니다. Docker는 기존
`<project>_postgres-data` 볼륨을 컨테이너의 `/var/lib/postgresql/data`에 마운트하므로
Docker가 보고하는 마운트포인트를 호스트 경로로 씁니다.

```bash
(
  set -e
  POSTGRES_VOLUME="${COMPOSE_PROJECT_NAME:?}_postgres-data"
  POSTGRES_MOUNTPOINT=$(ops_docker volume inspect --format '{{.Mountpoint}}' "$POSTGRES_VOLUME")
  ops_compose stop postgres
  sudo -n chown -R 999:999 -- "${POSTGRES_MOUNTPOINT:?}"
  ops_compose up -d --no-deps --wait postgres
)
```

## 신고 초안 전용 운영

보고서 본문, 불변 리비전, 복사된 증거, 레지스트리 연락처를 검토합니다. 연락처 선택과
갱신은 새 리비전을 만들 수 있으며 거부 처리는 레코드를 보존합니다. 실제 메일 발송은
외부 도구에서 초안을 사용해 처리하세요. SMTP 시크릿, 오버라이드, 테스트 주소, 자동
승인·발송 설정은 사용하지 않습니다. 과거 발송 보고서는 읽기 전용 `archived`로
표시됩니다([신고 초안 전용 결정](../decisions/0003-report-drafts-only.md)).

## 로그 재시작 및 교체

수집기 복구는 DB 파일 세대(generation), 체크포인트, 단일 소유권 리스를 사용합니다.
`copytruncate`는 절대 쓰지 마세요. 원본 JSONL은 컨테이너 표준 출력이 아니라
`logs/cowrie/cowrie.json`과 `logs/web/events.jsonl`에 저장됩니다. Docker 표준 출력의
5 MiB × 2파일 제한은 별개이며 [원본 및 DB 보관 정책](retention.md)을 대신하지
않습니다. 디스크 공간, 아카이브 개수, 수집 공백, 정체된 보호 증거를 모니터링하세요.

Cowrie는 매일 `cowrie.json.YYYY-MM-DD`(충돌 시 `_N` 추가)로 로테이션합니다. 웹
로그는 엔진을 멈춘 뒤 미사용 `events.jsonl.N`으로 이름을 바꾸고 새 inode에 기록합니다.
기존 `.1` 덮어쓰기, 복사 후 원본 삭제, 다른 센서 경로로 이동은 금지합니다. 테스트 후
이전 원본 파일은 보존하세요.

수집기를 시작하거나 재시작하기 전에는 반드시 매니페스트의 `archive_paths`를 갱신하세요.
수집기는 글롭 패턴을 동적으로 추측하지 않으며 `restart: no`이므로 프로세스 종료나
호스트 재부팅 후 자동 재시작되지 않습니다. 일일 Cowrie 로테이션 뒤 오래된 아카이브
목록이 남지 않도록 `dc start collector` 전에 갱신해야 합니다. 갱신은 UUID, 공인 매핑,
테스트 상태를 유지한 채 설정 디렉터리의 매니페스트를 원자적으로 교체합니다.

```sh
sudo -n python3 scripts/install-prepare.py --refresh-sources \
  --config "$INSTALL_CONFIG" --output "$INSTALL_ROOT"
dc restart collector
```

갱신은 센서당 최대 64개 아카이브까지 허용하며 심볼릭 링크, 비정상 이름, 초과 파일을
거부합니다. 실패하면 아카이브를 임의로 버리지 않고 이전 매니페스트를 유지하므로,
체크포인트와 보존 요구 사항을 점검한 뒤 명시적으로 아카이브를 정리하세요. 갱신은
로그 삭제, 공백 초기화, 미수집 바이트 무시를 수행하지 않습니다.

웹 로그를 수동 로테이션할 때 `.1`이 이미 있으면 새 번호를 쓰세요. 중지된 엔진이 이전
파일에 더 이상 쓰지 않는지 확인하고, 이름을 바꾼 뒤 엔진 UID/GID와 `0644` 권한으로
빈 활성 파일을 배타적 생성한 다음 매니페스트를 갱신하고 수집기를 시작합니다. Cowrie
수동 교체도 UID/GID 999로 같은 절차를 따릅니다.

```sh
dc stop web collector
sudo -n test ! -e "$INSTALL_ROOT/logs/web/events.jsonl.1"
sudo -n mv "$INSTALL_ROOT/logs/web/events.jsonl" "$INSTALL_ROOT/logs/web/events.jsonl.1"
sudo -n python3 - "$INSTALL_ROOT/logs/web/events.jsonl" <<'PYLOG'
import os
import sys
from pathlib import Path
path = Path(sys.argv[1])
with path.open('x'):
    pass
path.chmod(0o644)
os.chown(path, 65534, 65534)
PYLOG
sudo -n python3 scripts/install-prepare.py --refresh-sources \
  --config "$INSTALL_CONFIG" --output "$INSTALL_ROOT"
dc start web collector
```

재개 후 인가된 입력을 보내 이벤트 개수, 체크포인트, 세대를 대조하세요. 이름이 바뀐
파일의 마지막 완전한 JSONL 줄까지 중복이나 누락 없이 DB 체크포인트가 도달했는지
확인합니다. 원본 파일이 유실되거나 덮어쓰였다면 날짜별 수집 공백 이력을 그대로
보존하세요. 센서 상태는 현재 건전성을 나타내며 보류 중인 공백 없이 커밋되면 활성
상태로 돌아옵니다. 증거 센서의 공백 사건이 보고서 윈도우와 겹치면 초안이 보류됩니다.
UI가 비어 있다고 과거 관측이 없었다는 뜻은 아닙니다.

### 재부팅 후 재개

API, 수집기, 센서, 선택 워커는 모두 `restart: "no"`이며 DB만 자동 재시작됩니다.
중단 전에 실행 중이던 서비스와 워커 사용 여부를 기록해 두세요. 배포된 리비전의 저장소
루트에서 아래 헬퍼를 정의하고 이후 블록도 같은 셸에서 실행합니다. `RAW_TIMER`에는
[원본 JSONL 보관](retention.md#원본-jsonl)에서 등록한 정확한 타이머 유닛 이름을 넣고,
등록하지 않았다면 비워 둡니다(1단계에서 활성화 여부를 기록합니다). 복구 단계는
실패해도 SSH 셸이 닫히지 않도록 서브셸에서 실행합니다. 2단계의 가드 복구를 제외하고
블록이 실패하면 즉시 멈추고 원인을 확인하세요.

```sh
INSTALL_CONFIG=/absolute/path/to/install-config.yaml
INSTALL_ROOT=/absolute/install/root
RAW_TIMER=
rdc() {
  sudo -n env INSTALL_ROOT="$INSTALL_ROOT" docker compose \
    --env-file "$INSTALL_ROOT/compose.env" -f deploy/compose.yaml "$@"
}

rdc --profile worker ps -a
```

1. 기존 SSH 세션을 유지하고 다른 터미널에서 새 연결을 확인합니다. Docker와 DB 상태를
   점검한 뒤 실제 원본 보관 타이머를 중지합니다. 아래 재개 목록은 예시이므로 이전에
   실행 중이던 서비스만 남기고 워커를 썼다면 `worker`를 포함하세요.

```sh
RESUME_SERVICES='api collector cowrie web worker'
RAW_TIMER_WAS_ACTIVE=no
if [ -n "$RAW_TIMER" ] && sudo -n systemctl is-active --quiet "$RAW_TIMER"; then
  RAW_TIMER_WAS_ACTIVE=yes
fi
(
set -eu
if [ -n "$RAW_TIMER" ]; then
  sudo -n systemctl stop "$RAW_TIMER"
fi
rdc --profile worker stop api collector cowrie web worker
sudo -n python3 scripts/install-firewall.py check \
  --config "$INSTALL_CONFIG" --output "$INSTALL_ROOT"
)
```

2. `check`가 성공하면 호스트 가드를 유지한 채 3단계로 넘어갑니다. 실패하면 재개하지
   말고 원인을 조사하세요. 설정·스냅샷·규칙 불일치를 재적용으로 덮어쓰지 말고,
   재부팅으로 두 소유 테이블이 모두 사라졌음을 확인한 경우에만 아래 블록을 실행합니다.
   `apply`는 센서·API 네트워크의 `Containers` 목록이 비어 있어야 하므로 중지만으로는
   부족합니다. 이 설치의 중지된 API·센서 컨테이너만 삭제하고, 다른 컨테이너가 남아
   있으면 중지 상태에서 조사하세요. DB 볼륨, 원본 파일, 시크릿, 센서 네트워크는
   보존합니다.

```sh
(
set -eu
rdc rm -f api cowrie web
sudo -n python3 scripts/install-firewall.py apply \
  --config "$INSTALL_CONFIG" --output "$INSTALL_ROOT"
sudo -n python3 scripts/install-firewall.py check \
  --config "$INSTALL_CONFIG" --output "$INSTALL_ROOT"
)
```

네트워크 강제 분리나 전역 `nftables flush`로 실패를 우회하지 마세요. 남아 있는 소유
테이블을 확인하고 다른 서비스에 영향 없이 아래 제거 절차를 사용하세요.

3. DB가 정상 기동 중이고 같은 버전 마이그레이션이 이미 완료되었는지 확인합니다(새
   버전이면 [업그레이드 가이드](upgrade.md)를 따르세요). 매니페스트를 갱신하고 호스트
   가드를 점검한 뒤 기록된 서비스만 재개합니다. `--no-deps`는 기록되지 않은 앱 기동을
   막을 뿐 DB·마이그레이션 선행 조건을 대체하지 않습니다. 워커 프로필을 유지하고
   워커를 명시적으로 시작하세요. 아래 단어 분리는 고정 서비스 이름에만 적용됩니다.

```sh
(
set -eu
sudo -n python3 scripts/install-prepare.py --refresh-sources \
  --config "$INSTALL_CONFIG" --output "$INSTALL_ROOT"
sudo -n python3 scripts/install-firewall.py check \
  --config "$INSTALL_CONFIG" --output "$INSTALL_ROOT"
for service in $RESUME_SERVICES; do
  case "$service" in api|collector|cowrie|web|worker) ;; *) exit 1 ;; esac
done
for service in $RESUME_SERVICES; do
  rdc --profile worker up -d --no-deps "$service"
done
rdc --profile worker ps -a
rdc --profile worker logs --tail=50 api collector worker cowrie web
)
```

API 준비 상태와 로그인, 인가된 센서 입력, 원본-이벤트 수집과 체크포인트 진행, 워커
큐와 탐지를 확인하세요. 기존 `unknown` 결과와 공백 기록은 보존합니다. 1단계에서
활성이었던 경우에만 원본 보관 타이머를 다시 시작하고, 없었거나 비활성이었던 타이머는
중지 상태로 둡니다.

```sh
if [ "$RAW_TIMER_WAS_ACTIVE" = yes ]; then
  sudo -n systemctl start "$RAW_TIMER"
fi
```

## 복구와 제거

현재 관리 연결을 열어 두고 새 SSH 연결과 기존 서비스를 확인하세요. DB 데이터와 원본
로그를 보존해야 한다면 `down`에 `--volumes`를 절대 붙이지 마세요.

```sh
dc down
sudo -n python3 scripts/install-firewall.py remove \
  --config "$INSTALL_CONFIG" --output "$INSTALL_ROOT"
sudo -n docker network rm cheesetrap-example-sensor
```

제거 시에는 센서·API 게시 네트워크가 비어 있어야 하며 정확한 소유권 주석이 달린 두
테이블만 삭제합니다. 다른 체인, 테이블, 라우트는 건드리지 않습니다. 호스트 가드를
제거한 뒤에는 센서를 실행하지 마세요. 재시도 시 남아 있는 소유 테이블을 확인해
제거합니다. 새 SSH 접속, 기존 컨테이너, 포트와 규칙, 이 설치의 컨테이너·브리지·테이블
제거 여부를 각각 확인하세요.

격리된 설치 회귀 검증은 `python3 scripts/test_install.py`,
`docker compose -f deploy/compose.yaml config --quiet`,
`scripts/test-integration.sh ./tests/acceptance -run TestInstall`로 실행합니다.

## 관측 및 보고서 검토

관리용 SSH 터널로 로그인하면 개요 화면에서 수집·탐지 상태를 볼 수 있습니다. 이벤트는
출발지 IP, 서비스, 유형, 테스트 상태, 수집 시각으로 필터링하고 관측 시각과 수집
시각을 구분해서 확인하세요. IP 상세 화면은 저장된 레지스트리 정보, 탐지, 보고서를
연결해 주며 화면을 새로고침해도 외부 레지스트리 조회를 일으키지 않습니다.

보고서는 출발지 IP와 상태로 필터링해 본문, 복사된 증거, 규칙, 품질, 보류 사유를
검토합니다. 연락처를 선택하거나 현재 초안을 거부하거나 갱신을 요청할 수 있습니다.
갱신 수락과 완료는 별개 상태이며 실행 중인 워커가 필요합니다. 이전 리비전은 읽기
전용입니다. 409 충돌이 나면 새로고침해 최신 내용을 다시 확인하고, 요청 결과를 알 수
없을 때는 같은 내용과 같은 멱등성 키로 재시도하세요.

설정 화면에서는 회신 주소, 집계 시간대와 주기, 반복 규칙 임계값, 보관 정책을 관리합니다.
설정 버전, 적용 시작 수집 시퀀스, 현재·예정 일정을 함께 확인하세요. 집계 일정은 이메일
발송 시각이 아니라 증거 윈도우 기준입니다. 설정만 바꿔서는 기존 보고서 복사본이 다시
쓰이지 않으며, 버전 충돌 시 설정을 새로고침해 다시 입력해야 합니다.

## 리소스 제한과 용량

컨테이너 제한은 [Compose 설정](../../deploy/compose.yaml)에 정의되어 있으며,
PostgreSQL 설정은 고정 이미지의 기본값입니다. 이는 최소 호스트 사양이나 처리량
보장이 아닙니다.

| 구성 요소 | 메모리 제한 | CPU 제한 | 기타 기본값 |
| --- | --- | --- | --- |
| PostgreSQL | 1 GiB | 1 | `shared_buffers=128MB`, `work_mem=4MB`, `maintenance_work_mem=64MB`, `max_connections=100` |
| 각 Go 역할 | 256 MiB | 1 | DB 풀 최대 4, `GOMEMLIMIT=192MiB` |
| 각 센서 | 256 MiB | 0.5 | 128 PIDs |

Go 역할 5가지는 `api`, `collector`, `worker`, `migrate`, `admin`입니다. 메모리 설정은
프로세스 전체 하드 상한이 아니라 Go 소프트 GC 예산이며 `GOGC`는 기본값을 유지합니다.
PostgreSQL과 센서는 이 예산을 쓰지 않으며 CLI나 이미지에 내장되지도 않으므로 사용자
정의 컨테이너에서는 적절한 예산을 직접 지정하세요. 컨테이너 제한 합계가 호스트 CPU나
메모리를 예약하지는 않습니다.

증거 청크는 최대 128개 이벤트를 담습니다. 원본 보관은 기본 7일·센서당 1 GiB, 이벤트는
30일, 종료 보고서 이력은 180일, 완료된 작업은 7일입니다. 웹 보조 로그는 증거 JSONL과
별도로 5 MiB × 백업 1개로 로테이션합니다([보관 정책과 용량](retention.md)).

`minimum_free_gib=10`은 설치 전 여유 공간 점검일 뿐 호스트 사양이나 보관 용량을
보증하지 않습니다. 보호 중이거나 미복사·미해결 상태인 데이터는 보관 기간보다 오래
남을 수 있으므로 실제 유입량, 보고서 크기, 리비전, WAL, 백업, 복구 공간을 함께
산정하세요. 과거 유한 부하 실행은 운영 보장이 아닙니다. OOM, PSI, 회수(reclaim),
큐, 탐지 지연을 함께 관측하되 메모리 제한에 닿았다는 이유만으로 장애로 단정하지
마세요. 다른 호스트 크기, 아키텍처, 출발지 분포, 인터넷 경로에서의 성능은 별도로
검증해야 합니다.

기존 배포에 변경된 메모리 제한을 적용하려면 [업그레이드 가이드](upgrade.md)에 따라
점검 창을 열고 백업·격리 복구 후 PostgreSQL을 재생성하세요. 기존 웹 설정은 덮어쓰지
않으므로 엔진을 멈춘 뒤 [보조 로그 설정](retention.md#보조-로그와-용량-산정)을
적용합니다. DB 볼륨, 원본 파일, UUID, 시크릿은 모두 보존하세요.
