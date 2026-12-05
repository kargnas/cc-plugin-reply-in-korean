#!/usr/bin/env -S uv run --quiet --no-project --script
# /// script
# requires-python = ">=3.9"
# ///
"""Claude Code hook that keeps user-facing replies in the `language` setting.

    reply-language.py remind  UserPromptSubmit, PostToolBatch, SessionStart(compact):
                              add the reply-language rule as context.
    reply-language.py stop    Stop: when the final message is not in that language,
                              block once and ask for a restatement.

It does nothing when `language` is unset or English, and in sessions that no
person reads: Agent SDK and `claude -p` runs (entrypoint `sdk-*`) and sessions
started from inside another Claude Code process, such as a `claude -p` consult
or a script an agent runs.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata

RULE = (
    "Write all user-facing text in {language} unless the user asks for another language, "
    "including short progress notes between tool calls, questions, and the final summary. "
    "Use English only for text the user does not read (code, identifiers, subagent briefs) and for verbatim quotes."
)
NEXT_TEXT = ("Write the next user-facing text (progress notes and the final answer) in {language} "
             "unless the user asks for another language.")
RESTATE = (
    "Most of the user-facing text in your last response is not in {language}. "
    "If the user asked for another language in this request, send your last response again unchanged, "
    "without explanation. Otherwise, without new tool calls, restate the same content in natural {language}. "
    "Keep code, identifiers, paths, and verbatim quotes as they are."
)

ENGLISH = {"english", "en"}
NON_LATIN = {
    "korean", "ko", "japanese", "ja", "chinese", "mandarin", "cantonese", "zh", "yue",
    "russian", "ru", "ukrainian", "uk", "bulgarian", "bg", "greek", "el", "hebrew", "he",
    "arabic", "ar", "persian", "farsi", "fa", "urdu", "ur", "hindi", "hi", "bengali", "bn", "thai", "th",
}
ENGLISH_WORDS = frozenset(
    "the and that this with from has been were which what there their they them these those your you "
    "it its into about not would should could does did when where than then because if here now who "
    "how why our each only some any very other both while until without through after before being "
    "must already".split()
)

MIN_LETTERS = 40
MAX_NATIVE_SHARE = 0.30
MIN_ENGLISH_SHARE = 0.10

NON_PROSE = [
    re.compile(r"^[ \t]{0,3}(?P<f>`{3,}|~{3,}).*?(?:^[ \t]{0,3}(?P=f)[`~]*[ \t]*$|\Z)", re.S | re.M),
    re.compile(r"`[^`\n]*`"),
    re.compile(r"\]\([^)]*\)"),
    re.compile(r"\b[a-z][a-z0-9+.-]*://\S+", re.I),
    re.compile(r"<[^>\n]{1,200}>"),
    re.compile(r"^\s*>.*$", re.M),
    re.compile(r"(?:~|\.{1,2})?/[\w.@%+~-]+(?:/[\w.@%+~-]+)*|\b[\w.-]+\.[a-z0-9]{1,5}\b", re.I),
]


def configured_language():
    # Claude Code does not pass the `language` setting to hooks, so read the
    # settings files that can set it, highest precedence first. A language set
    # only through --settings or managed settings is not visible here.
    project = os.environ["CLAUDE_PROJECT_DIR"]
    user = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    for path in (os.path.join(project, ".claude", "settings.local.json"),
                 os.path.join(project, ".claude", "settings.json"),
                 os.path.join(user, "settings.json")):
        try:
            with open(path) as fh:
                language = json.load(fh).get("language")
        except FileNotFoundError:
            continue
        if language:
            return language
    return None


def name_words(language):
    return set(re.findall(r"[a-z]+", language.lower()))


def is_latin(ch):
    return "LATIN" in unicodedata.name(ch, "")


def written_in_latin(language):
    return not (name_words(language) & NON_LATIN
                or any(ch.isalpha() and not is_latin(ch) for ch in language))


def in_wrong_language(text, language):
    for pattern in NON_PROSE:
        text = pattern.sub(" ", text)
    words = re.findall(r"[^\W\d_]+", text)
    letters = sum(map(len, words))
    if letters < MIN_LETTERS:
        return False
    if written_in_latin(language):
        return sum(w.lower() in ENGLISH_WORDS for w in words) / len(words) >= MIN_ENGLISH_SHARE
    latin = sum(is_latin(ch) for w in words for ch in w)
    return 1 - latin / letters < MAX_NATIVE_SHARE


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


def remind(event, language):
    name = event["hook_event_name"]
    return {"hookSpecificOutput": {"hookEventName": name,
                                   "additionalContext": CONTEXT[name].format(language=language)}}


def stop(event, language):
    if event.get("stop_hook_active") or not in_wrong_language(event.get("last_assistant_message") or "", language):
        return None
    return {"decision": "block", "reason": RESTATE.format(language=language)}


def main():
    handler = {"remind": remind, "stop": stop}[sys.argv[1]]
    event = json.load(sys.stdin)
    language = configured_language()
    if not language or name_words(language) & ENGLISH or nobody_reads(event):
        return
    result = handler(event, language)
    if result:
        json.dump(result, sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    main()
