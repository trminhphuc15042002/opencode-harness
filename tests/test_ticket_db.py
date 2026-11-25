import contextlib
import importlib.util
import io
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("ticket_db", ROOT / "tools" / "ticket_db.py")
tdb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tdb)
PASSWORD = "pw-" + "never-print"
ENV = f"# dev\nPOSTGRES_USER=nacc\nNACC_DEV_UI=1\nDATABASE_URL=postgres://nacc:{PASSWORD}@127.0.0.1:5433/nacc?sslmode=disable\n"
PORTS = "127.0.0.1:5433->5432/tcp"


class FakeDocker:
    """Answers docker, passes git through, and keeps the databases as {name: comment}."""

    endpoint = "npipe:////./pipe/docker_engine"

    def __init__(self, ports=(PORTS,)):
        self.ports, self.dbs, self.calls, self.fail_copy = list(ports), {"postgres": "", "nacc": ""}, [], False

    def __call__(self, args, stdin=None):
        if args[0] == "git":
            return REAL_RUN(args, stdin)
        self.calls.append((args, stdin))
        if args[1] == "context":
            return self.endpoint + "\n"
        if args[1] == "ps":
            return "".join(json.dumps({"ID": f"c{i}", "Ports": p}) + "\n" for i, p in enumerate(self.ports))
        if "sh" in args:
            if self.fail_copy:
                raise tdb.Failed("docker failed: ERROR: boom")
            return ""
        sql = stdin.decode()
        if sql.startswith("select"):
            return "".join(f"{n}\t{c}\n" for n, c in self.dbs.items())
        name = sql.split('"')[1]
        if sql.startswith("create"):
            self.dbs[name] = ""
        elif sql.startswith("comment"):
            self.dbs[name] = sql.split(" is '")[1].rsplit("'", 1)[0]
        elif sql.startswith("drop"):
            self.dbs.pop(name, None)
        return ""


REAL_RUN = tdb.run


class TicketDbTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.main = Path(self.tmp.name, "main")
        self.main.mkdir()
        for args in (["init", "-q", "-b", "main"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
            self.git(*args)
        (self.main / ".gitignore").write_text(".env\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        (self.main / ".env").write_text(ENV, encoding="utf-8")
        self.a, self.b = self.tree("NACC-1-Một nhánh"), self.tree("NACC-2")
        self.docker = FakeDocker()
        patch = mock.patch.object(tdb, "run", self.docker)
        patch.start()
        self.addCleanup(patch.stop)

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.main), *args], check=True, capture_output=True, text=True).stdout.strip()

    def tree(self, name):
        path = Path(self.tmp.name, name)
        self.git("worktree", "add", "-q", str(path), "-b", f"b{len(name)}")
        return path

    def call(self, action, path):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = tdb.main([action, "--worktree", str(path)])
        self.assertNotIn(PASSWORD, out.getvalue() + err.getvalue())
        return code, out.getvalue() + err.getvalue()

    def ticket_dbs(self):
        return [n for n in self.docker.dbs if "_t_" in n]

    def test_create_copies_into_a_named_database_and_points_env_at_it(self):
        code, out = self.call("create", self.a)
        self.assertEqual(code, 0, out)
        (name,) = self.ticket_dbs()
        self.assertRegex(name, r"^nacc_t_nacc_1_m[a-z0-9_]*_[0-9a-f]{8}$")
        text = (self.a / ".env").read_text(encoding="utf-8")
        self.assertIn(f"postgres://nacc:{PASSWORD}@127.0.0.1:5433/{name}?sslmode=disable\n", text)
        self.assertEqual(text.count("DATABASE_URL="), 1)
        self.assertIn("NACC_DEV_UI=1\n", text)
        self.assertTrue(text.startswith(f"# ticket_db: {name}\n"))
        self.assertEqual((self.main / ".env").read_text(encoding="utf-8"), ENV)

    def test_the_password_never_reaches_a_command_line(self):
        self.call("create", self.a)
        self.call("drop", self.a)
        self.assertNotIn(PASSWORD, repr(self.docker.calls))

    def test_two_worktrees_get_two_databases(self):
        self.call("create", self.a)
        self.call("create", self.b)
        self.assertEqual(len(set(self.ticket_dbs())), 2)

    def test_drop_removes_only_this_worktrees_database_and_env(self):
        self.call("create", self.a)
        self.call("create", self.b)
        self.assertEqual(self.call("drop", self.a)[0], 0)
        self.assertEqual(len(self.ticket_dbs()), 1)
        self.assertFalse((self.a / ".env").exists())
        self.assertTrue((self.b / ".env").exists())
        self.assertIn("nothing to drop", self.call("drop", self.a)[1])

    def test_a_database_without_this_worktrees_mark_is_never_dropped(self):
        self.call("create", self.a)
        (name,) = self.ticket_dbs()
        for comment in ("", "someone else's", "ticket_db:e:/other"):
            with self.subTest(comment=comment):
                self.docker.dbs[name] = comment
                self.assertEqual(self.call("drop", self.a)[0], 1)
                self.assertIn(name, self.docker.dbs)
                self.assertEqual(self.call("create", self.a)[0], 1)
                self.assertTrue((self.a / ".env").exists())

    def test_the_dev_database_is_never_dropped(self):
        for text in (ENV.replace("/nacc?", "/nacc_t_x?"), ENV.replace("/nacc?", "/postgres-x?")):
            (self.main / ".env").write_text(text, encoding="utf-8")
            self.assertEqual(self.call("drop", self.a)[0], 1)
        self.assertEqual(set(self.docker.dbs), {"postgres", "nacc"})
        self.assertFalse([c for c in self.docker.calls if c[1] and b"drop" in c[1]])

    def test_an_existing_env_is_never_overwritten_or_removed(self):
        (self.a / ".env").write_text("MINE=1\n", encoding="utf-8")
        self.assertEqual(self.call("create", self.a)[0], 1)
        self.assertEqual(self.ticket_dbs(), [])
        self.assertIn("nothing", self.call("drop", self.b)[1])
        (self.a / ".env").unlink()
        self.call("create", self.a)
        (self.a / ".env").write_text("MINE=2\n", encoding="utf-8")
        code, out = self.call("drop", self.a)
        self.assertEqual(code, 0)
        self.assertIn("kept .env", out)
        self.assertEqual((self.a / ".env").read_text(encoding="utf-8"), "MINE=2\n")

    def test_env_must_be_git_ignored(self):
        (self.a / ".gitignore").write_text("", encoding="utf-8")
        self.assertEqual(self.call("create", self.a)[0], 1)
        self.assertEqual(self.docker.calls, [])

    def test_only_this_machine(self):
        for host in ("10.0.0.5", "db.example.com", "127.0.0.1.example.com", "[::1]", "0.0.0.0", "", "127.0.0.1@evil.example"):
            with self.subTest(host=host):
                (self.main / ".env").write_text(ENV.replace("@127.0.0.1:", f"@{host}:"), encoding="utf-8")
                self.assertEqual(self.call("create", self.a)[0], 1)
        for query in ("?host=10.0.0.5", "?sslmode=disable&hostaddr=10.0.0.5", "?dbname=nacc", "?port=9999", "?service=x", "?h%6Fst=db.example.com"):
            (self.main / ".env").write_text(ENV.replace("?sslmode=disable", query), encoding="utf-8")
            self.assertEqual(self.call("create", self.a)[0], 1)
        self.assertEqual(self.docker.calls, [])

    def test_a_remote_docker_is_refused(self):
        with mock.patch.dict(os.environ, {"DOCKER_HOST": "tcp://203.0.113.9:2375"}):
            self.assertEqual(self.call("create", self.a)[0], 1)
        for endpoint in ("tcp://203.0.113.9:2375", "ssh://me@host", ""):
            with self.subTest(endpoint=endpoint), mock.patch.dict(os.environ, {"DOCKER_HOST": ""}):
                self.docker.endpoint = endpoint
                self.assertEqual(self.call("create", self.a)[0], 1)
        self.assertFalse([c for c in self.docker.calls if c[0][1] != "context"])

    def test_only_a_single_loopback_container(self):
        for ports in ([], [PORTS, PORTS], ["0.0.0.0:5433->5432/tcp"], [PORTS + ", 0.0.0.0:5433->5432/tcp"], ["127.0.0.1:5433->3306/tcp"], ["127.0.0.1:5434->5432/tcp"]):
            with self.subTest(ports=ports):
                self.docker.ports = ports
                self.assertEqual(self.call("create", self.a)[0], 1)
        self.assertEqual(self.ticket_dbs(), [])

    def test_names_from_env_cannot_carry_sql_or_shell(self):
        for old, new in (("/nacc?", "/nacc%22;drop?"), ("/nacc?", "/?"), ("/nacc?", "/$(x)?"), ("nacc:", "na'cc:"), ("nacc:", "-U:"), ("postgres://", "mysql://")):
            with self.subTest(new=new):
                (self.main / ".env").write_text(ENV.replace(old, new), encoding="utf-8")
                self.assertEqual(self.call("create", self.a)[0], 1)
        self.assertEqual(self.docker.calls, [])

    def test_missing_or_useless_env_is_refused(self):
        for text in ("", "DATABASE_URL=\n", "DATABASE_URL=postgres://nacc@127.0.0.1:x/nacc\n"):
            (self.main / ".env").write_text(text, encoding="utf-8")
            self.assertEqual(self.call("create", self.a)[0], 1)
        (self.main / ".env").unlink()
        self.assertEqual(self.call("create", self.a)[0], 1)

    def test_the_main_checkout_and_other_folders_are_refused(self):
        self.assertEqual(self.call("create", self.main)[0], 1)
        self.assertEqual(self.call("create", Path(self.tmp.name, "nope"))[0], 2)
        self.assertEqual(self.call("drop", self.main)[0], 1)

    def test_a_failed_copy_leaves_nothing_behind(self):
        self.docker.fail_copy = True
        self.assertEqual(self.call("create", self.a)[0], 2)
        self.assertEqual(self.ticket_dbs(), [])
        self.assertFalse((self.a / ".env").exists())

    def test_list_shows_owner_and_missing_worktrees(self):
        self.call("create", self.a)
        self.assertIn(self.ticket_dbs()[0], self.call("list", self.b)[1])
        self.docker.dbs["nacc_t_gone_00000000"] = "ticket_db:e:/gone"
        self.docker.dbs["other_t_x_00000000"] = "ticket_db:e:/x"
        out = self.call("list", self.b)[1]
        self.assertIn("(worktree gone)", out)
        self.assertNotIn("other_t_x", out)

    def test_database_names_fit_postgres(self):
        source = tdb.Source(ENV.replace("/nacc?", f"/{'d' * 31}?"))
        name = tdb.db_name(source, Path(self.tmp.name, "X" * 200))
        self.assertLessEqual(len(name), 63)
        self.assertRegex(name, tdb.IDENT_LONG)

    def test_tool_failures_do_not_echo_their_output(self):
        res = subprocess.CompletedProcess([], 1, b"", f"psql: connection string {PASSWORD}\nERROR:  no such thing\n".encode())
        with mock.patch.object(tdb.subprocess, "run", return_value=res), self.assertRaises(tdb.Failed) as caught:
            REAL_RUN(["docker", "x"])
        self.assertNotIn(PASSWORD, str(caught.exception))
        self.assertIn("no such thing", str(caught.exception))


@unittest.skipUnless(os.environ.get("TICKET_DB_LIVE") == "1" and shutil.which("docker"), "set TICKET_DB_LIVE=1 to start a throwaway Postgres container")
class LiveTicketDbTests(unittest.TestCase):
    """A throwaway postgres:17-alpine with a random password on a random loopback port; never the developer's own."""

    def test_two_worktrees_do_not_see_each_other(self):
        password, name = secrets.token_hex(8), f"ticket-db-test-{secrets.token_hex(4)}"
        docker = lambda *a, **k: subprocess.run(["docker", *a], check=True, capture_output=True, text=True, encoding="utf-8", **k).stdout.strip()  # noqa: E731
        docker("run", "-d", "--rm", "--name", name, "-e", "POSTGRES_USER=nacc", "-e", "POSTGRES_DB=nacc", "-e", f"POSTGRES_PASSWORD={password}",
               "-p", "127.0.0.1::5432", "postgres:17-alpine")
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        try:
            port = docker("port", name, "5432/tcp").splitlines()[0].rsplit(":", 1)[1]
            psql = lambda db, sql: docker("exec", name, "psql", "-XAtq", "-U", "nacc", "-d", db, "-c", sql)  # noqa: E731
            for _ in range(60):
                with contextlib.suppress(subprocess.CalledProcessError):
                    psql("nacc", "select 1")
                    break
                time.sleep(1)
            time.sleep(2)
            psql("nacc", "create table t (v text); insert into t values ('gốc')")
            main = Path(tmp.name, "main")
            git = lambda *a: subprocess.run(["git", "-C", str(main), *a], check=True, capture_output=True)  # noqa: E731
            main.mkdir()
            git("init", "-q")
            (main / ".gitignore").write_text(".env\n")
            git("add", "-A")
            git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "x")
            (main / ".env").write_text(f"DATABASE_URL=postgres://nacc:{password}@127.0.0.1:{port}/nacc\n")
            trees = [Path(tmp.name, n) for n in ("one", "two")]
            names = []
            for tree in trees:
                git("worktree", "add", "-q", str(tree), "-b", tree.name)
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(tdb.main(["create", "--worktree", str(tree)]), 0)
                self.assertNotIn(password, out.getvalue())
                names.append((tree / ".env").read_text(encoding="utf-8").split("\n")[0].removeprefix(tdb.MARK))
            psql(names[0], "alter table t add column moi int; update t set v = 'một'")
            self.assertEqual(psql(names[0], "select v from t"), "một")
            self.assertEqual([psql(db, "select v from t") for db in (names[1], "nacc")], ["gốc", "gốc"])
            self.assertEqual(psql(names[1], "select count(*) from information_schema.columns where table_name = 't'"), "1")
            for tree in trees:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(tdb.main(["drop", "--worktree", str(tree)]), 0)
            self.assertEqual(psql("nacc", "select datname from pg_database where datname like '%\\_t\\_%'"), "")
            self.assertEqual(psql("nacc", "select v from t"), "gốc")
        finally:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
