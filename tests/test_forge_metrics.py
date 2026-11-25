import contextlib
import hashlib
import importlib.util
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("forge_metrics", ROOT / "tools" / "forge_metrics.py")
fm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fm)

DAY = 86_400_000
T0 = 1_793_750_400_000  # 2026-11-04T00:00:00Z
SECRET = "CHAT-TEXT-MUST-NOT-LEAK"


def tool(name, inp, text="", status="completed", error=None, **time):
    state = {"status": status, "input": inp, "content": [{"type": "text", "text": text}]}
    if error:
        state["error"] = {"message": error}
    return {"type": "tool", "name": name, "state": state, "time": time}


def say(text):
    return {"type": "text", "text": text}


class ForgeMetricsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name, "opencode.db")
        self.con = sqlite3.connect(self.db)
        self.con.execute("create table session_v2 (id text, parent_id text, agent text, model text, title text, time_created int, "
                         "tokens_input int, tokens_output int, tokens_cache_read int, tokens_cache_write int)")
        self.con.execute("create table session_message (session_id text, type text, seq int, data text)")
        self.n = 0

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def session(self, agent, parts=(), parent=None, title="", at=None, model="claude-opus-5-5", peak=100):
        self.n += 1
        sid = f"s{self.n}"
        self.con.execute("insert into session_v2 values (?,?,?,?,?,?,?,?,?,?)",
                         (sid, parent, agent, model, title, T0 + self.n if at is None else at, 10, 20, 30, 40))
        msg = {"tokens": {"input": peak, "cache": {"read": 5, "write": 1}}, "content": list(parts)}
        self.con.execute("insert into session_message values (?,?,?,?)", (sid, "assistant", 1, json.dumps(msg)))
        self.con.commit()
        return sid

    def collect(self, since=T0, until=T0 + DAY, prices=None):
        con = fm.connect(self.db)
        try:
            return fm.collect(con, since, until, prices)
        finally:
            con.close()

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = fm.main(["--db", str(self.db), "--since", "2026-11-04", "--until", "2026-11-05", *args])
        return code, out.getvalue(), err.getvalue()

    def test_database_is_untouched_and_cannot_be_written(self):
        self.session("forge")
        self.con.close()
        before = hashlib.sha256(self.db.read_bytes()).hexdigest()
        self.assertEqual(self.run_main()[0], 0)
        self.assertEqual(hashlib.sha256(self.db.read_bytes()).hexdigest(), before)
        con = fm.connect(self.db)
        with self.assertRaises(sqlite3.OperationalError):
            con.execute("delete from session_v2")
        con.close()

    def test_output_never_contains_chat_commands_titles_or_errors(self):
        self.session("forge", [say(SECRET), tool("shell", {"command": f"echo {SECRET}"}, SECRET, "error", SECRET)],
                     title=f"NACC-12 {SECRET}")
        target = Path(self.tmp.name, "out.json")
        code, out, _ = self.run_main("--json", str(target))
        self.assertEqual(code, 0)
        self.assertNotIn(SECRET, out + target.read_text(encoding="utf-8"))
        self.assertIn("NACC-12", target.read_text(encoding="utf-8"))

    def test_same_range_gives_the_same_bytes(self):
        forge = self.session("forge", title="NACC-1")
        self.session("arbiter", [say("Verdict: approve")], parent=forge)
        paths = [Path(self.tmp.name, f"{i}.json") for i in (1, 2)]
        for path in paths:
            self.assertEqual(self.run_main("--json", str(path))[0], 0)
        self.assertEqual(paths[0].read_bytes(), paths[1].read_bytes())

    def test_range_end_is_exclusive(self):
        self.session("forge", at=T0)
        self.session("forge", at=T0 + DAY)
        self.session("forge", at=T0 - 1)
        self.assertEqual(self.collect()["sessions"], 1)

    def test_changed_schema_stops_with_exit_2(self):
        self.con.execute("alter table session_v2 rename column tokens_output to tokens_out")
        self.con.commit()
        code, out, err = self.run_main()
        self.assertEqual((code, out), (2, ""))
        self.assertIn("tokens_output", err)

    def test_missing_database_is_an_error_and_is_not_created(self):
        missing = Path(self.tmp.name, "nope.db")
        with self.assertRaises(fm.MetricsError):
            fm.connect(missing)
        self.assertFalse(missing.exists())

    def test_verdict_reading(self):
        cases = {
            ("arbiter", "Verdict: approve"): "approve",
            ("arbiter", "**Disposition: `request changes`**\n\nwould approve after F1"): "request_changes",
            ("arbiter", "Em ghi phán quyết.\n\n# Disposition: `approve`"): "approve",
            ("arbiter", "## Verdict\n\n**approve**"): "approve",
            ("arbiter", "request_changes\n1. x"): "request_changes",
            ("arbiter", "I looked at the approve button in the UI"): "unknown",
            ("ui-qa", "## Verdict: `fail`\npass on others"): "fail",
            ("ui-qa", "**Verdict: pass** tại abc"): "pass",
            ("ui-qa", "Nothing to report"): "unknown",
        }
        for (role, text), want in cases.items():
            with self.subTest(text=text):
                self.assertEqual(fm.verdict(role, [text]), want)

    def test_latest_verdict_wins_and_a_follow_up_without_one_does_not_hide_it(self):
        self.assertEqual(fm.verdict("arbiter", ["Verdict: request changes", "Verdict: approve", "Thanks, done."]), "approve")

    def test_recall_sizes_and_missing_caps(self):
        self.session("forge", [
            tool("execute", {"code": "hindsight.recall({query:'x'})"}, "a" * 100),
            tool("execute", {"code": "hindsight.recall({query:'x', max_tokens: 50})"}, "a" * 40),
            tool("shell", {"command": "python E:/config_harmess/tools/recall.py --repo . x"}, "a" * 10),
            tool("execute", {"code": "hindsight.retain({})"}, "ok"),
        ])
        forge = self.collect()["agents"]["forge"]
        self.assertEqual(forge["recall"], {"calls": 3, "chars": 150, "median": 40, "max": 100, "without_max_tokens": 1})
        self.assertEqual(forge["read_chars_by_source"], {"hindsight": 152})

    def test_images_are_not_counted_as_text(self):
        part = tool("read", {"path": "a.png"}, "hi")
        part["state"]["content"].append({"type": "image", "data": "x" * 5000})
        self.session("ui-qa", [part])
        self.assertEqual(self.collect()["agents"]["ui-qa"]["read_chars_by_source"], {"read": 2})

    def test_push_order_against_review(self):
        forge = self.session("forge", title="NACC-73 fix")
        commit, push = [tool("shell", {"command": "git commit -m x"})], [tool("shell", {"command": "git push -v origin x"})]
        for agent, parts in (("agentgit", push), ("worker-low", commit), ("arbiter", [say("approve")]), ("agentgit", push),
                             ("worker-low", commit), ("agentgit", push), ("agentgit", [tool("shell", {"command": "git push --dry-run"})])):
            self.session(agent, parts, parent=forge)
        result = self.collect()
        self.assertEqual(result["pushes"], {"commit_after_review": 1, "no_review": 1, "reviewed": 1})
        row = result["forge_sessions"][0]
        self.assertEqual((row["tickets"], row["arbiter"], row["dispatches"]["agentgit"]), (["NACC-73"], ["approve"], 4))

    def test_tool_errors_and_test_minutes(self):
        self.session("forge", [tool("shell", {"command": "x"}, "", "error", "scanner: invalid-structure")])
        self.session("worker-low", [tool("shell", {"command": "npx vitest run"}, "", ran=0 + 1, completed=120_001),
                                    tool("shell", {"command": "npx vitest run"}, "", ran=5)])
        agents = self.collect()["agents"]
        self.assertEqual(agents["forge"]["tool_errors"], {"shell:invalid-structure": 1})
        self.assertEqual((agents["worker-low"]["test_runs"], agents["worker-low"]["test_minutes"],
                          agents["worker-low"]["test_runs_without_end"]), (2, 2, 1))

    def test_money_needs_a_dated_price_file(self):
        self.session("arbiter")
        self.session("forge", model="other-model")
        self.assertNotIn("usd", self.collect())
        prices = Path(self.tmp.name, "p.json")
        row = {"input": 1, "output": 2, "cache_read": 0.5, "cache_write": 4}
        prices.write_text(json.dumps({"usd_per_mtok": {"opus": row}}), encoding="utf-8")
        code, _, err = self.run_main("--prices", str(prices))
        self.assertEqual(code, 2)
        self.assertIn("checked_on", err)
        result = self.collect(prices={"checked_on": "2026-11-25", "usd_per_mtok": {"opus": {k: v * 1e6 for k, v in row.items()}}})
        self.assertEqual(result["agents"]["arbiter"]["usd"], 10 + 40 + 15 + 160)
        self.assertEqual(result["usd"]["sessions_without_price"], 1)

    def test_until_must_follow_since(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(fm.main(["--db", str(self.db), "--since", "2026-11-05", "--until", "2026-11-05"]), 2)


if __name__ == "__main__":
    unittest.main()
