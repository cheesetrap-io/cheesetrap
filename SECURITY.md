# 보안

지원 범위는 [요구 사항과 기준 배포](docs/operations/reference-deployments.md) 및
[릴리스 절차](docs/operations/release.md)에 따릅니다. 구버전 태그에 대한 장기 보안
유지보수 기간이나 응답 SLA는 약속하지 않습니다. 수정 사항을 확인한 뒤 고정된 리비전과
이미지로 업그레이드하세요. 이미지 다이제스트가 고정되어 있더라도 취약점이 없다는 뜻은
아닙니다.

## 취약점 제보

[cheesetrap-io/cheesetrap](https://github.com/cheesetrap-io/cheesetrap)의
[GitHub 비공개 취약점 제보](https://github.com/cheesetrap-io/cheesetrap/security/advisories/new)를
이용하세요. 양식을 쓸 수 없으면 취약점 세부 내용 없이 제보 경로를 요청하는 이슈를
열어 주세요. 별도의 공개 보안 이메일 주소는 두지 않습니다. 운영 중인 서버를 상대로
공격을 재현하지 마세요.

제보에는 영향받는 리비전과 이미지 다이제스트, 영향 범위, 민감 정보를 제거한 재현 절차,
기대 동작과 실제 결과를 함께 적어 주세요. 시크릿, 운영 주소, 원본 증거, 신고 수신자는
공개 이슈, PR, CI 아티팩트에 올리지 마세요.

## 배포 경계

- UI는 기본적으로 `127.0.0.1:8080`에만 엽니다. SSH 터널이나 별도로 설정한 [HTTPS 관리 프록시](docs/operations/https-access.md)를 쓰고, 프록시 접근은 관리 네트워크로 제한하세요. API나 DB를 외부에 직접 노출하지 마세요. HTTPS 환경에서도 정확한 Host·Origin 검증, 로그인, CSRF, Secure 쿠키를 유지합니다.
- 센서는 Docker `iptables` 백엔드를 쓰는 Linux 공인 IPv4 환경만 지원합니다. IPv6는 지원하지 않습니다.
- 호스트 가드는 센서의 새 아웃바운드 연결과 DB·API·관리용 SSH·메타데이터 접근을 차단합니다. Compose 네트워크 분리나 컨테이너만으로는 완전한 격리가 되지 않습니다.
- 원본 입력은 공격자가 제어하는 데이터로 다루세요. UI 마스킹, XSS 방어, 원본 증거 권한을 유지해야 합니다. Docker 소켓, 관리 시크릿, 업무 키는 센서에 마운트하지 마세요.
- 현재 바이너리에는 메일 발송 기능이나 SMTP 전송 계층이 없습니다. 기존 발송 기록, 설정, 큐는 호환성을 위해 남아 있을 뿐 소비되지 않습니다. 업그레이드 전에 구버전 워커를 모두 중지하세요.

침해가 의심되면 증거를 별도로 보전하고 수집기와 워커를 중지하세요. 이후
[보관](docs/operations/retention.md), [백업과 복구](docs/operations/backup-restore.md),
[업그레이드](docs/operations/upgrade.md) 절차를 따릅니다. 기존 DB나 원본 로그를
임의로 삭제하거나 Goose Down으로 상태를 되돌리지 마세요.
