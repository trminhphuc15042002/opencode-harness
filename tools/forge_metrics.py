#!/usr/bin/env python3
"""Measure the harness from the OpenCode session database (read-only).

Usage: python E:/config_harmess/tools/forge_metrics.py --since 2026-11-04 --until 2026-11-26
           [--db <opencode.db>] [--json <out.json>] [--prices <prices.json>]

Dates are UTC; `--until` is exclusive. Prints a Markdown report; `--json` also writes the numbers.
The database is opened with mode=ro. The output holds counts, sizes, session ids and ticket ids only:
never chat text, commands, titles or error messages. Anything that cannot be classified is counted as
`unknown`. Money appears only with `--prices`, a JSON file
`{"checked_on": "YYYY-MM-DD", "usd_per_mtok": {"opus": {"input":, "output":, "cache_read":, "cache_write":}}}`
whose keys are matched as a substring of the model id.
Exit 0 = report written, 2 = usage, database or schema error.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import re
import sqlite3
import statistics
import sys
from pathlib import Path

AGENTS = ("forge", "brainstorm", "brainstorm-low", "plan-review", "context-explorer", "doc-writer", "worker-low",
          "worker-medium", "worker-high", "arbiter", "sentinel", "ux-ui", "ui-qa", "agentgit", "cross-review")
REQUIRED = {
    "session_v2": {"id", "parent_id", "agent", "model", "title", "time_created", "tokens_input", "tokens_output",
                   "tokens_cache_read", "tokens_cache_write"},
    "session_message": {"session_id", "type", "seq", "data"},
}
VERDICTS = {
    "arbiter": (("request_changes", r"request[ _-]changes"), ("approve", r"approved?"), ("blocked", r"blocked")),
    "ui-qa": (("fail", r"fail(?:ed)?"), ("pass", r"pass(?:ed)?"), ("blocked", r"blocked")),
}
LABEL = re.compile(r"verdict|disposition|phán quyết|kết luận", re.I)
TICKET = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")
TEST_CMD = re.compile(r"\bvitest\b|\bpnpm\b.*\btest\b|\bunittest\b|\bpytest\b|\bplaywright test\b", re.I)
ERROR_KINDS = ("invalid-structure", "unterminated-quote", "permission denied", "not found", "does not exist")


class MetricsError(Exception):
    pass


def connect(path: "str | Path") -> sqlite3.Connection:
    if not Path(path).is_file():
        raise MetricsError(f"{path}: no such database")
    con = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
    for table, columns in REQUIRED.items():
        have = {r[1] for r in con.execute(f"pragma table_info({table})")}
        missing = sorted(columns - have)
        if missing:
            con.close()
            raise MetricsError(f"schema changed: {table} lacks {', '.join(missing)}")
    return con


def text_len(state: dict) -> int:
    """Characters of text a tool call returned; images and other binary parts are not counted."""
    out = state.get("content")
    if out is None:
        out = state.get("output")
    if isinstance(out, str):
        return len(out)
    if isinstance(out, list):
        return sum(len(p.get("text") or "") for p in out if isinstance(p, dict) and p.get("type", "text") == "text")
    return 0


def verdict(role: str, texts: "list[str]") -> str:
    """The latest verdict a reviewer stated: next to a label, or as the first words of a message."""
    words = VERDICTS[role]
    for text in reversed(texts):
        lines = [ln for ln in text.splitlines() if ln.strip()][:25]
        for i, line in enumerate(lines):
            label = LABEL.search(line)
            if not label:
                continue
            tail = line[label.end():]
            if not re.search(r"\w", tail) and i + 1 < len(lines):  # "## Verdict" with the word on the next line
                tail = lines[i + 1]
            hits = [(m.start(), name) for name, rx in words for m in [re.search(rf"\b{rx}\b", tail, re.I)] if m]
            if hits:
                return min(hits)[1]
        for name, rx in words:
            if lines and re.match(rf"[\W_]*{rx}\b", lines[0], re.I):
                return name
    return "unknown"


def _tool_source(name: str, state: dict) -> str:
    blob = json.dumps(state.get("input"), ensure_ascii=False)
    if "hindsight" in name or (name == "shell" and "recall.py" in blob):
        return "hindsight"
    if name == "execute":
        if "hindsight" in blob or "recall" in blob:
            return "hindsight"
        return "figwright" if "figwright" in blob else "mcp-other"
    return name


def _error_kind(state: dict) -> str:
    blob = json.dumps(state.get("error")).lower()
    return next((k for k in ERROR_KINDS if k in blob), "other")


def _stats(values: "list[int]") -> dict:
    return {"median": round(statistics.median(values)) if values else 0, "max": max(values, default=0)}


def _sum(counters) -> collections.Counter:
    total: collections.Counter = collections.Counter()
    for c in counters:
        total.update(c)
    return total


def _ranked(counter: collections.Counter) -> dict:
    return {k: v for k, v in sorted(counter.items(), key=lambda kv: (-kv[1], str(kv[0])))}


def read_session(con: sqlite3.Connection, sid: str) -> dict:
    out = {"steps": 0, "peak": 0, "texts": [], "errors": collections.Counter(), "calls": collections.Counter(),
           "chars": collections.Counter(), "recalls": [], "recall_uncapped": 0, "test_ms": 0, "test_runs": 0,
           "test_unfinished": 0, "commit": False, "push": False}
    rows = con.execute("select data from session_message where session_id=? and type='assistant' order by seq", (sid,))
    for (raw,) in rows:
        try:
            msg = json.loads(raw)
        except ValueError:
            out["errors"]["message:unreadable"] += 1
            continue
        out["steps"] += 1
        tok = msg.get("tokens") or {}
        cache = tok.get("cache") or {}
        out["peak"] = max(out["peak"], (tok.get("input") or 0) + (cache.get("read") or 0) + (cache.get("write") or 0))
        for part in msg.get("content") or []:
            kind = part.get("type") or ""
            if kind == "text" and (part.get("text") or "").strip():
                out["texts"].append(part["text"])
            if "tool" in kind:
                _read_tool(out, part)
    return out


def _read_tool(out: dict, part: dict) -> None:
    name, state = part.get("name") or "unknown", part.get("state") or {}
    source, size = _tool_source(name, state), text_len(state)
    out["calls"][name] += 1
    out["chars"][source] += size
    if state.get("status") == "error":
        out["errors"][f"{name}:{_error_kind(state)}"] += 1
    blob = json.dumps(state.get("input"), ensure_ascii=False)
    if source == "hindsight" and "recall" in blob + name:
        out["recalls"].append(size)
        out["recall_uncapped"] += "max_tokens" not in blob and "recall.py" not in blob
    if name != "shell":
        return
    cmd = str((state.get("input") or {}).get("command") or "")
    out["commit"] |= bool(re.search(r"\bgit\b[^|;&]*\bcommit\b", cmd))
    out["push"] |= bool(re.search(r"\bgit\b[^|;&]*\bpush\b", cmd)) and "dry-run" not in cmd
    if TEST_CMD.search(cmd):
        times = part.get("time") or {}
        begin, end = times.get("ran") or times.get("created"), times.get("completed")
        out["test_runs"] += 1
        if begin and end and end >= begin:
            out["test_ms"] += end - begin
        else:
            out["test_unfinished"] += 1


def _ticket_row(s: dict, kids: "list[dict]") -> dict:
    """`kids` in creation order. `pushes` compares that order only: a lead to check, not proof."""
    pushes = collections.Counter(reviewed=0, commit_after_review=0, no_review=0)
    reviewed = dirty = False
    for kid in kids:
        if kid["agent"] == "arbiter":
            reviewed, dirty = True, False
        elif kid["agent"].startswith("worker") and kid["commit"]:
            dirty = True
        elif kid["agent"] == "agentgit" and kid["push"]:
            pushes["no_review" if not reviewed else "commit_after_review" if dirty else "reviewed"] += 1
    return {
        "session": s["id"], "tickets": sorted({t for x in [s, *kids] for t in x["tickets"]}),
        "dispatches": dict(sorted(collections.Counter(k["agent"] for k in kids).items())),
        "arbiter": [verdict("arbiter", k["texts"]) for k in kids if k["agent"] == "arbiter"],
        "ui_qa": [verdict("ui-qa", k["texts"]) for k in kids if k["agent"] == "ui-qa"],
        "pushes": dict(pushes), "peak_context": s["peak"],
    }


def collect(con: sqlite3.Connection, since: int, until: int, prices: "dict | None" = None) -> dict:
    rows = con.execute(
        "select id, parent_id, agent, model, title, time_created, tokens_input, tokens_output, tokens_cache_read, "
        "tokens_cache_write from session_v2 where time_created >= ? and time_created < ? "
        f"and agent in ({','.join('?' * len(AGENTS))}) order by time_created, id", (since, until, *AGENTS)).fetchall()
    per: "dict[str, list[dict]]" = collections.defaultdict(list)
    children: "dict[str, list[dict]]" = collections.defaultdict(list)
    for sid, parent, agent, model, title, created, t_in, t_out, c_read, c_write in rows:
        s = read_session(con, sid)
        s.update(id=sid, agent=agent, model=model or "", tickets=sorted(set(TICKET.findall(title or ""))),
                 tokens={"input": t_in or 0, "output": t_out or 0, "cache_read": c_read or 0, "cache_write": c_write or 0})
        per[agent].append(s)
        if parent:
            children[parent].append(s)

    agents: dict = {}
    total_usd, unpriced = 0.0, 0
    for agent, sessions in sorted(per.items()):
        recalls = [n for s in sessions for n in s["recalls"]]
        agents[agent] = {
            "sessions": len(sessions), "tokens": dict(sorted(_sum(s["tokens"] for s in sessions).items())),
            "steps": _stats([s["steps"] for s in sessions]), "peak_context": _stats([s["peak"] for s in sessions]),
            "sessions_with_recall": sum(bool(s["recalls"]) for s in sessions),
            "recall": {"calls": len(recalls), "chars": sum(recalls), **_stats(recalls),
                       "without_max_tokens": sum(s["recall_uncapped"] for s in sessions)},
            "read_chars_by_source": _ranked(_sum(s["chars"] for s in sessions)),
            "tool_calls": _ranked(_sum(s["calls"] for s in sessions)),
            "tool_errors": _ranked(_sum(s["errors"] for s in sessions)),
            "test_runs": sum(s["test_runs"] for s in sessions),
            "test_minutes": round(sum(s["test_ms"] for s in sessions) / 60000),
            "test_runs_without_end": sum(s["test_unfinished"] for s in sessions),
        }
        if prices:
            usd = 0.0
            for s in sessions:
                row = next((v for k, v in prices["usd_per_mtok"].items() if k in s["model"]), None)
                if row is None:
                    unpriced += 1
                else:
                    usd += sum(n * float(row[k]) for k, n in s["tokens"].items()) / 1e6
            agents[agent]["usd"] = round(usd, 2)
            total_usd += usd
    tickets = [_ticket_row(s, children.get(s["id"], [])) for s in per.get("forge", [])]
    iso = lambda ms: dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%d")
    result = {
        "since": iso(since), "until": iso(until), "sessions": len(rows), "agents": agents,
        "verdicts": {role: dict(sorted(collections.Counter(verdict(role, s["texts"]) for s in per.get(role, [])).items()))
                     for role in VERDICTS},
        "pushes": dict(sorted(_sum(t["pushes"] for t in tickets).items())), "forge_sessions": tickets,
    }
    if prices:
        result["usd"] = {"total": round(total_usd, 2), "prices_checked_on": prices["checked_on"],
                         "sessions_without_price": unpriced}
    return result


def load_prices(path: str) -> dict:
    try:
        prices = json.loads(Path(path).read_text(encoding="utf-8"))
        dt.date.fromisoformat(prices["checked_on"])
        for row in prices["usd_per_mtok"].values():
            for key in ("input", "output", "cache_read", "cache_write"):
                float(row[key])
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise MetricsError(f"{path}: prices need checked_on and usd_per_mtok ({exc!r})") from None
    return prices


def markdown(m: dict) -> str:
    out = [f"# Harness metrics {m['since']} to {m['until']} (end exclusive, UTC)", "", f"Sessions: {m['sessions']}", "",
           "| Agent | Sessions | Output tok | Cache read tok | Steps med/max | Peak context med/max | Recall calls "
           "| Recall chars med/max | No max_tokens | Test min |", "|---|---|---|---|---|---|---|---|---|---|"]
    for name, a in m["agents"].items():
        out.append(f"| {name} | {a['sessions']} | {a['tokens'].get('output', 0)} | {a['tokens'].get('cache_read', 0)} "
                   f"| {a['steps']['median']}/{a['steps']['max']} | {a['peak_context']['median']}/{a['peak_context']['max']} "
                   f"| {a['recall']['calls']} | {a['recall']['median']}/{a['recall']['max']} "
                   f"| {a['recall']['without_max_tokens']} | {a['test_minutes']} |")
    sources = m["agents"].get("forge", {}).get("read_chars_by_source", {})
    total = sum(sources.values())
    out += ["", "## What Forge reads (text characters, no images)", ""]
    out += [f"- {k}: {v} ({v / total:.0%})" for k, v in sources.items() if v]
    out += ["", "## Verdicts", ""] + [f"- {r}: {json.dumps(v)}" for r, v in m["verdicts"].items()]
    out += ["", "## Pushes by agentgit", "", "From dispatch order inside one Forge session; a lead to check, not proof.",
            f"- {json.dumps(m['pushes'])}", "", "## Tool errors", ""]
    out += [f"- {n}: {json.dumps(a['tool_errors'])}" for n, a in m["agents"].items() if a["tool_errors"]]
    if "usd" in m:
        out += ["", f"## API-equivalent cost: {m['usd']['total']} USD (prices checked {m['usd']['prices_checked_on']}, "
                    f"{m['usd']['sessions_without_price']} sessions without a price)", ""]
        out += [f"- {n}: {a['usd']}" for n, a in m["agents"].items()]
    return "\n".join(out) + "\n"


def main(argv: "list[str] | None" = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(prog="forge_metrics.py", description=__doc__.splitlines()[0])
    parser.add_argument("--since", required=True, type=dt.date.fromisoformat)
    parser.add_argument("--until", required=True, type=dt.date.fromisoformat)
    parser.add_argument("--db", default=str(Path.home() / ".local" / "share" / "opencode" / "opencode.db"))
    parser.add_argument("--json")
    parser.add_argument("--prices")
    ns = parser.parse_args(argv)
    ms = lambda d: int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp() * 1000)
    try:
        if ns.until <= ns.since:
            raise MetricsError("--until must be after --since")
        prices = load_prices(ns.prices) if ns.prices else None
        con = connect(ns.db)
        try:
            result = collect(con, ms(ns.since), ms(ns.until), prices)
        finally:
            con.close()
    except (MetricsError, sqlite3.Error) as exc:
        print(f"forge_metrics: {exc}", file=sys.stderr)
        return 2
    if ns.json:
        Path(ns.json).parent.mkdir(parents=True, exist_ok=True)
        Path(ns.json).write_text(json.dumps(result, indent=1, ensure_ascii=False, sort_keys=True) + "\n",
                                 encoding="utf-8", newline="\n")
    print(markdown(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
