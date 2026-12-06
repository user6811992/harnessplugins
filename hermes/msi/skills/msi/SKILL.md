---
name: msi
description: Read-only inspection of Windows .msi installers. Use when the user asks what an MSI contains, which tables/properties/custom actions it has, whether it is signed, its file list, or how it is packaged. Never modify the MSI or remove licensing.
version: 0.1.0
author: harnessplugins contributors
---

# MSI inspection

Use the `msi_inspect` tool for a Windows installer. It reads the MSI database through the Windows Installer COM API and returns JSON.

## When to use

- "What is in this MSI?"
- "List its properties / custom actions / launch conditions / files / dialogs."
- "Is it signed? What is its SHA-256?"
- "Why does this installer prompt for a license/site key?" â€” inspect the `Property`, `Dialog`, `Control`, `CustomAction`, and `LaunchCondition` tables.

Do not use it to edit tables, extract files, execute custom actions, or remove licensing. For authorized edits use Orca, WiX, or a vendor transform.

## Procedure

1. Call `msi_inspect` with the absolute `.msi` path.
2. Read the JSON summary and the key table rows.
3. For a focused question, call again with `table` set, for example:
   - `Property`
   - `CustomAction`
   - `LaunchCondition`
   - `Dialog`
   - `File`
   - `InstallExecuteSequence`
4. Keep `max_rows` small unless the user asks for a full dump.

## Reading the output

- `summary`: product name/version/manufacturer/codes, file count, total file bytes.
- `signature`: `Valid`, `NotSigned`, `HashMismatch`, etc.
- `properties`: MSI properties. Values whose names look like keys/serials/licenses are shown as `<redacted>`.
- `custom_actions`: action, type, source, target. These are not executed.
- `launch_conditions`: conditions that can block installation.
- `files`: file table rows (names, sizes, versions).
- `errors`: per-table failures; the rest of the report is still usable.

## Limits

- Full structured output requires Windows. On Linux, `msitools`/`msiinfo` provides table listing and raw table export.
- Binary streams (`Binary`, `Icon`) are reported by name/size, not content.
- Redaction is name-based. Do not treat a report as proof that no secret exists elsewhere in the installer.
- The tool is read-only by design. Do not ask it to patch an installer.
