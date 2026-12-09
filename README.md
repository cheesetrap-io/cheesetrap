# cheesetrap

공인 IPv4 서버에 직접 설치하는 SSH·HTTP·HTTPS 디코이입니다. 공격자 입력을 수집해
운영자가 증거와 침해 신고 초안을 검토할 수 있게 합니다. 센서는 Cowrie와 패치된
OpenCanary를 쓰며, Go 백엔드와 PostgreSQL이 수집·탐지·증거 보관·초안 검토를 처리합니다.
React 관리 UI는 Go 바이너리에 내장됩니다.

[설치 가이드](docs/operations/install.md) · [전체 문서](docs/README.md) · [English](README.en.md)

## 요구 사항

| 구성 요소 | 조건 |
| --- | --- |
| 호스트 | 공인 IPv4가 할당된 Linux. IPv6 센서는 지원하지 않습니다. |
| 컨테이너 | Docker Engine 28 이상, Compose 플러그인, `iptables` 백엔드. |
| 격리 | `inet`·`bridge` 필터링을 지원하는 호스트 nftables. Compose만으로는 부족합니다. |

[설치 가이드](docs/operations/install.md)에 따라 관리용 SSH 접속을 유지하면서 시크릿과
센서 식별 정보를 준비하고, nftables 호스트 가드로 센서 트래픽을 차단한 뒤 관리자 계정을
생성합니다. 먼저 신뢰할 수 있는 테스트 클라이언트 IPv4 `/32` 하나로 검증하세요.
센서를 외부에 공개하려면 운영 인그레스 정책을 명시적으로 설정해야 합니다.

## 보안 경계

UI와 API는 기본적으로 루프백에만 열립니다. SSH 터널이나 별도로 구성한
[HTTPS 관리 프록시](docs/operations/https-access.md)를 통해 접속하세요. 호스트 가드는
센서가 데이터베이스, API, 관리용 SSH, 메타데이터 서비스, 새 아웃바운드 연결에 닿지
못하도록 차단합니다. 컨테이너는 VM 수준의 격리를 제공하지 않습니다.

UI는 개요, 이벤트 탐색, IP 상세, 신고 초안, 설정 화면으로 구성됩니다. 외부 도구에서
초안을 쓰기 전에 증거, 연락처 출처, 변경 불가능한 리비전을 직접 검토하세요.
cheesetrap은 이메일을 발송하지 않으며 SMTP 설정, 발송·승인·예약·재시도 기능, 발송 이력
화면도 두지 않습니다.

## 검증된 환경

| 호스트 | 범위 |
| --- | --- |
| Ubuntu 24.04, 네이티브 ARM64, Docker `iptables` 백엔드 | 기준 환경입니다. 최소 사양이나 처리량 보장이 아닙니다. |

로드밸런서 구성 예시는 [기준 배포 가이드](docs/operations/reference-deployments.md)를
참고하고, 유입량과 검토 대기량에 맞는 스토리지 용량은 [보관 가이드](docs/operations/retention.md)로
산정하세요. CI 통과는 호스트 네트워크 격리나 운영 처리 용량을 보장하지 않습니다.

## 운영과 설계

- [고정된 소스와 도구로 빌드하기](docs/operations/release.md)
- [백업과 격리 복구 테스트](docs/operations/backup-restore.md)
- [업그레이드와 장애 복구](docs/operations/upgrade.md)
- [증거 저장 구조](docs/decisions/0002-streamed-evidence.md)와 [신고 초안 전용 결정](docs/decisions/0003-report-drafts-only.md)
- [취약점 제보와 보안 경계](SECURITY.md)

이 소스 릴리스는 자체 코드에 [MIT 라이선스](LICENSE)를 적용하며, 서드파티 구성 요소는
각 원본 라이선스를 따릅니다. 배포된 컨테이너 이미지, 바이너리, 호스팅 서비스는 이 릴리스의
범위 밖입니다. 소스에서 직접 빌드해도 서드파티 라이선스 의무는 그대로 적용되므로,
FoxIO 1.1이 적용된 Cowrie의 내장 JA4+ 코드를 포함해 [서드파티 고지](THIRD_PARTY_NOTICES.md)를
확인하세요. 이 프로젝트의 MIT 라이선스는 센서 이미지의 라이선스를 변경하지 않습니다.
소스는 공개되어 있지만 외부 기여는 받지 않습니다.
