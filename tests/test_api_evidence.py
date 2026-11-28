import contextlib
import importlib.util
import io
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("api_evidence", ROOT / "tools" / "api_evidence.py")
ev = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ev)

BRIEF = """# NACC-9 — Tài khoản chi phí
- Branch: feature/NACC-9

## Intent
Source: chat 2026-11-28.
- AC1: Danh sách trả thêm mã tài khoản.
- AC2: Màn hình hiển thị mã tài khoản.
- AC3: Tài khoản không tồn tại trả lỗi 422.

## Mandate
- Gate: v2
- Difficulty: hard
- Files/area (allowed path globs): api/**, web/**
- Out of scope: anything not needed by an AC above
- UI: no
- API-first: on
- API ACs: AC1, AC3
- API paths: api/**

## Acceptance checklist
- [ ] AC1 → x
"""

LIST_OK = """```http
GET /api/expenses?limit=2 HTTP/1.1
Authorization: Bearer <token>
```

```response
HTTP/1.1 200 OK
Content-Type: application/json

{"items": [{"id": 1, "accountCode": "6421"}], "total": 1}
```
"""
CREATE_422 = """```bash
curl -i -X POST http://localhost:3101/api/expenses -H 'Authorization: Bearer <token>' -d '{"accountCode":"0000"}'
```

```response
HTTP/1.1 422 Unprocessable Entity
Content-Type: application/json

{"error": "invalid_account"}
```
"""


NOTES = "\n## Notes\n\n"


def evidence(sha, ac1=LIST_OK, ac3=CREATE_422, head=None, extra=""):
    head = head if head is not None else f"Base URL: http://localhost:3101\nCommit: {sha}\nCaptured: 2026-11-28T10:15:00+07:00\nSource: live\n"
    out = f"# API evidence — NACC-9\n\n{head}\n"
    if ac1 is not None:
        out += f"## AC1 — Danh sách\n\n{ac1}\n"
    if ac3 is not None:
        out += f"## AC3 — Tài khoản lạ\n\n{ac3}\n"
    return out + extra


def rules(found):
    return sorted({r for r, _ in found})


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name, "r")
        self.repo.mkdir()
        for args in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"], ["config", "core.autocrlf", "false"]):
            self.git(*args)
        (self.repo / ".git/info/exclude").write_text(".forge/\n", encoding="utf-8")
        self.sha = self.commit("api/a.py", "1\n")
        (self.repo / ".forge").mkdir()
        self.put("task.md", BRIEF)

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, rel, text):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        return self.git("rev-parse", "HEAD")

    def put(self, name, text):
        (self.repo / ".forge" / name).write_text(text, encoding="utf-8", newline="\n")

    def check(self, text, brief=BRIEF, **kw):
        return ev.check(str(self.repo), text, brief, **kw)

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ev.main(["--repo", str(self.repo), *args])
        return code, out.getvalue(), err.getvalue()

    def test_a_good_file_passes_from_the_command_line(self):
        self.put("api-evidence.md", evidence(self.sha))
        self.assertEqual(self.run_main(), (0, "API_EVIDENCE_PASS\n", ""))
        self.assertEqual(self.run_main("--brief", ".forge/task.md")[:2], (0, "API_EVIDENCE_PASS\n"))

    def test_the_template_with_a_real_commit_passes(self):
        text = (ROOT / "templates/api-evidence.md").read_text(encoding="utf-8").replace("<back-end commit sha the API was started from>", self.sha)
        self.assertEqual(self.check(text, brief=BRIEF.replace("AC1, AC3", "AC1"))[0], [])
        self.assertIn("header", rules(self.check(text.replace(self.sha, "<sha>"), brief=BRIEF.replace("AC1, AC3", "AC1"))[0]))

    def test_a_missing_file_is_a_finding(self):
        code, out, _ = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("no-evidence", out)

    def test_every_api_ac_needs_a_case(self):
        errors, _ = self.check(evidence(self.sha, ac3=None))
        self.assertEqual(rules(errors), ["missing-ac"])
        self.assertIn("AC3", errors[0][1])
        errors, _ = self.check(evidence(self.sha, ac3="no case here\n"))
        self.assertEqual(rules(errors), ["no-case"])
        self.assertEqual(self.check(evidence(self.sha, ac1=None, ac3=CREATE_422), acs=[3])[0], [])

    def test_an_ac_that_is_not_api_backed_may_be_left_out(self):
        self.assertEqual(self.check(evidence(self.sha))[0], [])
        self.assertNotIn("AC2", "".join(m for _, m in self.check(evidence(self.sha))[0]))

    def test_request_and_response_must_pair_up(self):
        request_only = "```http\nGET /api/x\n```\n"
        response_only = "```response\nHTTP/1.1 200 OK\n\n{}\n```\n"
        self.assertEqual(rules(self.check(evidence(self.sha, ac1=request_only))[0]), ["no-case", "no-response"])
        self.assertEqual(rules(self.check(evidence(self.sha, ac1=response_only))[0]), ["no-case", "no-request"])
        self.assertEqual(rules(self.check(evidence(self.sha, ac1=LIST_OK + request_only))[0]), ["no-response"])

    def test_a_request_block_must_look_like_a_request(self):
        self.assertEqual(rules(self.check(evidence(self.sha, ac1=LIST_OK.replace("GET /api", "FETCH /api")))[0]), ["bad-request"])
        self.assertEqual(rules(self.check(evidence(self.sha, ac1=LIST_OK.replace("```http", "```bash")))[0]), ["bad-request"])
        curl = LIST_OK.replace("```http\nGET /api/expenses?limit=2 HTTP/1.1\nAuthorization: Bearer <token>", "```bash\ncurl -s localhost:3101/api/x")
        self.assertEqual(self.check(evidence(self.sha, ac1=curl))[0], [])

    def test_the_response_needs_a_status_line(self):
        for body in ("Content-Type: application/json\n\n{}\n", "200 OK\n\n{}\n", ""):
            with self.subTest(body=body):
                errors, _ = self.check(evidence(self.sha, ac1=LIST_OK.split("```response")[0] + f"```response\n{body}```\n"))
                self.assertEqual(rules(errors), ["no-case", "no-status"])
        self.assertEqual(self.check(evidence(self.sha, ac1=LIST_OK.replace("HTTP/1.1 200 OK", "HTTP/2 200")))[0], [])

    def test_a_json_body_that_does_not_parse_fails_for_2xx_and_4xx_only(self):
        bad = LIST_OK.replace('{"items": [{"id": 1, "accountCode": "6421"}], "total": 1}', '{"items": [,]}')
        self.assertEqual(rules(self.check(evidence(self.sha, ac1=bad))[0]), ["bad-json"])
        self.assertEqual(rules(self.check(evidence(self.sha, ac3=CREATE_422.replace('{"error": "invalid_account"}', "{error: nope")))[0]), ["bad-json"])
        html = bad.replace("application/json", "text/html").replace('{"items": [,]}', "<html>ok</html>")
        self.assertEqual(self.check(evidence(self.sha, ac1=html))[0], [])
        self.assertEqual(self.check(evidence(self.sha, ac1=bad.replace("200 OK", "502 Bad Gateway")))[0], [])
        self.assertEqual(rules(self.check(evidence(self.sha, ac1=LIST_OK.replace('{"items": [{"id": 1, "accountCode": "6421"}], "total": 1}', "")))[0]), ["bad-json"])
        no_body = LIST_OK.replace("200 OK", "204 No Content").replace('{"items": [{"id": 1, "accountCode": "6421"}], "total": 1}', "")
        self.assertEqual(self.check(evidence(self.sha, ac1=no_body))[0], [])

    def test_a_truncated_body_is_not_parsed(self):
        cut = LIST_OK.replace('{"items": [{"id": 1, "accountCode": "6421"}], "total": 1}', '{"items": [{"id": 1, "acc…[truncated 4096 bytes]')
        self.assertEqual(self.check(evidence(self.sha, ac1=cut))[0], [])
        self.assertEqual(self.check(evidence(self.sha, ac1=cut.replace("…", "...")))[0], [])

    def test_the_source_must_be_live(self):
        for value in ("mock", "stub", "fixture", "recorded from Postman", "hand-written", "Live-ish"):
            with self.subTest(value=value):
                head = f"Base URL: http://localhost:3101\nCommit: {self.sha}\nCaptured: 2026-11-28T10:15:00Z\nSource: {value}\n"
                self.assertEqual(rules(self.check(evidence(self.sha, head=head))[0]), ["not-live"])
        no_source = f"Base URL: http://localhost:3101\nCommit: {self.sha}\nCaptured: 2026-11-28T10:15:00Z\n"
        self.assertEqual(rules(self.check(evidence(self.sha, head=no_source))[0]), ["not-live"])
        mock_url = f"Base URL: https://mockapi.io/x\nCommit: {self.sha}\nCaptured: 2026-11-28T10:15:00Z\nSource: live\n"
        self.assertEqual(rules(self.check(evidence(self.sha, head=mock_url))[0]), ["not-live"])
        self.assertEqual(self.check(evidence(self.sha, head=no_source.replace("Z\n", "Z\nSource: `live`\n")))[0], [])

    def test_the_header_is_complete(self):
        full = f"Base URL: http://localhost:3101\nCommit: {self.sha}\nCaptured: 2026-11-28T10:15:00+07:00\nSource: live\n"
        for drop in ("Base URL", "Commit", "Captured"):
            with self.subTest(drop=drop):
                head = "".join(ln + "\n" for ln in full.splitlines() if not ln.startswith(drop))
                self.assertEqual(rules(self.check(evidence(self.sha, head=head))[0]), ["header"])
        for old, new in (("http://localhost:3101", "ftp://x"), ("2026-11-28T10:15:00+07:00", "yesterday"), (self.sha, "zzz")):
            with self.subTest(new=new):
                self.assertEqual(rules(self.check(evidence(self.sha, head=full.replace(old, new)))[0]), ["header"])

    def test_the_commit_must_be_head_or_an_ancestor(self):
        old = self.sha
        self.commit("web/w.ts", "x\n")
        self.assertEqual(self.check(evidence(old))[0], [])
        self.git("switch", "-q", "-c", "other", old)
        side = self.commit("api/b.py", "2\n")
        self.git("switch", "-q", "-")
        errors, _ = self.check(evidence(side))
        self.assertEqual(rules(errors), ["commit-not-ancestor"])

    def test_evidence_older_than_the_api_code_is_stale(self):
        old = self.sha
        self.commit("web/w.ts", "x\n")
        self.assertEqual(self.check(evidence(old))[0], [])
        self.commit("api/a.py", "changed\n")
        errors, _ = self.check(evidence(old))
        self.assertEqual(rules(errors), ["stale-evidence"])
        self.assertEqual(self.check(evidence(self.git("rev-parse", "HEAD")))[0], [])

    def test_uncommitted_api_code_and_an_unknown_commit_fail_and_a_missing_api_path_only_warns(self):
        (self.repo / "api/a.py").write_text("dirty\n", encoding="utf-8")
        self.assertEqual(rules(self.check(evidence(self.sha))[0]), ["uncommitted-api"])
        self.git("checkout", "--", "api/a.py")
        errors, _ = self.check(evidence("a" * 40))
        self.assertEqual(rules(errors), ["commit-unknown"])
        self.assertEqual(self.check(evidence(self.sha[:8]))[0], [])
        self.assertEqual(self.check(evidence(self.sha[:7].upper()))[0], [])
        no_paths = BRIEF.replace("- API paths: api/**\n", "").replace("- Files/area (allowed path globs): api/**, web/**", "- Files/area (allowed path globs): api/**")
        self.assertEqual(self.check(evidence(self.sha), brief=no_paths)[0], [])
        front = BRIEF.replace("- API paths: api/**\n", "- Needs API evidence: yes\n")
        errors, warnings = self.check(evidence(self.sha), brief=front)
        self.assertEqual((errors, rules(warnings)), ([], ["stale-unknown"]))

    def test_secrets_must_be_placeholders(self):
        jwt = ".".join(["eyJ" + "hbGciOiJIUzI1NiJ9", "eyJ" + "zdWIiOiIxMjM0NTY3ODkwIn0", "dBjftJeZ4CVPmB92K27uhbUJU1p1r"])
        stripe = "sk_" + "live_" + "0123456789abcdef"
        dirty = (f"Authorization: Bearer {jwt}", "Authorization: Bearer abc123", 'Authorization: Basic dXNlcjpwYXNz',
                 'Cookie: sid=abc123', 'Set-Cookie: sid=abc123; HttpOnly', 'X-Api-Key: k_live_9999', '{"password": "hunter2"}',
                 '"access_token": "abcdef"', "password=hunter2", f'{{"token": "{jwt}"}}', f"curl -H 'Authorization: Bearer {stripe}'",
                 '{"accessToken": "abcdef"}', '{"refreshToken": "abcdef"}', '{"idToken": "abcdef"}', '{"apiKey": "abcdef"}',
                 '{"clientSecret": "abcdef"}', '{"Password": "hunter2"}', '{"secretKey": "abcdef"}', '{"authToken": "abcdef"}',
                 "curl -u admin:hunter2 http://x", "curl --user admin:hunter2 http://x", "curl --user=admin:hunter2 http://x",
                 "curl -u 'admin:hunter2' http://x", "curl http://admin:hunter2@localhost:3101/api")
        for line in dirty:
            with self.subTest(line=line):
                body = f"curl http://x -d '{line}'" if "curl" not in line else line
                errors, _ = self.check(evidence(self.sha, extra=NOTES + f"```bash\n{body}\n```\n"))
                self.assertEqual(rules(errors), ["secret"], line)
        clean = ("Authorization: Bearer <token>", "Authorization: Bearer <redacted>", 'Authorization: Bearer $TOKEN', '{"password": "<redacted>"}',
                 '{"token": "<token>"}', 'Cookie: sid=<redacted>', '{"errors": {"password": ["Mật khẩu quá ngắn"]}}', '{"password": ""}',
                 '{"password": "Mật khẩu quá ngắn"}', '"tokenType": "Bearer"', "-d password=<redacted>",
                 "curl -u admin:<redacted> http://x", "curl -u admin:$PASS http://x", "curl -u admin http://x", '{"accessTokenExpiresIn": 3600}',
                 '{"accessToken": "<token>"}', "curl http://localhost:3101/api")
        for line in clean:
            with self.subTest(line=line):
                self.assertEqual(self.check(evidence(self.sha, extra=NOTES + f"```bash\ncurl http://x -d '{line}'\n```\n"))[0], [], line)

    def test_the_secret_finding_does_not_echo_the_secret(self):
        errors, _ = self.check(evidence(self.sha, extra=NOTES + "Authorization: Bearer topsecretvalue\n"))
        self.assertEqual(rules(errors), ["secret"])
        self.assertNotIn("topsecretvalue", errors[0][1])

    def test_an_error_ac_without_a_4xx_case_warns(self):
        _, warnings = self.check(evidence(self.sha, ac3=LIST_OK))
        self.assertEqual(rules(warnings), ["no-negative-case"])
        self.assertIn("AC3", warnings[0][1])
        self.assertEqual(self.check(evidence(self.sha))[1], [])
        _, warnings = self.check(evidence(self.sha, ac1=LIST_OK), brief=BRIEF.replace("Danh sách trả thêm mã tài khoản.", "Danh sách trả lỗi 403 khi thiếu quyền."))
        self.assertEqual(rules(warnings), ["no-negative-case"])

    def test_without_a_brief_only_the_file_is_checked_and_it_says_so(self):
        errors, warnings = ev.check(str(self.repo), evidence(self.sha), None)
        self.assertEqual((errors, rules(warnings)), ([], ["no-brief", "stale-unknown"]))
        self.assertEqual(rules(ev.check(str(self.repo), evidence(self.sha, ac1="x\n"), None)[0]), ["no-case"])

    def test_a_brief_that_is_not_api_first_is_skipped_and_a_broken_one_is_refused(self):
        self.put("task.md", BRIEF.replace("- API-first: on\n- API ACs: AC1, AC3\n- API paths: api/**\n", ""))
        self.assertEqual(self.run_main()[:2], (0, "API_EVIDENCE_SKIP the brief has no '- API-first: on' line\n"))
        self.put("task.md", BRIEF.replace("- API ACs: AC1, AC3\n", ""))
        code, out, _ = self.run_main()
        self.assertEqual((code, out.split()[0]), (1, "bad-api-acs"))

    def test_acs_option_overrides_the_brief(self):
        self.put("api-evidence.md", evidence(self.sha, ac3=None))
        self.assertEqual(self.run_main()[0], 1)
        self.assertEqual(self.run_main("--acs", "1")[0], 0)
        self.assertEqual(self.run_main("--acs", "AC1")[0], 0)
        self.assertEqual(self.run_main("--acs", "x")[0], 2)

    def test_the_command_prints_findings_and_warnings(self):
        self.put("api-evidence.md", evidence(self.sha, ac3=LIST_OK).replace("Source: live", "Source: mock"))
        code, out, _ = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("not-live Source is 'mock'", out)
        self.assertIn("warning no-negative-case", out)
        self.assertNotIn("API_EVIDENCE_PASS", out)

    def test_not_a_git_worktree_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as other:
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(ev.main(["--repo", other]), 2)


class LintTests(unittest.TestCase):
    def lint(self, mandate_lines, brief=BRIEF):
        text = brief.replace("- API-first: on\n- API ACs: AC1, AC3\n- API paths: api/**\n", mandate_lines)
        return ev.lint(text, [1, 2, 3])

    def test_a_brief_without_the_lines_has_no_findings(self):
        self.assertEqual(self.lint(""), [])

    def test_the_good_lines_have_no_findings(self):
        self.assertEqual(self.lint("- API-first: on\n- API ACs: AC1, AC3\n"), [])
        self.assertEqual(self.lint("- API-first: on\n- API ACs: AC2\n- Needs API evidence: yes\n- API paths: api/**, lib/*.py\n"), [])
        self.assertEqual(self.lint("- API-first: on\n- API ACs: AC1\n- Needs API evidence: no\n"), [])

    def test_the_gate_line_is_exact_and_the_others_need_it(self):
        for line in ("- API-first: yes\n", "- API-first: on (ok)\n", "- API-first: on\n- API-first: on\n", "- **API-first:** on\n", "- API first: on\n"):
            with self.subTest(line=line):
                self.assertEqual(rules(self.lint(line + "- API ACs: AC1\n")), ["bad-api-first"])
        self.assertEqual(rules(self.lint("- API ACs: AC1\n")), ["api-first-off"])
        self.assertEqual(rules(self.lint("- Needs API evidence: yes\n")), ["api-first-off"])

    def test_api_acs_must_be_a_list_of_numbered_acs_that_exist(self):
        for acs in ("", "- API ACs:\n", "- API ACs: none\n", "- API ACs: 1, 3\n", "- API ACs: AC1, AC7\n", "- API ACs: AC1\n- API ACs: AC2\n", "- API ACs: AC1 and AC2\n"):
            with self.subTest(acs=acs):
                self.assertEqual(rules(self.lint("- API-first: on\n" + acs)), ["bad-api-acs"])

    def test_needs_and_paths_have_exact_forms(self):
        base = "- API-first: on\n- API ACs: AC1\n"
        for line in ("- Needs API evidence: true\n", "- Needs API evidence: yes\n- Needs API evidence: no\n"):
            self.assertEqual(rules(self.lint(base + line)), ["bad-needs-api"])
        for line in ("- API paths:\n", "- API paths: src/{a,b}/**\n"):
            self.assertEqual(rules(self.lint(base + line)), ["bad-api-paths"])

    def test_lines_inside_a_comment_or_fence_grant_nothing(self):
        self.assertEqual(self.lint("<!-- - API-first: on\n- API ACs: AC9 -->\n"), [])
        info = ev.brief_api(BRIEF.replace("- API-first: on\n", "```\n- API-first: on\n```\n"))
        self.assertFalse(info["first"])
        info = ev.brief_api(BRIEF)
        self.assertEqual((info["first"], info["acs"], info["needs"], info["paths"]), (True, [1, 3], False, ["api/**"]))


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


class ContractTests(unittest.TestCase):
    def test_arbiter_fails_the_four_api_faults(self):
        text = read("agents/arbiter.md")
        section = text.split("## API evidence\n")[1].split("\n## ")[0]
        for needle in ("`- API-first: on`", "api-evidence.md", "api_evidence.py", "no matching case", "absent from the evidence", "`## Mock data` FAIL",
                       "`Mock-ok:`", "not live", "edited by hand", "Failed items"):
            with self.subTest(needle=needle):
                self.assertIn(needle, section)

    def test_forge_routes_the_flow_in_a_few_lines(self):
        text = read("agents/forge.md")
        line = next(ln for ln in text.splitlines() if ln.startswith("- **API-first:**"))
        for needle in ("- API-first: on", "- API ACs:", "`api` column", "api-evidence.md", "api_evidence.py", "API_EVIDENCE_PASS", "brief.py build", "`contract:`",
                       "## Mock data", "Mock-ok"):
            with self.subTest(needle=needle):
                self.assertIn(needle, line)
        self.assertLessEqual(len(text.splitlines()), 140)

    def test_the_intake_reference_points_at_the_evidence_in_twelve_lines(self):
        text = read("skills/forge-fullstack/references/contract-first-intake.md")
        section = text.split("## Real API before the front end (API-first)\n")[1]
        self.assertLessEqual(len([ln for ln in section.splitlines() if ln.strip()]), 12)
        for needle in ("templates/api-evidence.md", "api_evidence.py", "API_EVIDENCE_PASS", "`contract:`", "split_check.py", "Mock-ok"):
            with self.subTest(needle=needle):
                self.assertIn(needle, section)

    def test_the_templates_and_tools_name_the_same_things(self):
        template = read("templates/api-evidence.md")
        for needle in ("Base URL:", "Commit:", "Captured:", "Source: live", "## AC1 — ", "```http", "```response", "<token>", "…[truncated N bytes]"):
            with self.subTest(needle=needle):
                self.assertIn(needle, template)
        self.assertIn("produces AC1, AC3", read("templates/split.md"))
        for needle in ("API_EVIDENCE_PASS", "Source: live", "truncated", "API-first"):
            self.assertIn(needle, read("tools/api_evidence.py"))

    def test_the_evidence_format_names_no_agent(self):
        import re
        template = read("templates/api-evidence.md")
        self.assertEqual(re.findall(r"arbiter|sentinel|agentgit|worker|forge|ui-qa|guard|claude|\bagent\b|\bAI\b", template, re.I), [])


if __name__ == "__main__":
    unittest.main()
