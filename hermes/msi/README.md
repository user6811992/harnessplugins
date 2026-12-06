# hermes/msi

Read-only MSI inspection for Hermes.

## Tool

`msi_inspect` returns JSON for a Windows `.msi`:

- product summary, signature status, SHA-256
- table list
- properties (secret-like values redacted)
- custom actions, launch conditions
- features, files, dialogs, registry, shortcuts, services, media
- binary/icon stream names and sizes

It never modifies the MSI, extracts files, executes custom actions, or removes licensing.

## Requirements

- Windows: built-in Windows Installer COM API. No extra packages.
- Linux: `msitools` (`msiinfo`) for table listing/raw export; full structured output is Windows-only.
- Python 3.10+.

## Install

The plugin calls the shared CLI. Either install the repo somewhere stable or set `MSI_INSPECT_CLI`.

```bash
mkdir -p ~/.hermes/plugins/msi
cp -r ~/harnessplugins/hermes/msi/. ~/.hermes/plugins/msi/
hermes plugins doctor ~/.hermes/plugins/msi --ci
hermes plugins enable msi
```

Install the shared CLI once:

```bash
mkdir -p ~/.local/share/msi-inspect
cp ~/harnessplugins/shared/msi/msi_inspect.* ~/.local/share/msi-inspect/
```

Add to `~/.hermes/.env`:

```dotenv
MSI_INSPECT_CLI=/home/<user>/.local/share/msi-inspect/msi_inspect.py
```

If the plugin is installed from the repo layout, the relative path is found automatically.

## Use

> Inspect `<path>\app.msi` and tell me its product, signature status, and custom actions.

Or call the tool directly:

```json
{"path": "<path>\\app.msi", "table": "Property", "max_rows": 50}
```

## Scope

Read-only analysis for compatibility, packaging, and security review. It does not patch MSI tables or bypass licensing. For authorized edits use Orca, WiX, or a vendor transform.

