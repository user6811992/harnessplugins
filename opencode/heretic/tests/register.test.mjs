import test from "node:test";
import assert from "node:assert/strict";
import { register } from "../register.js";

test("registers the three tools and the bundled skill", async () => {
  const tools = new Map();
  const skills = new Map();
  const ctx = {
    tool: {
      transform: async (callback) => {
        callback({ add: (tool) => tools.set(tool.name, tool) });
      },
    },
    skill: {
      transform: async (callback) => {
        callback({ add: (skill) => skills.set(skill.id, skill) });
      },
    },
  };

  await register(ctx);

  assert.deepEqual([...tools.keys()].sort(), [
    "heretic_cancel",
    "heretic_start",
    "heretic_status",
  ]);
  assert.equal(tools.get("heretic_start").input.required[0], "model");
  assert.match(tools.get("heretic_start").description, /OpenCode/);
  assert.equal(tools.get("heretic_start").input.additionalProperties, false);

  assert.equal(skills.size, 1);
  assert.equal(skills.get("heretic").autoinvoke, true);
  assert.match(skills.get("heretic").content, /Heretic decensoring/);
});
