import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GUARD = REPO / "tools" / "pook_guard.py"


class PookGuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / "state"
        self.work = Path(self.tmp.name) / "work"
        self.work.mkdir()
        self.state.mkdir()
        (self.state / "s1").touch()  # session s1 has recalled; recall-gate tests use their own sessions
        (self.state / "s1.skills").write_text("ak-ship\n", encoding="utf-8")  # ...and loaded the ship skill

    def tearDown(self):
        self.tmp.cleanup()

    def run_guard(self, tool, tool_input, cwd=None, agent=None, session="s1", raw=None):
        event = {"session_id": session, "tool_name": tool, "tool_input": tool_input, "cwd": str(cwd or self.work)}
        if agent:
            event.update(agent_id="a1", agent_type=agent)
        env = {**os.environ, "POOK_GUARD_STATE": str(self.state)}
        return subprocess.run([sys.executable, str(GUARD)], input=raw if raw is not None else json.dumps(event),
                              capture_output=True, text=True, encoding="utf-8", env=env)

    def bash(self, command, **kw):
        return self.run_guard("Bash", {"command": command}, **kw)

    def recalled(self, session="s1"):
        self.assertEqual(self.bash("python E:/config_harmess/tools/recall.py --repo x --rules q", session=session).returncode, 0)

    def assertBlocked(self, r, needle=""):
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn(needle, r.stderr)

    def assertAllowed(self, r):
        self.assertEqual(r.returncode, 0, r.stderr)

    # recall gate
    def test_skill_and_agent_blocked_before_recall_on_main_thread(self):
        self.assertBlocked(self.run_guard("Skill", {"skill": "ak-cook"}, session="new"), "recall Hindsight first")
        self.assertBlocked(self.run_guard("Agent", {"subagent_type": "planner"}, session="new"), "recall")
        self.assertBlocked(self.run_guard("Edit", {"file_path": "a"}, session="new"), "recall")
        self.assertBlocked(self.bash("git status", session="new"), "recall")
        self.assertBlocked(self.run_guard("PowerShell", {"command": "Get-ChildItem"}, session="new"), "recall")
        self.assertAllowed(self.run_guard("Read", {"file_path": "a"}, session="new"))
        self.assertAllowed(self.bash('python E:/config_harmess/tools/recall.py --repo "$(pwd)" --rules q', session="new"))
        self.assertAllowed(self.bash("git status", session="new"))

    def test_recall_opens_the_gate_for_that_session_only(self):
        self.recalled("s1")
        self.assertAllowed(self.run_guard("Skill", {"skill": "ak-cook"}, session="s1"))
        self.assertBlocked(self.run_guard("Skill", {"skill": "ak-cook"}, session="s2"), "recall")

    def test_subagents_are_not_recall_gated(self):
        self.assertAllowed(self.run_guard("Edit", {"file_path": "a"}, agent="fullstack-developer"))

    # skills
    def test_skill_set(self):
        self.recalled()
        for name in ("ak-cook", "/ak-plan", "anthropic-skills:docx", "huly", "artifact-design", "ui-qa-browser-use", "diagram-design",
                     "codebase-harden-audit", "ak-dogfood"):
            self.assertAllowed(self.run_guard("Skill", {"skill": name}))
        for name in ("forge-fullstack", "worker-dispatch", "writing-plans", "executing-plans", "ticket-worktree", ""):
            self.assertBlocked(self.run_guard("Skill", {"skill": name}), "outside Pook's set")
        self.assertBlocked(self.run_guard("Skill", {"skill": "writing-plans"}, agent="planner"), "outside")
        for name in ("ak-vibe", "ak-atoz", "ak-orchestrate", "ak-team", "ak-loop", "/ak-bootstrap"):
            self.assertBlocked(self.run_guard("Skill", {"skill": name}), "own end-to-end pipeline")

    # AgentKit-owned files
    def test_agentkit_files_are_not_edited_in_place(self):
        self.recalled()
        home = Path.home()
        for path in (home / ".claude/skills/ak-cook/SKILL.md", self.work / ".claude/skills/ak-plan/SKILL.md",
                     home / ".claude/agents/code-reviewer.md", home / ".claude/hooks/host-pressure-reminder.cjs",
                     home / ".agentkit/config.yaml", self.work / ".agentkit/adapters/x.json"):
            self.assertBlocked(self.run_guard("Edit", {"file_path": str(path)}), "belongs to AgentKit")
        self.assertBlocked(self.run_guard("Write", {"file_path": str(home / ".claude/skills/ak-test/x.md")},
                                          agent="fullstack-developer"), "ak-dogfood")
        for path in (self.work / "src/app.ts", self.work / ".agentkit/config.yaml", home / ".claude/agents/ui-qa.md",
                     self.work / ".claude/skills/team-rules/SKILL.md"):
            self.assertAllowed(self.run_guard("Edit", {"file_path": str(path)}))

    def test_push_options_and_plus_refspecs(self):
        self.assertBlocked(self.bash("git push origin +feat/x"), "force push")
        self.assertBlocked(self.bash("git push origin +HEAD:feat/x"), "force push")
        self.assertBlocked(self.bash("git push -o merge_request.merge_when_pipeline_succeeds origin feat/x"), "auto-merge")
        self.assertBlocked(self.bash("git push --push-option=merge_request.auto_merge origin feat/x"), "auto-merge")
        self.assertBlocked(self.bash('git push -o "merge_request.title=done by claude" origin feat/x'), "claude")
        self.assertAllowed(self.bash("git push -o merge_request.create -o merge_request.target=main origin feat/x"))
        repo = self.work / "r"
        subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "i"], check=True)
        self.assertBlocked(self.bash("git push -o ci.skip origin", cwd=repo), "main")

    def test_pr_needs_review_verdict_for_head(self):
        repo = self.work / "rv"
        subprocess.run(["git", "init", "-q", "-b", "feat/x", str(repo)], check=True)
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "i"], check=True)
        head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        create = "gh pr create --title t --body b"
        self.assertBlocked(self.bash(create, cwd=repo), "no independent review")
        self.assertBlocked(self.bash("glab mr create --title t --description b", cwd=repo), "no independent review")
        (repo / ".forge").mkdir()
        verdict = repo / ".forge" / "review.md"
        verdict.write_text("Verdict: approve\nSHA: 0000000aaaa\n", encoding="utf-8")
        self.assertBlocked(self.bash(create, cwd=repo), "no independent review")
        verdict.write_text("Verdict: request changes\nSHA: " + head + "\n", encoding="utf-8")
        self.assertBlocked(self.bash(create, cwd=repo), "no independent review")
        verdict.write_text("# Review\nVerdict: approve\nSHA: " + head[:12] + "\n", encoding="utf-8")
        self.assertAllowed(self.bash(create, cwd=repo))
        self.assertAllowed(self.bash("glab mr create --title t --description b", cwd=repo))
        # the session sits elsewhere and cds into the worktree in the same command
        self.assertAllowed(self.bash(f'cd "{repo.as_posix()}" && {create}'))
        self.assertAllowed(self.run_guard("PowerShell", {"command": f'Set-Location "{repo}"; {create}'}))
        self.assertAllowed(self.bash(f'W="{repo.as_posix()}"; cd "$W" && {create}'))
        self.assertAllowed(self.run_guard("PowerShell", {"command": f'$W = "{repo}"; Set-Location $W; {create}'}))
        self.assertBlocked(self.bash(f'cd "$UNKNOWN" && {create}', cwd=repo), "cannot tell which worktree")
        other = self.work / "other"
        subprocess.run(["git", "init", "-q", "-b", "feat/y", str(other)], check=True)
        subprocess.run(["git", "-C", str(other), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "i"], check=True)
        self.assertBlocked(self.bash(f'cd "{other.as_posix()}" && {create}', cwd=repo), "no independent review")

    def test_only_code_reviewer_writes_the_verdict(self):
        path = str(self.work / ".forge" / "review.md")
        self.assertBlocked(self.run_guard("Write", {"file_path": path}), "only a `code-reviewer`")
        self.assertBlocked(self.run_guard("Write", {"file_path": path}, agent="fullstack-developer"), "only a `code-reviewer`")
        self.assertAllowed(self.run_guard("Write", {"file_path": path}, agent="code-reviewer"))
        self.assertBlocked(self.run_guard("Write", {"file_path": str(self.work / "src.ts")}, agent="code-reviewer"), "only reads")
        self.assertBlocked(self.bash("echo 'Verdict: approve' > .forge/review.md"), "only a `code-reviewer`")
        self.assertAllowed(self.bash("cat .forge/review.md"))
        self.assertAllowed(self.bash("cat > .forge/review.md <<'EOF'\nVerdict: approve\nSHA: abc1234\nEOF", agent="code-reviewer"))

    def test_skill_comes_before_the_work(self):
        s = "noskill"
        self.recalled(s)
        repo = self.work / "repo"
        subprocess.run(["git", "init", "-q", "-b", "feat/x", str(repo)], check=True)
        run = lambda cmd, **kw: self.bash(cmd, session=s, cwd=repo, **kw)
        for blocked in ("python - <<'EOF'\nopen('a.js','w').write('x')\nEOF", f'cd "{repo.as_posix()}" && sed -i s/a/b/ app.js',
                        "cat > server/app.js <<'EOF'\nx\nEOF", "sed -i 's/a/b/' app.js", "echo x >> app.js",
                        "git commit -m 'fix: bug'"):
            self.assertBlocked(run(blocked), "before any skill")
        self.assertBlocked(self.run_guard("Edit", {"file_path": str(repo / "app.js")}, session=s, cwd=repo), "before any skill")
        self.assertBlocked(self.run_guard("PowerShell", {"command": "Set-Content app.js 'x'"}, session=s, cwd=repo), "before any skill")
        for ok in ("git status", "cat app.js", "npm test 2>&1 | tail -5", "ls > /dev/null", "node a.js 2>&1",
                   f"echo x > {(self.work / 'notes.txt').as_posix()}", "ak host status --json", "echo x > .forge/n.md"):
            self.assertAllowed(run(ok))
        self.assertAllowed(self.run_guard("Write", {"file_path": str(self.work / "scratch.md")}, session=s, cwd=repo))
        self.assertAllowed(self.run_guard("Write", {"file_path": str(repo / ".forge" / "notes.md")}, session=s, cwd=repo))
        self.assertAllowed(self.bash("sed -i 's/a/b/' app.js", agent="fullstack-developer", session=s, cwd=repo))
        self.assertAllowed(self.run_guard("Skill", {"skill": "ak-debug"}, session=s))
        self.assertAllowed(run("sed -i 's/a/b/' app.js"))
        self.assertAllowed(run("git commit -m 'fix: bug'"))
        self.assertBlocked(run("git push origin feat/x"), "ship skill")
        self.assertBlocked(run("gh pr create --title t --body b"), "ship skill")
        self.assertAllowed(self.run_guard("Skill", {"skill": "ak-ship"}, session=s))
        self.assertAllowed(run("git push origin feat/x"))

    def test_route_and_typed_skills_count(self):
        self.recalled("routed")
        self.assertAllowed(self.bash('ak skills route "rename a config key"', session="routed"))
        self.assertAllowed(self.run_guard("Edit", {"file_path": str(self.work / "a.js")}, session="routed"))
        self.recalled("typed")
        transcript = self.work / "t.jsonl"
        transcript.write_text('{"message":"<command-name>/ak-fix</command-name> fix the bug"}\n', encoding="utf-8")
        event = {"session_id": "typed", "tool_name": "Edit", "tool_input": {"file_path": str(self.work / "a.js")},
                 "cwd": str(self.work), "transcript_path": str(transcript)}
        self.assertAllowed(self.run_guard("Edit", {}, raw=json.dumps(event)))
        repo = self.work / "r2"
        subprocess.run(["git", "init", "-q", "-b", "feat/x", str(repo)], check=True)
        self.assertAllowed(self.run_guard("Skill", {"skill": "ak-cook"}, session="typed"))
        push = {"session_id": "typed", "tool_name": "Bash", "tool_input": {"command": "git push origin feat/x"},
                "cwd": str(repo), "transcript_path": str(transcript)}
        self.assertBlocked(self.run_guard("Bash", {}, raw=json.dumps(push)), "ship skill")
        transcript.write_text(transcript.read_text(encoding="utf-8") + '{"message":"<command-name>/ak-ship</command-name>"}\n', encoding="utf-8")
        self.assertAllowed(self.run_guard("Bash", {}, raw=json.dumps(push)))

    def test_host_gate_runs_the_wrapped_command_through_the_rules(self):
        self.assertBlocked(self.bash("ak host gate gh pr merge 1"), "merge")
        self.assertBlocked(self.bash("ak host gate --max-wait 5m git push origin main"), "main")
        self.assertBlocked(self.bash("ak host gate -- gh pr merge 1"), "merge")
        self.assertBlocked(self.bash("ak host gate --max-wait 10m -- git push origin HEAD:main"), "main")
        self.assertAllowed(self.bash("ak host gate -- pnpm test"))
        self.assertAllowed(self.bash("ak host gate --pause-on-hold -- go test ./..."))
        self.assertAllowed(self.bash("ak host status --json"))

    # bypasses found by the codebase audit
    def test_separators_inside_quotes_do_not_split_the_message(self):
        self.assertBlocked(self.bash('git commit -m "fix; done by claude"'), "claude")
        self.assertBlocked(self.bash('git commit -m "fix | reviewed by AI"'), "AI")
        self.assertBlocked(self.run_guard("PowerShell", {"command": "git commit -m @'\nfix footer\ndone by claude\n'@"}), "claude")
        self.assertAllowed(self.bash('git commit -m "fix; tidy footer | spacing"'))
        self.assertAllowed(self.bash("git status; git log --oneline -3 | head -1"))
        self.assertBlocked(self.bash('echo "a;b" && gh pr merge 1'), "merg")

    def test_here_documents_and_stdin_are_scanned(self):
        self.assertBlocked(self.bash("git commit -F - <<'EOF'\nfix footer\ndone by claude\nEOF"), "claude")
        self.assertBlocked(self.bash("git commit -m \"$(cat <<'EOF'\nfix footer\n\nCo-authored by an agent\nEOF\n)\""), "agent")
        self.assertBlocked(self.bash('echo "made by claude" | git commit -F -'), "claude")
        self.assertBlocked(self.bash("gh pr create --title t --body-file - <<EOF\nwritten by claude\nEOF"), "claude")
        self.assertAllowed(self.bash("git commit -F - <<'EOF'\nfix: footer spacing\nEOF"))
        self.assertAllowed(self.bash("cat <<'EOF' > notes.txt\nclaude worker forge\nEOF"))

    def test_mentioning_recall_does_not_open_the_gate(self):
        for fake in ("echo recall.py", "python -c \"print('tools/recall.py')\"", "# python tools/recall.py --repo x",
                     "cat E:/config_harmess/tools/recall.py", "python E:/config_harmess/tools/recall.py --help"):
            self.assertBlocked(self.bash(fake, session="fake"), "recall Hindsight first")
            self.assertBlocked(self.run_guard("Skill", {"skill": "ak-cook"}, session="fake"), "recall Hindsight first")
        self.assertAllowed(self.bash("python -I E:\\config_harmess\\tools\\recall.py --repo x --rules q", session="real"))
        self.assertAllowed(self.run_guard("Skill", {"skill": "ak-cook"}, session="real"))

    def test_git_global_options_do_not_hide_the_push(self):
        for cmd in ("git --no-pager push origin main", "git --git-dir=.git push origin main",
                    "git --git-dir .git --work-tree . push origin HEAD:master", "git -c a.b=c --no-pager push -f origin feat/x",
                    "git -P push --all origin"):
            self.assertBlocked(self.bash(cmd), "pook-guard")
        self.assertAllowed(self.bash("git --no-pager push origin feat/T-1-footer"))
        self.assertBlocked(self.bash('git --no-pager commit -m "by claude"'), "claude")
        self.assertBlocked(self.bash("git --no-pager commit -m x", agent="code-reviewer"), "only reads")

    # merge
    def test_merge_is_refused_everywhere(self):
        for cmd in ("gh pr merge 12 --squash", "gh-nexora pr merge 3 --auto",
                    "gh api repos/o/r/pulls/5/merge -X PUT", "gh api graphql -f query='mutation { mergePullRequest(input: {}) { x } }'",
                    "gh api graphql -f query='mutation { enablePullRequestAutoMerge(input: {}) { x } }'",
                    "git status && gh pr merge 1"):
            self.assertBlocked(self.bash(cmd, agent="git-manager"), "merg")

    def test_powershell_call_operator(self):
        self.assertBlocked(self.run_guard("PowerShell", {"command": "& gh-nexora pr merge 7"}, agent="git-manager"), "merg")

    # push
    def test_push_to_protected_or_forced_is_refused(self):
        for cmd in ("git push origin main", "git push origin HEAD:refs/heads/master", "git push origin feat:develop",
                    "git push -f origin feat/x", "git push --force origin feat/x", "git push origin +feat:release/1.2",
                    "git push --all origin", "git push --mirror origin"):
            self.assertBlocked(self.bash(cmd, agent="git-manager"))

    def test_push_feature_branch_is_allowed(self):
        self.assertAllowed(self.bash("git push -u origin feat/NEX-12-login", agent="git-manager"))
        self.assertAllowed(self.bash("git push --force-with-lease origin feat/NEX-12-login", agent="git-manager"))

    def test_bare_push_checks_current_branch(self):
        repo = self.work / "r"
        subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                        "--allow-empty", "-m", "init"], check=True)
        self.assertBlocked(self.bash("git push", cwd=repo, agent="git-manager"), "current branch is `main`")
        subprocess.run(["git", "-C", str(repo), "checkout", "-q", "-b", "feat/x"], check=True)
        self.assertAllowed(self.bash("git push", cwd=repo, agent="git-manager"))

    # account routing
    def test_bare_gh_in_team_repo_is_refused(self):
        nexora = Path("E:/Nexora_system/Nexora-Management-System")
        self.assertBlocked(self.bash("gh pr view 1", cwd=nexora, agent="git-manager"), "gh-nexora")
        self.assertBlocked(self.bash("cd E:/Nexora_system/x && gh pr list", agent="git-manager"), "gh-nexora")
        self.assertAllowed(self.bash("gh-nexora pr view 1", cwd=nexora, agent="git-manager"))
        self.assertAllowed(self.bash("gh pr view 1", agent="git-manager"))

    # hard rule 1
    def test_agent_names_in_commit_text_are_refused(self):
        self.assertBlocked(self.bash('git commit -m "fix login (reviewed by Claude)"', agent="git-manager"), "Claude")
        self.assertBlocked(self.bash('git commit -am "agent wrote this"', agent="git-manager"), "agent")
        msg = self.work / "msg.txt"
        msg.write_text("feat: x\n\nVerified by the arbiter", encoding="utf-8")
        self.assertBlocked(self.bash(f"git commit -F {msg.as_posix()}", agent="git-manager"), "arbiter")
        self.assertAllowed(self.bash('git commit -m "fix(auth): keep session after refresh"', agent="git-manager"))

    def test_file_paths_themselves_are_not_scanned(self):
        msg = self.work / ".forge" / "msg.txt"
        msg.parent.mkdir()
        msg.write_text("fix: clean text", encoding="utf-8")
        self.assertAllowed(self.bash(f"git commit -F {msg.as_posix()}", agent="git-manager"))

    def test_agent_names_in_pr_text_and_branches_are_refused(self):
        self.assertBlocked(self.bash('gh pr create --title "x" --body "Done by AI"', agent="git-manager"), "AI")
        body = self.work / "body.md"
        body.write_text("Checked by ui-qa", encoding="utf-8")
        self.assertBlocked(self.bash(f"gh pr create -t ok -F {body.as_posix()}", agent="git-manager"), "ui-qa")
        self.assertBlocked(self.bash("gh api repos/o/r/issues/1/comments -f body='forge says hi'", agent="git-manager"), "forge")
        self.assertBlocked(self.bash("git checkout -b agent/login", agent="git-manager"), "branch name")
        self.assertAllowed(self.bash('gh pr create --title "feat: login" --body "AC1 pass"', agent="git-manager"))
        body.write_text("## Ủy thác subagent\nNot listed", encoding="utf-8")
        self.assertBlocked(self.bash(f"gh pr create -t ok -F {body.as_posix()}", agent="git-manager"), "subagent")

    def test_skill_security_decisions_stay_with_the_user(self):
        self.assertBlocked(self.bash("ak skills security trust add ./skills/x --reason ok"), "anh Phúc")
        self.assertBlocked(self.bash("ak skills security policy advisory"), "anh Phúc")
        self.assertAllowed(self.bash("ak skills security policy --json"))
        self.assertAllowed(self.bash("ak skills audit ./skills/x --json"))

    # GitLab
    def test_gitlab_merge_text_and_reviewer(self):
        for cmd in ("glab mr merge 12", "glab mr update 3 --auto-merge", "glab api projects/1/merge_requests/2/merge -X PUT"):
            self.assertBlocked(self.bash(cmd, agent="git-manager"), "merg")
        body = self.work / "mr.md"
        body.write_text("Verified by the sentinel", encoding="utf-8")
        self.assertBlocked(self.bash(f'glab mr create -t "feat: x" -d "$(cat {body.as_posix()})"', agent="git-manager"), "sentinel")
        self.assertBlocked(self.bash('glab mr note 4 -m "approved by Claude"', agent="git-manager"), "Claude")
        self.assertBlocked(self.bash(f'git commit -m "$(cat {body.as_posix()})"', agent="git-manager"), "sentinel")
        body.write_text("AC1 pass, vitest 42/42", encoding="utf-8")
        self.assertAllowed(self.bash(f'glab mr create -t "feat(ui): sidebar" -d "$(cat {body.as_posix()})" --target-branch main', agent="git-manager"))
        self.assertAllowed(self.bash("glab mr view 4", agent="code-reviewer"))
        self.assertBlocked(self.bash("glab mr note 4 -m ok", agent="code-reviewer"), "code-reviewer")
        self.assertBlocked(self.bash("glab mr approve 4", agent="code-reviewer"), "code-reviewer")

    # reviewer is read-only
    def test_code_reviewer_only_reads(self):
        for cmd in ("git commit -m x", "git push origin feat/x", "git checkout feat/x", "gh pr comment 1 --body ok",
                    "gh pr review 1 --approve", "gh api repos/o/r/pulls/1/reviews -X POST"):
            self.assertBlocked(self.bash(cmd, agent="code-reviewer"), "code-reviewer")
        self.assertBlocked(self.run_guard("Edit", {"file_path": "a"}, agent="code-reviewer"), "code-reviewer")
        for cmd in ("git diff base..HEAD", "git log --oneline", "git show HEAD", "gh pr view 1", "git branch --show-current"):
            self.assertAllowed(self.bash(cmd, agent="code-reviewer"))

    # Figma spec before UI code
    def spawn(self, prompt, kind="fullstack-developer", tool="Agent", cwd=None):
        return self.run_guard(tool, {"subagent_type": kind, "prompt": prompt}, cwd=cwd)

    def test_figma_links_and_task_tool_are_covered(self):
        for brief in ("See https://www.figma.com/design/abc/Ke-toan?node-id=305-30594&t=x",
                      "Figma node 305%3A30594", "figma NODE-ID=I320-67131"):
            self.assertBlocked(self.spawn(brief), "no `.forge/figma/` spec")
        self.assertBlocked(self.spawn("Figma 305:30594", tool="Task"), "no `.forge/figma/` spec")
        self.assertAllowed(self.spawn("Figma review on 2026-12-09, sprint 305-30594 budget"))  # bare hyphen pair

    def test_short_figma_ids_after_a_figma_word_are_covered(self):
        for brief in ("Build it per Figma 12:45.", "Figma node 1:23", "figma frames I1:2 and 3:4",
                      "Figma node-id: 7:8", "Figma frame #12:45", "Figma 1%3A2"):
            self.assertBlocked(self.spawn(brief), "no `.forge/figma/` spec")
        self.assertAllowed(self.spawn("Sync about the Figma file at 12:45, then fix app.ts:42."))

    def test_long_whitespace_after_a_figma_word_stays_fast(self):
        import time
        start = time.monotonic()
        r = self.spawn("Figma" + "\n" * 50000 + "x " + "frame" + " " * 50000 + "y")
        self.assertAllowed(r)
        self.assertLess(time.monotonic() - start, 10)  # a quadratic regex needs minutes here (measured 143 s)

    def cook(self, args, skill="ak-cook"):
        return self.run_guard("Skill", {"skill": skill, "args": args})

    def test_cook_and_fix_with_figma_ids_need_a_spec_directory(self):
        for skill in ("ak-cook", "ak-fix"):
            self.assertBlocked(self.cook('"Build the form per Figma 305:30594" --fast', skill), "no `.forge/figma/` spec")
        spec = self.work / ".forge" / "figma"
        spec.mkdir(parents=True)
        self.assertBlocked(self.cook(f'"Figma 305:30594, values in {spec}/" --fast'), "missing or empty")
        (spec / "index.md").write_text("x", encoding="utf-8")
        self.assertAllowed(self.cook(f'"Figma 305:30594, values in {spec}/" --fast'))
        self.assertAllowed(self.cook('"Fix the total on app.ts:42" --fast'))
        self.assertAllowed(self.cook('"Figma 305:30594"', skill="ak-plan"))  # planning reads Figma itself

    def test_cook_reads_figma_ids_from_the_plan_it_is_given(self):
        plan_dir = self.work / "plans" / "p1"
        plan_dir.mkdir(parents=True)
        (plan_dir / "plan.md").write_text("# Plan\nPhases: phase-01-ui.md\n", encoding="utf-8")
        (plan_dir / "phase-01-ui.md").write_text("Build per Figma node-id=305-30594\n", encoding="utf-8")
        self.assertBlocked(self.cook(f"{plan_dir / 'plan.md'} --auto"), "no `.forge/figma/` spec")
        spec = self.work / ".forge" / "figma"
        spec.mkdir(parents=True)
        (spec / "305-30594.json").write_text("{}", encoding="utf-8")
        self.assertAllowed(self.cook(f"{plan_dir / 'plan.md'} --auto. Figma values in {spec}/"))
        (plan_dir / "phase-01-ui.md").write_text(f"Build per Figma 305:30594 from {spec}/\n", encoding="utf-8")
        self.assertAllowed(self.cook(f"{plan_dir / 'plan.md'} --auto"))  # the plan itself names the spec

    def test_cook_reads_only_plan_files(self):
        readme = self.work / "README.md"
        readme.write_text("Rule example: Figma 305:30594 needs .forge/figma/\n", encoding="utf-8")
        self.assertAllowed(self.cook(f'"Fix a typo in {readme}" --fast', skill="ak-fix"))
        self.assertAllowed(self.cook('"Fix a typo in README.md" --fast', skill="ak-fix"))

    def test_cook_plan_path_with_spaces_or_home(self):
        plan_dir = Path(self.tmp.name) / "my wt" / "plans" / "p1"
        plan_dir.mkdir(parents=True)
        (plan_dir / "plan.md").write_text("# Plan\n", encoding="utf-8")
        (plan_dir / "phase-01-ui.md").write_text("Figma node-id=305-30594\n", encoding="utf-8")
        for args in (f'"{plan_dir / "plan.md"}" --auto', f"`{plan_dir / 'plan.md'}` --auto",
                     f"[plan]({plan_dir / 'plan.md'}) --auto"):
            self.assertBlocked(self.cook(args), "no `.forge/figma/` spec")
        home_plan = Path(self.tmp.name) / "home" / "plans" / "p2"
        home_plan.mkdir(parents=True)
        (home_plan / "plan.md").write_text("Figma 305:30594\n", encoding="utf-8")
        r = subprocess.run([sys.executable, str(GUARD)], capture_output=True, text=True, encoding="utf-8",
                           input=json.dumps({"session_id": "s1", "tool_name": "Skill", "cwd": str(self.work),
                                             "tool_input": {"skill": "ak-cook", "args": "~/plans/p2/plan.md --auto"}}),
                           env={**os.environ, "POOK_GUARD_STATE": str(self.state), "HOME": str(home_plan.parents[1]),
                                "USERPROFILE": str(home_plan.parents[1])})
        self.assertBlocked(r, "no `.forge/figma/` spec")

    def test_cook_reads_a_plan_directory_and_any_case(self):
        plan_dir = self.work / "plans" / "p4"
        plan_dir.mkdir(parents=True)
        (plan_dir / "Plan.md").write_text("# Plan\n", encoding="utf-8")
        (plan_dir / "Phase-01-ui.md").write_text("Figma node-id=305-30594\n", encoding="utf-8")
        for args in ("plans/p4 --auto", "plans/p4/ --auto", f'"{plan_dir}" --auto', "plans/p4/Plan.md --auto"):
            self.assertBlocked(self.cook(args), "no `.forge/figma/` spec")

    def test_plans_above_the_worktree_do_not_make_every_md_a_plan(self):
        repo = Path(self.tmp.name) / "plans" / "repo"
        repo.mkdir(parents=True)
        (repo / "README.md").write_text("Figma 305:30594 example\n", encoding="utf-8")
        r = self.run_guard("Skill", {"skill": "ak-fix", "args": '"Fix typo in README.md"'}, cwd=repo)
        self.assertAllowed(r)

    def test_a_missing_plan_md_does_not_read_its_neighbours(self):
        (self.work / "README.md").write_text("Figma 305:30594 needs .forge/figma/\n", encoding="utf-8")
        (self.work / "floorplans" / "x").mkdir(parents=True)
        (self.work / "floorplans" / "x" / "notes.md").write_text("Figma 305:30594\n", encoding="utf-8")
        self.assertAllowed(self.cook('"Fix the wording in plan.md template docs" --auto', skill="ak-fix"))
        self.assertAllowed(self.cook('"Tidy floorplans/x" --auto', skill="ak-fix"))

    def test_cook_check_stays_fast_on_long_tokens(self):
        import time
        plan_dir = self.work / "plans" / "p3"
        plan_dir.mkdir(parents=True)
        (plan_dir / "plan.md").write_text("# Plan\n", encoding="utf-8")
        (plan_dir / "phase-01.md").write_text("Figma 305:30594\n" + "A" * 200_000 + "\n", encoding="utf-8")
        start = time.monotonic()
        self.assertBlocked(self.cook(f"{plan_dir / 'plan.md'} --auto " + "B" * 50_000), "no `.forge/figma/` spec")
        self.assertLess(time.monotonic() - start, 10)

    def test_figma_spec_path_forms(self):
        spaced = Path(self.tmp.name) / "my wt" / ".forge" / "figma"
        spaced.mkdir(parents=True)
        (spaced / "index.md").write_text("x", encoding="utf-8")
        for brief in (f'Figma 305:30594. Values in "{spaced}/".', f"Figma 305:30594. Values in `{spaced}`.",
                      f"Figma 305:30594. Values in [spec]({spaced}/index.md)."):
            self.assertAllowed(self.spawn(brief))
        as_file = self.work / "x" / ".forge"
        as_file.mkdir(parents=True)
        (as_file / "figma").write_text("not a dir", encoding="utf-8")
        self.assertBlocked(self.spawn(f"Figma 305:30594. Values in {as_file / 'figma'}"), "missing or empty")

    def test_ui_brief_with_figma_ids_needs_a_spec_directory(self):
        self.assertBlocked(self.spawn("Build the form per Figma 305:30594 and 305:31306."), "no `.forge/figma/` spec")
        spec = self.work / ".forge" / "figma"
        self.assertBlocked(self.spawn(f"Figma 305:30594. Values in {spec}/"), "missing or empty")
        spec.mkdir(parents=True)
        self.assertBlocked(self.spawn(f"Figma 305:30594. Values in {spec}/"), "missing or empty")
        (spec / "305-30594.json").write_text("{}", encoding="utf-8")
        self.assertAllowed(self.spawn(f"Figma 305:30594. Values in {spec}/ only."))
        self.assertAllowed(self.spawn(f"Figma I320:67131. Values in {str(spec).replace('/', chr(92))}"))
        self.assertAllowed(self.spawn("Figma 305:30594. Values in .forge/figma/"))  # relative to cwd

    def test_figma_spec_rule_leaves_other_briefs_alone(self):
        self.assertAllowed(self.spawn("Fix sales-form.tsx:120 and the server on localhost:3000 by 19:48."))
        self.assertAllowed(self.spawn("Match Figma closely; see src/app.tsx:1200."))
        self.assertAllowed(self.spawn("Figma 305:30594", kind="general-purpose"))
        self.assertAllowed(self.spawn("Figma 305:30594", kind="ui-qa"))

    def test_unreadable_payload_blocks(self):
        self.assertBlocked(self.run_guard("Bash", {}, raw="not json"), "internal error")


if __name__ == "__main__":
    unittest.main()
