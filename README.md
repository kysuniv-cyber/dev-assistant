# dev-assistant

코드 이해, 코드 품질 검토, 위험 작업 보호를 지원하는 Claude Code 플러그인입니다. 버전 0.1.0.

## 주요 기능

| 구성 | 이름 | 역할 |
|---|---|---|
| Skill | `/dev-assistant:project-insight` | 코드, 문서, Git 이력에서 설계 결정의 이유와 결과를 분석해 기술 회고 보고서 작성 |
| Skill | `/dev-assistant:adaptive-review` | diff 전달, 모델 선택, 재검토 횟수를 관리하는 코드 리뷰 절차 |
| Agent | `dev-assistant:code-reviewer` | 읽기 전용 리뷰어 (`Read`, `Grep`, `Glob`) |
| Hook | safety guard | 위험 명령, 비밀 파일 접근, 프로젝트 밖 수정을 차단하거나 확인 요청 |
| Hook | secret guard | 리뷰어의 `Read`, `Grep`이 비밀 파일에 닿지 못하게 차단 |

MCP 서버와 MCP 설정은 포함하지 않습니다. 반복 작업 자동화 전용 Skill은 아직 없습니다.

## 요구 사항

| 항목 | 내용 |
|---|---|
| Claude Code | 2.1.352에서 확인 |
| 운영체제 | Windows 10에서 확인. macOS, Linux는 미검증 |
| Python | 3.9 이상. 3.11.18과 3.14.6에서 확인, 3.9와 3.10은 미검증. 표준 라이브러리만 사용하며 `pip install`은 필요 없음 |
| Git for Windows | Hook 명령이 `sh`를 사용하고, 리뷰 Skill이 `git diff`를 사용 |

Python은 `python3`, `python`, `py` 순서로 찾고 실제로 실행되는 것을 씁니다. Microsoft Store 연결용 `python3`처럼 실행되지 않는 항목은 건너뜁니다. 설치 전에 Git Bash에서 확인하세요.

```bash
python --version
```

Python을 찾지 못하면 safety guard는 **대상 도구 호출(명령 실행, 파일 읽기와 쓰기)을 모두 차단**합니다. 이 경우 Python을 설치하거나 플러그인을 끄세요.

## 설치

내려받은 폴더로 바로 실행합니다.

```bash
claude --plugin-dir ./dev-assistant
```

GitHub에 올린 뒤에는 Claude Code 안에서 설치합니다.

```text
/plugin marketplace add <GitHub-계정>/dev-assistant
/plugin install dev-assistant@dev-assistant
```

설치 후 Claude Code를 다시 시작하세요.

## 중복 실행 방지

같은 기능을 이미 쓰고 있다면 설치 후 한쪽만 켜세요.

| 겹치는 구성 | 증상 | 해결 |
|---|---|---|
| `project-insight` 플러그인 | 같은 Skill이 두 이름으로 보임 | `claude plugin disable project-insight@project-insight` |
| `adaptive-review` 플러그인 | 리뷰 Skill과 리뷰어가 두 개씩 보임. secret guard는 각자 자기 리뷰어만 막으므로 판정은 겹치지 않음 | `claude plugin disable adaptive-review@adaptive-review` |
| `settings.json`이나 `settings.local.json`에 직접 등록한 safety-guard | 호출마다 두 번 검사하고 로그도 두 번 남음 | 직접 등록한 `PreToolUse` 항목을 지우거나, 그 프로젝트에서 이 플러그인을 끔 |
| 전역 `code-reviewer` 에이전트, `team-review` 스킬 | 이름이 달라 충돌하지 않지만 자연어 요청 시 어느 쪽이 선택될지 정해지지 않음 | `/dev-assistant:adaptive-review`로 호출 |

특정 프로젝트에서만 끄려면 그 폴더에서 `--scope local`을 붙입니다. 예:

```bash
claude plugin disable project-insight@project-insight --scope local
```

## 사용법

```text
/dev-assistant:project-insight why 캐시 전략
/dev-assistant:project-insight report
/dev-assistant:adaptive-review quick src/utils.py
/dev-assistant:adaptive-review standard 로그인 처리 변경. 요구사항: 5회 실패 시 잠금
```

`project-insight`는 처음 실행할 때 플러그인 폴더의 `ANALYSIS.md`, `TEMPLATE.md` 읽기 권한을 요청할 수 있습니다. 허용하지 않으면 표준 양식 없이 보고서가 만들어집니다. 비대화형(`claude -p`)에서는 `--add-dir <플러그인>/skills/project-insight`를 지정하세요.

리뷰 모드는 `quick`(변경 주변), `standard`(기본, 직접 관련 모듈), `deep`(프로젝트 전체)입니다. 리뷰어는 코드를 수정하거나 실행하지 않습니다.

## Hook 동작

### safety guard (모든 세션의 도구 호출)

| 대상 | 결과 |
|---|---|
| 드라이브 루트·홈 삭제, `.git` 삭제, 디스크 포맷 | 차단 |
| `.env`, `*.pem`, `id_rsa*`, `.credentials.json` 읽기 (공개 인증서 `.pem`도 포함) | 차단 |
| 재귀 삭제, 강제 push, `reset --hard`, `clean -f` | 확인 요청 |
| 프로젝트 밖 파일, `.git`, Claude 설정 파일 수정 | 확인 요청 |

- 차단·확인 기록은 `~/.claude/logs/safety-guard/`에 남습니다. 비밀값 형태는 가려서 저장하지만 모든 형태를 보장하지는 않습니다.
- 프로젝트에 `.claude/safety-guard.json`을 두면 `secret_patterns`, `protected_patterns`, `deny_command_patterns`, `ask_command_patterns`를 추가할 수 있습니다. 규칙을 완화할 수는 없습니다.
- 명령 문자열을 분석하는 방식이라 우회가 가능합니다. 샌드박스를 대신하지 않습니다.

### secret guard (리뷰어만)

`.env`, 키, 인증 정보 파일 접근을 차단합니다. 폴더 단위 `Grep`은 소스 확장자 `glob`(예: `*.py`)이 필요합니다.

## 구조

```text
.claude-plugin/   plugin.json, marketplace.json
agents/           code-reviewer.md
skills/           adaptive-review/, project-insight/
hooks/            hooks.json
scripts/          run-hook.sh, guard.py, rules.py, common.py, rules.json, secret_guard.py
tests/            단위 테스트, RESULTS.md
```

## 검증 상태

| 확인함 | 확인하지 않음 |
|---|---|
| 단위 테스트, Hook 차단 | macOS, Linux, Git for Windows가 없는 환경 |
| 로컬 폴더 marketplace 설치, 비활성화, 제거 | GitHub 주소로 설치 |
| 리뷰 시나리오 35건: 모델 전환, 승인 없는 Opus 금지, 2회 재검토 뒤 중단 | 실제 대화를 이어 가며 재검토 횟수를 세는 동작, 승인 창에서 승인하는 흐름 |
| `project-insight report` (작은 예제) | `record`, `recover`, `why`, `history`, `metrics`, 큰 저장소 |

재검토 횟수와 Opus 호출 횟수 제한은 Skill 지시문이며 코드로 강제하지 않습니다. 자세한 내용은 [tests/RESULTS.md](tests/RESULTS.md)를 보세요.

## 테스트

```bash
python -m unittest discover -s tests   # 모델 호출 없음
claude plugin validate .
python tests/run_cases.py              # 실제 모델 35건 호출, 사용량 발생
python tests/check_json.py
python tests/digest.py tests/results/*.jsonl
```

시나리오 결과는 `tests/results/`(Git 제외)에 저장됩니다. `REVIEW_RESULTS` 환경 변수로 위치를 바꿀 수 있습니다. 실행 로그에는 로컬 경로가 들어가므로 공유하지 마세요.

## 출처와 라이선스

- `skills/project-insight/`: [kysuniv-cyber/project-insight](https://github.com/kysuniv-cyber/project-insight) 0.3.0, MIT (해당 폴더의 `LICENSE`)
- 리뷰어, 리뷰 Skill, secret guard: adaptive-review 0.1.0에서 복사 후 플러그인 이름 변경
- safety guard: 개인 전역 Hook에서 복사 (코드 변경 없음)

이 저장소는 [MIT License](LICENSE)를 따릅니다. Copyright (c) 2026 Yiseon

`skills/project-insight/LICENSE`의 원래 라이선스와 저작권 표기는 그대로 유지합니다.
