# cheesetrap 문서 안내

목적과 검증된 리비전에 맞는 문서를 선택하세요. 과거 기록은 현재 동작을 보장하지
않습니다. 이 저장소에는 실행 가능한 운영 절차와 그 소스가 들어 있습니다.

## 작업별 시작점

| 작업 | 문서 |
| --- | --- |
| 설치 | [Linux 설치 가이드](operations/install.md), [요구 사항과 기준 배포](operations/reference-deployments.md) |
| 개발 및 검증 | [영역별 작업 지침](../AGENTS.md), [생성된 API 스키마](../api/openapi.json) |
| 설계 결정 확인 | [엔진 선택](decisions/0001-honeypot-engines.md), [스트리밍 증거 저장과 연락처 신뢰](decisions/0002-streamed-evidence.md), [신고 초안 전용 결정](decisions/0003-report-drafts-only.md) |
| UI 수정 | [프론트엔드 지침](../web/AGENTS.md) |
| 릴리스 준비 | [릴리스 절차](operations/release.md), [보안 경계](../SECURITY.md) |

## 운영 가이드

| 작업 | 문서 |
| --- | --- |
| 관리용 SSH 유지, 센서 인그레스 설정, 초안 검토 | [설치](operations/install.md) |
| HTTPS 관리 주소, Tailscale Serve, 프록시 설정 | [HTTPS 접속](operations/https-access.md) |
| 용량 산정 및 장애 관측 | [보관](operations/retention.md) |
| 격리 복구 환경에서 초안과 증거 보전 | [백업과 복구](operations/backup-restore.md) |
| 업그레이드 및 장애 복구 | [업그레이드](operations/upgrade.md) |
| 고정 도구로 생성 코드·바이너리·이미지 재현 | [릴리스](operations/release.md) |
