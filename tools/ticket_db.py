#!/usr/bin/env python3
"""A private copy of the local dev database for one ticket worktree.

Usage: python E:/config_harmess/tools/ticket_db.py create --worktree <path>
       python E:/config_harmess/tools/ticket_db.py drop   --worktree <path>
       python E:/config_harmess/tools/ticket_db.py list   --worktree <path>

For slices that migrate or write the database at the same time, or UI checks running side by side. `create` reads
`DATABASE_URL` from the main checkout's `.env`, copies that database inside its Docker container to
`<db>_t_<worktree>_<hash>`, and writes `<worktree>/.env` (git-ignored) pointing at the copy. Then run the branch's
migrations as usual. `drop` removes only a database this tool made for this worktree, and the `.env` it wrote.
Only a Postgres container published on this machine's loopback is touched; no connection string or password is
printed. A `DATABASE_URL` in the shell still wins over `.env`. Exit 0 = done, 1 = refused, 2 = usage, git or Docker error.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path

LOOPBACK = ("127.0.0.1", "localhost")
SAFE_QUERY = {"sslmode", "application_name", "connect_timeout"}  # nothing that can name another server or database
IDENT = re.compile(r"[a-z][a-z0-9_]{0,30}")
MARK = "# ticket_db: "
OWNER = "ticket_db:"
TIMEOUT = 900


class Refused(Exception):
    """The request is understood and unsafe, or not this tool's to carry out."""


class Failed(Exception):
    """A tool this one depends on failed."""


def run(args: "list[str]", stdin: "bytes | None" = None) -> str:
    try:
        res = subprocess.run(args, input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Failed(f"{args[0]}: {type(exc).__name__}") from None
    if res.returncode != 0:
        # Never the arguments or the output of psql as a whole: only its ERROR/FATAL lines.
        text = res.stderr.decode("utf-8", "replace")
        lines = [ln.strip() for ln in text.splitlines() if re.search(r"error|fatal|denied|no such|not a git", ln, re.I)]
        raise Failed(f"{args[0]} failed: {' / '.join(lines[:2])[:300] or f'exit {res.returncode}'}")
    return res.stdout.decode("utf-8", "replace")


def git(path: str, *args: str) -> str:
    return run(["git", "-C", path, *args]).strip()


def worktree_paths(path: str) -> "tuple[Path, Path]":
    """(this worktree, main checkout); the main checkout itself is refused."""
    if not os.path.isdir(path):
        raise Failed(f"{path}: not a directory")
    top = Path(git(path, "rev-parse", "--show-toplevel")).resolve()
    common = Path(git(path, "rev-parse", "--path-format=absolute", "--git-common-dir")).resolve()
    if common.name != ".git":
        raise Refused("the main checkout is not a normal clone")
    if common.parent == top:
        raise Refused("this is the main checkout; it keeps the shared dev database")
    return top, common.parent


def env_value(text: str, key: str) -> "str | None":
    found = None
    for line in text.splitlines():
        m = re.match(rf"\s*(?:export\s+)?{key}\s*=\s*(.*?)\s*$", line)
        if m:
            found = m.group(1)
    if found and found[0] in "'\"" and found[-1:] == found[0] and len(found) > 1:
        found = found[1:-1]
    return found


class Source:
    """The dev database named by DATABASE_URL. Its password stays inside `url`."""

    def __init__(self, text: str) -> None:
        self.url = env_value(text, "DATABASE_URL") or ""
        try:
            parts = urllib.parse.urlsplit(self.url)
            self.port = parts.port or 5432
        except ValueError:
            raise Refused("DATABASE_URL in the main checkout's .env is not a URL") from None
        if parts.scheme not in ("postgres", "postgresql"):
            raise Refused("the main checkout's .env has no postgres DATABASE_URL")
        if parts.hostname not in LOOPBACK:
            raise Refused("DATABASE_URL does not point at this machine (127.0.0.1 or localhost)")
        if {k for k, _ in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)} - SAFE_QUERY:
            raise Refused(f"DATABASE_URL has parameters other than {', '.join(sorted(SAFE_QUERY))}")
        self.user, self.db = urllib.parse.unquote(parts.username or ""), urllib.parse.unquote(parts.path.lstrip("/"))
        if not IDENT.fullmatch(self.db) or not IDENT.fullmatch(self.user):
            raise Refused("the database or user name is not a plain identifier")
        if "_t_" in self.db:
            raise Refused("DATABASE_URL already points at a ticket database")
        self._parts = parts

    def url_for(self, db: str) -> str:
        return urllib.parse.urlunsplit(self._parts._replace(path="/" + db))


def local_docker() -> None:
    endpoint = os.environ.get("DOCKER_HOST") or run(["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"]).strip()
    if not endpoint.startswith(("npipe://", "unix://")):
        raise Refused("Docker does not point at this machine")


def container_for(port: int) -> str:
    """The one Postgres container that publishes this port on loopback only."""
    local_docker()
    found = []
    for line in run(["docker", "ps", "--no-trunc", "--format", "{{json .}}"]).splitlines():
        row = json.loads(line)
        if f"127.0.0.1:{port}->5432/tcp" in [p.strip() for p in row.get("Ports", "").split(",")]:
            found.append((row["ID"], row.get("Ports", "")))
    if len(found) != 1:
        raise Refused(f"{len(found)} running containers publish 127.0.0.1:{port} as Postgres; need exactly one")
    if re.search(rf"(0\.0\.0\.0|\[::\]):{port}->", found[0][1]):
        raise Refused("that container is also published beyond this machine")
    return found[0][0]


def db_name(source: Source, top: Path) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", top.name.lower()).strip("_")[:18].strip("_") or "wt"
    tag = hashlib.sha256(os.path.normcase(str(top)).encode("utf-8")).hexdigest()[:8]
    return f"{source.db[:24]}_t_{slug}_{tag}"


def owner(top: Path) -> str:
    return OWNER + os.path.normcase(str(top)).replace("\\", "/")


class Server:
    def __init__(self, container: str, source: Source) -> None:
        self.container, self.user = container, source.user

    def psql(self, sql: str, db: str = "postgres") -> str:
        return run(["docker", "exec", "-i", self.container, "psql", "-X", "-A", "-t", "-q", "-v", "ON_ERROR_STOP=1", "-U", self.user, "-d", db],
                   sql.encode("utf-8")).strip()

    def comments(self) -> "dict[str, str]":
        out = self.psql("select datname || E'\\t' || coalesce(shobj_description(oid, 'pg_database'), '') from pg_database where not datistemplate;")
        return dict((ln.split("\t", 1) + [""])[:2] for ln in out.splitlines() if ln)

    def copy(self, src: str, dst: str) -> None:
        # Names are checked identifiers; the shell gets them as arguments, never inside the script text.
        run(["docker", "exec", self.container, "sh", "-c", 'set -eo pipefail; pg_dump -U "$1" --no-owner "$2" | psql -X -q -v ON_ERROR_STOP=1 -U "$1" -d "$3" >/dev/null',
             "copy", self.user, src, dst])


def literal(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def connect(main: Path) -> "tuple[Source, Server]":
    env = main / ".env"
    if not env.is_file():
        raise Refused(f"{env}: the main checkout has no .env")
    source = Source(env.read_text(encoding="utf-8-sig"))
    return source, Server(container_for(source.port), source)


def ours(name: str, source: Source, comments: "dict[str, str]", top: Path) -> bool:
    return name.startswith(f"{source.db[:24]}_t_") and IDENT_LONG.fullmatch(name) is not None and comments.get(name) == owner(top)


IDENT_LONG = re.compile(r"[a-z][a-z0-9_]{0,62}")


def create(top: Path, main: Path) -> str:
    env = top / ".env"
    if os.path.lexists(env):
        raise Refused(f"{env} already exists; it is never overwritten")
    if subprocess.run(["git", "-C", str(top), "check-ignore", "-q", ".env"], capture_output=True).returncode != 0:
        raise Refused(".env is not git-ignored in this worktree")
    source, server = connect(main)
    name, comments = db_name(source, top), server.comments()
    if name in comments:
        raise Refused(f"database {name} already exists; drop it first" + ("" if ours(name, source, comments, top) else " (it is not this worktree's)"))
    if source.db not in comments:
        raise Refused("the dev database named in .env does not exist in that container")
    server.psql(f'create database "{name}";')
    try:
        server.psql(f'comment on database "{name}" is {literal(owner(top))};')
        server.copy(source.db, name)
        text = (main / ".env").read_text(encoding="utf-8-sig")
        lines = [ln for ln in text.splitlines() if not re.match(r"\s*(?:export\s+)?DATABASE_URL\s*=", ln)]
        with open(env, "x", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join([MARK + name, *lines, f"DATABASE_URL={source.url_for(name)}"]) + "\n")
    except BaseException:
        server.psql(f'drop database if exists "{name}" with (force);')
        raise
    return (f"created {name} (a copy of {source.db}) and wrote .env in the worktree. Run the branch's migrations as usual; "
            "unset DATABASE_URL in the shell if it is set.")


def drop(top: Path, main: Path) -> str:
    source, server = connect(main)
    name, comments = db_name(source, top), server.comments()
    env = top / ".env"
    first = env.read_text(encoding="utf-8-sig").split("\n", 1)[0].strip() if env.is_file() and not env.is_symlink() else ""
    if name in comments and not ours(name, source, comments, top):
        raise Refused(f"database {name} was not made by this tool for this worktree")
    if name == source.db:
        raise Refused("that is the dev database")
    done = []
    if name in comments:
        server.psql(f'drop database "{name}" with (force);')
        done.append(f"dropped {name}")
    if first == MARK + name:
        env.unlink()
        done.append("removed the worktree's .env")
    elif os.path.lexists(env):
        done.append("kept .env: this tool did not write it for this database")
    return "; ".join(done) or "nothing to drop"


def listing(main: Path) -> str:
    source, server = connect(main)
    rows = [(n, c[len(OWNER):]) for n, c in sorted(server.comments().items()) if c.startswith(OWNER) and n.startswith(f"{source.db[:24]}_t_")]
    return "\n".join(f"{n}  {path}{'' if os.path.isdir(path) else '  (worktree gone)'}" for n, path in rows) or "no ticket databases"


def main(argv: "list[str] | None" = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(prog="ticket_db.py", description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument("action", choices=("create", "drop", "list"))
    parser.add_argument("--worktree", required=True, help="absolute path of the ticket worktree")
    ns = parser.parse_args(argv)
    try:
        top, checkout = worktree_paths(ns.worktree)
        print(create(top, checkout) if ns.action == "create" else drop(top, checkout) if ns.action == "drop" else listing(checkout))
    except Refused as exc:
        print(f"ticket_db: refused: {exc}", file=sys.stderr)
        return 1
    except (Failed, OSError, ValueError) as exc:
        print(f"ticket_db: {exc if isinstance(exc, Failed) else type(exc).__name__}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
