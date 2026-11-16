// hindsight-memory — OpenCode V2 plugin: automatic recall + batched retain against the local
// Hindsight daemon (bank shared with Hermes). Replaces the retired agentmemory capture plugin.
//
// Recall: the first user prompt of a session (and every compaction) starts one recall in the
//   background; the system prompt gets the hits if they arrive within RECALL_WAIT_MS, otherwise
//   the turn goes on without them (fail-open, never blocks a turn for long).
// Retain: user prompt + final assistant reply of each turn are buffered and appended to one
//   Hindsight document per session (document_id opencode-<session>, update_mode append, async).
//   Flushed when RETAIN_BATCH turns are pending, after RETAIN_IDLE_MS of silence, or on
//   compaction/delete — so one extraction LLM call covers several turns. Subagent sessions are
//   skipped (their parent session already carries the task).
// Uses only globals (fetch/AbortSignal/setTimeout); no import resolution needed by the V2 loader.

const API = (process.env.HINDSIGHT_URL || "http://127.0.0.1:9177").replace(/\/$/, "");
const BANK = process.env.HINDSIGHT_BANK || "pookchill";
const RECALL_WAIT_MS = Number(process.env.HINDSIGHT_RECALL_WAIT_MS || 8000);
const RECALL_MAX_TOKENS = Number(process.env.HINDSIGHT_RECALL_MAX_TOKENS || 1200);
const RETAIN = process.env.HINDSIGHT_AUTO_RETAIN !== "0";
const RETAIN_BATCH = Number(process.env.HINDSIGHT_RETAIN_BATCH || 3);
const RETAIN_IDLE_MS = Number(process.env.HINDSIGHT_RETAIN_IDLE_MS || 10 * 60 * 1000);
const DEBUG = process.env.HINDSIGHT_PLUGIN_DEBUG === "1";

const MEMORY_INSTRUCTIONS =
  "Long-term memory is Hindsight (MCP `hindsight`, bank shared with Hermes). Relevant memories are " +
  "recalled automatically at session start; call `recall` yourself for anything else. Conversation " +
  "turns are retained automatically, so do not `retain` routine progress. Do `retain` a prevention " +
  "lesson (tags `lesson`, `project:<repo>`, `type:<...>`) when the user gives review/PM feedback.";

let project = "";
const sessions = new Map(); // sid -> state

function log(...a) { if (DEBUG) console.error("[hindsight]", ...a); }

function st(sid) {
  let s = sessions.get(sid);
  if (!s) {
    s = { child: false, injected: false, recall: null, firstPrompt: "", lastPrompt: "",
          texts: new Map(), pending: [], timer: null };
    sessions.set(sid, s);
  }
  return s;
}

async function call(path, body, timeoutMs) {
  try {
    const res = await fetch(`${API}/v1/default/banks/${BANK}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs),
    });
    if (!res.ok) { log(path, res.status); return null; }
    return await res.json();
  } catch (e) { log(path, e && e.message); return null; }
}

function startRecall(s, query) {
  s.waited = false;
  const q = `${project ? `[project ${project}] ` : ""}${query}`.slice(0, 1000);
  s.recall = call("/memories/recall", { query: q, budget: "low", max_tokens: RECALL_MAX_TOKENS }, 60000)
    .then((r) => {
      const items = (r && Array.isArray(r.results) ? r.results : []).map((x) => x && x.text).filter(Boolean);
      if (!items.length) return "";
      return "## Recalled memories (Hindsight, may be stale — verify before relying on them)\n" +
        items.map((t) => `- ${String(t).replace(/\s+/g, " ").trim()}`).join("\n");
    });
}

async function awaitRecall(s) {
  if (!s.recall) return "";
  const wait = s.waited ? 0 : RECALL_WAIT_MS; // block at most once; later turns take it only if ready
  s.waited = true;
  const timeout = new Promise((r) => setTimeout(() => r(null), wait));
  const out = await Promise.race([s.recall, timeout]);
  if (out === null) { log("recall slower than", RECALL_WAIT_MS, "ms; skipped this turn"); return null; }
  s.recall = null;
  return out;
}

function clip(t, n) { t = String(t || "").trim(); return t.length > n ? t.slice(0, n) + " …" : t; }

async function flush(sid) {
  const s = sessions.get(sid);
  if (!s || !s.pending.length) return;
  if (s.timer) { clearTimeout(s.timer); s.timer = null; }
  const turns = s.pending.splice(0);
  const content = turns.map((t) => `User: ${t.user}\nAssistant: ${t.assistant}`).join("\n\n");
  const tags = ["source:opencode"];
  if (project) tags.push(`project:${project.toLowerCase()}`);
  await call("/memories", {
    async: true,
    items: [{
      content,
      timestamp: new Date().toISOString(),
      context: `OpenCode session in ${project || "unknown project"}`,
      document_id: `opencode-${sid}`,
      update_mode: "append",
      tags,
      metadata: { source: "opencode", session: sid },
    }],
  }, 15000);
  log("retained", turns.length, "turn(s) for", sid);
}

function queueTurn(sid, assistantText) {
  const s = st(sid);
  if (!RETAIN || s.child || !s.lastPrompt) return;
  const user = clip(s.lastPrompt, 1500);
  const assistant = clip(assistantText, 2500);
  s.lastPrompt = "";
  if (user.length < 15 && assistant.length < 200) return; // "ok", "thanks" turns carry nothing
  s.pending.push({ user, assistant });
  if (s.pending.length >= RETAIN_BATCH) { void flush(sid); return; }
  if (s.timer) clearTimeout(s.timer);
  s.timer = setTimeout(() => { void flush(sid); }, RETAIN_IDLE_MS);
  if (s.timer.unref) s.timer.unref();
}

function propsOf(e) { return (e && (e.properties || e.data)) || {}; }

async function handleEvent(event) {
  const type = (event && event.type) || "";
  const p = propsOf(event);
  if (type === "session.created" || type === "session.updated") {
    const info = p.info || {};
    if (info.id && info.parentID) st(info.id).child = true;
    return;
  }
  if (type === "message.part.updated") {
    const part = p.part;
    if (part && part.type === "text" && part.sessionID && part.messageID && !part.synthetic) {
      st(part.sessionID).texts.set(part.messageID, part.text || "");
    }
    return;
  }
  if (type === "message.updated") {
    const info = p.info;
    if (!info || info.role !== "assistant" || !info.sessionID) return;
    if (!(info.time && info.time.completed) || info.finish === "tool-calls") return;
    const s = st(info.sessionID);
    const text = s.texts.get(info.id);
    s.texts.clear();
    if (text) queueTurn(info.sessionID, text);
    return;
  }
  if (type === "session.compacted") {
    const sid = p.sessionID || (p.info && p.info.id);
    if (sid) await flush(sid);
    return;
  }
  if (type === "session.deleted") {
    const sid = p.sessionID || (p.info && p.info.id);
    if (sid) { await flush(sid); sessions.delete(sid); }
  }
}

function promptText(event) {
  const parts = (event && (event.parts || (event.message && event.message.parts))) || [];
  let t = parts.filter((x) => x && x.type === "text" && !x.synthetic && !x.ignored).map((x) => x.text || "").join("\n");
  if (!t && typeof (event && event.prompt) === "string") t = event.prompt;
  return t.trim();
}

export default {
  id: "hindsight.memory",
  async setup(ctx) {
    const dir = (ctx && ctx.location && ((ctx.location.project && ctx.location.project.directory) || ctx.location.directory)) || process.cwd();
    project = String(dir).replace(/[\\/]+$/, "").split(/[\\/]/).pop() || "";

    if (ctx && ctx.event && ctx.event.subscribe) {
      void (async () => {
        try {
          for await (const ev of ctx.event.subscribe({ signal: new AbortController().signal })) {
            try { await handleEvent(ev); } catch (e) { log("event", e && e.message); }
          }
        } catch (_) {}
      })();
    }

    if (ctx && ctx.session && ctx.session.hook) {
      await ctx.session.hook("prompt", async (event) => {
        try {
          const sid = event && (event.sessionID || event.sessionId);
          if (!sid) return;
          const s = st(sid);
          const text = promptText(event);
          if (!text) return;
          s.lastPrompt = text;
          if (!s.firstPrompt) { s.firstPrompt = text; if (!s.child) startRecall(s, text); }
        } catch (_) {}
      });
      await ctx.session.hook("context", async (event) => {
        try {
          const sid = event && (event.sessionID || event.sessionId);
          const sys = event && event.system;
          if (!sid || !Array.isArray(sys)) return;
          const s = st(sid);
          if (s.child) return;
          if (!s.injected) { sys.push({ type: "text", text: MEMORY_INSTRUCTIONS }); s.injected = true; }
          const recalled = await awaitRecall(s);
          if (recalled) sys.push({ type: "text", text: recalled });
        } catch (_) {}
      });
      await ctx.session.hook("compaction", async (event) => {
        try {
          const sid = event && (event.sessionID || event.sessionId);
          if (!sid) return;
          const s = st(sid);
          await flush(sid);
          if (s.child || !s.firstPrompt) return;
          startRecall(s, s.firstPrompt);
          const recalled = await awaitRecall(s);
          if (!recalled) return;
          if (Array.isArray(event.context)) event.context.push(recalled);
          else if (Array.isArray(event.system)) event.system.push({ type: "text", text: recalled });
        } catch (_) {}
      });
    }

    return () => { for (const sid of sessions.keys()) void flush(sid); };
  },
};
