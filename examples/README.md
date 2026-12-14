# Example configuration

Placeholders only. Copy a file, then replace `YOUR_CARD_NUMBER` and `YOUR_PIN` and the
`subdomain` and `label` of each card. Keep your filled-in copy outside this repo.

| File | Use it for |
|---|---|
| [`library-shelf.example.json`](library-shelf.example.json) | Running on your own computer. Copy it to `~/.library-shelf.json`. Turns on the Markdown and JSON outputs and change tracking; delete any of those three settings you don't want. |
| [`accounts.example.json`](accounts.example.json) | The `LIBRARY_ACCOUNTS` GitHub secret, which takes the list of cards on its own, without the surrounding `{"LIBRARY_ACCOUNTS": …}`. It also works as a local config file if you only want `list`. |

For your own computer:

```bash
cp examples/library-shelf.example.json ~/.library-shelf.json
```

```bash
chmod 600 ~/.library-shelf.json
```

Then edit `~/.library-shelf.json`. For a GitHub secret, edit a copy of
`accounts.example.json` outside the repo, then:

```bash
gh secret set LIBRARY_ACCOUNTS --repo YOUR_NAME/library-shelf < /path/to/accounts.json
```

Delete that copy afterwards. Every setting is explained in the
[setup runbook](../docs/runbook.md#settings-reference).
