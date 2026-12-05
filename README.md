# harnessplugins

Public monorepo for agent-harness plugins.

## Layout

```text
harnessplugins/
├── hermes/
│   └── heretic/          # Heretic decensoring for Hermes Desktop/CLI
└── <harness>/
    └── <plugin>/
```

Each plugin folder is self-contained and can be installed by copying it into the harness's plugin directory, or by pointing the harness at the subdirectory in this repo.

## Hermes

### `hermes/heretic`

Runs Heretic decensoring/abliteration headlessly on the machine running Hermes and saves the merged model. Three tools: `heretic_start`, `heretic_status`, `heretic_cancel`.

```bash
hermes plugins install <owner>/harnessplugins/hermes/heretic --force --enable
```

The security scanner may block a community source with a caution verdict; `--force`
overrides that after you have reviewed the code. The copy method below avoids the
installer scan entirely.

Or copy it:

```bash
git clone https://github.com/<owner>/harnessplugins ~/harnessplugins
mkdir -p ~/.hermes/plugins/heretic
cp -r ~/harnessplugins/hermes/heretic/. ~/.hermes/plugins/heretic/
hermes plugins doctor ~/.hermes/plugins/heretic --ci
hermes plugins enable heretic
```

See [`hermes/heretic/README.md`](hermes/heretic/README.md) for hardware limits and configuration, and [`hermes/heretic/MODELS.md`](hermes/heretic/MODELS.md) for the recommended laptop model and llama.cpp commands.

## Security

Plugins run with the user's permissions inside the harness process. Only install code you trust, and review plugin changes before enabling them. Avoid pre-built "uncensored" model weights from unverified uploaders; generate your own from a trusted base model.

## License

AGPL-3.0-or-later. See [`LICENSE`](LICENSE).
