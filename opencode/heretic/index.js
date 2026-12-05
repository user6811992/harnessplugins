import { Plugin } from "@opencode/plugin";
import { register } from "./register.js";

export default Plugin.define({
  id: "heretic",
  setup: register,
});
