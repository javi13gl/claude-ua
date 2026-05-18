# UA — Claude Code Usage Analytics

Per-prompt token analytics for Claude Code. `/usage` shows you session totals — `/ua` shows you **which specific prompt consumed what**, why it was expensive, and how full your context window is.

Adds two slash commands to Claude Code:

- **`/ua`** — analytics for the current session
- **`/ua-history`** — historical view across all your sessions

Everything runs locally. No external API calls, no data leaves your machine.

---

## `/ua` — current session

![ua screenshot](docs/ua.png)

For each prompt in your session, `/ua` shows:

| Column | Meaning |
|--------|---------|
| **GEN**   | Tokens Claude generated as response — the primary metric |
| **CTX**   | Total tokens the model received (your prompt + cached history) |
| **CACHE** | % of context that came from cache (cheaper than fresh input) |
| **ITER**  | Internal reasoning iterations Claude performed |
| **TOOLS** | Number of tool uses (file reads, bash commands, etc.) |
| **TIME**  | API call duration in seconds |
| **COST**  | Total cost for that prompt |

Below each row, a horizontal bar shows what percentage of the **200k context window** that specific call consumed.

The bottom panels add:

- **Context window** — visual bar of the last call's context usage and how many tokens remain
- **Cost trend** — whether your prompts are getting cheaper, costlier, or staying stable
- **Cost breakdown** — split across input, output, cache read, and cache write
- **Warnings** — if any response hit `max_tokens` (truncated), if context is filling up, or if a single prompt dominates the session cost

---

## `/ua-history` — across sessions

![ua-history screenshot](docs/ua-history.png)

After running `/ua` enough times to accumulate history, `/ua-history` shows:

- Totals across all time, last 7 days, last 30 days, and average per session
- Cumulative prompts, tokens generated, and API time
- A table of every session with cost bar, cache rate, and avg cost per prompt
- Cost trend chart comparing sessions oldest → newest

History is upserted by session ID, so running `/ua` multiple times in the same session updates the same entry — you always see the most complete data per session.

---

## How it works

Claude Code stores every session locally as JSONL files in `~/.claude/projects/<project-slug>/<session-id>.jsonl`. Each line is a structured event: user prompts, assistant responses with full `usage` data, tool calls, and file reads.

`ua_data.py` parses the most recently modified JSONL for the current project, groups events by `promptId`, and aggregates per-prompt token usage from the `usage` field of assistant messages. No data is sent anywhere — everything is read from your local filesystem.

Session summaries are appended to `~/.claude/ua_history.jsonl` (also local) so `/ua-history` can render historical comparisons.

---

## Install

```powershell
# Scripts
copy ua_data.py    $env:USERPROFILE\.claude\scripts\ua_data.py
copy ua_history.py $env:USERPROFILE\.claude\scripts\ua_history.py

# Slash commands
copy ua.md         $env:USERPROFILE\.claude\commands\ua.md
copy ua-history.md $env:USERPROFILE\.claude\commands\ua-history.md
```

On macOS/Linux:

```bash
cp ua_data.py ua_history.py ~/.claude/scripts/
cp ua.md ua-history.md      ~/.claude/commands/
```

Then in any Claude Code session, type `/ua` or `/ua-history`.

---

## Requirements

Python 3.8+. No external dependencies (uses only the standard library).
