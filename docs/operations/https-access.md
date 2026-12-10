# HTTPS 관리 주소 설정

API는 기본적으로 `127.0.0.1:8080`에서 대기하며, 기본 설치는 SSH 터널을 사용합니다.
대신 같은 호스트에 HTTPS 리버스 프록시를 둘 수 있으며, Tailscale Serve와 일반 HTTPS
프록시 모두 동일한 앱 설정을 씁니다.

인증서, DNS, 프록시, tailnet ACL은 직접 구성해야 하며 프록시 접근은 신뢰하는 관리
네트워크로 제한하세요. HTTPS 오리진을 설정한다고 접근 권한이 부여되지는 않으며,
관리자 로그인, 세션, CSRF, 초안 변경 보호는 그대로 동작합니다.

## 앱 및 설치 설정

| 설정 | 기본값 | 의미 |
| --- | --- | --- |
| `CHEESETRAP_API_LISTEN` | `127.0.0.1:8080` | 내부 HTTP 리스너. HTTPS 오리진을 써도 바뀌지 않습니다. |
| `CHEESETRAP_API_ORIGIN` | 생략 시 `http://` + 리스너 주소 | 스킴, 호스트, 선택 포트를 포함한 단일 브라우저 오리진. |
| 설치 `api_origin` | `http://127.0.0.1:8080` | 검증 후 `compose.env`에 `CHEESETRAP_API_ORIGIN`으로 기록. 기존 설정에서는 생략 가능. |

바이너리를 직접 실행할 때는 별도의 [DB 시크릿 파일](install.md)을 사용하고, 오리진은
`api` 역할에만 전달합니다.

```sh
CHEESETRAP_API_LISTEN=127.0.0.1:8080 \
CHEESETRAP_API_ORIGIN=https://dashboard.example.com \
CHEESETRAP_DATABASE_URL_FILE=/absolute/private/api-url \
./bin/cheesetrap api
```

새 Docker 설치에서는 [HTTPS 설정 예시](../../deploy/config.https.example.yaml)를
복사해 `api_origin`과 나머지 값을 환경에 맞게 채우세요. SSH 터널 접속을 쓰려면
[기본 설정 예시](../../deploy/config.example.yaml)를 사용합니다. 기존 설치 디렉터리
위에서 `install-prepare.py`를 다시 실행하지 마세요. 설치 JSON 객체에 아래 속성을
추가합니다.

```json
"api_origin": "https://dashboard.example.com"
```

준비, 호스트 가드 적용, 관리자 생성 순서는 [설치 가이드](install.md)를 따릅니다.
생성된 `compose.env`에는 다음 값이 들어갑니다.

```dotenv
CHEESETRAP_API_ORIGIN=https://dashboard.example.com
```

Compose는 이 변수를 API에만 전달합니다. 컨테이너 내부는
`CHEESETRAP_API_CONTAINER_LISTENER=true`로 `0.0.0.0:8080`에서 대기하지만 호스트
게시는 `127.0.0.1:8080`에 유지되며 DB와 센서 네트워크도 변하지 않습니다. Compose를
직접 호출할 때는 `--env-file`로 같은 변수를 넘기되, 셸에 남아 있는 환경 변수가 파일보다
우선하므로 먼저 해제하세요.

## 허용되는 오리진

| 입력 | 결과 |
| --- | --- |
| `http://127.0.0.1:8080` | SSH 터널 |
| `https://dashboard.example.com` | 사용자 지정 HTTPS 도메인 |
| `https://node.tail-example.ts.net:8443` | 포트를 명시한 Tailnet HTTPS |
| `https://192.0.2.10` | IP SAN이 포함된 신뢰 인증서를 쓰는 HTTPS IP |
| `http://192.0.2.10:8080` | 거부됨. HTTP는 루프백 IP 리터럴만 허용합니다. |

소문자 ASCII 호스트명 또는 정규 IP 표기를 사용하세요. 다국어 도메인은 소문자 퓨니코드로
입력합니다. 정규화 시 기본 포트(HTTPS `:443`, HTTP `:80`)는 생략되며 포트는 선행 0이
없는 `1`~`65535` 범위여야 합니다. 끝 슬래시(`/`), 하위 경로, 쿼리, 프래그먼트, 사용자
자격 증명, 와일드카드, 목록, 끝 점(`.`), 축약·16진수 IPv4, IPv4 매핑 IPv6, 존 ID는
모두 거부됩니다. 하위 경로 배포는 지원하지 않으며, 잘못된 오리진을 주면 API는
`api_origin_invalid`로 종료됩니다.

## 프록시 연결

브라우저가 프록시에 HTTPS로 접속하면 프록시가 `127.0.0.1:8080`으로 HTTP를 전달합니다.
원본 **Host와 Origin**을 그대로 유지하고 루트 아래 모든 경로를 전달하세요. 앱은
`Host`를 설정된 오리진의 호스트·포트와 정확히 대조하며, 상태 변경 요청에는 정확한
`Origin`과 세션에 묶인 CSRF 쿠키·헤더가 모두 필요합니다.

`Forwarded`, `X-Forwarded-Host`, `X-Forwarded-Proto`, Tailscale 신원 헤더는 인증이나
허용 오리진 근거로 쓰지 않습니다. `Origin`을 상수로 덮어쓰거나 CSRF 헤더를 임의로
생성하지 마세요. HTTPS 모드에서는 세션과 CSRF 쿠키가 발급·회전·삭제 시 모두 `Secure`,
`HttpOnly`, `SameSite=Strict` 속성을 갖습니다. HTTP 우회 경로를 만들지 마세요.

Tailscale Serve를 쓰려면 `api_origin`을 노드의 실제 MagicDNS HTTPS 주소로 맞춘 뒤
기존 Serve 설정, 포트 충돌, tailnet 규칙을 확인하고 아래 명령을 실행합니다.

```sh
tailscale serve --bg --https=443 http://127.0.0.1:8080
tailscale serve status
```

HTTPS 인증서가 준비되지 않았다면 CLI가 안내하는 계정 설정을 완료하세요. 출력된 주소가
`api_origin`과 일치해야 하며 tailnet 접근 규칙이 적용됩니다. 이 배포에서는 공개 Funnel을
사용하지 마세요. 자세한 내용은 [Tailscale Serve 가이드](https://tailscale.com/docs/features/tailscale-serve)와
[CLI 레퍼런스](https://tailscale.com/docs/reference/tailscale-cli/serve)를 참고합니다.

nginx에서는 준비된 HTTPS `server` 블록(인증서, HTTPS 리스너, 관리망 접근 제한 포함)에
아래 설정을 추가합니다.

```nginx
location / {
    proxy_pass http://127.0.0.1:8080;
    proxy_set_header Host $http_host;
}
```

이 설정이 없으면 nginx가 업스트림 Host를 보낼 수 있습니다. `$http_host`로 원본 호스트와
포트를 보존하고 `Origin`은 덮어쓰지 마세요([proxy_set_header](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_set_header)).
이 예시는 호스트 프로세스 기준이므로, 별도 프록시 컨테이너에서는 `127.0.0.1`이 호스트를
가리키지 않아 그대로 복사해 쓸 수 없습니다.

## 기존 설치 전환과 원복

1. HTTPS를 지원하는 버전으로 [업그레이드 가이드](upgrade.md)를 따라 업그레이드하고,
   이전 이미지와 설정 사본을 남겨 둡니다. 같은 호스트의 프록시, 인증서, 접근 제한을
   준비합니다.
2. 기존 `install.json`의 `api_origin`과 `compose.env`의 `CHEESETRAP_API_ORIGIN`을
   같은 주소로 맞추고, 빠진 키가 있으면 추가합니다. 센서 주소는 바꾸지 마세요.
3. 기존 호스트 가드를 확인한 뒤 API만 재생성합니다. 설치 가이드의 `dc` 헬퍼로
   `dc config --quiet`, 이어서 `dc up -d --no-deps api`를 실행하세요. API가 재시작되면
   CSRF 토큰이 회전하므로 새 브라우저 세션에서 로그인합니다.
4. 설정한 HTTPS 주소에서 로그인, 새로고침, 로그아웃을 확인합니다. 로컬 헬스 체크와
   외부 프록시 접속은 별개입니다. HTTPS가 선택된 상태에서 이전 `http://127.0.0.1:8080`
   오리진으로 브라우저가 접근하면 정상적으로 403이 반환됩니다.
5. 원복할 때는 두 값을 `http://127.0.0.1:8080`으로 되돌리고 API만 재생성한 뒤 SSH
   터널로 로그인합니다. 해당 프록시 경로만 중지하고 DB, 증거, 시크릿은 재생성하지 마세요.

로컬 헬스 체크에는 공인 네트워크가 필요 없으며, `Host` 헤더에 설정된 호스트와 비기본
포트를 넣어 호출합니다.

```sh
curl --fail -H 'Host: dashboard.example.com' \
  http://127.0.0.1:8080/api/v1/health/ready
```

이 점검은 프록시 인증서, ACL, 외부 도달성을 검증하지 않습니다. 다른 모니터링 도구도
같은 `Host` 헤더를 보내야 하며, 헬스 경로에도 Host 검증이 유지됩니다.

## 검증 범위

Go 설정과 Python 설치 스크립트는 `testdata/api-origins.json`의 허용·거부 케이스를
공유합니다. 통합 테스트 러너는 Testcontainers PostgreSQL, HTTP 백엔드, 임시 인증서를
쓰는 루프백 HTTPS 프록시를 직접 띄워 로그인, CSRF, 쿠키, 로그아웃을 검증합니다.
`npm --prefix web run test:e2e`는 HTTP 여정과 Chromium HTTPS 로그인·새로고침·로그아웃을
모두 다룹니다. 다만 이 테스트들은 실제 Tailscale 계정, 운영 프록시, Linux 방화벽을
검증하지 않습니다.
