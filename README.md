# reply-language

A Claude Code plugin that keeps Claude's replies in the language from Claude Code's `language` setting.

Opus 5.5 often switches to English for progress notes and final answers right after it reads English tool output or an English task notification. The `language` setting and CLAUDE.md rules alone do not hold over a long session ([anthropics/claude-code#96326](https://github.com/anthropics/claude-code/issues/96326)). This plugin adds a short language rule at the points where the switch happens. When the final answer is still in the wrong language, it blocks once and asks Claude to restate it.

The plugin also ships writing-style presets as output styles. A preset sits in the system prompt, so it adds nothing to each turn.

## Install

Run this at the prompt of a Claude Code terminal session:

```
/plugin install reply-language --marketplace kargnas/cc-plugin-reply-language
```

Answer `y` when it asks to add the marketplace, and choose the user scope.

From a shell:

```
claude plugin install reply-language --marketplace kargnas/cc-plugin-reply-language
```

On versions without the `--marketplace` option, install in two steps:

```
/plugin marketplace add kargnas/cc-plugin-reply-language
/plugin install reply-language@cc-plugin-reply-language
```

In the desktop app, press the + button next to the prompt box, open Plugins, then Add marketplace, enter `kargnas/cc-plugin-reply-language`, and press Add plugin.

Sessions that were already running when you installed the plugin do not load it. Run `/reload-plugins` in those sessions or start a new one.

## Choose the language

The plugin follows Claude Code's `language` setting. Set it with `/config` (Language) or in a settings file:

```json
{ "language": "Korean" }
```

Any language name or ISO code works, for example `Fluent Korean`, `日本語`, `ja`, or `pt-BR`. The plugin does nothing when `language` is unset or names English.

Claude Code does not pass this setting to hooks, so the plugin reads it from these files and uses the first one that sets it:

1. `.claude/settings.local.json` in the project
2. `.claude/settings.json` in the project
3. `~/.claude/settings.json`, or `$CLAUDE_CONFIG_DIR/settings.json` when that variable is set

A `language` that is set only with `--settings` or in managed settings is not seen.

## Writing-style presets

| Preset | For | What it asks for |
|---|---|---|
| `reply-language:Fluent Korean` | Korean | Calm, plain Korean in full sentences, without translationese such as "~에 대한 분석을 진행하다", padded noun phrases, or em dashes. |

Select a preset with `/output-style`, or in a settings file:

```json
{ "outputStyle": "reply-language:Fluent Korean" }
```

A preset keeps Claude Code's default coding instructions (`keep-coding-instructions: true`). Only one output style is active at a time, so a preset replaces any other output style you use. A preset sets only the tone. The reply language still comes from `language`.

## Update

```
claude plugin update reply-language@cc-plugin-reply-language
```

`plugin.json` has no `version`, so the installed copy uses the commit SHA as its version, and this command fetches the newest commit. Start a new session to load it.

## Requirements

- [uv](https://docs.astral.sh/uv/) on PATH. The hooks run a standard-library Python script with `uv run`.
- Tested with Claude Code 2.1.335 only.

## What it does

| When | Hook event | Action |
|---|---|---|
| A prompt arrives | `UserPromptSubmit` | Adds a two-sentence language rule. |
| A batch of tool calls ends | `PostToolBatch` | Adds one line that asks for the next text in the language. |
| After compaction | `SessionStart` (`compact`) | Adds the language rule again. |
| Claude finishes its answer | `Stop` | If the final answer is in the wrong language, blocks once and asks Claude to restate it. |

How the `Stop` hook decides that an answer is in the wrong language:

- For a language written in a non-Latin script, the hook compares the answer's non-Latin letters with its Latin letters. A language counts as non-Latin when its English name or ISO code is in `NON_LATIN`, or when the name itself is written in a non-Latin script, such as `한국어`.
- For any other language, the hook counts common English words such as "the" and "which" (`ENGLISH_WORDS`), because the answer and English share one alphabet.
- Code blocks, inline code, URLs, paths, and quotes are not counted, and short answers are never blocked.
- The thresholds are `MIN_LETTERS`, `MAX_NATIVE_SHARE`, and `MIN_ENGLISH_SHARE`. All of these live in `hooks/reply-language.py`.

If the user asked for a reply in another language, Claude sends the same answer again without explanation.

Sessions that nobody reads are skipped: `claude -p` runs, Agent SDK runs, and sessions started from inside another Claude Code process.

## Limitations

- When the `Stop` hook blocks, the wrong-language draft is already on screen, and the restated answer comes after it.
- When you ask for another language, you see the same answer twice.
- Progress notes still come out in English now and then.
- For a Latin-script language, a short English answer with few common words, such as a list of "Fixed X" bullets, is not caught.
- A session started from inside another Claude Code process is recognized by the executable path (`/claude/versions/`) or name (`claude`). This check can break if Claude Code changes its install path.

## Tests

```
uv run --script hooks/reply-language.test.py
```

## License

[GPL-3.0](LICENSE)
