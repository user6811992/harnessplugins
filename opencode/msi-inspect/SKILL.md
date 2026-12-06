---
name: msi-inspect
description: Read-only inspection of Windows .msi installers. Use when the user asks what an MSI contains, its properties, custom actions, launch conditions, files, signature, or hash. Never modify the MSI or remove licensing.
version: 0.1.0
author: harnessplugins contributors
---

# MSI inspection

Use the shared read-only inspector. It reads the MSI database through the Windows Installer COM API; on Linux it uses `msiinfo` from `msitools`.

```bash
python3 "$HOME/.local/share/msi-inspect/msi_inspect.py" "D:\path\app.msi" --pretty
```

On Windows use python; on Linux/macOS use python3. The CLI is installed at ~/.local/share/msi-inspect/msi_inspect.py.

```bash
export MSI_INSPECT_CLI="$HOME/.local/share/msi-inspect/msi_inspect.py"
```

## Focused table dumps

```bash
python3 "$HOME/.local/share/msi-inspect/msi_inspect.py" "D:\path\app.msi" --table Property --max-rows 100
python3 "$HOME/.local/share/msi-inspect/msi_inspect.py" "D:\path\app.msi" --table CustomAction --max-rows 100
python3 "$HOME/.local/share/msi-inspect/msi_inspect.py" "D:\path\app.msi" --table LaunchCondition
python3 "$HOME/.local/share/msi-inspect/msi_inspect.py" "D:\path\app.msi" --table File --max-rows 50
```

## What it returns

- `summary`: product, version, manufacturer, product/upgrade codes, file count/bytes.
- `signature`: signed/unsigned status and signer details when present.
- `sha256` and `size`.
- `tables`: MSI table names.
- `properties`: MSI properties; key/serial/license/password/token-like values are `<redacted>`.
- `custom_actions`, `launch_conditions`, `features`, `files`, `dialogs`, `registry`, `shortcuts`, `services`, `media`, `binaries`, `icons`.
- `errors`: per-table failures; the rest of the report is still valid.

## Scope

Read-only analysis for compatibility, packaging, and security review. It does not edit MSI tables, extract files, execute custom actions, or remove licensing. For authorized edits use Orca, WiX, or a vendor transform.

Binary streams are reported by name/size, not content. Redaction is name-based; a clean report is not proof that no secret exists elsewhere.


