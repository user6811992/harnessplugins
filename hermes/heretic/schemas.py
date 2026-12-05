"""Tool schemas for the heretic Hermes plugin."""

START = {
    "name": "heretic_start",
    "description": (
        "Start a Heretic decensoring/abliteration job in the background on the machine "
        "running Hermes. Heretic modifies a Hugging Face model id or a local model folder "
        "to suppress refusals, then saves the merged model. Returns immediately with a "
        "job_id; a run typically takes 30-90+ minutes on a GPU. Use heretic_status to poll. "
        "Requires heretic-llm installed and HERETIC_BIN set if 'heretic' is not on PATH. "
        "Use device='cpu' on a CPU-only host and keep the model small. Only one job runs "
        "at a time. This does not import the result into LM Studio or switch the Hermes model."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "model": {
                "type": "string",
                "description": (
                    "Hugging Face repo id (for example Qwen/Qwen3-4B-Instruct-2507) or an "
                    "absolute path to a local Hugging Face model directory."
                ),
            },
            "save_directory": {
                "type": "string",
                "description": (
                    "Absolute output folder for the merged model. Must not already contain "
                    "files. Defaults to ~/models/<model>-decensored."
                ),
            },
            "n_trials": {
                "type": "integer",
                "minimum": 1,
                "maximum": 10000,
                "default": 100,
                "description": "Heretic optimization trials. Heretic's default is 100; fewer is faster and rougher.",
            },
            "batch_size": {
                "type": "integer",
                "minimum": 0,
                "maximum": 512,
                "default": 0,
                "description": (
                    "0 lets Heretic benchmark batch sizes, which is slow on small GPUs. "
                    "Set 8-32 to skip the sweep; 16 is a safe start on an 8 GB card."
                ),
            },
            "device": {
                "type": "string",
                "enum": ["auto", "cpu"],
                "default": "auto",
                "description": (
                    "Use 'cpu' on a CPU-only host; it sets device_map=cpu and batch_size=1. "
                    "CPU runs are only realistic for 0.6B-1.5B models with low n_trials."
                ),
            },
            "quantization": {
                "type": "string",
                "enum": ["none", "bnb_4bit"],
                "default": "none",
                "description": (
                    "Load the base model in 4-bit to fit small GPUs. GPU only; do not use "
                    "on a CPU-only host. Merging a quantized model needs roughly 3x the "
                    "parameter count in system RAM."
                ),
            },
        },
        "required": ["model"],
        "additionalProperties": False,
    },
}

STATUS = {
    "name": "heretic_status",
    "description": (
        "Poll a Heretic job started with heretic_start. Omit job_id for the most recent "
        "job. Returns status (running/succeeded/failed/cancelled/interrupted), the output "
        "folder, whether the model was saved, and the tail of the Heretic log."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "job_id": {
                "type": "string",
                "description": "Job id returned by heretic_start. Omit to use the latest job.",
            },
            "tail_lines": {
                "type": "integer",
                "minimum": 1,
                "maximum": 200,
                "default": 40,
                "description": "Number of log lines to include.",
            },
        },
        "additionalProperties": False,
    },
}

CANCEL = {
    "name": "heretic_cancel",
    "description": (
        "Stop a running Heretic job and its child process. Omit job_id for the most recent "
        "job. The partially saved model is not deleted."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "job_id": {
                "type": "string",
                "description": "Job id returned by heretic_start. Omit to use the latest job.",
            },
        },
        "additionalProperties": False,
    },
}
