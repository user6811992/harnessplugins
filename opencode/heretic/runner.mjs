import fs from "node:fs";
import path from "node:path";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const jobDirectory = process.argv[2];

if (!jobDirectory) process.exit(2);

const logPath = path.join(jobDirectory, "heretic.log");
const resultPath = path.join(jobDirectory, "result.json");

function append(text) {
  try {
    fs.appendFileSync(logPath, text, "utf8");
  } catch {
    // Logging must not stop the run.
  }
}

function writeResult(exitCode, error, durationSeconds) {
  if (fs.existsSync(resultPath)) return; // A cancel already recorded the outcome.
  const payload = {
    exit_code: exitCode,
    finished_at: Date.now() / 1000,
    duration_seconds: Math.round(durationSeconds * 10) / 10,
  };
  if (error) payload.error = error;
  const tmp = `${resultPath}.tmp`;
  try {
    fs.writeFileSync(tmp, JSON.stringify(payload), "utf8");
    try {
      fs.renameSync(tmp, resultPath);
    } catch {
      fs.rmSync(resultPath, { force: true });
      fs.renameSync(tmp, resultPath);
    }
  } catch (writeError) {
    append(`\n[runner] cannot write result.json: ${writeError.message}\n`);
  }
}

let command;
try {
  const parsed = JSON.parse(fs.readFileSync(path.join(jobDirectory, "command.json"), "utf8"));
  command = parsed.command;
  if (!Array.isArray(command) || command.length === 0) throw new Error("empty command");
} catch (error) {
  append(`\n[runner] cannot read command.json: ${error.name}: ${error.message}\n`);
  writeResult(null, `${error.name}: ${error.message}`, 0);
  process.exit(2);
}

if (process.platform === "win32" && process.env.HERETIC_PYTHON) {
  command = [
    process.env.HERETIC_PYTHON,
    path.join(HERE, "heretic_headless.py"),
    ...command.slice(1),
  ];
}

const started = Date.now() / 1000;
append(`\n[runner] ${new Date().toLocaleString()} starting Heretic\n`);

let logFd;
try {
  logFd = fs.openSync(logPath, "a");
} catch (error) {
  writeResult(null, `${error.name}: ${error.message}`, 0);
  process.exit(1);
}

let settled = false;
function finish(exitCode, error) {
  if (settled) return;
  settled = true;
  writeResult(exitCode, error, Date.now() / 1000 - started);
  process.exit(exitCode === 0 ? 0 : 1);
}

let child;
try {
  const needsShell = process.platform === "win32" && /\.(cmd|bat)$/i.test(command[0]);
  child = spawn(command[0], command.slice(1), {
    cwd: jobDirectory,
    stdio: ["ignore", logFd, logFd],
    env: process.env,
    windowsHide: true,
    shell: needsShell,
  });
} catch (error) {
  finish(null, `${error.name}: ${error.message}`);
}

try {
  fs.closeSync(logFd);
} catch {
  // The child holds its own copy of the descriptor.
}

child.on("error", (error) => {
  append(`\n[runner] failed: ${error.name}: ${error.message}\n`);
  finish(null, `${error.name}: ${error.message}`);
});

child.on("exit", (code, signal) => {
  const exitCode = typeof code === "number" ? code : 1;
  if (signal) append(`\n[runner] Heretic terminated by ${signal}\n`);
  finish(exitCode, null);
});
