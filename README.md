# library-shelf

Reads your loans and holds from any [BiblioCommons](https://www.bibliocommons.com/) public library (San Francisco, Oakland, and hundreds of others), across as many library cards as you have, and sends them to the outputs you choose.

- **Read-only.** It never renews, places or cancels anything.
- **Your data stays yours.** Nothing about your loans is stored in this repo or printed in CI logs. Your cards and PINs live in your own environment or GitHub secrets.
- **Pluggable outputs.** The core fetches loans and works out what changed. Outputs (local files today; a Google Sheet, Postgres via dlt, push notifications and email planned) are plugins behind one interface.

> **Status: early (milestone 1).** Fetching, change detection, the CLI, local file outputs and the MCP server work and are tested against stand-in data. It has **not yet been run against live library sites**. See [the design doc](docs/design.md) and the roadmap below.

## Quick start

```bash
# 1. Install uv: https://docs.astral.sh/uv/
git clone https://github.com/fireplacetv/library-shelf && cd library-shelf

# 2. Tell it about your cards
cat > ~/.library-shelf.json <<'JSON'
{
  "LIBRARY_ACCOUNTS": [
    {"label": "SFPL",    "subdomain": "sfpl",           "card": "YOUR_CARD", "pin": "YOUR_PIN"},
    {"label": "Oakland", "subdomain": "oaklandlibrary", "card": "YOUR_CARD", "pin": "YOUR_PIN"}
  ]
}
JSON
chmod 600 ~/.library-shelf.json

# 3. See your loans
uv run library-shelf list
```

For the full walkthrough (outputs, cron, Claude, GitHub Actions and troubleshooting), see the [setup runbook](docs/runbook.md). Ready-to-copy config files are in [`examples/`](examples/).

`subdomain` is the part before `.bibliocommons.com` in your library's catalog address. `label` is any name you like. You can list several cards at the same library, for example for a household.

## Commands

| Command | What it does |
|---|---|
| `library-shelf list` | Prints your loans and holds, sorted by due date. Add `--json` for JSON, or `--account SFPL` for one card. |
| `library-shelf sync` | Fetches, works out what changed since last time, and writes to every configured output. |
| `library-shelf sync --dry-run` | Fetches and shows what would happen, without writing anything. |
| `library-shelf sync --strict` | Exits with an error if any card or output failed, after writing what worked. Useful in CI. |
| `library-shelf mcp` | Runs an MCP server so Claude can answer questions about your loans live. Needs `uv run --extra mcp`. |

Add `--quiet` (or set `LIBRARY_SHELF_QUIET=1`) to print only counts, never titles.

## Configuration

Everything is set with environment variables. Locally, `~/.library-shelf.json` can hold the same keys, and environment variables override it.

| Variable | Purpose |
|---|---|
| `LIBRARY_ACCOUNTS` | **Required.** JSON list of `{label, subdomain, card, pin}`. |
| `LIBRARY_SHELF_QUIET` | `1` prints counts only. Always set it in CI. |
| `LIBRARY_SHELF_OUTPUTS` | Comma-separated outputs to run, such as `markdown,json`. If unset, every configured output runs. |
| `LIBRARY_SHELF_MARKDOWN_FILE` | Turns on the Markdown output and sets where it writes. |
| `LIBRARY_SHELF_JSON_FILE` | Turns on the JSON output (snapshot plus changes). |
| `LIBRARY_SHELF_STATE_FILE` | Where to remember the last run, which is needed to detect changes. |
| `LIBRARY_SHELF_CONFIG` | Path to a config file other than `~/.library-shelf.json`. |

### Changes

`sync` compares each run with the last one and reports `new_checkout`, `returned`, `renewed`, `hold_ready` and `due_soon` (due within 2 days). If a card's login fails, its books are never reported as returned.

## Use with Claude

**MCP server (Claude desktop).** Add this to your Claude config:

```json
{
  "mcpServers": {
    "library-shelf": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/library-shelf", "--extra", "mcp", "library-shelf", "mcp"]
    }
  }
}
```

**Claude Project.** Once the Google Sheet output exists (milestone 2), add the Sheet to a private Project's knowledge. It refreshes from Drive automatically.

## Writing an output

Implement the `Output` protocol in [`outputs/base.py`](src/library_shelf/outputs/base.py) and register it under the `library_shelf.outputs` entry-point group:

```python
class MyOutput:
    name = "mine"

    def configure(self, env) -> bool: ...  # True when your settings are present
    def write(self, snapshot, changes) -> OutputResult: ...
```

An output's messages are logged, so they must never include titles or secrets.

## Roadmap

1. **Fetch** (now): CLI, change detection, local outputs, MCP server. Next: verify against live SFPL and Oakland pages and save redacted HTML fixtures.
2. **Data quality:** author, catalog record ID and ISBN, through a small upstream patch to `wccls` plus a cached record-page lookup.
3. **Google Sheet output:** Current, History and Status tabs, plus a Sheet-backed state store, so it can run unattended on GitHub Actions.
4. **More outputs:** Postgres via dlt (`scd2` history), ntfy push and email.

## How it works

Signing in and reading the account pages is handled by [`wccls`](https://pypi.org/project/wccls/), an open-source BiblioCommons scraper. BiblioCommons has no public patron API, so this reads the same pages your browser does, once per card per run. Changes to BiblioCommons' site can break it, and the test fixtures and `--strict` alerts exist to catch that quickly.

This automates your own account for personal use. Check your library's terms of use.

## License

Public domain ([Unlicense](LICENSE)).
