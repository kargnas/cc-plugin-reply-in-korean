# reply-in-korean

한국어로 대화하는데 Claude Code가 영어로 답하는 문제를 막는 Claude Code 플러그인입니다.

Opus 5.5는 영어 도구 출력이나 영어 작업 알림을 읽은 직후에 진행 안내와 최종 답변을 영어로 쓰는 일이 잦습니다. CLAUDE.md에 응답 언어 규칙을 적어 두어도 대화가 길어지면 잘 지켜지지 않습니다([anthropics/claude-code#96326](https://github.com/anthropics/claude-code/issues/96326)). 이 플러그인은 응답 언어 규칙을 계속 다시 넣고, 최종 답이 대부분 영어면 한 번 막아서 한국어로 다시 쓰게 합니다.

## 설치

Claude Code 터미널 세션의 프롬프트에서 실행합니다.

```
/plugin install reply-in-korean --marketplace kargnas/cc-plugin-reply-in-korean
```

마켓플레이스를 추가할지 물으면 `y`를 누르고, 설치 범위는 user를 고릅니다.

셸에서는 다음 명령을 씁니다.

```
claude plugin install reply-in-korean --marketplace kargnas/cc-plugin-reply-in-korean
```

`--marketplace` 옵션이 없는 버전에서는 두 단계로 설치합니다.

```
/plugin marketplace add kargnas/cc-plugin-reply-in-korean
/plugin install reply-in-korean@cc-plugin-reply-in-korean
```

데스크톱 앱에서는 프롬프트 입력칸 옆의 + 버튼을 누르고 Plugins, Add marketplace 순서로 들어가 `kargnas/cc-plugin-reply-in-korean`을 넣은 뒤 Add plugin을 누릅니다.

저장소가 비공개이면, 이 저장소를 읽을 수 있는 GitHub 계정의 git 자격 증명이 있는 컴퓨터에서만 설치됩니다. SSH 키를 쓰거나, `gh auth login` 뒤에 `gh auth setup-git`을 실행해 두면 됩니다.

설치할 때 이미 실행 중이던 세션은 플러그인을 바로 불러오지 않습니다. 그런 세션에서는 `/reload-plugins`를 실행하거나 세션을 다시 시작하면 훅이 켜집니다.

## 업데이트

```
claude plugin update reply-in-korean@cc-plugin-reply-in-korean
```

`plugin.json`에 `version`이 없어서, 설치본은 커밋 SHA를 버전으로 씁니다. 그래서 이 저장소에 새 커밋이 올라오면 위 명령으로 그 커밋을 받습니다. 새 내용은 세션을 다시 시작한 뒤에 적용됩니다.

## 요구 사항

- PATH에서 찾을 수 있는 [uv](https://docs.astral.sh/uv/). 훅은 `uv run`으로 표준 라이브러리만 쓰는 Python 스크립트를 실행합니다.
- Claude Code 2.1.335에서 시험했습니다. 다른 버전은 시험하지 않았습니다.

## 하는 일

| 시점 | 훅 이벤트 | 하는 일 |
|---|---|---|
| 프롬프트가 들어올 때 | `UserPromptSubmit` | 응답 언어 규칙 한 문단을 맥락에 넣습니다. |
| 도구 호출 묶음이 끝날 때 | `PostToolBatch` | 다음 글을 한국어로 쓰라는 한 줄을 넣습니다. |
| 대화를 압축한 뒤 | `SessionStart` (`compact`) | 규칙 한 문단을 다시 넣습니다. |
| 답을 끝낼 때 | `Stop` | 최종 답이 대부분 영어면 한 번 막고, 같은 내용을 한국어로 다시 쓰게 합니다. |

- 영어인지 판정할 때 코드 블록, 인라인 코드, URL, 경로, 인용은 세지 않습니다. 판정 기준은 `hooks/reply-in-korean.py`의 `MIN_LETTERS`와 `MAX_HANGUL_SHARE`입니다.
- 판정은 한글과 영문자만 셉니다. 그래서 일본어나 중국어 답은 막지 않습니다.
- 사용자가 영어로 답하라고 했으면, 한 번 막힌 뒤 같은 영어 답을 설명 없이 다시 보냅니다.
- 사람이 읽지 않는 세션에서는 아무것도 하지 않습니다. `claude -p` 실행, Agent SDK 실행, 다른 Claude Code 프로세스 안에서 띄운 세션이 여기에 해당합니다.

## 실험 결과

영어 드리프트가 있던 실제 세션을 Opus 5.5와 Claude Code 2.1.335로 재생했습니다. 재생한 장면에서는 영어 작업 알림이 도구 호출 세 번을 요청하고, 호출마다 사용자에게 한 문장씩 알리라고 합니다.

| 조건 | 실행 횟수 | 진행 안내 중 영어 | 영어 최종 초안 | 사용자가 받은 최종 답 중 영어 |
|---|---|---|---|---|
| `Stop` 훅만 | 15 | 32개 중 9개 | 15회 중 13회 | 0회 |
| 네 훅 모두 | 20 | 50개 중 2개 | 20회 중 0회 | 0회 |

- "영어 최종 초안"은 `Stop` 훅이 검사하기 직전의 마지막 답입니다.
- 모든 조건에서 `language` 설정은 "Fluent Korean"이었고, CLAUDE.md에는 한국어 작성 지침이 들어 있었습니다. 이런 설정이 없는 환경은 시험하지 않았습니다.

## 한계

- `Stop` 훅이 막아도 영어 초안이 먼저 화면에 보이고, 그 뒤에 한국어 답이 옵니다.
- 영어로 답하라고 하면 같은 영어 답을 두 번 보게 됩니다.
- 진행 안내가 가끔 영어로 나옵니다.
- 다른 Claude Code 프로세스 안에서 띄운 세션은 실행 파일 경로(`/claude/versions/`)나 이름(`claude`)으로 알아봅니다. Claude Code의 설치 경로가 바뀌면 이 판단이 틀릴 수 있습니다.

## 테스트

```
uv run --script hooks/reply-in-korean.test.py
```

## 라이선스

[GPL-3.0](LICENSE)
