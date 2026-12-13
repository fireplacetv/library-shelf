# library-shelf — notes for Claude Code

Reads BiblioCommons library loans and holds for several cards and sends them to pluggable
outputs. Full design: `docs/design.md` (a snapshot; decisions below override it).

## Commands

- `uv run pytest -q` — tests (offline; no network needed)
- `uv run ruff check . && uv run ruff format .` — lint and format (line length 100)
- `uv run library-shelf list | sync [--dry-run] [--strict] | mcp`

## Layout

- `config.py` — `LIBRARY_ACCOUNTS` parsing and validation; env wins over `~/.library-shelf.json`
- `models.py` — `ShelfItem`, `Snapshot`, `Change` (plain data; `to_dict()` for every output)
- `fetch.py` — `Fetcher` protocol, `WcclsFetcher`, `fetch_snapshot()` with per-account error isolation
- `diff.py` — pure `compute_changes()` and `snapshot_to_save()`
- `state.py` — `StateStore` protocol + JSON file store
- `plugins.py` — shared registry for outputs and state stores (lazy; built-ins + entry points)
- `sync.py` — `run_sync()`: one fetch → diff → outputs → save-state run
- `outputs/` — `Output` protocol, registry and runner (`base.py`), and the file outputs
- `render.py` — Markdown reading list and the quiet one-line summary
- `cli.py`, `mcp_server.py` — entry points

## Rules (do not break)

1. **The core never imports a specific output.** Outputs and state stores are found through
   the registries and the `library_shelf.outputs` / `library_shelf.state` entry points.
2. **No titles, authors, card numbers or PINs in logs** when quiet, and never in error
   messages or `OutputResult.message`. Exceptions are reported by type only.
   `tests/test_cli.py::test_quiet_never_prints_titles_or_secrets` guards this.
3. **Read-only at the library.** Never call renew, hold, cancel or any state-changing endpoint.
4. **A failed account never looks like returned books.** Keep the `errors` handling in
   `diff.py` and its tests intact.
5. **No personal data in the repo.** Test fixtures must be redacted (no names, card numbers,
   addresses). Raw captures go in `*.raw.html`, which is gitignored.
6. Keep `ShelfItem` fields simple types so dlt and spreadsheets can take them unchanged.

## Decisions since the design doc

- **Scraper:** `wccls` is the primary fetcher, not a fallback. Missing fields (author, catalog
  record ID, maybe checkout date) are to be added by an upstream patch to wccls's
  `parser.py`. `convert_wccls_item` already picks up `author` and `recordId` if present.
  ISBN, publisher and year come from a separate, cached record-page lookup keyed by record ID.
- **Item key:** `sfpl:<recordId>` once available. Until then `sfpl:<normalized title>|<format>`.

## Next steps

1. Run `library-shelf list` against real SFPL and Oakland accounts. This can't be done from
   CI or a sandbox without access to `*.bibliocommons.com`.
2. Save redacted HTML of the account pages to `tests/fixtures/<subdomain>/`, and add parser
   tests from them.
3. Patch wccls upstream (author, record ID), then add the record lookup.
4. Google Sheet output + Sheet-backed state store (`gspread` + `google-auth`), then enable the
   schedule in `.github/workflows/sync.yml`.
