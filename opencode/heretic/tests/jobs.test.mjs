import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import assert from "node:assert/strict";
import { createHereticJobs } from "../jobs.js";

const FAKE_HERETIC = `
import fs from "node:fs";
import path from "node:path";

const args = process.argv.slice(2);
const save = args[args.indexOf("--save-directory") + 1];
const delay = Number(process.env.FAKE_HERETIC_DELAY || "0");
console.log("fake heretic starting");
if (delay) await new Promise((resolve) => setTimeout(resolve, delay * 1000));
fs.mkdirSync(save, { recursive: true });
fs.writeFileSync(path.join(save, "config.json"), "{}", "utf8");
fs.writeFileSync(path.join(save, "model.safetensors"), "weights", "utf8");
console.log("fake heretic done");
`;

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function makeManager(t, overrides = {}) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "opencode-heretic-"));
  const fake = path.join(root, "fake-heretic.mjs");
  fs.writeFileSync(fake, FAKE_HERETIC, "utf8");
  const jobsRoot = path.join(root, "jobs");
  const manager = createHereticJobs({
    jobsRoot,
    hereticCommand: () => [process.execPath, fake],
    ...overrides,
  });
  t.after(() => {
    try {
      fs.rmSync(root, { recursive: true, force: true });
    } catch {
      // A detached process may still hold a log handle on Windows.
    }
  });
  return { root, fake, jobsRoot, manager };
}

async function waitFor(manager, jobId, timeout = 15000) {
  const deadline = Date.now() + timeout;
  let last;
  while (Date.now() < deadline) {
    last = manager.status({ job_id: jobId, tail_lines: 10 });
    if (["succeeded", "failed", "cancelled", "interrupted"].includes(last.status)) return last;
    await sleep(100);
  }
  assert.fail(`job did not finish: ${JSON.stringify(last)}`);
}

test("start, record the command, and save a model", async (t) => {
  const { root, jobsRoot, manager } = makeManager(t);
  const saveDirectory = path.join(root, "out");

  const response = manager.start({
    model: "fake/model",
    save_directory: saveDirectory,
    n_trials: 1,
    batch_size: 16,
    device: "cpu",
    quantization: "none",
  });
  assert.ok(response.job_id, JSON.stringify(response));

  const command = JSON.parse(
    fs.readFileSync(path.join(jobsRoot, response.job_id, "command.json"), "utf8"),
  ).command;
  for (const flag of ["--model-action", "--save-directory", "--export-strategy", "--trial-index"]) {
    assert.ok(command.includes(flag), `missing ${flag}`);
  }
  assert.ok(command.includes("merge"));
  assert.ok(command.includes("save"));
  assert.ok(command.includes("--device-map"));
  assert.ok(command.includes("cpu"));
  assert.ok(command.includes("--batch-size"));
  assert.ok(command.includes("16"));

  const result = await waitFor(manager, response.job_id);
  assert.equal(result.status, "succeeded", JSON.stringify(result));
  assert.equal(result.device, "cpu");
  assert.equal(result.batch_size, 16);
  assert.equal(result.saved_model, true);
  assert.ok(result.saved_size_bytes > 0);
  assert.ok(fs.existsSync(path.join(saveDirectory, "config.json")));
});

test("cancel a running job", async (t) => {
  const { root, manager } = makeManager(t);
  const previous = process.env.FAKE_HERETIC_DELAY;
  process.env.FAKE_HERETIC_DELAY = "30";
  t.after(() => {
    if (previous === undefined) delete process.env.FAKE_HERETIC_DELAY;
    else process.env.FAKE_HERETIC_DELAY = previous;
  });

  const response = manager.start({
    model: "fake/model",
    save_directory: path.join(root, "cancelled"),
    n_trials: 1,
  });
  assert.ok(response.job_id, JSON.stringify(response));
  t.after(async () => {
    try {
      await manager.cancel({ job_id: response.job_id });
    } catch {
      // Best-effort cleanup.
    }
  });

  await sleep(500);
  const running = manager.status({ job_id: response.job_id });
  assert.equal(running.status, "running", JSON.stringify(running));

  const cancelled = await manager.cancel({ job_id: response.job_id });
  assert.equal(cancelled.status, "cancelled", JSON.stringify(cancelled));

  const final = manager.status({ job_id: response.job_id });
  assert.equal(final.status, "cancelled", JSON.stringify(final));
});

test("rejects path traversal job ids", (t) => {
  const { manager } = makeManager(t);
  assert.throws(() => manager.status({ job_id: "../outside" }), /invalid job id/);
});

test("rejects bnb_4bit on CPU", (t) => {
  const { manager } = makeManager(t);
  assert.throws(
    () =>
      manager.start({
        model: "fake/model",
        device: "cpu",
        quantization: "bnb_4bit",
      }),
    /GPU/,
  );
});

test("reports a missing heretic executable", (t) => {
  const { jobsRoot, manager } = makeManager(t, {
    hereticCommand: () => {
      throw new Error("Heretic executable not found");
    },
  });
  assert.throws(() => manager.start({ model: "fake/model" }), /Heretic executable not found/);
  assert.equal(fs.existsSync(jobsRoot), false);
});

test("refuses a non-empty save directory", (t) => {
  const { root, manager } = makeManager(t);
  const saveDirectory = path.join(root, "occupied");
  fs.mkdirSync(saveDirectory);
  fs.writeFileSync(path.join(saveDirectory, "keep.txt"), "keep", "utf8");

  assert.throws(
    () => manager.start({ model: "fake/model", save_directory: saveDirectory }),
    /not empty/,
  );
});
