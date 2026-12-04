#!/usr/bin/env -S uv run --quiet --no-project --script
# /// script
# requires-python = ">=3.9"
# ///
"""Self-check for reply-in-korean.py.

    uv run --script hooks/reply-in-korean.test.py [hook path]

The hook path defaults to the reply-in-korean.py next to this file.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

SCRIPT = (os.path.expanduser(sys.argv[1]) if len(sys.argv) > 1
          else os.path.join(os.path.dirname(os.path.abspath(__file__)), "reply-in-korean.py"))
TOP_PID = os.environ.get("CLAUDE_PID") or str(os.getppid())
RULE_MARK = "사용자가 읽는 모든 텍스트"
NEXT_MARK = "다음으로 사용자에게 보이는 텍스트"


def run(mode, event, pid=TOP_PID, entrypoint="t3-code", raw=None):
    stdin = raw if raw is not None else json.dumps({"session_id": str(uuid.uuid4()), **event}, ensure_ascii=False)
    env = {**os.environ, "CLAUDE_PID": str(pid), "CLAUDE_CODE_ENTRYPOINT": entrypoint}
    p = subprocess.run([sys.executable, SCRIPT, mode], input=stdin, text=True, capture_output=True, env=env)
    return p.returncode, p.stdout


ENGLISH = "All 500 tests passed in each of the 3 runs. Next I will rebuild the Dev app and push the branch."
KOREAN_WITH_TERMS = ("`fix/recovery-test-wait` 브랜치와 PR #7을 확인했습니다. CI test job은 green이고 "
                     "Lighthouse score는 98입니다. 변경 파일은 없습니다.")
JAPANESE = ("本日のデプロイで、サーバーとデータベースのマイグレーションがすべて完了しました。テストは20回実行して"
            "すべて合格し、エラーの記録もありません。明日の朝、ユーザー画面をもう一度確認したうえで、正式にお知らせいたします。")
CODE_ONLY = "```json\n{\"title\": \"Fix login bug\", \"labels\": [\"bug\", \"auth\"], \"assignee\": \"kargnas\"}\n```\n완료."


def stop_event(message, active=False):
    return {"hook_event_name": "Stop", "stop_hook_active": active, "last_assistant_message": message}


cases = [
    ("prompt gets the rule", "remind", {"hook_event_name": "UserPromptSubmit", "prompt": "테스트 고쳐줘"}, RULE_MARK),
    ("tool batch gets the short line", "remind", {"hook_event_name": "PostToolBatch"}, NEXT_MARK),
    ("compaction gets the rule", "remind", {"hook_event_name": "SessionStart", "source": "compact"}, RULE_MARK),
    ("English final is blocked", "stop", stop_event(ENGLISH), '"decision": "block"'),
    ("Korean with English terms passes", "stop", stop_event(KOREAN_WITH_TERMS), ""),
    ("fenced code is not counted", "stop", stop_event(CODE_ONLY), ""),
    ("Japanese answer passes", "stop", stop_event(JAPANESE), ""),
    ("second stop never loops", "stop", stop_event(ENGLISH, active=True), ""),
]
for name, mode, event, expect in cases:
    rc, out = run(mode, event)
    assert rc == 0 and (expect in out if expect else out == ""), (name, rc, out)
    print("ok  ", name)

rc, out = run("stop", stop_event(ENGLISH), entrypoint="sdk-cli")
assert rc == 0 and out == "", ("sdk run skipped", rc, out)
print("ok   claude -p and Agent SDK runs are skipped")

fake_dir = tempfile.mkdtemp()
fake_claude = os.path.join(fake_dir, "claude")
os.symlink("/bin/bash", fake_claude)
outer = subprocess.Popen([fake_claude, "-c", "sleep 30; :"])
time.sleep(0.3)
inner_pid = subprocess.run(["pgrep", "-P", str(outer.pid)], capture_output=True, text=True).stdout.split()[0]
rc, out = run("stop", stop_event(ENGLISH), pid=inner_pid)
outer.kill()
shutil.rmtree(fake_dir)
assert rc == 0 and out == "", ("nested run skipped", rc, out)
print("ok   session started inside another Claude process is skipped")

for name, mode, event, raw in [("bad input", "stop", None, "not json"),
                               ("unknown mode", "ask", {"hook_event_name": "PreToolUse"}, None),
                               ("unknown event", "remind", {"hook_event_name": "PostCompact"}, None)]:
    rc, out = run(mode, event, raw=raw)
    assert rc not in (0, 2) and out == "", (name, rc, out)
    print(f"ok   {name} fails visibly without blocking, exit {rc}")

event = json.dumps({"session_id": "latency", "hook_event_name": "PostToolBatch"})
for label in ("first call (walks ancestry)", "cached call"):
    t0 = time.perf_counter()
    subprocess.run([sys.executable, SCRIPT, "remind"], input=event, text=True, capture_output=True,
                   env={**os.environ, "CLAUDE_PID": TOP_PID})
    print(f"time {label}: {(time.perf_counter() - t0) * 1000:.0f} ms")
