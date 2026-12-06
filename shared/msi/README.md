# shared/msi

Read-only MSI inspector used by the Hermes `msi` plugin and the OpenCode
`msi-inspect` skill.

## What it does

Given a Windows `.msi`, it returns JSON with:

- product name, version, manufacturer, product/upgrade codes
- Authenticode signature status and signer details
- SHA-256 and file size
- MSI table list
- properties (secret-like values redacted)
- custom actions, launch conditions, features
- files, dialogs, registry, shortcuts, services, media
- binary/icon stream names and sizes

It never modifies the MSI, extracts files, executes custom actions, or removes
licensing.

## Requirements

- Windows: built-in Windows Installer COM API. No extra packages.
- Linux/macOS: `msitools` (`msiinfo`) for table listing and raw table export.
  Full structured output is Windows-only.
- Python 3.10+.

## Install

```bash
mkdir -p ~/.local/share/msi-inspect
cp msi_inspect.py msi_inspect.ps1 ~/.local/share/msi-inspect/
```

On Windows, use `python`; on Linux/macOS, `python3`.

## Usage

```bash
python3 ~/.local/share/msi-inspect/msi_inspect.py "D:\path\app.msi" --pretty
python3 ~/.local/share/msi-inspect/msi_inspect.py "D:\path\app.msi" --table Property --max-rows 50
python3 ~/.local/share/msi-inspect/msi_inspect.py "D:\path\app.msi" --table CustomAction
```

Options:

| Option | Meaning |
|---|---|
| `--table NAME` | Dump one MSI table instead of the summary. |
| `--max-rows N` | Row limit per table, 1-1000. Default 200. |
| `--out FILE` | Also write JSON to a file. |
| `--pretty` | Indented JSON. |

## Scope

Read-only analysis for compatibility, packaging, and security review. It does
not patch MSI tables or bypass licensing. For authorized edits use Orca, WiX, or
a vendor transform.

Binary streams are reported by name/size, not content. Redaction is name-based;
a clean report is not proof that no secret exists elsewhere in the installer.
