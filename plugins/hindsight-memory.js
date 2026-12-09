// hindsight-memory — OpenCode V2 plugin: automatic recall + batched retain against the local
// Hindsight daemon (bank shared with Hermes). Replaces the retired agentmemory capture plugin.
//
// Recall: the `context` session hook (the only hook that sees the system prompt: payload is
//   {session, agent, tools, model, initial, messages}) starts one recall from the latest user
//   message the first time a session is seen; the hits are appended to `initial` on every call
//   if they arrive within RECALL_WAIT_MS, otherwise the turn goes on without them (fail-open).
// Retain: each `context` call carries the whole conversation (`messages`); a turn (user message +
//   the assistant text that followed) is queued once the NEXT user message shows up, and the
//   latest turn is queued by the idle timer. Turns are appended to one
//   Hindsight document per session (document_id opencode-<session>, update_mode append, async).
//   Flushed when RETAIN_BATCH turns are pending, after RETAIN_IDLE_MS of silence, or on
//   compaction/delete — so one extraction LLM call covers several turns. Subagent sessions are
//   skipped (their parent session already carries the task).
// Uses only globals (fetch/AbortSignal/setTimeout, Bun.spawn or process.getBuiltinModule for the
// self-heal); no import resolution needed by the V2 loader.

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
  "recalled automatically at session start; for anything else run " +
  "`python E:/config_harmess/tools/recall.py --repo <repo> [--rules] \"<question>\"` (no shell: MCP `recall` with " +
  "max_tokens 1200 and budget low, its defaults return about 35000 characters). Conversation " +
  "turns are retained automatically, so do not `retain` routine progress. Do `retain` a prevention " +
  "lesson (tags `lesson`, `project:<repo>`, `type:<...>`) when the user gives review/PM feedback.";

const RULES_STATIC =
  "## Standing rules (Hindsight)\n" +
  "Never name an agent or tool (forge, arbiter, sentinel, agentgit, worker, ui-qa, guard, claude, pook, kongming, AI) or say an AI did/approved the work in MR/PR text, comments, commits or tickets; write results and evidence only. " +
  "Before posting external text, recall the rules: `python E:/config_harmess/tools/recall.py --repo <repo> --rules \"<task>\"`.";

let project = "";

// One tag per project (rules/project-tags.json); an unreadable table falls back to the lowercase folder name.
const TAGS_FILE = process.env.HINDSIGHT_PROJECT_TAGS || "E:/config_harmess/rules/project-tags.json";
function canonicalProject(name) {
  const low = String(name).toLowerCase();
  try {
    const table = JSON.parse(process.getBuiltinModule("fs").readFileSync(TAGS_FILE, "utf8"));
    for (const [key, row] of Object.entries(table)) {
      if (key.toLowerCase() === low || row.aliases.some((a) => a.toLowerCase() === low)) return key;
    }
  } catch (e) { log("project tags", e && e.message); }
  return low;
}
const sessions = new Map(); // sid -> state

function log(...a) { if (DEBUG) console.error("[hindsight]", ...a); }

function st(sid) {
  let s = sessions.get(sid);
  if (!s) {
    s = { child: false, injected: false, recall: null, firstPrompt: "", lastPrompt: "",
          texts: new Map(), pending: [], timer: null, turns: new Map(), order: [], queued: new Set() };
    sessions.set(sid, s);
  }
  return s;
}

// Self-heal like the Hermes plugin's ensure_running: when the daemon refuses or errors, run the
// HindsightWatchdog scheduled task (it checks /health itself and restarts only if needed). Running it
// through Task Scheduler keeps the daemon out of OpenCode's process tree, so closing a shell or
// session cannot kill it. Timeouts don't trigger it: a slow LLM call is not a dead daemon.
const HEAL_TASK = process.env.HINDSIGHT_HEAL_TASK || "HindsightWatchdog";
const HEAL_COOLDOWN_MS = 2 * 60 * 1000;
let lastHeal = 0;
function heal(reason) {
  if (process.platform !== "win32" || !HEAL_TASK) return;
  const now = Date.now();
  if (now - lastHeal < HEAL_COOLDOWN_MS) return;
  lastHeal = now;
  const cmd = ["schtasks.exe", "/run", "/tn", HEAL_TASK];
  try {
    if (globalThis.Bun && Bun.spawn) Bun.spawn(cmd, { stdout: "ignore", stderr: "ignore", stdin: "ignore" });
    else process.getBuiltinModule("node:child_process").spawn(cmd[0], cmd.slice(1), { stdio: "ignore", windowsHide: true }).unref();
    log("heal: ran", HEAL_TASK, "after", reason);
  } catch (e) { log("heal failed", e && e.message); }
}

async function call(path, body, timeoutMs) {
  try {
    const res = await fetch(`${API}/v1/default/banks/${BANK}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs),
    });
    if (!res.ok) { log(path, res.status); if (res.status >= 500) heal(`HTTP ${res.status}`); return null; }
    return await res.json();
  } catch (e) {
    log(path, e && e.message);
    if (!e || (e.name !== "TimeoutError" && e.name !== "AbortError")) heal(e && (e.code || e.message));
    return null;
  }
}

function startRecall(s, query) {
  s.waited = false;
  const q = String(query).slice(0, 1000);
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
  if (project) tags.push(`project:${canonicalProject(project)}`);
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
  void shapeLog("retained", {}, { turns: turns.length, sid, chars: content.length });
}

function queueTurn(sid, userText, assistantText) {
  const s = st(sid);
  if (!RETAIN || s.child) return;
  const user = clip(userText, 1500);
  const assistant = clip(assistantText, 2500);
  if (user.length < 15 && assistant.length < 200) return; // "ok", "thanks" turns carry nothing
  s.pending.push({ user, assistant });
  if (s.pending.length >= RETAIN_BATCH) { void flush(sid); }
}

function armIdle(sid) {
  const s = st(sid);
  if (s.timer) clearTimeout(s.timer);
  s.timer = setTimeout(() => { closeLatest(sid); void flush(sid); }, RETAIN_IDLE_MS);
  if (s.timer.unref) s.timer.unref();
}

// queue the latest (still open) turn, with whatever assistant text has been seen so far
function closeLatest(sid) {
  const s = st(sid);
  const id = s.order[s.order.length - 1];
  if (!id || s.queued.has(id)) return;
  const tr = s.turns.get(id);
  s.queued.add(id);
  if (tr) queueTurn(sid, tr.user, tr.assistant);
}

// walk the conversation: a user message opens a turn, assistant text after it fills it
function trackTurns(sid, messages) {
  const s = st(sid);
  let cur = null;
  for (const m of Array.isArray(messages) ? messages : []) {
    const role = m && (m.role || (m.info && m.info.role));
    if (role === "user") {
      const text = textOf(m).trim();
      const id = (m && (m.id || (m.info && m.info.id))) || `u${s.order.length}`;
      if (!text) { cur = null; continue; }
      if (!s.turns.has(id)) { s.turns.set(id, { user: text, assistant: "" }); s.order.push(id); }
      cur = s.turns.get(id);
      cur.id = id;
    } else if (role === "assistant" && cur) {
      const text = textOf(m).trim();
      if (text) cur.assistant = text; // the last assistant text of the turn wins
    }
  }
  // every turn except the newest is finished: queue it exactly once
  for (let i = 0; i < s.order.length - 1; i++) {
    const id = s.order[i];
    if (s.queued.has(id)) continue;
    s.queued.add(id);
    const tr = s.turns.get(id);
    if (tr) queueTurn(sid, tr.user, tr.assistant);
  }
  armIdle(sid);
}

function propsOf(e) { return (e && (e.properties || e.data)) || {}; }

const seenTypes = new Set();
async function handleEvent(event) {
  const type = (event && event.type) || "";
  if (seenTypes.size < 12 && !seenTypes.has(type)) { seenTypes.add(type); void shapeLog("event:" + type, event); }
  const p = propsOf(event);
  if (type === "session.created" || type === "session.updated") {
    const info = p.info || {};
    if (info.id && info.parentID) st(info.id).child = true;
    return;
  }
  if (type === "session.compacted") {
    const sid = p.sessionID || (p.info && p.info.id);
    if (sid) { closeLatest(sid); await flush(sid); }
    return;
  }
  if (type === "session.deleted") {
    const sid = p.sessionID || (p.info && p.info.id);
    if (sid) { closeLatest(sid); await flush(sid); sessions.delete(sid); }
  }
}

function textOf(m) {
  if (!m) return "";
  if (typeof m === "string") return m;
  if (typeof m.text === "string") return m.text;
  if (typeof m.content === "string") return m.content;
  const parts = Array.isArray(m.parts) ? m.parts : Array.isArray(m.content) ? m.content : [];
  return parts.filter((x) => x && typeof x.text === "string" && !x.synthetic && !x.ignored).map((x) => x.text).join("\n");
}

function lastUserText(messages) {
  if (!Array.isArray(messages)) return "";
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i];
    const role = m && (m.role || (m.info && m.info.role) || m.type);
    if (role === "user") { const t = textOf(m).trim(); if (t) return t; }
  }
  return "";
}

function sidOfContext(ev) {
  return (ev && ev.session && (ev.session.id || ev.session.sessionID)) || (ev && (ev.sessionID || ev.sessionId)) || "";
}

let shapeLogged = 0; // first few calls only
async function shapeLog(label, ev, extra) {
  if (shapeLogged >= 30) return;
  shapeLogged++;
  try {
    const fs = await import("node:fs");
    const os = await import("node:os");
    const path = await import("node:path");
    const dir = path.join(os.homedir(), ".hindsight");
    const info = {
      t: new Date().toISOString(), label, keys: Object.keys(ev || {}),
      initialType: typeof (ev && ev.initial), messages: Array.isArray(ev && ev.messages) ? ev.messages.length : null,
      firstMsgKeys: ev && Array.isArray(ev.messages) && ev.messages[0] ? Object.keys(ev.messages[0]) : null,
      sid: sidOfContext(ev),
      systemLen: Array.isArray(ev && ev.system) ? ev.system.length : null,
      systemFirstType: Array.isArray(ev && ev.system) && ev.system.length ? typeof ev.system[0] : null,
      ...(extra || {}),
    };
    fs.appendFileSync(path.join(dir, "opencode-plugin.log"), JSON.stringify(info) + "\n");
  } catch (_) {}
}

function inject(ev, text) {
  if (Array.isArray(ev.system)) {
    ev.system.push(ev.system.length && typeof ev.system[0] === "string" ? text : { type: "text", text });
    return "system";
  }
  if (typeof ev.initial === "string") { ev.initial = ev.initial ? `${ev.initial}\n\n${text}` : text; return "initial"; }
  return "";
}

async function onContext(ev) {
  void shapeLog("context", ev);
  const sid = sidOfContext(ev);
  if (!sid) return;
  const s = st(sid);
  if (s.child === false && ev.session && (ev.session.parentID || ev.session.parentId)) s.child = true;
  if (s.child) {
    // Subagents get no turn-based recall/retain, but must still see the standing rules.
    if (!s.rules) s.rules = call("/memories/recall", { query: "standing rules never do", tags: ["rule"], tags_match: "any", budget: "low", max_tokens: 600 }, 20000)
      .then((r) => (r && Array.isArray(r.results) ? r.results : []).map((x) => x && x.text).filter(Boolean));
    const items = await Promise.race([s.rules, new Promise((res) => setTimeout(() => res(null), RECALL_WAIT_MS))]);
    const text = RULES_STATIC + (items && items.length ? "\n" + items.map((t) => `- ${String(t).replace(/\s+/g, " ").trim()}`).join("\n") : "");
    inject(ev, text);
    return;
  }
  const user = lastUserText(ev.messages);
  if (user) s.lastPrompt = user;
  try { trackTurns(sid, ev.messages); } catch (e) { log("track", e && e.message); }
  if (!s.firstPrompt && user) { s.firstPrompt = user; startRecall(s, user); }
  const recalled = await awaitRecall(s);
  if (recalled !== null && recalled !== "") s.recalled = recalled;
  const out = [MEMORY_INSTRUCTIONS, RULES_STATIC];
  if (s.recalled) out.push(s.recalled);
  const where = inject(ev, out.join("\n\n"));
  void shapeLog("injected", ev, { where, recalledChars: (s.recalled || "").length });
}

async function onCompaction(ev) {
  const sid = sidOfContext(ev);
  if (sid) { closeLatest(sid); await flush(sid); }
}

export default {
  id: "hindsight.memory",
  async setup(ctx) {
    const dir = (ctx && ctx.location && ((ctx.location.project && ctx.location.project.directory) || ctx.location.directory)) || process.cwd();
    project = String(dir).replace(/[\\/]+$/, "").split(/[\\/]/).pop() || "";
    if (/^(session|ses)[-_]/i.test(project)) project = ""; // OpenChamber scratch chat dir, not a project

    try {
      if (ctx && ctx.event && ctx.event.subscribe) {
        void (async () => {
          try {
            for await (const ev of ctx.event.subscribe({ signal: new AbortController().signal })) {
              try { await handleEvent(ev); } catch (e) { log("event", e && e.message); }
            }
          } catch (_) {}
        })();
      }
    } catch (e) { log("subscribe", e && e.message); }

    const reg = async (name, fn) => {
      try { await ctx.session.hook(name, async (ev) => { try { await fn(ev); } catch (e) { log(name, e && e.message); } }); }
      catch (e) { log("hook", name, e && e.message); }
    };
    if (ctx && ctx.session && ctx.session.hook) {
      await reg("context", onContext);
      await reg("compaction", onCompaction);
    }

    return () => { for (const sid of sessions.keys()) { closeLatest(sid); void flush(sid); } };
  },
};
