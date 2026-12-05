import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createHereticJobs } from "./jobs.js";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const jobs = createHereticJobs();

const START_SCHEMA = {
  type: "object",
  properties: {
    model: {
      type: "string",
      description:
        "Hugging Face repo id (for example Qwen/Qwen3-4B-Instruct-2507) or an " +
        "absolute path to a local Hugging Face model directory.",
    },
    save_directory: {
      type: "string",
      description:
        "Absolute output folder for the merged model. Must not already contain " +
        "files. Defaults to ~/models/<model>-decensored.",
    },
    n_trials: {
      type: "integer",
      minimum: 1,
      maximum: 10000,
      default: 100,
      description:
        "Heretic optimization trials. Heretic's default is 100; fewer is faster " +
        "and rougher.",
    },
    batch_size: {
      type: "integer",
      minimum: 0,
      maximum: 512,
      default: 0,
      description:
        "0 lets Heretic benchmark batch sizes, which is slow on small GPUs. " +
        "Set 8-32 to skip the sweep; 16 is a safe start on an 8 GB card.",
    },
    device: {
      type: "string",
      enum: ["auto", "cpu"],
      default: "auto",
      description:
        "Use 'cpu' on a CPU-only host; it sets device_map=cpu and batch_size=1. " +
        "CPU runs are only realistic for 0.6B-1.5B models with low n_trials.",
    },
    quantization: {
      type: "string",
      enum: ["none", "bnb_4bit"],
      default: "none",
      description:
        "Load the base model in 4-bit to fit small GPUs. GPU only; do not use " +
        "on a CPU-only host. Merging a quantized model needs roughly 3x the " +
        "parameter count in system RAM.",
    },
  },
  required: ["model"],
  additionalProperties: false,
};

const STATUS_SCHEMA = {
  type: "object",
  properties: {
    job_id: {
      type: "string",
      description: "Job id returned by heretic_start. Omit to use the latest job.",
    },
    tail_lines: {
      type: "integer",
      minimum: 1,
      maximum: 200,
      default: 40,
      description: "Number of log lines to include.",
    },
  },
  additionalProperties: false,
};

const CANCEL_SCHEMA = {
  type: "object",
  properties: {
    job_id: {
      type: "string",
      description: "Job id returned by heretic_start. Omit to use the latest job.",
    },
  },
  additionalProperties: false,
};

const START_DESCRIPTION =
  "Start a Heretic decensoring/abliteration job in the background on the machine " +
  "running OpenCode. Heretic modifies a Hugging Face model id or a local model " +
  "folder to suppress refusals, then saves the merged model. Returns immediately " +
  "with a job_id; a run typically takes 30-90+ minutes on a GPU. Use " +
  "heretic_status to poll. Requires heretic-llm installed and HERETIC_BIN set if " +
  "'heretic' is not on PATH. Use device='cpu' on a CPU-only host and keep the " +
  "model small. Only one job runs at a time. This does not import the result " +
  "into LM Studio or switch the OpenCode model.";

const STATUS_DESCRIPTION =
  "Poll a Heretic job started with heretic_start. Omit job_id for the most recent " +
  "job. Returns status (running/succeeded/failed/cancelled/interrupted), the " +
  "output folder, whether the model was saved, and the tail of the Heretic log.";

const CANCEL_DESCRIPTION =
  "Stop a running Heretic job and its child process. Omit job_id for the most " +
  "recent job. The partially saved model is not deleted.";

function toolResult(value) {
  return { content: JSON.stringify(value) };
}

async function run(operation) {
  try {
    return toolResult(await operation());
  } catch (error) {
    return toolResult({
      error: `${error?.name || "Error"}: ${error?.message || String(error)}`,
    });
  }
}

export async function register(ctx) {
  await ctx.tool.transform((editor) => {
    editor.add({
      name: "heretic_start",
      description: START_DESCRIPTION,
      input: START_SCHEMA,
      execute: (input) => run(() => jobs.start(input)),
    });
    editor.add({
      name: "heretic_status",
      description: STATUS_DESCRIPTION,
      input: STATUS_SCHEMA,
      execute: (input) => run(() => jobs.status(input)),
    });
    editor.add({
      name: "heretic_cancel",
      description: CANCEL_DESCRIPTION,
      input: CANCEL_SCHEMA,
      execute: (input) => run(() => jobs.cancel(input)),
    });
  });

  const skillPath = path.join(HERE, "skills", "heretic", "SKILL.md");
  const content = fs.readFileSync(skillPath, "utf8");
  await ctx.skill.transform((editor) => {
    editor.add({
      id: "heretic",
      name: "Heretic",
      description:
        "Decensor or abliterate a model with Heretic on the machine running " +
        "OpenCode. Use when the user asks to uncensor, decensor, abliterate, " +
        "remove refusals from, or otherwise modify a local or Hugging Face model " +
        "and save the merged result.",
      path: skillPath,
      content,
      autoinvoke: true,
    });
  });
}
