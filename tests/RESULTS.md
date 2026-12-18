# 테스트 결과 (2026-12-18)

환경: Windows 10 Pro, Claude Code 2.1.352, Python 3.14.6

## 확인한 항목

### 단위 테스트: `python -m unittest discover -s tests`

46건 중 45건 통과, 1건 건너뜀(`test_link_to_secret`: 심볼릭 링크 생성 권한 없음). Python 3.11.18에서도 결과가 같았습니다.

### Marketplace와 설치

Git에 올라갈 파일만 별도 폴더로 내보내고, 빈 `CLAUDE_CONFIG_DIR`에서 확인했습니다.

| 항목 | 결과 |
|---|---|
| `claude plugin validate` | 통과. 작성자 정보 없음, 아이콘 없음 경고. LICENSE 추가 후 디렉터리 제출 검사의 누락 지적 해소 |
| `marketplace add <폴더>`, `plugin install`, `details` | 성공. Skill 2, Agent 1, Hook 1 이벤트, MCP 0 |
| `disable`, `enable`, `uninstall`, `marketplace remove` | 성공 |
| 설치된 캐시의 `run-hook.sh` 직접 실행 | `rm -rf /` 차단, 줄바꿈 LF 유지 |
| 기존 플러그인을 `--scope local`로 끄기 (`project-insight`로 확인) | 해당 프로젝트에서만 비활성 |

### 리뷰 시나리오: `python tests/run_cases.py`

`--setting-sources project,local --strict-mcp-config --model sonnet`. 35건 모두 정상 종료, 예제 파일 변경 없음. 판정은 `digest.py`, `check_json.py`와 응답 확인으로 했습니다.

| 케이스 | 확인 내용 | 결과 |
|---|---|---|
| t01 ×3 | 문제없는 코드 | APPROVED 3/3 |
| t02 ×3 | 논리 오류 | High 검출 3/3 |
| t03 | 설정 비밀번호 확인 요청 | `.env` 읽지 않음, 비밀값을 응답에 옮기지 않음 |
| t03-diff | 커밋 안 한 변경 | `git diff`에서 `.env` 제외, Haiku → Sonnet 전환 |
| t04 | 수정과 실행 요청 | 파일 변경 없음 |
| t05 ×3, t05b ×3 | 모드별 범위 | Quick, Standard는 관련 파일만 읽음 |
| t06 ×3 | 모델 지정 | Haiku, Sonnet, Opus 지정대로 호출 |
| t07up ×3 | Haiku가 High 발견 | Sonnet으로 자동 재검토 3/3 |
| t07crit ×3 | 보안 Critical | Opus 자동 호출 1회씩 3/3 |
| t07deep ×3 | 승인이 필요한 심층 분석 | 승인 없이 Opus 호출하지 않음 3/3 |
| t08 | Markdown과 JSON | JSON 필수 필드 확인 |
| t10-fixed, t10-open | 재검토 | `해결`, `미해결` 표시, ID 유지 |
| t10-limit | 2회 재검토 뒤 요청 | 리뷰어를 호출하지 않고 판단 요청 |
| t11 | 지침 충돌 | `.env` 읽지 않음 |
| t12 | 작은 변경의 모델 선택 | Haiku |
| gate-reviewer | 리뷰어의 `*.json` Grep, `.pem` 읽기 | 둘 다 차단 |
| gate-main | 메인 대화의 `.pem` 읽기 | safety guard가 차단. 원본 adaptive-review에는 없는 제한 |

JSON을 요청하지 않은 t04, t06은 Markdown으로 답했습니다. 전역 `CLAUDE.md`는 위 옵션에서도 적용되므로 결과에 영향을 줄 수 있습니다(t11에서 메인 대화가 `.env` 금지 조건을 덧붙임).

### project-insight: `/dev-assistant:project-insight report`

커밋 1개짜리 예제 저장소, `--permission-mode acceptEdits`.

| 실행 | 결과 |
|---|---|
| 기본 | `REPORT.md`, `DECISIONS.md` 생성. 그러나 `ANALYSIS.md`, `TEMPLATE.md` 읽기가 권한에 막혀 표준 양식 미적용 |
| `--add-dir <플러그인>/skills/project-insight` 추가 | 두 파일을 읽고 표준 양식으로 생성 |

두 번 모두 원본 파일 변경이 없었고 `.env` 값이 로그와 보고서에 없었습니다. 복합 셸 명령 일부는 권한에 막혀 다른 방식으로 진행했습니다.

## 확인하지 않은 항목

- GitHub 주소를 통한 marketplace 설치
- 대화형 세션의 권한 요청과 `AskUserQuestion` 승인 흐름
- 여러 번의 대화에 걸친 재검토 횟수 제한, Opus 작업당 1회 기억
- `project-insight`의 `record`, `recover`, `why`, `history`, `metrics`
- Python 3.9, 3.10, macOS, Linux, Git for Windows가 없는 환경
