# library-shelf: design doc

Snapshot of the design doc as of Dec 13, 2026.

## Overview

library-shelf is an open-source tool that signs in to any BiblioCommons public-library account and writes current loans and holds to a private Google Sheet every day. A Claude Project reads that Sheet. The first users are San Francisco Public Library (`sfpl`) and Oakland Public Library (`oaklandlibrary`), but nothing library-specific lives in the code.

**Goals**

- One view of everything checked out across several library cards, sorted by due date.
- A borrowing history that builds itself (first seen, returned) for a reading Project to analyze.
- Runs unattended on a GitHub Actions schedule. The same code also runs locally as a CLI and as an MCP server.
- Public code repo, private data: no reading data or credentials ever land in the repo or its logs.

**Non-goals (v1)**

- Changing anything at the library: no renewing, placing, cancelling or pausing holds. The tool is read-only.
- Libby/OverDrive loans that BiblioCommons doesn't show on its Checked out page.
- A hosted service or web UI. Each person runs their own copy with their own secrets.

**Prototype:** a working single-file prototype exists (`library_shelf.py`, CLI + MCP server, tested only against stand-in data). Use it as a reference for the data model and formatting, not as the architecture.

## Architecture

One Python package holds all the logic. The GitHub Action, the CLI and the MCP server are thin entry points over it.

```mermaid
flowchart LR
  subgraph modes[Run modes]
    A[GitHub Action<br/>daily]:::m
    C[CLI<br/>list, sync, --dry-run]:::m
    M[MCP server<br/>live answers in Claude]:::m
  end
  subgraph core[library-shelf core]
    CFG[Config<br/>LIBRARY_ACCOUNTS] --> F[Fetch<br/>per card -> Snapshot] --> D[Diff<br/>vs last state -> changes] --> O[Output interface<br/>plugins]
  end
  modes --> core
  F --> B[(BiblioCommons<br/>read-only account pages)]
  S[(State store)] --> D
  O --> G[Google Sheet / Postgres via dlt / push / email ...]
  G --> P[Claude reading Project]
```

Each run follows the same path: load config, fetch every card, diff against History, then hand the snapshot and changes to each enabled output. The MCP server stops after fetch and answers from live data.

**Repo layout**

```
library-shelf/
  pyproject.toml            # uv-managed; console script `library-shelf`
  src/library_shelf/
    config.py               # env + ~/.library-shelf.json, validation
    bibliocommons.py        # login + page parsing (wccls fallback)
    models.py               # ShelfItem, Snapshot, Change
    diff.py                 # pure History diff
    outputs/sheet.py        # Current / History / Status writer
    outputs/base.py         # Output protocol; ntfy, email later
    cli.py                  # list | sync | mcp
    mcp_server.py           # FastMCP tools
  tests/fixtures/<subdomain>/*.html
  .github/workflows/sync.yml
  README.md
```

Commands: `library-shelf list` prints the reading list, `library-shelf sync [--dry-run] [--strict]` fetches and writes outputs, and `library-shelf mcp` runs the MCP server over stdio. Use Python 3.11+, uv and ruff, with pytest for tests.

## Data source: BiblioCommons

BiblioCommons has no public patron API, so the tool reads the same account pages a browser does. Start with the open-source [`wccls`](https://pypi.org/project/wccls/) package (v5.x), which supports any BiblioCommons subdomain through `BiblioCommons(subdomain, login, password)`.

**How wccls works**

1. GET `https://<subdomain>.bibliocommons.com/user/login`, read the `loginForm` hidden inputs, then POST them with `name` = card number or username and `user_pin` = PIN.
2. With the session cookie, GET these pages and parse each `.item-row`: `/v2/checkedout`, `/v2/holds/ready_for_pickup`, `/v2/holds/in_transit`, `/v2/holds/not_yet_available` and `/v2/holds/suspended`.
3. It returns typed items: `Checkout` (dueDate, renewals), `HoldReady` (expiryDate), `HoldInTransit`, `HoldNotReady` (queuePosition, copies) and `HoldPaused` (reactivationDate). Each has a title, a format and isDigital. A failed parse raises `ParseError`.

**Known gaps and decision**

- **No author, ISBN or record ID.** A reading log needs authors, and History needs a stable key. Plan: write our own thin parser (`bibliocommons.py`), modelled on wccls's request flow, that also reads the author, the bib ID from the title link (`/v2/record/S<n>C<id>`) and the checkout date if shown. Keep wccls as a fallback until the parser is verified against live pages.
- **Untested against SFPL and Oakland.** The build sandbox can't reach `*.bibliocommons.com`. Step 1 of milestone 1 is to capture real HTML from a logged-in browser (Save page as, with personal details removed) into `tests/fixtures/`.
- **Login hardening.** It's unknown whether BiblioCommons adds CAPTCHA or blocks datacenter IPs (GitHub runners). Detect a login page in the response and report "login rejected" clearly. Never retry in a loop.

## Configuration and secrets

All configuration comes from environment variables, so GitHub secrets, a local shell and the MCP config all work the same way. Locally, `~/.library-shelf.json` (mode 600) can hold the same keys. Environment variables win.

`LIBRARY_ACCOUNTS` is a JSON list, one entry per card. It allows several cards at the same library, such as a household's:

```json
[
  {"label": "SFPL",    "subdomain": "sfpl",           "card": "2122301234…", "pin": "1234"},
  {"label": "Oakland", "subdomain": "oaklandlibrary", "card": "2132101234…", "pin": "5678"}
]
```

| Variable | Required | Purpose |
| --- | --- | --- |
| `LIBRARY_ACCOUNTS` | yes | Cards to read (above). `label` is optional, and defaults to the subdomain. |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | for Sheet output | The whole service-account key JSON. The Sheet must be shared with its `client_email` as Editor. |
| `SHEET_ID` | for Sheet output | The ID from the Sheet URL (`/d/<id>/edit`). |
| `TZ` | no | Time zone for "today" and days-left math. Defaults to UTC; set `America/Los_Angeles` in the workflow. |
| `LIBRARY_SHELF_QUIET` | no | `1` logs counts only, never titles. Always on in CI. |

Rules: config is validated at startup with a clear message naming the missing or bad key. Secrets are never printed, even partly. A malformed `LIBRARY_ACCOUNTS` fails before any network call.

## Data model

Every item from every card becomes one `ShelfItem`, a frozen dataclass that every output consumes. Dates are ISO strings in the configured time zone.

| Field | Type | Notes |
| --- | --- | --- |
| `key` | str | Stable ID: `<subdomain>:<bib id>`. Fallback when there's no bib ID: `<subdomain>:<normalized title>\|<format>`. |
| `account` | str | The account's `label`. |
| `title` | str | Includes the subtitle after ` :  ` when present. |
| `author` | str \| None | From our parser. None while on the wccls fallback. |
| `format` | str \| None | Book, eBook, Audiobook (digital), DVD, Blu-ray, Graphic novel, Object. |
| `digital` | bool |  |
| `status` | enum | `checked_out`, `ready_for_pickup`, `in_transit`, `waiting` or `paused`. |
| `due` | date \| None | Checkouts only. |
| `renewable` | bool \| None | Checkouts only. Best effort. |
| `pickup_by` | date \| None | Ready holds only. |
| `queue_position`, `copies` | int \| None | Waiting holds only. |
| `catalog_url` | str \| None | The record page, so Claude and the person can click through. |

A fetch returns a `Snapshot`: the date, the items, and per-account errors (`{label: message}`). One account failing never drops another account's items.

## Output interface

The core fetches and diffs; every destination is a plugin behind one interface. Nothing in config, fetch, models or diff imports an output, and adding an output never changes core code.

```python
class Output(Protocol):
    name: str

    def configure(self, env: Mapping[str, str]) -> bool: ...  # True when its settings are present
    def write(self, snapshot: Snapshot, changes: list[Change]) -> OutputResult: ...


class StateStore(Protocol):
    def load_previous(self) -> list[ShelfItem] | None: ...  # None on first run
    def save(self, snapshot: Snapshot) -> None: ...


@dataclass(frozen=True)
class Change:
    kind: Literal["new_checkout", "returned", "renewed", "hold_ready", "due_soon"]
    item: ShelfItem
    on: date
```

**Rules**

- **Registration:** built-in outputs and state stores register through the Python entry-point groups `library_shelf.outputs` and `library_shelf.state`, so a separate package can add one without forking.
- **Selection:** `LIBRARY_SHELF_OUTPUTS=sheet,ntfy` names the outputs to run. When it's unset, every output whose `configure()` returns True runs.
- **Changes come from the core.** Each run loads the previous snapshot from the one configured `StateStore`, computes `changes`, and passes the same list to every output. Accounts in `snapshot.errors` are excluded, so a failed login never produces "returned" changes.
- **State stores are swappable:** the Sheet's Current tab, Postgres (alongside a dlt output) or a local JSON file. With none configured, `changes` is empty and notifiers send a plain summary.
- **Outputs that keep their own history** (the Sheet's History tab, dlt's `scd2`) may ignore `changes`.
- **Isolation:** each `write` runs in its own try/except and returns `OutputResult(ok, message)`. A failure is reported to Status and the `--strict` exit code but never stops the other outputs. State is saved last.
- **Privacy:** outputs get the same quiet-mode logger as the core and must not log titles in CI.

## Google Sheet output

The Sheet is the first implementation of the Output interface, and its Current tab can also serve as the StateStore. Each run rewrites **Current**, appends to and closes rows in **History**, and stamps **Status**. Use `gspread` with `google-auth` service-account credentials, scoped to `https://www.googleapis.com/auth/spreadsheets`. The tool creates any missing tab and its header row on first run, and never deletes a tab.

**Current tab** (fully rewritten each run, sorted by status then due date)

| Column | Value |
| --- | --- |
| Account | `account` |
| Title | `title` |
| Author | `author` |
| Format | `format` |
| Status | Human label: Checked out, Ready for pickup, In transit, On hold or Paused |
| Due | Date cell |
| Days left | Formula `=IF(F2="","",F2-TODAY())`, so it stays correct between runs |
| Renewable | TRUE or FALSE |
| Pickup by | Date cell |
| Queue | e.g. `12 of 40` |
| Link | `catalog_url` |

Write with one `batch_update` (clear the range, then write values with `USER_ENTERED` so dates and formulas parse). A run never leaves Current half-written.

**History tab** (append-only; the tool writes only columns A to H)

| Column | Meaning |
| --- | --- |
| A Key | `ShelfItem.key` |
| B Account |  |
| C Title |  |
| D Author |  |
| E Format |  |
| F First seen | Date the item first appeared as checked out |
| G Last seen | Date of the most recent run that saw it checked out |
| H Returned | Date of the first run where it was gone. Blank while still out. |
| I and later | The person's own columns (Rating, Notes, Finished?). The tool never reads or writes them. |

**Diff rules** (checkouts only; holds don't go into History)

1. An open row is one whose Returned is blank. Match today's checkouts to open rows by Key.
2. A match updates Last seen only.
3. A checkout with no open row appends a new row, so re-borrowing a book creates a second row.
4. An open row whose key is missing today gets Returned = today, **unless that row's account errored this run**. Then it's left untouched.
5. Write History by row number, through `batch_update` on cells A:H only, so the person's columns and sorting survive. Re-read the Key column right before writing. If the row count changed (the person sorted or deleted rows), match by Key again instead of trusting positions.

Dates are approximate: as precise as the schedule, so within a day when it runs daily.

**Status tab:** last run time, items per account, and errors per account. Claude can then tell when the data is stale or an account is failing.

## Other outputs (later phases)

Each of these implements the Output interface above and turns on when its settings are present. Notifiers send only `changes`, so they stay quiet when nothing happened.

| Output | Turns on with | Sends | Notes |
| --- | --- | --- | --- |
| Google Sheet | `SHEET_ID` + service account | Everything | v1 |
| Postgres via dlt (e.g. Neon) | `DATABASE_URL` | Snapshot, loaded with dlt's `scd2` merge | Keeps its own history; Claude can query it through the Neon connector. Pair it with the Postgres StateStore. |
| Phone push (ntfy) | `NTFY_TOPIC`, optional `NTFY_SERVER` and `NTFY_TOKEN` | Changes only: due within 2 days, ready for pickup | ntfy.sh topics are readable by anyone who knows the name. Use a long random topic or a token. |
| Email digest | `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_TO` | Daily or weekly summary, or changes only | Gmail works with an app password. |
| Webhook | `WEBHOOK_URL`, `WEBHOOK_FORMAT` = json, slack or discord | Snapshot + changes | Reaches Zapier, Make, n8n and through them Notion or Todoist. |
| Google Calendar | `CALENDAR_ID` + the same service account | Due and pickup-by events, updated in place by key | Gives reminders before due dates. |
| Local files | CLI `--markdown` and `--json-file` | Everything | For local cron use. Never used in CI. |

Outputs considered and rejected: committing data to the code repo, and workflow artifacts. In a public repo both are readable by others.

## GitHub Actions workflow

The workflow runs daily in the public repo, writes only to Google, and commits nothing.

- **Triggers:** `schedule` daily at about 6:20am Pacific (`23 14 * * *` UTC; cron doesn't follow daylight saving, so it's 7:23am in summer) plus `workflow_dispatch`.
- **Permissions:** `contents: read` only. The job has no write access to the repo.
- **Steps:** `actions/checkout`, `astral-sh/setup-uv`, then `uv run library-shelf sync --strict` with secrets passed as env. Set `TZ` and `LIBRARY_SHELF_QUIET=1`.
- **Logs:** counts and account labels only, such as `SFPL: 4 items · Oakland: error (login rejected)`. No titles, no card numbers.
- **Failure alerts:** `--strict` exits non-zero if any account or output failed, after writing what succeeded. GitHub then emails the repo owner.
- **Inactivity rule:** GitHub turns off scheduled workflows in public repos after 60 days with no repo activity. Two options: (a) the person forks or templates the repo privately, or (b) a tiny keepalive step that re-enables the workflow through the API, with no dummy commits. Decide in milestone 3.
- **Forks and templates:** ship it as a GitHub template repo. The README tells users to add their own secrets; forks get none.

Pin action versions to tags, and set `timeout-minutes: 10` and `concurrency` so overlapping runs can't both write History.

## Claude Project integration

The reading Project reads the Sheet as project knowledge, and the MCP server covers live questions on the desktop.

- **Add the Sheet:** in a private Project, go to Add files, then Google Drive, and pick the Sheet. Claude gets it as CSV with every tab, and it refreshes from Drive when the Project is opened ([Google Drive connector docs](https://claude.com/docs/connectors/google/drive)). This only works in private Projects.
- **Keep the Sheet readable as CSV:** short, stable headers, no merged cells, and nothing important in colors or notes.
- **Project instructions** (ship this text in the README):

> My library loans are in the "library-shelf" Sheet. Current = what I have now, History = everything I've borrowed (my own Rating and Notes columns are on the right), Status = when it last updated. If Status is more than two days old or shows an error, tell me before answering. Due dates are in Pacific time.

- **Write-back (open question):** whether the Project's chats may write Rating or Notes into History through a Google Sheets connector. If yes, the rule in the History section (the tool owns A to H only) already keeps both writers apart.
- **MCP server (local):** `library-shelf mcp` exposes `reading_list`, `checkouts(account?)` and `holds(account?)`. It reads live from the libraries, not the Sheet, for up-to-the-minute answers on the desktop.

## Privacy and security

Reading history is sensitive personal data. The code repo is public and holds none of it.

- **Where data lives:** only in the person's Google Sheet, plus any outputs they turn on. Never in the repo, workflow logs, artifacts or caches.
- **Credentials:** GitHub encrypted secrets in CI; locally, environment variables or `~/.library-shelf.json` with a warning if its permissions are looser than 600. Never logged, never in exception messages. Wrap HTTP errors so URLs with tokens aren't printed.
- **Service account:** give it access to the one Sheet (and Calendar) only, shared explicitly. No domain-wide delegation. The README explains how to rotate the key.
- **Read-only at the library:** the code never calls renew, hold or cancel endpoints. A test asserts that only GET requests are sent after the login POST.
- **Politeness:** one login per account per run, a descriptive User-Agent, sequential requests per library and no retry storms. At most a few runs a day.
- **Terms:** this automates the person's own account for personal use. The README states that, and links each library's terms.

## Testing strategy

Almost everything is testable offline. Only one smoke test touches the real libraries.

- **Parser:** run pytest against saved HTML fixtures in `tests/fixtures/<subdomain>/` (login form, checked out, each hold page, empty states, wrong-PIN response). Collect them from a real logged-in browser with names and card numbers removed, and add fixtures whenever BiblioCommons changes markup.
- **HTTP flow:** use `respx` or `responses` to mock `*.bibliocommons.com`, covering login success, login rejected, a redirect for an empty page, a timeout and a 5xx.
- **History diff:** pure-function tests on `diff(previous_rows, snapshot, errored_accounts)`: new checkout, renewal (same key, new due date), return, re-borrow, an errored account doesn't close rows, and a person-sorted History.
- **Sheet writer:** a fake Sheets client records calls. Assert that only A:H are written, Current is replaced in one batch, and missing tabs are created.
- **CI hygiene:** a test runs the CLI in quiet mode and asserts that no title or card number appears in stdout or stderr.
- **Live smoke test (manual only):** `library-shelf sync --dry-run` prints counts against real accounts without writing to Google. Run it before each release, never in CI.

## Milestones

1. **Fetch:** capture fixtures, write the `bibliocommons.py` parser with author and bib ID, add `ShelfItem`, `Snapshot` and config validation, and ship the CLI `list` and `--dry-run`. Done when both real accounts print correctly locally.
2. **Sheet:** the History diff as a pure function plus the Sheets writer (Current, History, Status). Done when three local runs on different days produce a correct History.
3. **Schedule:** the GitHub workflow, quiet logs, `--strict` alerts, the template-repo README and a decision on the 60-day inactivity rule. Done when it runs unattended for a week.
4. **Project:** connect the Sheet to the reading Project, write the instructions, and port the MCP server onto the new core.
5. **Notifications:** the `Output` interface, then ntfy and email on `changes`. Webhook and Calendar after that, if wanted.

## Prior art

The closest existing tool is [Library Elf](https://www.libraryelf.com), a hosted service. It combines several cards and libraries in one account, sends due-date and holds-ready alerts by email or text, and offers RSS and calendar feeds. [SFPL subscribes to Library Elf](https://sfpl.org/textme), so SFPL cardholders get the multi-card premium service free. It's unconfirmed whether Elf supports Oakland Public Library; its site has a list of supported libraries. Elf covers reminders well, but it has no Sheet, no borrowing history to analyze, and no way to feed a Claude Project. It also stores your PINs on its servers.

Other options are narrower. Each library's own BiblioCommons app can switch between several cards, but only within that one library. The [`wccls`](https://pypi.org/project/wccls/) package parses any BiblioCommons account but stops at a Python list. The older [`sfpl`](https://pypi.org/project/sfpl/) package targets SFPL's former site.

**Decision to revisit:** if reminders are the main need, use Library Elf, and let library-shelf focus on the Sheet and History for the reading Project. Notifications (milestone 5) are then optional.

## Open questions and risks

- **Datacenter blocking:** do SFPL and Oakland accept logins from GitHub runners? If not, the fallback is a local `launchd` or cron job on the person's Mac, with the same Sheet output.
- **Digital loans:** do Libby/OverDrive loans appear on each library's Checked out page? Check this in milestone 1.
- **Write-back:** may the reading Project write Rating and Notes into History? It needs a Sheets connector with write access.
- **Markup drift:** BiblioCommons changes its HTML without notice. Fixture tests catch it locally, and `--strict` alerts catch it in CI.
