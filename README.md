# harnessplugins

Private monorepo for agent-harness plugins.

## Layout

```text
harnessplugins/
├── hermes/
│   └── heretic/          # Heretic decensoring for Hermes Desktop/CLI
├── opencode/
│   └── heretic/          # Heretic decensoring for OpenCode
└── <harness>/
    └── <plugin>/
```

Each plugin folder is self-contained and can be installed by copying it into the harness's plugin directory, or by pointing the harness at the subdirectory in this repo.

## Hermes

### `hermes/heretic`

Runs Heretic decensoring/abliteration headlessly on the machine running Hermes and saves the merged model. Three tools: `heretic_start`, `heretic_status`, `heretic_cancel`.

```bash
hermes plugins install <owner>/harnessplugins/hermes/heretic --enable
```

Or copy it:

```bash
git clone https://github.com/<owner>/harnessplugins ~/harnessplugins
mkdir -p ~/.hermes/plugins/heretic
cp -r ~/harnessplugins/hermes/heretic/. ~/.hermes/plugins/heretic/
hermes plugins doctor ~/.hermes/plugins/heretic --ci
hermes plugins enable heretic
```

See [`hermes/heretic/README.md`](hermes/heretic/README.md) for hardware limits and configuration, [`hermes/heretic/MODELS.md`](hermes/heretic/MODELS.md) for the recommended laptop model and llama.cpp commands, and [`hermes/heretic/RESULTS.md`](hermes/heretic/RESULTS.md) for the completed 4B run and benchmark, and [`hermes/heretic/EVAL.md`](hermes/heretic/EVAL.md) for the accuracy/hallucination comparison against the base model.

## OpenCode

### `opencode/heretic`

The same headless Heretic workflow for OpenCode V2. Three tools (`heretic_start`, `heretic_status`, `heretic_cancel`) and a bundled `heretic` skill. Job state lives in `~/.heretic/opencode-jobs` by default.

Add the plugin directory to `opencode.json` (global or project):

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "plugins": ["<path-to-harnessplugins>/opencode/heretic"]
}
```

Or copy it into `.opencode/plugins/heretic`. Run `opencode plugin list` and `opencode reload` to verify.

See [`opencode/heretic/README.md`](opencode/heretic/README.md) for requirements, environment variables, and the job layout.

## Security

Plugins run with the user's permissions inside the harness process. Only install code you trust, and review plugin changes before enabling them. Avoid pre-built "uncensored" model weights from unverified uploaders; generate your own from a trusted base model.

## License

AGPL-3.0-or-later. See [`LICENSE`](LICENSE).
