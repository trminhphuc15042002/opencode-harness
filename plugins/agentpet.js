// AgentPet integration (auto-generated, safe to delete to uninstall).
// OpenCode V2 plugin: a default-exported definition with { id, setup }.
// V1 plugin modules (named exports returning a hooks object) are rejected by
// the V2 loader, so this file targets V2 only.
import { spawn } from "node:child_process"

const AGENTPET_BIN = "C:\\Users\\trmin\\AppData\\Local\\AgentPet\\agentpet.exe"

function getString(value) {
  return typeof value === "string" && value.length > 0 ? value : ""
}
function propsOf(event) {
  return (event && (event.properties || event.data)) || {}
}
function extractSessionID(event) {
  const p = propsOf(event)
  return (
    getString(p.info && p.info.id) ||
    getString(p.sessionID) || getString(p.sessionId) || getString(p.session_id) ||
    getString(p.id) ||
    getString(event && event.sessionID) || getString(event && event.sessionId) ||
    getString(event && event.session_id) ||
    getString(event && event.session && event.session.id) ||
    getString(event && event.id)
  )
}

function modelName(model) {
  if (!model) return ""
  if (typeof model === "string") return model
  return (
    getString(model.modelID) ||
    getString(model.id) ||
    getString(model.name) ||
    getString(model.displayName) ||
    ""
  )
}

export default {
  id: "agentpet",
  async setup(ctx) {
    // `ctx.location.directory` is the process cwd captured once per plugin
    // instance, so a session opened in another project was labelled with the
    // server's directory (e.g. "rutting-laser"). Prefer the directory carried
    // by each event's session info, remember it per session, and only fall back
    // to the setup value when it looks like a real path.
    const setupDir = (ctx && ctx.location && ctx.location.directory) || ""
    const looksLikePath = (s) => s.indexOf("/") >= 0 || s.indexOf("\\") >= 0
    const baseDir = looksLikePath(setupDir) ? setupDir : ""
    const roles = new Map()
    const models = new Map()
    const dirs = new Map()
    const extractDirectory = (event) => {
      const p = propsOf(event)
      const info = p.info || {}
      return (
        getString(info.location && info.location.directory) ||
        getString(info.directory) ||
        getString(p.location && p.location.directory) ||
        getString(p.directory) ||
        getString(p.cwd) ||
        getString(event && event.location && event.location.directory) ||
        getString(event && event.directory)
      )
    }
    const projectFor = (event, sid) => {
      const found = extractDirectory(event)
      if (found) dirs.set(sid, found)
      return dirs.get(sid) || found || baseDir
    }
    // The model can arrive on session.model.selected, but also on session.updated
    // / message info (info.model / modelID). Read it from any event so a session
    // that started before this plugin loaded still reports its model.
    const extractModel = (event) => {
      const p = propsOf(event)
      const info = p.info || {}
      return (
        modelName(p.model) ||
        modelName(info.model) ||
        getString(p.modelID) ||
        getString(info.modelID) ||
        ""
      )
    }
    const send = (state, sid, tokens, cost, event) => {
      try {
        const project = projectFor(event, sid)
        const args = ["hook", "--agent", "opencode", "--event", state, "--session", sid, "--project", project]
        const role = roles.get(sid)
        if (role) args.push("--role", role)
        const model = models.get(sid)
        if (model) args.push("--model", model)
        if (tokens > 0) args.push("--tokens", String(tokens))
        if (cost > 0) args.push("--cost", String(cost))
        const child = spawn(AGENTPET_BIN, args,
          { stdio: "ignore", detached: true, windowsHide: true })
        child.on("error", () => {})
        if (child.unref) child.unref()
      } catch (e) {}
    }
    const sidFor = (event) => "opencode:" + (extractSessionID(event) || baseDir || "default")

    if (ctx && ctx.tool && ctx.tool.hook) {
      await ctx.tool.hook("execute.before", (event) => send("working", sidFor(event), 0, 0, event))
    }

    if (ctx && ctx.event && ctx.event.subscribe) {
      const controller = new AbortController()
      void (async () => {
        try {
          for await (const event of ctx.event.subscribe({ signal: controller.signal })) {
            const type = (event && event.type) || ""
            const sid = sidFor(event)
            const mdl = extractModel(event)
            if (mdl) models.set(sid, mdl)
            // OpenCode V2 event names. V1 names (session.status /
            // session.idle / session.updated) are no longer emitted, so the
            // turn end comes from session.execution.*. Remember the driving
            // agent/role so state reports carry it.
            if (type === "session.agent.selected") {
              const role = (propsOf(event).agent) || ""
              if (role) roles.set(sid, role)
            } else if (type === "permission.asked" || type === "session.permission.create") {
              send("waiting", sid, 0, 0, event)
            } else if (type === "session.execution.succeeded" ||
                       type === "session.execution.failed" ||
                       type === "session.execution.interrupted" ||
                       type === "session.deleted") {
              send("done", sid, 0, 0, event)
            } else if (type === "session.execution.started" ||
                       type === "session.tool.called" ||
                       type === "session.tool.input.started") {
              send("working", sid, 0, 0, event)
            } else if (type === "session.usage.updated") {
              // Cumulative usage; the server turns it into a delta and de-dupes.
              // Pet XP counts input + output, not cache-read.
              const p = propsOf(event)
              const t = p.tokens || {}
              const total = (t.input || 0) + (t.output || 0)
              const cost = typeof p.cost === "number" ? p.cost : 0
              if (total > 0 || cost > 0) send("usage", sid, total, cost, event)
            }
          }
        } catch (e) {}
      })()
      return () => controller.abort()
    }
  },
}
