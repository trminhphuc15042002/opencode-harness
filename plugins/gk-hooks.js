// gk-hooks - OpenCode V2 port. Forwards AI-session hook events to GitKraken CLI (gk.exe).
import { spawn } from "node:child_process";

const EVENTS = new Set(["permission.asked","permission.replied","session.compacted","session.created","session.deleted","session.error","session.idle","session.status","session.updated","tool.execute.after","tool.execute.before"]);
const EXECUTABLE = "C:/Users/trmin/AppData/Local/GitKrakenCLI/gk.exe";
const MAX_HOOK_INPUT_BYTES = 1024 * 1024;

function getString(value) {
  return typeof value === "string" && value.length > 0 ? value : "";
}
function propsOf(event) {
  return (event && (event.properties || event.data)) || {};
}
function extractSessionID(event) {
  const p = propsOf(event);
  return (
    getString(p?.info?.id) ||
    getString(p?.sessionID) ||
    getString(p?.sessionId) ||
    getString(p?.session_id) ||
    getString(p?.id) ||
    getString(event?.sessionID) ||
    getString(event?.sessionId) ||
    getString(event?.session_id) ||
    getString(event?.session?.id) ||
    getString(event?.id)
  );
}
function extractToolName(payload) {
  const e = payload && payload.event;
  return (
    getString(e?.tool) ||
    getString(e?.input?.tool) ||
    getString(e?.properties?.tool) ||
    getString(e?.properties?.part?.tool) ||
    ""
  );
}
function buildHookInput(eventName, sessionID, cwd, payload) {
  const toolName = extractToolName(payload);
  const hookInput = {
    hook_event_name: eventName,
    session_id: sessionID || "",
    cwd,
    tool_name: toolName || null,
    source: null,
    model: null,
    reason: null,
    agent_id: null,
    agent_type: null,
    hook_payload: payload || null,
  };
  const serialized = JSON.stringify(hookInput);
  const bytes = Buffer.byteLength(serialized, "utf8");
  if (bytes <= MAX_HOOK_INPUT_BYTES) return serialized;
  return JSON.stringify({ ...hookInput, hook_payload: { truncated: true, originalBytes: bytes } });
}
function runHook(eventName, sessionID, cwd, payload) {
  if (!EVENTS.has(eventName)) return;
  try {
    const input = buildHookInput(eventName, sessionID, cwd, payload);
    const child = spawn(EXECUTABLE, ["ai", "hook", "run", "--host", "opencode"], { stdio: ["pipe", "ignore", "ignore"], windowsHide: true });
    child.on("error", () => {});
    child.stdin.on("error", () => {});
    child.stdin.end(input);
    child.unref();
  } catch (_) {}
}

export default {
  id: "gitkraken.hooks",
  async setup(ctx) {
    const cwd = (ctx && ctx.location && ctx.location.directory) || process.cwd();
    const controller = new AbortController();

    if (ctx?.tool?.hook) {
      await ctx.tool.hook("execute.before", (event) => {
        runHook("tool.execute.before", extractSessionID(event), cwd, { event });
      });
      await ctx.tool.hook("execute.after", (event) => {
        runHook("tool.execute.after", extractSessionID(event), cwd, { event });
      });
    }

    if (ctx?.event?.subscribe) {
      void (async () => {
        try {
          for await (const event of ctx.event.subscribe({ signal: controller.signal })) {
            const type = (event && event.type) || "";
            if (!EVENTS.has(type)) continue;
            if (type === "tool.execute.before" || type === "tool.execute.after") continue;
            runHook(type, extractSessionID(event), cwd, { event });
          }
        } catch (_) {}
      })();
    }

    return () => controller.abort();
  },
};
