# harnessplugins

Monorepo for agent-harness plugins.

## Layout

```text
harnessplugins/
├── shared/
│   └── msi/              # read-only MSI inspector (shared CLI)
├── hermes/
│   ├── heretic/          # Heretic decensoring for Hermes Desktop/CLI
│   └── msi/              # MSI inspection tool for Hermes
├── opencode/
│   ├── heretic/          # Heretic decensoring for OpenCode
│   └── msi-inspect/      # MSI inspection skill for OpenCode
└── <harness>/
    └── <plugin>/
```

Each plugin folder is self-contained and can be installed by copying it into the harness's plugin directory, or by pointing the harness at the subdirectory in this repo.

Replace `<owner>` with the GitHub account that hosts this repo.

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

See [`hermes/heretic/README.md`](hermes/heretic/README.md) for hardware limits and configuration, [`hermes/heretic/MODELS.md`](hermes/heretic/MODELS.md) for the recommended laptop model and llama.cpp commands, [`hermes/heretic/RESULTS.md`](hermes/heretic/RESULTS.md) for the completed 4B run and benchmark, and [`hermes/heretic/EVAL.md`](hermes/heretic/EVAL.md) for the accuracy/hallucination comparison against the base model.

### `hermes/msi`

Read-only MSI inspection: product summary, signature, SHA-256, tables, properties, custom actions, launch conditions, files, dialogs, registry, shortcuts, services, and media. Secret-like values are redacted. It never modifies the MSI or executes custom actions.

```bash
hermes plugins install <owner>/harnessplugins/hermes/msi --enable
```

Install the shared CLI first (see [`shared/msi/README.md`](shared/msi/README.md)) or set `MSI_INSPECT_CLI`.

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

### `opencode/msi-inspect`

Read-only MSI inspection skill for OpenCode. It calls the shared CLI and summarizes product, signature, tables, properties, custom actions, files, and more.

Copy it into `~/.config/opencode/skills/msi-inspect` (or `.opencode/skills/`) and install the shared CLI:

```bash
mkdir -p ~/.local/share/msi-inspect
cp shared/msi/msi_inspect.* ~/.local/share/msi-inspect/
```

See [`opencode/msi-inspect/SKILL.md`](opencode/msi-inspect/SKILL.md).

## Security

Plugins run with the user's permissions inside the harness process. Only install code you trust, and review plugin changes before enabling them. Avoid pre-built "uncensored" model weights from unverified uploaders; generate your own from a trusted base model.

## License

AGPL-3.0-or-later. See [`LICENSE`](LICENSE).
