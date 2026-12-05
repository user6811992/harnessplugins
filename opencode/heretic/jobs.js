import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import crypto from "node:crypto";
import { spawn, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const RUNNER = fileURLToPath(new URL("./runner.mjs", import.meta.url));
const LOG_TAIL_BYTES = 16000;
const JOB_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$/;
const ANSI_RE = /\x1b\[[0-9;?]*[ -/]*[@-~]/g;
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function nowSeconds() {
  return Date.now() / 1000;
}

function defaultJobsRoot() {
  return path.join(os.homedir(), ".heretic", "opencode-jobs");
}

function readJson(file) {
  try {
    return JSON.parse(fs.readFileSync(file, "utf8"));
  } catch {
    return null;
  }
}

function writeJson(file, value) {
  const tmp = `${file}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(value), "utf8");
  try {
    fs.renameSync(tmp, file);
  } catch {
    fs.rmSync(file, { force: true });
    fs.renameSync(tmp, file);
  }
}

function isExecutable(file) {
  try {
    if (!fs.statSync(file).isFile()) return false;
    if (process.platform !== "win32") fs.accessSync(file, fs.constants.X_OK);
    return true;
  } catch {
    return false;
  }
}

function which(command) {
  if (!command) return null;
  if (command.includes("/") || command.includes("\\")) {
    const direct = path.resolve(command);
    return isExecutable(direct) ? direct : null;
  }

  const dirs = String(process.env.PATH || "")
    .split(path.delimiter)
    .map((dir) => dir.replace(/^"|"$/g, ""))
    .filter(Boolean);
  const exts =
    process.platform === "win32"
      ? (process.env.PATHEXT || ".EXE;.CMD;.BAT;.COM").split(";").filter(Boolean)
      : [""];

  for (const dir of dirs) {
    const direct = path.join(dir, command);
    if (isExecutable(direct)) return direct;
    for (const ext of exts) {
      const candidate = path.join(dir, command + ext);
      if (isExecutable(candidate)) return candidate;
    }
  }
  return null;
}

function findHereticCommand() {
  const raw = String(process.env.HERETIC_BIN || "heretic").trim();
  const found = which(raw);
  if (found) return [found];

  const expanded = raw.startsWith("~") ? path.join(os.homedir(), raw.slice(1)) : raw;
  if (isExecutable(expanded)) return [path.resolve(expanded)];

  throw new Error(
    `Heretic executable not found: ${raw}. Install heretic-llm or set HERETIC_BIN ` +
      "to the full path of the heretic executable.",
  );
}

function findRuntime() {
  const explicit = String(process.env.HERETIC_RUNTIME || "").trim();
  if (explicit) return explicit;

  const base = path.basename(process.execPath).toLowerCase();
  if (/^(node|bun)(\.exe)?$/.test(base)) return process.execPath;

  const found = which("node") || which("bun");
  if (found) return found;

  throw new Error(
    "Could not find Node.js or Bun to run the background Heretic runner. " +
      "Set HERETIC_RUNTIME to the full path of node.exe or bun.exe.",
  );
}

function validateModel(value) {
  if (typeof value !== "string" || !value.trim()) throw new Error("model is required");
  const model = value.trim();
  if (model.startsWith("-")) throw new Error("model must be a Hugging Face id or path, not a flag");
  if (model.length > 500) throw new Error("model is too long");
  return model;
}

function validateInteger(value, fallback, name, min, max) {
  const number = value === undefined || value === null || value === "" ? fallback : Number(value);
  if (!Number.isInteger(number)) throw new Error(`${name} must be an integer`);
  if (number < min || number > max) throw new Error(`${name} must be between ${min} and ${max}`);
  return number;
}

function validateDevice(value) {
  const device = String(value || "auto");
  if (device !== "auto" && device !== "cpu") throw new Error("device must be 'auto' or 'cpu'");
  return device;
}

function validateQuantization(value) {
  const quantization = String(value || "none");
  if (quantization !== "none" && quantization !== "bnb_4bit") {
    throw new Error("quantization must be 'none' or 'bnb_4bit'");
  }
  return quantization;
}

function slug(model) {
  const base = String(model).replace(/[\\/]+$/, "").split(/[\\/]/).pop() || "model";
  const cleaned = base.replace(/[^A-Za-z0-9._-]+/g, "-").replace(/^-+|-+$/g, "");
  return (cleaned || "model").slice(0, 64);
}

function expandHome(value) {
  if (value === "~") return os.homedir();
  if (value.startsWith("~/") || value.startsWith("~\\")) return path.join(os.homedir(), value.slice(1));
  return value;
}

function defaultSaveDirectory(model) {
  const base = path.join(os.homedir(), "models");
  const name = `${slug(model)}-decensored`;
  let folder = path.join(base, name);
  if (fs.existsSync(folder)) {
    const date = new Date();
    const pad = (number) => String(number).padStart(2, "0");
    const stamp =
      `${date.getFullYear()}${pad(date.getMonth() + 1)}${pad(date.getDate())}-` +
      `${pad(date.getHours())}${pad(date.getMinutes())}${pad(date.getSeconds())}`;
    folder = path.join(base, `${name}-${stamp}`);
  }
  return folder;
}

function resolveSaveDirectory(value, model) {
  const raw = value ? String(value).trim() : "";
  let folder = raw ? path.resolve(expandHome(raw)) : defaultSaveDirectory(model);
  folder = path.resolve(folder);
  if (fs.existsSync(folder)) {
    if (!fs.statSync(folder).isDirectory()) {
      throw new Error(`save_directory is not a directory: ${folder}`);
    }
    if (fs.readdirSync(folder).length > 0) {
      throw new Error(`save_directory is not empty: ${folder}`);
    }
  }
  fs.mkdirSync(folder, { recursive: true });
  return folder;
}

function newJobId(model) {
  const date = new Date();
  const pad = (number) => String(number).padStart(2, "0");
  const stamp =
    `${date.getFullYear()}${pad(date.getMonth() + 1)}${pad(date.getDate())}-` +
    `${pad(date.getHours())}${pad(date.getMinutes())}${pad(date.getSeconds())}`;
  return `${stamp}-${slug(model).slice(0, 48)}-${crypto.randomBytes(2).toString("hex")}`;
}

function modelSaved(job) {
  const saveDirectory = job.save_directory;
  if (typeof saveDirectory !== "string" || !saveDirectory) return false;
  const folder = path.resolve(saveDirectory);
  try {
    if (!fs.statSync(path.join(folder, "config.json")).isFile()) return false;
    return fs.readdirSync(folder, { withFileTypes: true }).some((entry) => {
      if (!entry.isFile()) return false;
      if (![".safetensors", ".bin", ".gguf"].includes(path.extname(entry.name).toLowerCase())) {
        return false;
      }
      return fs.statSync(path.join(folder, entry.name)).size > 0;
    });
  } catch {
    return false;
  }
}

function savedSize(job) {
  const saveDirectory = job.save_directory;
  if (typeof saveDirectory !== "string" || !saveDirectory) return 0;
  const walk = (folder) => {
    let total = 0;
    try {
      for (const entry of fs.readdirSync(folder, { withFileTypes: true })) {
        const child = path.join(folder, entry.name);
        try {
          if (entry.isDirectory()) total += walk(child);
          else if (entry.isFile()) total += fs.statSync(child).size;
        } catch {
          // Ignore files that disappear while measuring.
        }
      }
    } catch {
      // Ignore an unreadable output folder.
    }
    return total;
  };
  return walk(path.resolve(saveDirectory));
}

function tail(file, maxBytes) {
  let fd;
  try {
    fd = fs.openSync(file, "r");
    const size = fs.fstatSync(fd).size;
    const start = Math.max(0, size - maxBytes);
    const buffer = Buffer.alloc(size - start);
    fs.readSync(fd, buffer, 0, buffer.length, start);
    return buffer
      .toString("utf8")
      .replace(ANSI_RE, "")
      .replace(/\r\n/g, "\n")
      .replace(/\r/g, "\n");
  } catch {
    return "";
  } finally {
    if (fd !== undefined) {
      try {
        fs.closeSync(fd);
      } catch {
        // Ignore close errors.
      }
    }
  }
}

function lastLine(text) {
  const lines = text.split("\n").map((line) => line.trim()).filter(Boolean);
  return lines.length ? lines[lines.length - 1].slice(-500) : "";
}

function iso(timestamp) {
  if (typeof timestamp !== "number" || !Number.isFinite(timestamp)) return null;
  const date = new Date(timestamp * 1000);
  const pad = (number) => String(number).padStart(2, "0");
  const offset = -date.getTimezoneOffset();
  const sign = offset >= 0 ? "+" : "-";
  const absolute = Math.abs(offset);
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}` +
    `${sign}${pad(Math.floor(absolute / 60))}:${pad(absolute % 60)}`
  );
}

function pidAlive(pid) {
  if (!Number.isInteger(pid) || pid <= 0) return false;
  if (process.platform === "win32") {
    const result = spawnSync("tasklist", ["/FI", `PID eq ${pid}`, "/NH"], {
      encoding: "utf8",
      windowsHide: true,
    });
    return result.status === 0 && String(result.stdout || "").includes(String(pid));
  }
  try {
    process.kill(pid, 0);
    return true;
  } catch (error) {
    return error.code === "EPERM";
  }
}

export function createHereticJobs(options = {}) {
  const jobsRoot = path.resolve(options.jobsRoot || process.env.HERETIC_JOBS_DIR || defaultJobsRoot());
  const commandFor = options.hereticCommand || findHereticCommand;
  let starting = false;

  function jobDir(jobId) {
    if (typeof jobId !== "string" || !JOB_RE.test(jobId)) {
      throw new Error(`invalid job id: ${JSON.stringify(jobId)}`);
    }
    const root = path.resolve(jobsRoot);
    const folder = path.resolve(root, jobId);
    if (path.dirname(folder) !== root) {
      throw new Error(`invalid job id: ${JSON.stringify(jobId)}`);
    }
    return folder;
  }

  function jobs() {
    if (!fs.existsSync(jobsRoot)) return [];
    const found = [];
    for (const entry of fs.readdirSync(jobsRoot, { withFileTypes: true })) {
      if (!entry.isDirectory()) continue;
      const job = readJson(path.join(jobsRoot, entry.name, "job.json"));
      if (
        job &&
        typeof job === "object" &&
        job.job_id === entry.name &&
        JOB_RE.test(job.job_id)
      ) {
        found.push(job);
      }
    }
    return found;
  }

  function latestJob() {
    const found = jobs();
    if (!found.length) return null;
    return found.reduce((latest, job) =>
      (job.started_at || 0) > (latest.started_at || 0) ? job : latest,
    );
  }

  function selectJob(jobId) {
    if (jobId) {
      const job = readJson(path.join(jobDir(String(jobId)), "job.json"));
      if (!job || typeof job !== "object") throw new Error(`job not found: ${jobId}`);
      return job;
    }
    return latestJob();
  }

  function deriveStatus(job) {
    const result = readJson(path.join(jobDir(job.job_id), "result.json"));
    if (result && typeof result === "object") {
      if (result.cancelled) return "cancelled";
      if (result.exit_code === 0) return modelSaved(job) ? "succeeded" : "failed";
      return "failed";
    }
    if (pidAlive(Number(job.pid) || 0)) return "running";
    const started = job.started_at;
    if (!job.pid && typeof started === "number" && nowSeconds() - started < 30) return "running";
    return "interrupted";
  }

  function activeJob() {
    const found = jobs().sort((a, b) => (b.started_at || 0) - (a.started_at || 0));
    return found.find((job) => deriveStatus(job) === "running") || null;
  }

  function start(args = {}) {
    if (starting) throw new Error("Another Heretic start is already in progress.");
    starting = true;
    let createdDir = null;

    try {
      const model = validateModel(args.model);
      const nTrials = validateInteger(args.n_trials, 100, "n_trials", 1, 10000);
      const batchSize = validateInteger(args.batch_size, 0, "batch_size", 0, 512);
      const device = validateDevice(args.device);
      const quantization = validateQuantization(args.quantization);
      if (device === "cpu" && quantization === "bnb_4bit") {
        throw new Error("bnb_4bit needs a GPU; use quantization='none' with device='cpu'");
      }

      const active = activeJob();
      if (active) {
        return {
          error: "Another Heretic job is already running.",
          job_id: active.job_id,
          status: "running",
          log_tail: tail(path.join(jobDir(active.job_id), "heretic.log"), 2000),
        };
      }

      const binary = commandFor();
      const saveDirectory = resolveSaveDirectory(args.save_directory, model);
      fs.mkdirSync(jobsRoot, { recursive: true });

      const jobId = newJobId(model);
      const folder = path.join(jobsRoot, jobId);
      fs.mkdirSync(folder, { recursive: false });
      createdDir = folder;

      const command = [
        ...binary,
        "--model",
        model,
        "--model-action",
        "save",
        "--save-directory",
        saveDirectory,
        "--export-strategy",
        "merge",
        "--trial-index",
        "0",
        "--checkpoint-action",
        "restart",
        "--n-trials",
        String(nTrials),
        "--quantization",
        quantization,
      ];
      if (batchSize) {
        command.push("--batch-size", String(batchSize));
      } else if (device === "cpu") {
        command.push("--device-map", "cpu", "--batch-size", "1");
      }
      if (device === "cpu" && batchSize) command.push("--device-map", "cpu");

      const job = {
        job_id: jobId,
        model,
        save_directory: saveDirectory,
        n_trials: nTrials,
        batch_size: batchSize,
        device,
        quantization,
        pid: null,
        started_at: nowSeconds(),
        log_path: path.join(folder, "heretic.log"),
      };

      writeJson(path.join(folder, "command.json"), { command });
      writeJson(path.join(folder, "job.json"), job);

      const runtime = findRuntime();
      const child = spawn(runtime, [RUNNER, folder], {
        cwd: folder,
        detached: true,
        windowsHide: true,
        stdio: "ignore",
        env: { ...process.env, PYTHONUNBUFFERED: "1" },
      });
      child.on("error", (error) => {
        try {
          const resultPath = path.join(folder, "result.json");
          if (!fs.existsSync(resultPath)) {
            writeJson(resultPath, {
              exit_code: null,
              error: `${error.name}: ${error.message}`,
              finished_at: nowSeconds(),
            });
          }
        } catch {
          // Ignore failures while recording a spawn error.
        }
      });
      child.unref();

      if (!child.pid) throw new Error("Could not start the Heretic runner.");
      job.pid = child.pid;
      writeJson(path.join(folder, "job.json"), job);

      return {
        job_id: jobId,
        status: "running",
        pid: child.pid,
        model,
        save_directory: saveDirectory,
        n_trials: nTrials,
        batch_size: batchSize,
        device,
        quantization,
        log_path: path.join(folder, "heretic.log"),
        message:
          "Heretic started in the background. Reply to the user now, then use " +
          "heretic_status to poll; do not wait for the run in one tool call.",
      };
    } catch (error) {
      if (createdDir && fs.existsSync(createdDir)) {
        try {
          const resultPath = path.join(createdDir, "result.json");
          if (!fs.existsSync(resultPath)) {
            writeJson(resultPath, {
              exit_code: null,
              error: `${error.name || "Error"}: ${error.message || String(error)}`,
              finished_at: nowSeconds(),
            });
          }
        } catch {
          // Ignore failures while recording the start error.
        }
      }
      throw error;
    } finally {
      starting = false;
    }
  }

  function status(args = {}) {
    const job = selectJob(args.job_id);
    if (!job) return { error: "No Heretic jobs found yet." };

    const tailLines = validateInteger(args.tail_lines, 40, "tail_lines", 1, 200);
    const folder = jobDir(job.job_id);
    const result = readJson(path.join(folder, "result.json")) || {};
    const state = deriveStatus(job);
    const logText = tail(path.join(folder, "heretic.log"), LOG_TAIL_BYTES);
    const logTail = logText.split("\n").slice(-tailLines).join("\n");
    const saved = modelSaved(job);

    const payload = {
      job_id: job.job_id,
      status: state,
      model: job.model,
      save_directory: job.save_directory,
      n_trials: job.n_trials,
      batch_size: job.batch_size,
      device: job.device,
      quantization: job.quantization,
      started_at: iso(job.started_at),
      elapsed_seconds:
        typeof job.started_at === "number"
          ? Math.max(
              0,
              Math.round(
                (typeof result.finished_at === "number" ? result.finished_at : nowSeconds()) -
                  job.started_at,
              ),
            )
          : null,
      exit_code: result.exit_code,
      saved_model: saved,
      saved_size_bytes: saved ? savedSize(job) : 0,
      last_log_line: lastLine(logTail),
      log_tail: logTail,
    };

    if (result.error) payload.error = result.error;
    if (state === "failed" && !saved) {
      payload.hint =
        "Check log_tail. Common causes: no compatible GPU/PyTorch, a gated model " +
        "without HF_TOKEN, or not enough RAM/VRAM.";
    }
    return payload;
  }

  async function cancel(args = {}) {
    const job = selectJob(args.job_id);
    if (!job) return { error: "No Heretic jobs found yet." };

    const state = deriveStatus(job);
    if (state !== "running") {
      return {
        job_id: job.job_id,
        status: state,
        message: "Job is not running; nothing to cancel.",
      };
    }

    const pid = Number(job.pid) || 0;
    if (pid <= 0) throw new Error("job has no pid");

    if (process.platform === "win32") {
      spawnSync("taskkill", ["/PID", String(pid), "/T", "/F"], { windowsHide: true });
    } else {
      try {
        process.kill(-pid, "SIGTERM");
      } catch (error) {
        if (error.code !== "ESRCH") throw error;
      }
      const deadline = Date.now() + 8000;
      while (Date.now() < deadline && pidAlive(pid)) await sleep(200);
      if (pidAlive(pid)) {
        try {
          process.kill(-pid, "SIGKILL");
        } catch {
          // Process already gone.
        }
      }
    }

    writeJson(path.join(jobDir(job.job_id), "result.json"), {
      cancelled: true,
      exit_code: null,
      finished_at: nowSeconds(),
    });

    return {
      job_id: job.job_id,
      status: "cancelled",
      save_directory: job.save_directory,
      message: "Heretic was stopped. A partially saved model, if any, was left in place.",
    };
  }

  return { jobsRoot, start, status, cancel };
}
