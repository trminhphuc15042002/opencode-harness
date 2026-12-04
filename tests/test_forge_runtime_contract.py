from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


class ForgeRuntimeContractTests(unittest.TestCase):
    def test_forge_role_has_adaptive_route_notice_contract(self):
        content = read("agents/forge.md")
        for marker in [
            "## Route notice",
            "Difficulty: <trivial|standard|moderate|hard|critical>",
            "Planning: <brainstorm-low|brainstorm|skipped (trivial fast path)|skipped (human supplied the plan)>",
            "Worker: <worker-low (trivial/standard)|worker-medium (moderate)|worker-high (hard/critical)|not-dispatched>",
            "No fallback worker",
            "human approval",
        ]:
            with self.subTest(marker=marker):
                self.assertIn(marker, content)

    def test_forge_diagnoses_before_last_iteration_and_records_git_baseline(self):
        content = read("agents/forge.md")
        for marker in [
            "Diagnosis before the last iteration",
            "dispatch a **new** `brainstorm` session",
            "the diagnosis never goes to arbiter",
            "record `git rev-parse HEAD` and `git status --short`",
            "best effort, not a backup",
            "Use it only when all hold",
        ]:
            with self.subTest(marker=marker):
                self.assertIn(marker, content)

    def test_plan_review_gates_plans_before_human_approval(self):
        agent = read("agents/plan-review.md")
        frontmatter = agent.split("\n---", 1)[0]
        self.assertIn("\nmodel: claude-agent/opus\n", frontmatter)
        self.assertIn("\nvariant: high\n", frontmatter)
        for marker in ("approve | revise | blocked", "## Blocking findings"):
            with self.subTest(marker=marker):
                self.assertIn(marker, agent)
        forge = read("agents/forge.md")
        for marker in (
            "## Plan review gate",
            "dispatch a **new** `plan-review` session",
            "One revision round",
            "plan-review findings",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, forge)

    def test_forge_workers_and_default_model_run_sonnet_1m(self):
        for name in ("forge", "worker-low", "worker-medium", "worker-high"):
            with self.subTest(agent=name):
                frontmatter = read(f"agents/{name}.md").split("\n---", 1)[0]
                self.assertIn("\nmodel: claude-agent/sonnet\n", frontmatter)
        self.assertIn('"model": "claude-agent/sonnet"', read("opencode/opencode.json"))

    def test_forge_bootstraps_missing_codegraph_index(self):
        forge = read("agents/forge.md")
        for marker in ("## Codegraph bootstrap", "codegraph init -y", "never commit `.codegraph/`"):
            with self.subTest(marker=marker):
                self.assertIn(marker, forge)
        self.assertIn("no `.codegraph/` index", read("agents/context-explorer.md"))

    def test_low_and_medium_workers_require_a_real_check(self):
        for name in ("worker-low", "worker-medium"):
            with self.subTest(agent=name):
                self.assertIn(
                    "A syntax-only check, or a check command that failed to start, does not count",
                    read(f"agents/{name}.md"),
                )

    def test_design_references_flow_from_ux_ui_to_workers(self):
        ux = read("agents/ux-ui.md")
        self.assertIn("## Worker references", ux)
        self.assertIn("impeccable\\reference\\craft-floor.md", ux)
        self.assertTrue((ROOT / "skills" / "impeccable" / "reference" / "craft-floor.md").is_file())
        self.assertIn("`Design references`", read("agents/forge.md"))
        self.assertIn("Design references", read("templates/worker-dispatch.md"))
        for name in ("worker-low", "worker-medium", "worker-high"):
            with self.subTest(agent=name):
                text = read(f"agents/{name}.md")
                self.assertIn("read every listed file before the first UI edit", text)
                self.assertIn("do not redesign", text)

    def test_retired_skills_stay_out_of_the_live_skill_dir(self):
        for name in ("testbench-evidence", "arbiter-review", "luna-ops", "superpowers-adapter"):
            with self.subTest(skill=name):
                self.assertFalse((ROOT / "skills" / name).exists())

    def test_routing_policy_has_short_user_visible_notice_and_no_fallback(self):
        forge = read("agents/forge.md")
        for marker in ["## Route notice", "Difficulty:", "Planning:", "Worker:"]:
            with self.subTest(marker=marker):
                self.assertIn(marker, forge)
        content = read("workflows/routing.md")
        for marker in ["agents/forge.md", "No automatic or temporary fallback worker"]:
            with self.subTest(marker=marker):
                self.assertIn(marker, content)

    def test_live_routing_has_no_retired_models_or_matt(self):
        paths = sorted((ROOT / "agents").glob("*.md")) + [
            ROOT / "workflows" / "routing.md",
            ROOT / "workflows" / "ticket-to-worktree.md",
            ROOT / "templates" / "worker-dispatch.md",
        ]
        self.assertFalse((ROOT / "agents" / "matt.md").exists())
        for path in paths:
            with self.subTest(path=path.name):
                text = path.read_text(encoding="utf-8").lower()
                for retired in ("grok", "9router", "deepseek", "gpt-5.6-luna", "matt-pocock"):
                    self.assertNotIn(retired, text)

    def test_fullstack_skill_requires_notice_and_plan_gate(self):
        content = read("skills/forge-fullstack/SKILL.md")
        for marker in [
            "Route notice",
            "human-approved",
            "No fallback worker",
            "brainstorm",
            "plan-review",
            "claude-agent/sonnet",
        ]:
            with self.subTest(marker=marker):
                self.assertIn(marker, content)

    def test_worker_skill_requires_the_same_one_line_route_notice(self):
        content = read("skills/worker-dispatch/SKILL.md")
        for marker in ["Route notice", "agents\\forge.md", "No fallback worker"]:
            with self.subTest(marker=marker):
                self.assertIn(marker, content)
        forge = read("agents/forge.md")
        supplied = forge.split("- **Human-supplied plan:** ", 1)[1].split("\n", 1)[0]
        for needle in ["a standard ticket whose request already names every change", "Only planning is skipped",
                       "still goes through brainstorm and the plan review gate", "Any doubt → `brainstorm-low`"]:
            self.assertIn(needle, supplied)
        for marker in [
            "Difficulty: <trivial|standard|moderate|hard|critical>",
            "Planning: <brainstorm-low|brainstorm|skipped (trivial fast path)|skipped (human supplied the plan)>",
            "Worker: <worker-low (trivial/standard)|worker-medium (moderate)|worker-high (hard/critical)|not-dispatched>",
        ]:
            with self.subTest(marker=marker):
                self.assertIn(marker, forge)


    def test_sdlc_upgrade_contract(self):
        import json
        import re

        forge = read("agents/forge.md")
        for marker in ["Assumptions", "tools/verify.py --repo", "[ask]", "drive_by"]:
            with self.subTest(file="forge", marker=marker):
                self.assertIn(marker, forge)
        arbiter = read("agents/arbiter.md")
        for marker in [
            "E:/config_harmess/tools/guard/guard.py --repo",
            "git show <baseline>:scripts/check.sh",
            "drive_by",
        ]:
            with self.subTest(file="arbiter", marker=marker):
                self.assertIn(marker, arbiter)
        self.assertIsNone(
            re.search(r"(^|[^:/])hermes/plugins/forge-permissions/guard.py", arbiter, re.M)
        )
        for worker in ["worker-low", "worker-medium", "worker-high"]:
            with self.subTest(worker=worker):
                self.assertIn("drive_by", read(f"agents/{worker}.md"))
        self.assertNotIn("unless small, default-off", read("skills/worker-dispatch/SKILL.md"))
        for path in [
            "agents/brainstorm.md",
            "agents/brainstorm-low.md",
            "agents/plan-review.md",
            "templates/task-brief.md",
        ]:
            with self.subTest(path=path):
                self.assertIn("Assumptions", read(path))
        self.assertTrue((ROOT / "templates/check.sh").is_file())
        self.assertTrue((ROOT / "scripts/check.sh").is_file())

    def test_mandate_and_talking_contract(self):
        forge = read("agents/forge.md")
        mandate = forge.split("\n## Mandate\n")[1].split("\n## ")[0]
        for needle in ["git check-ignore -q .forge/task.md", "info/exclude", "read it back", "huly.mjs ticket", "verbatim", "mandate:", "Changes log", "MR description"]:
            with self.subTest(needle=needle):
                self.assertIn(needle, mandate)
        self.assertNotIn("Policy version", forge)
        talking = forge.split("\n## Talking to the human\n")[1].split("\n## ")[0]
        for needle in ["Vietnamese", "One question", "recommended", "[ask]", "templates/final-report.md"]:
            with self.subTest(needle=needle):
                self.assertIn(needle, talking)
        self.assertTrue("2-4" in talking or "2–4" in talking)
        self.assertNotIn("together with plan approval", forge)
        self.assertLessEqual(len(forge.splitlines()), 140)
        self.assertIn("templates/task-brief.md", forge)

        skill = read("skills/forge-fullstack/SKILL.md")
        for gone in ["Batch the human gates", "into one `clarify` form", "before building the `clarify` form"]:
            self.assertNotIn(gone, skill)
        for needle in ["## Intent", "## Mandate", "## Changes log"]:
            self.assertIn(needle, skill)

        brief = read("templates/task-brief.md")
        for needle in ["## Intent", "## Mandate", "## Changes log", "Status:", "Revision:", "Accepted by:", "Files/area", "Out of scope", "Review route", "Assumptions"]:
            with self.subTest(needle=needle):
                self.assertIn(needle, brief)
        report = read("templates/final-report.md")
        order = [report.index(h) for h in ["Cần bạn làm gì", "Kết quả", "Bằng chứng"]]
        self.assertEqual(order, sorted(order))

        for w in ["low", "medium", "high"]:
            text = read(f"agents/worker-{w}.md")
            self.assertIn("mandate:", text)
            self.assertIn(".forge/", text)

        arbiter = read("agents/arbiter.md")
        for needle in ["--scope <glob>", "out-of-scope", "tools/forge_gate.py", "Behaviour changes"]:
            self.assertIn(needle, arbiter)
        self.assertNotIn("works only after merge and sync", arbiter)
        self.assertIn("tools/forge_gate.py", read("agents/agentgit.md"))
        self.assertIn("tools/forge_gate.py", mandate)
        self.assertIn("--pre-review", mandate)
        self.assertIn("Delta accepted", forge)
        self.assertIn("- Gate: v2\n", brief)
        self.assertIn("- Cards: auto\n", brief)
        self.assertIn("tools/brief.py lint --repo", mandate)
        self.assertIn("tools/brief.py build --repo", forge)
        for needle in [".forge/arbiter.md", "Verdict: approve|request changes|blocked", "SHA: <full sha you reviewed>"]:
            self.assertIn(needle, arbiter)
        self.assertIn("never pass `--pre-review`", read("agents/agentgit.md"))
        self.assertIn("tools/ticket_db.py create --worktree", read("skills/worker-dispatch/SKILL.md"))
        self.assertIn("tools/ticket_db.py drop --worktree", read("skills/forge-fullstack/references/worktree-cleanup.md"))
        for rel in ["tools/forge_gate.py", "tools/split_check.py", "agents/arbiter.md"]:
            self.assertNotIn("forge-permissions", read(rel))
        self.assertIn("not mutated (limit)", read("skills/worker-dispatch/cards/mutation.md"))
        self.assertIn("not mutated (limit)", arbiter)
        self.assertNotIn("then `git checkout -- <file>`", read("skills/worker-dispatch/references/brief-patterns.md"))
        self.assertNotIn("restore with `git checkout -- <file>`,", read("skills/worker-dispatch/references/brief-patterns.md"))
        self.assertIn("No reviewer is dispatched on a red or unchecked commit", forge)
        self.assertIn("tools/ticket_status.py --repo", forge)
        self.assertIn("repeat two rows of your choice", arbiter)
        self.assertIn("Name at least one thing you actively tried to break", arbiter)
        for rel in ["agents/arbiter.md", "skills/worker-dispatch/SKILL.md", "templates/worker-dispatch.md", "testing/README.md", "rules/working-principles.md",
                    "OPENCODE-SETUP.md", "OPERATING-GUIDE.md", "REINSTALL-SETUP.md", "README.md"]:
            with self.subTest(rel=rel):
                self.assertNotRegex(read(rel), r"(?i)only once, pre-merge|Chỉ 1 lần|chỉ ở release gate|arbiter runs the same|Worker and arbiter run the same|Run the brief's Verify command once|belongs only at the release gate")
        for name in ["forge", "worker-low", "worker-medium", "worker-high", "agentgit", "doc-writer"]:
            frontmatter = read(f"agents/{name}.md").split("\n---", 1)[0]
            for verdict in ["ui-qa", "arbiter", "checks"]:
                with self.subTest(agent=name, verdict=verdict):
                    self.assertIn(f'"**/.forge/{verdict}.md": deny', frontmatter)
                    self.assertIn(f'    ".forge/{verdict}.md": deny', frontmatter)
        for w in ["low", "medium", "high"]:
            self.assertIn("## Behaviour changes", read(f"agents/worker-{w}.md"))
            self.assertIn("`# Cards` section", read(f"agents/worker-{w}.md"))
        for needle in ["- AC1:", "Protected changes allowed", "- UI:"]:
            self.assertIn(needle, brief)
        plan_review = read("agents/plan-review.md")
        self.assertIn("**Mandate (moderate+):**", plan_review)
        self.assertIn("do not read `.forge/`", plan_review)
        self.assertIn("keeps its title, Branch and Base lines", read("workflows/ticket-to-worktree.md"))

    def test_worker_tiers_share_one_skills_block(self):
        def skills(name):
            body = read(f"agents/{name}.md")
            block = body.split("## Skills (load on demand", 1)[1].split("## Return format", 1)[0]
            return [ln for ln in block.splitlines() if ln.strip() and not ln.startswith("- Default: `ponytail")]

        low, medium, high = skills("worker-low"), skills("worker-medium"), skills("worker-high")
        self.assertGreater(len(low), 5)
        self.assertEqual(low, medium)
        self.assertEqual(low, high)
        for name in ("worker-low", "worker-medium", "worker-high"):
            self.assertEqual(read(f"agents/{name}.md").count("- Default: `ponytail"), 1)

    def test_the_reviewer_report_has_one_fixed_shape(self):
        arbiter = read("agents/arbiter.md")
        shape = arbiter.split("## Output format\n```markdown\n", 1)[1].split("```", 1)[0]
        heads = re.findall(r"^## (.+)$", shape, re.M)
        self.assertEqual(heads, ["Disposition", "Risk hypotheses", "Checklist", "Findings", "Behaviour changes", "drive_by", "Plan gaps",
                                 "Tried to break", "Next action"])
        self.assertEqual(re.findall(r"^## (.+)$", read("templates/reviewer-verdict.md"), re.M), heads)
        for named in re.findall(r"`## ([^`]+)`", arbiter.replace(shape, "")):  # every section the prose asks for is in the shape
            if named not in ("Intent", "Duplication", "Reuse", "Design checks", "Mock data", "Mandate", "Output format"):
                self.assertIn(named, heads)
        self.assertIn("never drop a section", arbiter)
        skills = arbiter.split("## Skills (load on demand, max 2 per run)\n", 1)[1].split("\n## ", 1)[0]
        self.assertIn("When more than two apply, load in this order", skills)
        self.assertIn("A skill you did not load still binds you through its line below", skills)

    def test_security_verdict_is_a_gated_file_no_maker_can_write(self):
        sentinel = read("agents/sentinel.md")
        for needle in [".forge/sentinel.md", "Verdict: approve|request changes|blocked|accepted risk", "SHA: <full sha you reviewed>",
                       "Sentinel risk accepted: <who> <YYYY-MM-DD> <reason>"]:
            self.assertIn(needle, sentinel)
        for needle in ["The ticket worktree is read-only for you", "git show <baseline>:<path>", "Never print a secret value",
                       "Never send a request to a live host", "marked `undeclared`", "## Not covered", "do not load skill `semgrep`",
                       "never install it", "Removing a past security fix is `high`", "`unproven`"]:
            self.assertIn(needle, sentinel)
        surfaces = re.search(r"<surface: ([^>]+)>", read("templates/task-brief.md")).group(1)
        for rel in ["agents/sentinel.md", "agents/arbiter.md", "agents/forge.md", "agents/plan-review.md", "skills/sentinel-risk/SKILL.md"]:
            with self.subTest(surface_list=rel):
                self.assertIn(surfaces, read(rel))
        for ref in re.findall(r"`(references/[^`]+)`", read("skills/sentinel-risk/SKILL.md")):
            self.assertTrue((ROOT / "skills/sentinel-risk" / ref).is_file(), ref)
        self.assertEqual(sorted(p.name for p in (ROOT / "skills/sentinel-risk/references").iterdir()),
                         sorted(Path(r).name for r in re.findall(r"`(references/[^`]+)`", read("skills/sentinel-risk/SKILL.md"))))
        for ref in ["methodology.md", "adversarial.md", "patterns.md", "reporting.md"]:
            self.assertIn(ref, read("skills/differential-review/SKILL.md"))
            self.assertTrue((ROOT / "skills/differential-review" / ref).is_file(), ref)
        self.assertIn("references/examples.md", read("skills/insecure-defaults/SKILL.md"))
        self.assertTrue((ROOT / "skills/insecure-defaults/references/examples.md").is_file())
        arbiter = read("agents/arbiter.md")
        for needle in ["failed item `undeclared-security-surface`", "Only the human turns the line to `yes`",
                       "You do not review security in sentinel's place", "not a failed item; report it under `## Plan gaps`"]:
            self.assertIn(needle, arbiter)
        forge = read("agents/forge.md")
        self.assertIn("--role sentinel", forge)
        self.assertIn("`undeclared-security-surface` item goes to the human", forge)
        for needle in ["- Sentinel: yes", ".forge/sentinel.md", "Sentinel risk accepted: <who> <YYYY-MM-DD> <reason>"]:
            self.assertIn(needle, forge)
        self.assertIn("- Sentinel: no | yes", read("templates/task-brief.md"))
        self.assertIn("`- Sentinel:` line missing or set to `no`", read("agents/plan-review.md"))
        for name in ["forge", "worker-low", "worker-medium", "worker-high", "agentgit", "doc-writer"]:
            with self.subTest(agent=name):
                head = read(f"agents/{name}.md").split("\n---", 1)[0]
                self.assertIn('"**/.forge/sentinel.md": deny', head)
                self.assertIn('".forge/sentinel.md": deny', head)
        gate = read("tools/forge_gate.py")
        self.assertIn('check_verdict(repo, head_sha, "sentinel", SENTINEL_FILE, "approve"', gate)

    def test_ui_gate_and_figma_as_spec(self):
        forge = read("agents/forge.md")
        self.assertIn("UI gate (no exceptions except a `- UI gate waived: all —", forge)
        self.assertIn("UI items waived:", forge)
        self.assertIn("worktree optional, brief still required", forge)
        self.assertIn("never resume a brainstorm session for review", forge)
        self.assertIn("Your edit tool is denied", read("agents/ui-qa.md"))
        self.assertIn("only an exact `no` turns the UI gate off", read("templates/task-brief.md"))
        self.assertNotIn("since workers cannot open Figma either", read("skills/forge-fullstack/references/situational-batch.md"))
        self.assertIn("never treated as a pass", forge)
        ui_qa = read("agents/ui-qa.md")
        frontmatter = ui_qa.split("\n---", 1)[0]
        self.assertIn("\nvariant: medium\n", frontmatter)
        for needle in ("Figma comparison by numbers", "never skip", "Verdict: pass|fail|blocked", "SHA: <full HEAD sha"):
            with self.subTest(needle=needle):
                self.assertIn(needle, ui_qa)
        for needle in ("cdp_qa.py measure", "**read** only one per node and viewport", "never skipped"):
            self.assertIn(needle, ui_qa)
        self.assertIn("Figma is the spec", read("agents/ux-ui.md"))
        for w in ["low", "medium", "high"]:
            text = read(f"agents/worker-{w}.md")
            self.assertIn("Figma is the spec", text)
            self.assertIn("`figma:` blocker", text)
        self.assertNotIn("dispatch exactly one per task", read("workflows/routing.md"))

    def test_parallel_slices_report_and_design_checks(self):
        forge = read("agents/forge.md")
        for needle in ("tools/split_check.py", "at most 4 at once", "Bun is not defined", "no slice ever has two implementers",
                       "templates/ticket-report.md", "humanizer-vi", "A percentage only when measured or computed"):
            with self.subTest(needle=needle):
                self.assertIn(needle, forge)
        self.assertNotIn("never two of the same role", forge)
        stale = re.compile(r"(?i)never two of the same role|same role never twice|same-profile pair|max 3, one per distinct|at most 3 subagents|tối đa \*\*3 subagent")
        live = [ROOT / "OPENCODE-SETUP.md"] + [p for d in ("agents", "templates", "workflows", "skills") for p in (ROOT / d).rglob("*.md")]
        hits = [f"{p.relative_to(ROOT)}" for p in live if stale.search(p.read_text(encoding="utf-8"))]
        self.assertEqual(hits, [], "old parallel limits still present")
        brainstorm = read("agents/brainstorm.md")
        for needle in ("## Work split", "templates/split.md", "## Out-of-scope proposals"):
            self.assertIn(needle, brainstorm)
        self.assertIn("## Slices", read("templates/split.md"))
        report = read("templates/ticket-report.md")
        for needle in ("## Đã làm theo từng AC", "report-flow.svg", "**Độ tin cậy:**", "Không có số đo thì không ghi %"):
            self.assertIn(needle, report)
        self.assertIn("ticket-report.md", read("agents/doc-writer.md"))
        self.assertIn("## Design checks", read("templates/task-brief.md"))
        self.assertIn("## Design checks", read("agents/arbiter.md"))
        self.assertIn("Checking the code against the design", read("skills/system-design-review/SKILL.md"))

    def test_worker_preamble_and_workdir_references(self):
        self.assertTrue((ROOT / "templates" / "worker-preamble.md").is_file())
        preamble = read("templates/worker-preamble.md")
        for needle in ("show-toplevel", "workdir", "guard:"):
            with self.subTest(needle=needle):
                self.assertIn(needle, preamble)

    def test_setup_documents_link_to_files_that_exist(self):
        import re

        for rel in ["README.md", "OPENCODE-SETUP.md", "REINSTALL-SETUP.md", "OPERATING-GUIDE.md"]:
            for link in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", read(rel)):
                if not link.startswith("http"):
                    with self.subTest(file=rel, link=link):
                        self.assertTrue((ROOT / link).exists())
        for rel in ["README.md", "OPENCODE-SETUP.md", "REINSTALL-SETUP.md", "OPERATING-GUIDE.md"]:
            for link, anchor in re.findall(r"\]\(([^)#\s]+\.md)#([^)]+)\)", read(rel)):
                heads = [re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in re.findall(r"^#+ (.+)$", read(link), re.M)]
                with self.subTest(file=rel, anchor=anchor):
                    self.assertIn(anchor, heads)

    def test_the_retired_hermes_files_stay_gone(self):
        for rel in ["hermes/plugins", "hermes/sync_to_hermes.py", "hermes/restore.py", "hermes/adapter-forge.md",
                    "hermes/adapter-subagent.md", "hermes/overrides", "hermes/mcp-servers.json"]:
            with self.subTest(path=rel):
                self.assertFalse((ROOT / rel).exists())
        for rel in ["hermes/sync_backup.py", "hermes/hindsight_setup.py", "hermes/qa_browser.py", "hermes/cdp_qa.py"]:
            with self.subTest(path=rel):
                self.assertTrue((ROOT / rel).is_file())

    def test_forge_fullstack_skill_byte_ceiling(self):
        skill = ROOT / "skills" / "forge-fullstack" / "SKILL.md"
        size = len(skill.read_text(encoding="utf-8").encode("utf-8"))
        self.assertLessEqual(size, 14700)

    def test_forge_fullstack_every_reference_is_pointed_to(self):
        """A reference file nobody points to is dead weight the agent never loads."""
        base = ROOT / "skills" / "forge-fullstack"
        skill = (base / "SKILL.md").read_text(encoding="utf-8")
        missing = [p.name for p in sorted((base / "references").glob("*.md")) if p.name not in skill]
        self.assertEqual(missing, [], f"references not mentioned in SKILL.md: {missing}")

    def test_forge_fullstack_referenced_paths_exist(self):
        """Every references/<name>.md named in SKILL.md must exist (no dangling pointers)."""
        base = ROOT / "skills" / "forge-fullstack"
        skill = (base / "SKILL.md").read_text(encoding="utf-8")
        paths = set(re.findall(r"references/[A-Za-z0-9_.-]+\.md", skill))
        missing = sorted(p for p in paths if not (base / p).is_file())
        self.assertEqual(missing, [], f"dangling reference paths: {missing}")

    def test_forge_fullstack_pointer_bullets_use_absolute_read_shape(self):
        """Pointer bullets must name the reference by absolute path for the read tool, not a bare relative path."""
        base = ROOT / "skills" / "forge-fullstack"
        skill = (base / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("skill_view(", skill)
        shape = "`E:/config_harmess/skills/forge-fullstack/references/"
        bad = []
        for line in skill.splitlines():
            if not (line.startswith("- **") and "references/" in line):
                continue
            # Two pre-existing plain-form pointers kept as is (rewording them was out of the ticket's scope).
            # Matched by EXACT full title on purpose: a prefix would silently exempt future bullets.
            if line.startswith(("- **Seed/data-loading script briefs:**", "- **MR blocked by conflicts / behind target after a push:**")):
                continue
            m = re.search(re.escape(shape) + r'([A-Za-z0-9_.-]+\.md)`', line)
            if not m or not (base / "references" / m.group(1)).is_file() or "see `references/" in line:
                bad.append(line[:60])
        self.assertEqual(bad, [], f"pointer bullets with wrong shape: {bad}")

    def test_artifact_diagrams_use_diagram_design(self):
        rules = read("rules/global-AGENTS.md")
        self.assertIn("Never a Mermaid block", rules)
        self.assertIn("`diagram-design`", rules)
        self.assertIn("skills/diagram-design/references/style-guide.md", rules)
        self.assertIn("artifact pages", read("agents/doc-writer.md"))


if __name__ == "__main__":
    unittest.main()
