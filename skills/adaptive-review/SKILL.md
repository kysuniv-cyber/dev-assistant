---
name: adaptive-review
description: code-reviewer 에이전트로 코드 검토를 진행하는 절차(diff 전달, 모델 선택, 승인, 재검토 횟수). 사용자가 adaptive review, code-reviewer 또는 팀 리뷰를 요청하거나, AI Development Team 작업에서 리뷰 단계일 때 사용한다. 내장 /code-review 요청에는 쓰지 않는다.
argument-hint: "[quick|standard|deep] [대상] [haiku|sonnet|opus]"
---

# Adaptive Review

인자: `$ARGUMENTS`. 리뷰는 `dev-assistant:code-reviewer` 에이전트가 하고, 너는 입력 준비, 모델 선택, 결과 전달을 맡는다. 같은 코드를 직접 다시 분석하지 않는다.

## 1. 입력 준비
- 모드: 사용자가 말한 것. 없으면 Standard. 승인 없이 범위를 넓히지 않는다.
- 변경 검토면 diff를 만들 때 비밀 파일을 반드시 제외한다(에이전트의 Hook은 네가 넘기는 내용을 막지 못한다). 스테이징 여부 등 대상에 맞게 `git diff` 인자를 조정하되 뒤의 제외 목록은 유지한다.

```bash
git diff HEAD -- . ':(exclude,icase,glob)**/.env' ':(exclude,icase,glob)**/.env.*' \
  ':(exclude,icase,glob)**/.credentials.json' ':(exclude,icase,glob)**/credentials*.json' \
  ':(exclude,icase,glob)**/.claude.json' ':(exclude,icase,glob)**/*.pem' ':(exclude,icase,glob)**/*.key' \
  ':(exclude,icase,glob)**/*.p12' ':(exclude,icase,glob)**/*.pfx' ':(exclude,icase,glob)**/id_rsa*' \
  ':(exclude,icase,glob)**/id_ed25519*' ':(exclude,icase,glob)**/.npmrc' ':(exclude,icase,glob)**/.netrc' \
  ':(exclude,icase,glob)**/.pypirc'
```

- `git diff`에 안 나오는 새 파일과 Git이 없는 폴더는 대상 파일 경로를 넘긴다. 비밀 파일은 넘기지 않는다.
- diff에 하드코딩된 비밀값이 보이면 값을 `***`로 바꿔 넘긴다.

## 2. 모델 선택
모드와 모델은 따로 정한다. 사용자가 모델을 지정하면 그것을 쓴다.
- `haiku`: 파일 1개, 변경이 대략 50줄 이하이고 인증, 권한, 데이터 삭제, 외부 입력 처리와 무관
- `sonnet`: 그 밖의 모든 경우

## 3. 호출
`Agent(subagent_type="dev-assistant:code-reviewer", model=<선택>)`로 호출한다. `model`은 항상 명시한다. 프롬프트에 담을 것: 요구사항, 모드, 범위, diff 또는 파일 경로, 출력 형식 `JSON`, 재검토면 이전 findings와 회차.

## 4. 상위 모델 전환
결과의 `escalation`과 `findings`를 보고 정한다. 상위 모델에는 해당 문제와 관련 파일만 넘기되, 이전 결과에서 이미 쓴 `id` 전체와 "새 항목은 그다음 번호부터"를 함께 적는다. 넘기지 않은 문제의 `id`는 그대로 유지한다.

| 조건 | 동작 |
|---|---|
| `haiku` 결과에 High 이상, High 이상의 confidence low, `BLOCKED`(판단 곤란), 또는 `escalation.target`이 `sonnet` | 묻지 않고 `sonnet`으로 1회 다시 검토 |
| 보안 또는 데이터 손실의 Critical(의심 포함) | 묻지 않고 `opus` 호출. 검토 작업당 1회 |
| 그 밖에 더 깊은 분석이 필요 | `AskUserQuestion`으로 승인받은 뒤 `opus`. 물을 수 없으면 호출하지 않고 승인 요청을 보고에 적는다 |

`BLOCKED`의 원인이 입력 부족이면 모델을 바꾸지 말고 입력을 보충한다. Opus 사용 여부는 검토 작업(재검토 포함) 동안 기억한다.

## 5. 결과 전달
- 사용자에게는 리뷰어의 JSON을 바탕으로 한 한국어 Markdown을 보인다. `id`, 심각도, 상태, 위치를 바꾸거나 새로 만들지 않는다.
- 인계나 JSON을 요청받으면 JSON을 그대로 함께 낸다.
- 모델을 여러 번 호출했으면 호출한 모델과 이유를 한 줄로 적고, 상위 모델 판정을 최종으로 하되 `id`는 유지한다.
- 리뷰는 정적 검토다. 테스트를 실행했다면 그 결과는 리뷰와 따로 적는다.

## 6. 수정과 재검토
- 사용자의 요청 없이 코드를 고치지 않는다.
- 재검토는 이전 findings와 회차를 넘긴다. 같은 문제의 재검토는 2회까지다. 그 뒤에도 미해결이면 호출하지 말고 사용자(리더)에게 판단을 요청한다.
