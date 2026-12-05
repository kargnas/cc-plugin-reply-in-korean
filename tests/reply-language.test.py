#!/usr/bin/env -S uv run --quiet --no-project --script
# /// script
# requires-python = ">=3.9"
# ///
"""Self-check for reply-language.py.

    uv run --script tests/reply-language.test.py [hook path]

The hook path defaults to hooks/reply-language.py in this repository. The settings
files live in temporary directories, so your own settings are not read.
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
          else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "reply-language.py"))
TOP_PID = os.environ.get("CLAUDE_PID") or str(os.getppid())
CONFIG_DIR = tempfile.mkdtemp()
PROJECT_DIR = tempfile.mkdtemp()
USER = os.path.join(CONFIG_DIR, "settings.json")
PROJECT = os.path.join(PROJECT_DIR, ".claude", "settings.json")
LOCAL = os.path.join(PROJECT_DIR, ".claude", "settings.local.json")


def set_language(language, path=USER):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        json.dump({} if language is None else {"language": language}, fh, ensure_ascii=False)


def run(mode, event, pid=TOP_PID, entrypoint="t3-code", raw=None):
    stdin = raw if raw is not None else json.dumps({"session_id": str(uuid.uuid4()), **event}, ensure_ascii=False)
    env = {**os.environ, "CLAUDE_PID": str(pid), "CLAUDE_CODE_ENTRYPOINT": entrypoint,
           "CLAUDE_CONFIG_DIR": CONFIG_DIR, "CLAUDE_PROJECT_DIR": PROJECT_DIR}
    p = subprocess.run([sys.executable, SCRIPT, mode], input=stdin, text=True, capture_output=True, env=env)
    return p.returncode, p.stdout


def check(name, mode, event, expect, **kwargs):
    rc, out = run(mode, event, **kwargs)
    assert rc == 0 and (expect in out if expect else out == ""), (name, rc, out)
    print("ok  ", name)


def stop_event(message, active=False):
    return {"hook_event_name": "Stop", "stop_hook_active": active, "last_assistant_message": message}


PROMPT = {"hook_event_name": "UserPromptSubmit", "prompt": "테스트 고쳐줘"}
BLOCK = '"decision": "block"'
ENGLISH = "All 500 tests passed in each of the 3 runs. Next I will rebuild the Dev app and push the branch."
TERSE_ENGLISH = "- Fixed login bug in auth module\n- Added regression tests for session refresh\n- Updated README install section"
KOREAN_WITH_TERMS = ("`fix/recovery-test-wait` 브랜치와 PR #7을 확인했습니다. CI test job은 green이고 "
                     "Lighthouse score는 98입니다. 변경 파일은 없습니다.")
JAPANESE = ("本日のデプロイで、サーバーとデータベースのマイグレーションがすべて完了しました。テストは20回実行して"
            "すべて合格し、エラーの記録もありません。明日の朝、ユーザー画面をもう一度確認したうえで、正式にお知らせいたします。")
RUSSIAN = "Все 500 тестов прошли в каждом из 3 запусков. Дальше я пересоберу приложение Dev и отправлю ветку на сервер."
SPANISH = ("Las 500 pruebas pasaron en cada una de las 3 ejecuciones. Ahora voy a reconstruir la aplicación Dev "
           "y subir la rama con los cambios.")
GERMAN = ("Alle 500 Tests sind in jedem der 3 Läufe bestanden. Als Nächstes baue ich die Dev-App neu und pushe "
          "den Branch, sobald alles bereit ist.")
VIETNAMESE = ("Tất cả 500 bài kiểm tra đều đạt trong cả 3 lần chạy. Tiếp theo tôi sẽ build lại ứng dụng Dev "
              "và đẩy nhánh lên máy chủ.")
CODE_ONLY = "```json\n{\"title\": \"Fix login bug\", \"labels\": [\"bug\", \"auth\"], \"assignee\": \"kargnas\"}\n```\n완료."

set_language("Fluent Korean")
check("prompt gets the rule", "remind", PROMPT, "in Fluent Korean unless")
check("tool batch gets the short line", "remind", {"hook_event_name": "PostToolBatch"}, "next user-facing text")
check("compaction gets the rule", "remind", {"hook_event_name": "SessionStart", "source": "compact"},
      "in Fluent Korean unless")
check("English final is blocked", "stop", stop_event(ENGLISH), "in natural Fluent Korean")
check("English list without function words is blocked", "stop", stop_event(TERSE_ENGLISH), BLOCK)
check("Korean with English terms passes", "stop", stop_event(KOREAN_WITH_TERMS), "")
check("fenced code is not counted", "stop", stop_event(CODE_ONLY), "")
check("Japanese answer passes", "stop", stop_event(JAPANESE), "")
check("second stop never loops", "stop", stop_event(ENGLISH, active=True), "")

for language, native, english in [("ko-KR", KOREAN_WITH_TERMS, TERSE_ENGLISH), ("日本語", JAPANESE, TERSE_ENGLISH),
                                  ("Русский", RUSSIAN, TERSE_ENGLISH), ("spanish", SPANISH, ENGLISH),
                                  ("Deutsch", GERMAN, ENGLISH), ("Tiếng Việt", VIETNAMESE, ENGLISH)]:
    set_language(language)
    check(f"{language}: English final is blocked", "stop", stop_event(english), BLOCK)
    check(f"{language}: answer in {language} passes", "stop", stop_event(native), "")

for language in ["English", "en-GB", None]:
    set_language(language)
    check(f"language {language}: no rule", "remind", PROMPT, "")
    check(f"language {language}: English final passes", "stop", stop_event(ENGLISH), "")

set_language("Korean")
set_language("Japanese", PROJECT)
set_language("Spanish", LOCAL)
check("local settings win", "remind", PROMPT, "in Spanish unless")
set_language(None, LOCAL)
check("project settings win over user settings", "remind", PROMPT, "in Japanese unless")
os.remove(PROJECT)
check("user settings apply when the project sets nothing", "remind", PROMPT, "in Korean unless")

set_language("Fluent Korean")
check("claude -p and Agent SDK runs are skipped", "stop", stop_event(ENGLISH), "", entrypoint="sdk-cli")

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
                   env={**os.environ, "CLAUDE_PID": TOP_PID, "CLAUDE_CONFIG_DIR": CONFIG_DIR,
                        "CLAUDE_PROJECT_DIR": PROJECT_DIR})
    print(f"time {label}: {(time.perf_counter() - t0) * 1000:.0f} ms")

shutil.rmtree(CONFIG_DIR)
shutil.rmtree(PROJECT_DIR)
