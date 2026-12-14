# Setup runbook

Step-by-step setup for your own copy of library-shelf, from a first `list` on your computer to
a scheduled run. Each stage ends with a check, so you know it worked before moving on.

> **Status:** library-shelf has not yet been run against live library sites. Your first
> `library-shelf list` is a real test. If it fails, the [troubleshooting](#troubleshooting)
> section tells you what each message means, and a report (without personal details) helps.

| Stage | You get | Time |
|---|---|---|
| [1. Install](#1-install) | The `library-shelf` command | 5 min |
| [2. Add your cards](#2-add-your-cards) | A private config file | 5 min |
| [3. First read](#3-first-read) | Your loans and holds in the terminal | 2 min |
| [4. Local outputs and change tracking](#4-local-outputs-and-change-tracking) | A reading-list file that updates itself | 10 min |
| [5. Use with Claude](#5-use-with-claude-optional) (optional) | Claude answers questions about your loans live | 5 min |
| [6. GitHub Actions](#6-github-actions-optional) (optional) | A check that your logins work from GitHub | 10 min |

## Before you start

You need:

- A library card and PIN (or password) for each account you want to read.
- A library whose online catalog runs on BiblioCommons. Open your library's catalog and sign
  in: if the address bar shows `something.bibliocommons.com`, you're set. Write down the
  `something` part; that is your library's **subdomain**. For example, San Francisco Public
  Library is `sfpl` and Oakland Public Library is `oaklandlibrary`. If you never see a
  `bibliocommons.com` address, your library uses a different system and library-shelf can't
  read it.
- macOS or Linux with `git`. (Windows should work through WSL; it is untested.)

library-shelf only reads your account. It never renews, places or cancels anything. Check your
library's terms of use before automating your own account.

## 1. Install

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), which also fetches a
suitable Python (3.11 or later) for you:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Get the code:

```bash
git clone https://github.com/fireplacetv/library-shelf
```

```bash
cd library-shelf
```

**Check:** this prints the help text. The first run installs dependencies, which takes a few
seconds.

```bash
uv run library-shelf --help
```

Run every `uv run library-shelf ...` command from inside the `library-shelf` folder, or add
`--directory /path/to/library-shelf` after `uv run`.

## 2. Add your cards

Create `~/.library-shelf.json` with one entry per card. Either copy
[`examples/library-shelf.example.json`](../examples/library-shelf.example.json) there and edit it, or
write it directly:

```bash
cat > ~/.library-shelf.json <<'JSON'
{
  "LIBRARY_ACCOUNTS": [
    {"label": "SFPL",    "subdomain": "sfpl",           "card": "YOUR_CARD", "pin": "YOUR_PIN"},
    {"label": "Oakland", "subdomain": "oaklandlibrary", "card": "YOUR_CARD", "pin": "YOUR_PIN"}
  ]
}
JSON
```

Then make it readable only by you. library-shelf warns on every run until you do.

```bash
chmod 600 ~/.library-shelf.json
```

Each entry has four fields:

| Field | What to put |
|---|---|
| `subdomain` | The part before `.bibliocommons.com`, in lower case. Not the whole address. |
| `card` | Your card number, exactly as you type it on the library's sign-in page. |
| `pin` | Your PIN or password. Keep it in quotes, even if it is all digits, so a leading zero isn't lost. |
| `label` | Any short name. It appears in the output and in logs. Optional (defaults to the subdomain), but labels must be unique, so set one when you have two cards at the same library. |

Several cards at one library (a household, say) are fine:

```json
{"label": "SFPL – Alex", "subdomain": "sfpl", "card": "…", "pin": "…"},
{"label": "SFPL – Sam",  "subdomain": "sfpl", "card": "…", "pin": "…"}
```

Keep this file out of the repo folder. It is in `.gitignore`, but `~/.library-shelf.json` is
the safest place. To keep it somewhere else, set `LIBRARY_SHELF_CONFIG=/path/to/file.json`.

## 3. First read

```bash
uv run library-shelf list
```

**Check:** you see `# My reading list — <today>` with your checkouts sorted by due date, then
any holds. If a card failed, a **Problems** section at the bottom names the card and the
reason; the other cards still show. See [troubleshooting](#troubleshooting).

Useful variations:

| Command | Shows |
|---|---|
| `uv run library-shelf list --account SFPL` | One card (label, any case) |
| `uv run library-shelf list --json` | Everything as JSON |
| `uv run library-shelf --quiet list` | Item counts per card only, no titles |

**If a card fails on a login error, stop and fix the card number or PIN before trying again.**
Repeated failed sign-ins can lock a library account. library-shelf never retries on its own.

## 4. Local outputs and change tracking

`sync` fetches your cards, works out what changed since the last run and writes to every
output you've turned on. Today the outputs are local files. Add their settings to the same
config file, next to `LIBRARY_ACCOUNTS`:

```json
{
  "LIBRARY_ACCOUNTS": [ … ],
  "LIBRARY_SHELF_MARKDOWN_FILE": "~/Documents/reading-list.md",
  "LIBRARY_SHELF_JSON_FILE": "~/.local/share/library-shelf/shelf.json",
  "LIBRARY_SHELF_STATE_FILE": "~/.local/share/library-shelf/state.json"
}
```

| Setting | Effect |
|---|---|
| `LIBRARY_SHELF_MARKDOWN_FILE` | Turns on the **markdown** output: the same reading list `list` prints. |
| `LIBRARY_SHELF_JSON_FILE` | Turns on the **json** output: every item plus this run's changes, for scripts and spreadsheets. |
| `LIBRARY_SHELF_STATE_FILE` | Remembers the last run. Without it, `sync` can't detect returns, renewals or new checkouts. |
| `LIBRARY_SHELF_OUTPUTS` | Optional. A comma-separated list (`markdown,json`) to run only those. When unset, every output with its settings present runs. |

Any of these can also be set as environment variables, which override the file.

Try it without writing anything first:

```bash
uv run library-shelf sync --dry-run
```

**Check:** the last line reads `dry run: would write to outputs [markdown, json]; state store:
json`. If an output you expected is missing from the list, its setting isn't being read.

Then run it for real:

```bash
uv run library-shelf sync
```

**Check:** each output reports `ok`, the files exist, and the state file was created.

What to expect from changes:

- The **first** run reports only `due_soon` (due within 2 days). It has nothing to compare with,
  so it doesn't announce everything as new.
- Later runs also report `new_checkout`, `returned`, `renewed` and `hold_ready`.
- If a card fails to sign in, its books are **not** reported as returned. Its last good state is
  kept, and comparison resumes on the next successful run.

### Run it on a schedule (cron)

Once a day is plenty. Find the full path to uv with `command -v uv` (cron doesn't load your
shell's `PATH`), then run `crontab -e` and add a line like this one, which runs at 7:10 each
morning:

```cron
10 7 * * * /home/you/.local/bin/uv run --directory /home/you/library-shelf --no-dev library-shelf --quiet sync >> /home/you/.local/share/library-shelf/sync.log 2>&1
```

`--quiet` keeps titles out of the log. Add `--strict` if you want a non-zero exit code (and,
with a mail-enabled cron, an email) whenever any card or output fails.

**Check:** the next morning, the log has a line like `SFPL: 6 items · Oakland: 2 items · 1
changes` and the Markdown file's date is today.

On macOS, cron needs Full Disk Access to write inside `~/Documents`. Either grant it to
`/usr/sbin/cron` in System Settings → Privacy & Security, or write the files outside
`~/Documents`, `~/Desktop` and `~/Downloads`.

## 5. Use with Claude (optional)

The MCP server lets Claude Desktop (or another MCP client) fetch your loans live when you
ask, such as "what's due this week?" or "anything ready to pick up?".

**Check the server starts.** It waits silently for a client; press Ctrl-C to stop it.

```bash
uv run --extra mcp library-shelf mcp
```

Add it to Claude Desktop's config (Settings → Developer → Edit Config), using the full paths to
uv and your clone:

```json
{
  "mcpServers": {
    "library-shelf": {
      "command": "/home/you/.local/bin/uv",
      "args": ["run", "--directory", "/home/you/library-shelf", "--extra", "mcp",
               "library-shelf", "mcp"]
    }
  }
}
```

Restart Claude Desktop. The server reads your cards from `~/.library-shelf.json`, so no PINs go
in the Claude config.

**Check:** ask Claude "What do I have checked out from the library?". It should call the
`reading_list` tool and answer with your books.

The server offers three tools: `reading_list` (everything, sorted by due date), `checkouts` and
`holds` (both take an optional account label). Each question signs in to your libraries afresh,
so expect a few seconds per answer.

## 6. GitHub Actions (optional)

This stage checks that your library sign-ins work from GitHub's servers, which is the
prerequisite for unattended daily runs. Today it is a **check only**: the local file outputs
don't keep anything in CI, so the daily schedule stays off until the Google Sheet output
exists (see the roadmap in the README).

1. **Make your own copy.** Fork the repository, or create a new private repository and push
   your clone to it. A private copy keeps your Actions logs private and avoids GitHub
   disabling schedules in inactive public repositories.
2. **Add the secret.** In your copy, go to Settings → Secrets and variables → Actions → New
   repository secret. Name it `LIBRARY_ACCOUNTS` and paste the JSON **list** only, with the
   square brackets, as in
   [`examples/accounts.example.json`](../examples/accounts.example.json):

   ```json
   [{"label": "SFPL", "subdomain": "sfpl", "card": "…", "pin": "…"}]
   ```

   Or, with the GitHub CLI, from a file you delete afterwards:

   ```bash
   gh secret set LIBRARY_ACCOUNTS --repo YOUR_NAME/library-shelf < accounts.json
   ```

3. **Run it.** Actions tab → **Sync library loans** → **Run workflow**.

**Check:** the run is green and its Sync step logs `SFPL: 6 items · … · 0 changes`, then
`warning: no outputs configured; nothing was written`. That warning is expected for now. The
workflow sets `LIBRARY_SHELF_QUIET=1`, so the log shows counts and labels only, never titles or
card numbers.

If a card shows `error` here but works on your computer, the library may be blocking sign-ins
from cloud servers. Please report it (library name and subdomain only).

## Troubleshooting

`list` shows the reason for a failed card in its **Problems** section. `sync` and quiet mode
print only `<label>: error`, so run `uv run library-shelf list --account <label>` to see why.

| Message | Meaning | Fix |
|---|---|---|
| `No library accounts configured` | No `LIBRARY_ACCOUNTS` in the environment or the config file. | Check the file is at `~/.library-shelf.json` (or that `LIBRARY_SHELF_CONFIG` points to it) and contains a `LIBRARY_ACCOUNTS` key. |
| `… is not valid JSON (line N)` | A syntax error in the file or the variable. | Usually a trailing comma or a missing quote near line N. Check with `python3 -m json.tool ~/.library-shelf.json`. |
| `LIBRARY_ACCOUNTS[0] is missing: pin` | That entry lacks a field. | Add `subdomain`, `card` and `pin` to every entry. |
| `…subdomain should be like 'sfpl'` | The whole address was used. | Use only the part before `.bibliocommons.com`. |
| `label 'X' is used twice` | Two entries share a label (or both lack one at the same library). | Give each card its own `label`. |
| `warning: … is readable by other users` | The config file's permissions are too open. | `chmod 600 ~/.library-shelf.json` |
| `couldn't read the account pages: check the card number and PIN, or the site layout may have changed` | The sign-in was refused, or the library's pages look different from what the scraper expects. | Sign in on the library's website with the same card and PIN. If that works and this still fails, it's likely a layout change: please report it. Don't retry repeatedly. |
| `request failed (ConnectionError)`, `(Timeout)`, `(SSLError)`, `(ProxyError)` | The library's site couldn't be reached. | Check your internet connection and the subdomain. On a corporate network or VPN, try without it. |
| `unexpected error (…)` | A bug in library-shelf. | Please report it with the error type. |
| `unknown output(s): sheet. Available: markdown, json` | `LIBRARY_SHELF_OUTPUTS` names an output that isn't installed. | Fix the name or remove it. |
| `output 'json' is selected but its settings are missing` | An output is named in `LIBRARY_SHELF_OUTPUTS` but its file setting isn't set. | Set `LIBRARY_SHELF_JSON_FILE` (or `…_MARKDOWN_FILE`), or remove it from the list. |
| `warning: no outputs configured; nothing was written` | `sync` ran with no output settings. | Expected in GitHub Actions for now. Locally, see [stage 4](#4-local-outputs-and-change-tracking). |
| `The MCP server needs the 'mcp' extra` | The server was started without `--extra mcp`. | Add `--extra mcp` after `uv run`, as in [stage 5](#5-use-with-claude-optional). |

Exit codes, for scripts: `0` success, `1` every card failed (or, with `--strict`, any card or
output failed), `2` a configuration error.

### Reporting a problem

Open an issue with the command, the error message, your library's subdomain and the
`wccls` version (`uv pip show wccls`). **Never include card numbers, PINs, titles or
screenshots of your account.** Every error message library-shelf prints is written to be safe
to share; the reading list itself is not.

## Helping verify your library

Parser tests use saved copies of real account pages, with personal details removed. To add your
library:

1. Signed in, open each account page (Checked out, and each Holds tab) and save it with your
   browser's Save Page As (HTML only).
2. Save the originals as `tests/fixtures/<subdomain>/<page>.raw.html`. Git ignores `*.raw.html`,
   so they never get committed.
3. Make a copy without `.raw` and remove your name, card number, address, email, phone number
   and anything else that identifies you. Titles of borrowed books can stay or be swapped for
   public-domain ones.
4. Open a pull request with the redacted copies only.

## Settings reference

Every setting except `LIBRARY_SHELF_CONFIG` and `TZ` can go in `~/.library-shelf.json` or the
environment; the environment wins.

| Setting | Required | Purpose |
|---|---|---|
| `LIBRARY_ACCOUNTS` | yes | JSON list of `{label, subdomain, card, pin}`. |
| `LIBRARY_SHELF_CONFIG` | no | Path to a config file other than `~/.library-shelf.json` (environment only). |
| `LIBRARY_SHELF_QUIET` | no | `1` prints counts only, never titles. Always on in CI. |
| `LIBRARY_SHELF_OUTPUTS` | no | Comma-separated outputs to run. Default: every configured output. |
| `LIBRARY_SHELF_MARKDOWN_FILE` | no | Turns on the Markdown output and sets its path. |
| `LIBRARY_SHELF_JSON_FILE` | no | Turns on the JSON output and sets its path. |
| `LIBRARY_SHELF_STATE_FILE` | no | Where the last run is remembered, for change detection. |
| `LIBRARY_SHELF_STATE` | no | Which state store to use when more than one is installed. Default: the first configured. |
| `TZ` | no | Time zone for "today" and days left, such as `America/Los_Angeles` (environment only). Defaults to your computer's time zone. |
