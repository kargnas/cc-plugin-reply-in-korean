#!/usr/bin/env -S uv run --quiet --no-project --script
# /// script
# requires-python = ">=3.9"
# ///
"""Claude Code hook that keeps user-facing replies in Korean.

    reply-in-korean.py remind  UserPromptSubmit, PostToolBatch, SessionStart(compact):
                               add the reply-language rule as context.
    reply-in-korean.py stop    Stop: when the final message is mostly English,
                               block once and ask for a Korean restatement.

Sessions that no person reads are skipped: Agent SDK and `claude -p` runs
(entrypoint `sdk-*`) and sessions started from inside another Claude Code
process, such as a `claude -p` consult or a script an agent runs.
"""

import json
import os
import re
import subprocess
import sys
import tempfile

RULE = (
    "사용자가 읽는 모든 텍스트(도구 호출 사이의 짧은 진행 안내, 질문, 최종 요약 포함)는 "
    "별도 언어 요청이 없는 한 반드시 한국어로 작성합니다. "
    "영어는 사용자가 아닌 대상이 읽는 것(코드, 식별자, 서브에이전트 브리프)과 원문 인용에만 씁니다."
)
NEXT_TEXT = "다음으로 사용자에게 보이는 텍스트(진행 안내와 최종 답변)는 별도 언어 요청이 없는 한 한국어로 작성합니다."
RESTATE = (
    "방금 응답에서 사용자에게 보이는 글이 대부분 영어입니다. "
    "사용자가 이번 요청에서 다른 언어로 답하라고 했다면, 방금 응답을 설명 없이 그대로 다시 보내세요. "
    "그렇지 않다면 새 도구 작업 없이 같은 내용을 자연스러운 한국어로 다시 써서 전달하세요. "
    "코드, 식별자, 경로, 원문 인용은 그대로 둡니다."
)

MIN_LETTERS = 40
MAX_HANGUL_SHARE = 0.30

NON_PROSE = [
    re.compile(r"^[ \t]{0,3}(?P<f>`{3,}|~{3,}).*?(?:^[ \t]{0,3}(?P=f)[`~]*[ \t]*$|\Z)", re.S | re.M),
    re.compile(r"`[^`\n]*`"),
    re.compile(r"\]\([^)]*\)"),
    re.compile(r"\b[a-z][a-z0-9+.-]*://\S+", re.I),
    re.compile(r"<[^>\n]{1,200}>"),
    re.compile(r"^\s*>.*$", re.M),
    re.compile(r"(?:~|\.{1,2})?/[\w.@%+~-]+(?:/[\w.@%+~-]+)*|\b[\w.-]+\.[a-z0-9]{1,5}\b", re.I),
]


def mostly_english(text):
    for pattern in NON_PROSE:
        text = pattern.sub(" ", text)
    hangul = sum("가" <= ch <= "힣" for ch in text)
    latin = sum(ch.isascii() and ch.isalpha() for ch in text)
    return hangul + latin >= MIN_LETTERS and hangul / (hangul + latin) < MAX_HANGUL_SHARE


def parent_and_command(pid):
    out = subprocess.run(["/bin/ps", "-o", "ppid=,comm=", "-p", str(pid)],
                         capture_output=True, text=True).stdout.split(None, 1)
    return (int(out[0]), out[1].strip()) if len(out) == 2 and out[0].isdigit() else (0, "")


def started_inside_claude(claude_pid):
    pid, _ = parent_and_command(claude_pid)
    while pid > 1:
        pid, command = parent_and_command(pid)
        if "/claude/versions/" in command or os.path.basename(command) == "claude":
            return True
    return False


def nobody_reads(event):
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk-"):
        return True
    claude_pid = os.environ.get("CLAUDE_PID", "")
    if not claude_pid.isdigit():
        return False
    cache = os.path.join(tempfile.gettempdir(), "claude-reply-language",
                         f"{event.get('session_id', '')}-{claude_pid}")
    try:
        with open(cache) as fh:
            return fh.read() == "nested"
    except FileNotFoundError:
        pass
    nested = started_inside_claude(int(claude_pid))
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    with open(cache, "w") as fh:
        fh.write("nested" if nested else "top")
    return nested


CONTEXT = {"UserPromptSubmit": RULE, "SessionStart": RULE, "PostToolBatch": NEXT_TEXT}


def remind(event):
    name = event["hook_event_name"]
    return {"hookSpecificOutput": {"hookEventName": name, "additionalContext": CONTEXT[name]}}


def stop(event):
    if event.get("stop_hook_active") or not mostly_english(event.get("last_assistant_message") or ""):
        return None
    return {"decision": "block", "reason": RESTATE}


def main():
    handler = {"remind": remind, "stop": stop}[sys.argv[1]]
    event = json.load(sys.stdin)
    if nobody_reads(event):
        return
    result = handler(event)
    if result:
        json.dump(result, sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    main()
