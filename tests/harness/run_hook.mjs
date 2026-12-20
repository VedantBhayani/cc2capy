// Test harness: runs one Capy hook event against a generated hooks.ts, the way Capy's hook
// runner behaves (as observed in Capy desktop 0.12.1): handlers in registration order,
// `match` filtering for tool events, input merging, stop at the first block, thrown errors
// become warnings (or a block when onFailure is "block" on beforeTool/userPrompt).
//
// usage: node run_hook.mjs <plugin dir> <event> <payload json> <repo dir> <plugin data dir>

import { spawn } from "node:child_process";
import { pathToFileURL } from "node:url";
import { join } from "node:path";

const [pluginDir, event, payloadJson, repoDir, pluginDataDir] = process.argv.slice(2);

const exec = (command, args = [], opts = {}) =>
  new Promise((resolve) => {
    const cwd = typeof opts.cwd === "string" && opts.cwd.length > 0 ? opts.cwd : repoDir;
    const timeoutMs = typeof opts.timeoutMs === "number" && opts.timeoutMs > 0 ? Math.floor(opts.timeoutMs) : 15000;
    const env = opts.env ? { ...process.env, ...opts.env } : { ...process.env };
    const child = spawn(command, args.map(String), { cwd, env, stdio: ["pipe", "pipe", "pipe"] });
    let stdout = "";
    let stderr = "";
    let timedOut = false;
    let settled = false;
    const timer = setTimeout(() => { timedOut = true; child.kill("SIGKILL"); }, timeoutMs);
    child.stdout.on("data", (d) => { stdout += d; });
    child.stderr.on("data", (d) => { stderr += d; });
    const finish = (code) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      resolve({ exitCode: typeof code === "number" ? code : 1, stdout, stderr, timedOut });
    };
    child.on("error", (err) => { stderr += String(err && err.message ? err.message : err); finish(127); });
    child.on("close", (code) => finish(code));
    // A hook may exit without reading its input; that is not an error.
    child.stdin.on("error", () => {});
    if (typeof opts.input === "string") child.stdin.write(opts.input);
    child.stdin.end();
  });

const mod = await import(pathToFileURL(join(pluginDir, "hooks.ts")).href);
const plugin = mod.default ?? mod;
const raw = plugin?.hooks?.[event];
const entries = (raw ? (Array.isArray(raw) ? raw : [raw]) : []).map((item, index) =>
  typeof item === "function" ? { id: event + "-" + (index + 1), run: item } : item,
);
const ctx = { repoDir, machineKind: "cloud", threadCode: "TEST-1", pluginDataDir, exec };

let payload = JSON.parse(payloadJson);
const out = { matchedIds: [], blocked: false, blockReason: undefined, contexts: [], updatedInput: undefined, warnings: [] };
for (const entry of entries) {
  if ((event === "beforeTool" || event === "afterTool") && entry.match && entry.match.length > 0 && !entry.match.includes(payload.tool)) continue;
  out.matchedIds.push(entry.id);
  try {
    const result = await entry.run(payload, ctx);
    if (result && typeof result === "object") {
      if (typeof result.context === "string" && result.context.length > 0) out.contexts.push(result.context);
      if (event === "beforeTool" && result.input && typeof result.input === "object") {
        const merged = { ...payload.input, ...result.input };
        payload = { ...payload, input: merged };
        out.updatedInput = merged;
      }
      if ((event === "beforeTool" || event === "userPrompt" || event === "stop") && typeof result.block === "string" && result.block.length > 0) {
        out.blocked = true;
        out.blockReason = result.block;
        break;
      }
    }
  } catch (err) {
    const message = err && err.message ? err.message : String(err);
    out.warnings.push({ hookId: entry.id, message });
    if (entry.onFailure === "block" && (event === "beforeTool" || event === "userPrompt")) {
      out.blocked = true;
      out.blockReason = "Hook " + entry.id + " failed: " + message;
      break;
    }
  }
}
process.stdout.write(JSON.stringify(out));
