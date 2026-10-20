// agentmemory-capture — OpenCode V2 port (V1 plugin API -> V2 { id, setup }).
// Captures session/tool activity into agentmemory (REST :3111) and injects
// recalled context. Uses only globals (fetch/AbortController) so no import
// resolution is required by the V2 loader.

const API = process.env.AGENTMEMORY_URL || "http://localhost:3111";
const FILE_TOOLS = new Set(["read", "write", "edit", "glob", "grep", "Read", "Write", "Edit", "Glob", "Grep"]);
const FILE_KEYS = ["filePath", "file_path", "path", "file", "pattern"];
const MAX_STASHED_FILES = 20;
const DEBUG = process.env.OPENCODE_AGENTMEMORY_DEBUG === "1";
const SECRET = process.env.AGENTMEMORY_SECRET || "";

let activeSessionId = null;
let projectPath = null;
const stashedFiles = new Map();
const seenToolCallIds = new Map();
const contextInjectedSessions = new Set();
const startContextCache = new Map();

function authHeaders() {
  const h = { "Content-Type": "application/json" };
  if (SECRET) h["Authorization"] = "Bearer " + SECRET;
  return h;
}

async function post(path, body, timeoutMs = 5000) {
  try {
    await fetch(API + "/agentmemory" + path, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch (e) {
    if (DEBUG) console.error("[agentmemory] POST " + path + " failed:", e && e.message);
  }
}

async function postJson(path, body) {
  try {
    const res = await fetch(API + "/agentmemory" + path, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(5000),
    });
    return res.ok ? await res.json() : null;
  } catch (e) {
    if (DEBUG) console.error("[agentmemory] POST " + path + " failed:", e && e.message);
    return null;
  }
}

function observe(sessionId, hookType, data) {
  return post("/observe", {
    hookType,
    sessionId,
    project: projectPath,
    cwd: projectPath,
    timestamp: new Date().toISOString(),
    data,
  });
}

function propsOf(event) {
  return (event && (event.properties || event.data)) || {};
}

function sidOf(props, event) {
  if (props && props.info && props.info.id) return props.info.id;
  return (
    (props && (props.sessionID || props.sessionId || props.session_id || props.id)) ||
    (event && (event.sessionID || event.sessionId || event.session_id)) ||
    activeSessionId
  );
}

function stashFor(sid) {
  let s = stashedFiles.get(sid);
  if (!s) { s = new Set(); stashedFiles.set(sid, s); }
  return s;
}

function toolCallSetFor(sid) {
  let s = seenToolCallIds.get(sid);
  if (!s) { s = new Set(); seenToolCallIds.set(sid, s); }
  return s;
}

function trimStash(stash) {
  if (stash.size > MAX_STASHED_FILES) {
    const keep = [...stash].slice(-MAX_STASHED_FILES);
    stash.clear();
    for (const f of keep) stash.add(f);
  }
}

function safeSlice(v, max) {
  if (typeof v === "string") return v.slice(0, max);
  if (v == null) return "";
  try { return JSON.stringify(v).slice(0, max); } catch { return ""; }
}

function extractFilePaths(args) {
  const out = [];
  for (const k of FILE_KEYS) {
    const v = args && args[k];
    if (typeof v === "string" && v.length > 0) out.push(v);
  }
  return out;
}

function extractErrorMessage(err) {
  if (typeof err === "string") return err;
  if (err && typeof err === "object") {
    if (typeof err.message === "string") return err.message;
    if (err.data && typeof err.data.message === "string") return err.data.message;
    if (typeof err.name === "string") return err.name;
    try { return JSON.stringify(err); } catch { return ""; }
  }
  return String(err == null ? "" : err);
}

const AGENTMEMORY_INSTRUCTIONS = `<agentmemory-instructions>
You have access to agentmemory for persistent cross-session memory. Use these tools proactively.

CORE TOOLS (exposed by the agentmemory MCP server, prefixed agentmemory_memory_):
memory_save, memory_recall, memory_smart_search, memory_sessions, memory_file_history,
memory_lesson_save, memory_lesson_recall, memory_governance_delete, memory_patterns, memory_consolidate.

Use memory_save after discovering a bug, making an architectural decision, or learning a project
convention. Use memory_recall / memory_smart_search when past context is needed. Always check what
was actually returned before presenting results to the user.
</agentmemory-instructions>`;

async function handleEvent(event) {
  const type = (event && event.type) || "";
  const props = propsOf(event);
  if (!type) return;

  if (type === "session.created") {
    const info = props.info || {};
    activeSessionId = info.id || props.sessionID || props.sessionId || null;
    if (!activeSessionId) return;
    stashedFiles.set(activeSessionId, new Set());
    contextInjectedSessions.delete(activeSessionId);
    const sessionId = activeSessionId;
    const startResult = await postJson("/session/start", {
      sessionId,
      title: info.title || null,
      parentID: info.parentID || null,
      version: info.version || null,
      project: projectPath,
      cwd: projectPath,
    });
    const startCtx = startResult && startResult.context;
    if (typeof startCtx === "string" && startCtx.length > 0) startContextCache.set(sessionId, startCtx);
    return;
  }

  if (type === "session.status") {
    const status = props.status;
    const sid = sidOf(props, event);
    if (!sid || !status) return;
    if (status.type === "idle") await post("/summarize", { sessionId: sid });
    await observe(sid, "session_status", {
      status_type: status.type,
      attempt: status.attempt == null ? null : status.attempt,
      message: safeSlice(status.message, 2000),
    });
    return;
  }

  if (type === "session.compacted") {
    const sid = sidOf(props, event);
    if (sid) {
      await post("/summarize", { sessionId: sid });
      await observe(sid, "session_compacted", {});
    }
    return;
  }

  if (type === "session.updated") {
    const info = props.info || {};
    const sid = sidOf(props, event);
    if (!sid) return;
    const summary = info.summary || {};
    await observe(sid, "session_updated", {
      title: info.title == null ? null : info.title,
      parentID: info.parentID == null ? null : info.parentID,
      additions: summary.additions == null ? null : summary.additions,
      deletions: summary.deletions == null ? null : summary.deletions,
      files: summary.files == null ? null : summary.files,
    });
    return;
  }

  if (type === "session.diff") {
    const sid = sidOf(props, event);
    if (!sid || !Array.isArray(props.diff)) return;
    const diffs = props.diff;
    await observe(sid, "session_diff", {
      files: diffs.map((d) => d && d.file),
      additions: diffs.reduce((s, d) => s + ((d && d.additions) || 0), 0),
      deletions: diffs.reduce((s, d) => s + ((d && d.deletions) || 0), 0),
      diffs: diffs.slice(0, 50),
    });
    return;
  }

  if (type === "session.deleted") {
    const sid = sidOf(props, event);
    if (!sid) return;
    await post("/session/end", { sessionId: sid });
    post("/crystals/auto", { olderThanDays: 7 }, 30000);
    post("/consolidate-pipeline", { tier: "all", force: true }, 30000);
    if (sid === activeSessionId) activeSessionId = null;
    stashedFiles.delete(sid);
    seenToolCallIds.delete(sid);
    startContextCache.delete(sid);
    contextInjectedSessions.delete(sid);
    return;
  }

  if (type === "session.error") {
    const sid = sidOf(props, event);
    if (sid) {
      await observe(sid, "post_tool_failure", {
        tool_name: "session.error",
        tool_input: "",
        tool_output: safeSlice(props.error, 8000),
      });
    }
    return;
  }

  if (type === "message.updated") {
    const info = props.info;
    if (!info || info.role !== "assistant") return;
    const sid = sidOf(props, event);
    if (!sid) return;
    const tokens = info.tokens || {};
    const cache = tokens.cache || {};
    const time = info.time || {};
    await observe(sid, "assistant_message", {
      messageID: info.id,
      parentID: info.parentID,
      modelID: info.modelID,
      providerID: info.providerID,
      mode: info.mode,
      cost: info.cost == null ? 0 : info.cost,
      tokens: {
        input: tokens.input == null ? 0 : tokens.input,
        output: tokens.output == null ? 0 : tokens.output,
        reasoning: tokens.reasoning == null ? 0 : tokens.reasoning,
        cache_read: cache.read == null ? 0 : cache.read,
        cache_write: cache.write == null ? 0 : cache.write,
      },
      finish: info.finish == null ? null : info.finish,
      error: info.error ? extractErrorMessage(info.error) : null,
      duration_ms: typeof time.completed === "number" ? time.completed - (time.created || 0) : null,
    });
    return;
  }

  if (type === "message.removed") {
    const sid = sidOf(props, event);
    if (sid) await observe(sid, "message_removed", { messageID: props.messageID });
    return;
  }

  if (type === "message.part.updated") {
    const part = props.part;
    if (!part) return;
    const sid = part.sessionID || props.sessionID || activeSessionId;
    if (!sid) return;

    if (part.type === "tool") {
      const state = part.state || {};
      const callId = part.callID;
      if (!callId) return;
      const toolName = part.tool;
      if (state.status !== "completed" && state.status !== "error") return;
      const callSet = toolCallSetFor(sid);
      if (callSet.has(callId)) return;
      callSet.add(callId);
      const t = state.time || {};
      const startTime = typeof t.start === "number" ? t.start : null;
      const endTime = typeof t.end === "number" ? t.end : null;
      const duration = startTime != null && endTime != null ? endTime - startTime : null;
      if (state.status === "completed") {
        await observe(sid, "post_tool_use", {
          tool_name: toolName,
          call_id: callId,
          tool_input: safeSlice(state.input, 4000),
          tool_output: safeSlice(state.output, 8000),
          title: state.title == null ? null : state.title,
          metadata: state.metadata || {},
          duration_ms: duration,
          attachments: Array.isArray(state.attachments)
            ? state.attachments.map((a) => (a && (a.filename || a.url)) || null)
            : [],
        });
      } else {
        await observe(sid, "post_tool_failure", {
          tool_name: toolName,
          call_id: callId,
          tool_input: safeSlice(state.input, 4000),
          tool_output: safeSlice(state.error, 8000),
          duration_ms: duration,
        });
      }
      return;
    }

    if (part.type === "subtask") {
      const id = part.id;
      if (!id) return;
      const set = toolCallSetFor(sid);
      if (set.has(id)) return;
      set.add(id);
      await observe(sid, "subagent_start", {
        subtask_id: part.id,
        agent: part.agent,
        prompt: safeSlice(part.prompt, 4000),
        description: safeSlice(part.description, 2000),
      });
      return;
    }

    if (part.type === "step-finish") {
      const tokens = part.tokens || {};
      await observe(sid, "step_finish", {
        messageID: part.messageID,
        reason: part.reason == null ? null : part.reason,
        cost: part.cost == null ? 0 : part.cost,
        input_tokens: tokens.input == null ? 0 : tokens.input,
        output_tokens: tokens.output == null ? 0 : tokens.output,
        reasoning_tokens: tokens.reasoning == null ? 0 : tokens.reasoning,
      });
      return;
    }

    if (part.type === "reasoning") {
      await observe(sid, "reasoning", { messageID: part.messageID, text: safeSlice(part.text, 4000) });
      return;
    }

    if (part.type === "file") {
      const filename = part.filename || part.url;
      if (filename) { const s = stashFor(sid); s.add(filename); trimStash(s); }
      return;
    }

    if (part.type === "patch") {
      await observe(sid, "patch_applied", { messageID: part.messageID, hash: part.hash, files: part.files || [] });
      return;
    }

    if (part.type === "compaction") {
      await observe(sid, "compaction_event", { messageID: part.messageID, auto: part.auto || false });
      return;
    }

    if (part.type === "agent") {
      await observe(sid, "agent_selected", { messageID: part.messageID, name: part.name });
      return;
    }

    if (part.type === "retry") {
      await observe(sid, "retry_attempt", {
        messageID: part.messageID,
        attempt: part.attempt,
        error: safeSlice(part.error, 2000),
      });
      return;
    }
    return;
  }

  if (type === "file.edited") {
    const sid = sidOf(props, event);
    if (sid && typeof props.file === "string" && props.file.length > 0) {
      const s = stashFor(sid); s.add(props.file); trimStash(s);
    }
    return;
  }

  if (type === "permission.asked" || type === "permission.updated") {
    const sid = sidOf(props, event);
    if (!sid) return;
    await observe(sid, "notification", {
      notification_type: "permission_prompt",
      permission: props.type || "unknown",
      pattern: Array.isArray(props.pattern) ? props.pattern.join(", ") : (props.pattern || ""),
      tool_call_id: props.callID == null ? null : props.callID,
      title: props.title || props.type || "",
      metadata: props.metadata || {},
    });
    return;
  }

  if (type === "permission.replied") {
    const sid = sidOf(props, event);
    if (!sid) return;
    await observe(sid, "permission_replied", {
      permission_id: props.permissionID || props.requestID || "",
      response: props.response || props.reply || "",
    });
    return;
  }

  if (type === "todo.updated") {
    const sid = sidOf(props, event);
    const todos = Array.isArray(props.todos) ? props.todos.slice(0, 100) : [];
    if (!sid || todos.length === 0) return;
    await observe(sid, "task_completed", {
      completed: todos.filter((t) => t && t.status === "completed").map((t) => ({ content: t.content, priority: t.priority })),
      in_progress: todos.filter((t) => t && t.status !== "completed").map((t) => ({ content: t.content, priority: t.priority })),
      total: todos.length,
    });
    return;
  }

  if (type === "command.executed") {
    const sid = sidOf(props, event);
    if (sid) await observe(sid, "command_executed", { name: props.name, arguments: props.arguments || "" });
    return;
  }
}

async function onPrompt(event) {
  const sid = (event && (event.sessionID || event.sessionId)) || activeSessionId;
  if (!sid) return;
  const parts = (event && (event.parts || (event.message && event.message.parts))) || [];
  const files = parts
    .filter((p) => p && p.type === "file")
    .map((p) => p.filename || p.url)
    .filter(Boolean);
  for (const f of files) { const s = stashFor(sid); s.add(f); trimStash(s); }
  const textParts = parts.filter((p) => p && p.type === "text" && !p.synthetic && !p.ignored);
  let userText = textParts.map((p) => p.text || "").join("\n");
  if (!userText && event && typeof event.prompt === "string") userText = event.prompt;
  await observe(sid, "prompt_submit", {
    agent: (event && event.agent) == null ? null : event.agent,
    model: (event && event.model) == null ? null : event.model,
    variant: (event && event.variant) == null ? null : event.variant,
    prompt: (userText || "").slice(0, 8000),
    files: files.slice(0, 20),
    parts_summary: parts.map((p) => p && p.type).filter(Boolean),
  });
}

async function onContext(event) {
  const sid = (event && (event.sessionID || event.sessionId)) || activeSessionId;
  if (!sid) return;
  const sys = event && event.system;
  if (Array.isArray(sys) && !contextInjectedSessions.has(sid)) {
    sys.push({ type: "text", text: AGENTMEMORY_INSTRUCTIONS });
    let ctxText = startContextCache.get(sid);
    if (typeof ctxText !== "string" || ctxText.length === 0) {
      const result = await postJson("/context", { sessionId: sid, project: projectPath });
      ctxText = result && result.context;
    } else {
      startContextCache.delete(sid);
    }
    if (typeof ctxText === "string" && ctxText.length > 0) sys.push({ type: "text", text: ctxText });
    contextInjectedSessions.add(sid);
  }
  const stash = stashFor(sid);
  if (stash.size === 0) return;
  const files = [...stash].slice(0, 10);
  const enrich = await postJson("/enrich", { sessionId: sid, files, toolName: "enrich_inject" });
  const ec = enrich && enrich.context;
  if (typeof ec === "string" && ec.length > 0 && Array.isArray(sys)) {
    sys.push({ type: "text", text: ec });
    for (const f of files) stash.delete(f);
  }
}

async function onCompaction(event) {
  const sid = (event && (event.sessionID || event.sessionId)) || activeSessionId;
  if (!sid) return;
  const result = await postJson("/context", { sessionId: sid, project: projectPath });
  const ctxText = result && result.context;
  if (typeof ctxText !== "string" || ctxText.length === 0) return;
  if (event && Array.isArray(event.context)) event.context.push(ctxText);
  else if (event && Array.isArray(event.system)) event.system.push({ type: "text", text: ctxText });
}

export default {
  id: "agentmemory.capture",
  async setup(ctx) {
    projectPath =
      (ctx && ctx.location && ((ctx.location.project && ctx.location.project.directory) || ctx.location.directory)) ||
      process.cwd();

    if (ctx && ctx.event && ctx.event.subscribe) {
      const controller = new AbortController();
      void (async () => {
        try {
          for await (const event of ctx.event.subscribe({ signal: controller.signal })) {
            try { await handleEvent(event); }
            catch (e) { if (DEBUG) console.error("[agentmemory] event error:", e && e.message); }
          }
        } catch (_) {}
      })();
    }

    if (ctx && ctx.tool && ctx.tool.hook) {
      await ctx.tool.hook("execute.before", (event) => {
        try {
          const tool = String((event && event.tool) || "");
          if (!FILE_TOOLS.has(tool)) return;
          const sid = (event && (event.sessionID || event.sessionId)) || activeSessionId;
          if (!sid) return;
          const args = (event && (event.input || event.args)) || null;
          if (!args || typeof args !== "object") return;
          const stash = stashFor(sid);
          for (const fp of extractFilePaths(args)) stash.add(fp);
          trimStash(stash);
        } catch (_) {}
      });
    }

    if (ctx && ctx.session && ctx.session.hook) {
      await ctx.session.hook("prompt", async (event) => { try { await onPrompt(event); } catch (_) {} });
      await ctx.session.hook("context", async (event) => { try { await onContext(event); } catch (_) {} });
      await ctx.session.hook("compaction", async (event) => { try { await onCompaction(event); } catch (_) {} });
    }

    return () => {};
  },
};
