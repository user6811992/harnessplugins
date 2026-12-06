"""Tool schema for the MSI inspector."""

INSPECT = {
    "name": "msi_inspect",
    "description": (
        "Read-only inspection of a Windows .msi installer. Returns the product summary, "
        "signature status, SHA-256, table list, properties, custom actions, launch conditions, "
        "features, files, dialogs, registry entries, shortcuts, services, media, and binary "
        "stream names. It never modifies the MSI, never extracts or executes its contents, and "
        "redacts values whose property/column name looks like a key, serial, license, password, "
        "token, or credential. Use table to dump one specific MSI table."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Absolute path to the .msi file.",
            },
            "table": {
                "type": "string",
                "description": (
                    "Optional MSI table to dump instead of the summary, for example Property, "
                    "CustomAction, LaunchCondition, File, or Dialog."
                ),
            },
            "max_rows": {
                "type": "integer",
                "minimum": 1,
                "maximum": 1000,
                "default": 200,
                "description": "Maximum rows returned per table. Default 200.",
            },
        },
        "required": ["path"],
        "additionalProperties": False,
    },
}
