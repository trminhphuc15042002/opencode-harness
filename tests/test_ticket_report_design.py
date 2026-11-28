from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


class TicketReportDesignPageTests(unittest.TestCase):
    def test_template_has_three_parts_six_checks_and_omit_line(self):
        t = read("templates/ticket-report.md")
        for needle in ("## Thiết kế hệ thống", "### Sơ đồ sau thay đổi", "### Design checks", "### Trade-off",
                       "Không đổi thiết kế hệ thống", "| Lựa chọn | Được | Mất |", "rủi ro — chưa có bằng chứng",
                       "luồng xác thực", "luồng dữ liệu chéo module", "tiêu đề `## Thiết kế hệ thống` vẫn giữ",
                       "kế hoạch đã được duyệt",
                       "Chỉ có ba trạng thái", "Mỗi mục một dòng: `ok` / `không áp dụng` / `rủi ro`, kèm"):
            with self.subTest(needle=needle):
                self.assertIn(needle, t)
        for check in ("Data", "Failure", "Scale", "Security & permissions", "Compatibility", "Observability"):
            with self.subTest(check=check):
                self.assertIn(f"- **{check}:**", t)

    def test_template_output_has_no_mermaid_or_agent_name(self):
        t = read("templates/ticket-report.md")
        self.assertNotIn("```mermaid", t.lower())
        output = re.sub(r"<!--.*?-->", "", t, flags=re.S)
        self.assertIsNone(re.search(r"(?i)arbiter|sentinel|agentgit|worker|forge|ui-qa|guard|claude|\bagent\b", output))
        self.assertIsNone(re.search(r"\bAI\b", output))

    def test_open_items_heading_and_forge_trigger_point_at_template(self):
        t = read("templates/ticket-report.md")
        self.assertIn("## Rủi ro còn lại và cần anh làm gì", t)
        self.assertIn("Chưa có bằng chứng", t)
        self.assertIn("## Thiết kế hệ thống", read("agents/forge.md"))

    def test_diagram_instruction_points_at_inline_svg(self):
        t = read("templates/ticket-report.md")
        self.assertIn("report-design.svg", t)
        self.assertIn("diagram-design", t)
        self.assertIn("inline SVG", t)

    def test_doc_writer_and_forge_mention_design_svg(self):
        dw = read("agents/doc-writer.md")
        self.assertIn("report-design.svg", dw)
        self.assertIn("diagram-design", dw)
        self.assertIn("rủi ro — chưa có bằng chứng", dw)
        self.assertIn("one of ok / không áp dụng / rủi ro", dw)
        self.assertIn("## Trade-offs", dw)
        self.assertIn("## Trade-offs", read("agents/forge.md"))
        self.assertNotIn("`rủi ro` > `chưa có bằng chứng`", read("templates/ticket-report.md"))
        self.assertIn("Rủi ro còn lại và cần anh làm gì", dw)
        self.assertNotIn("Cần bạn làm gì", dw)
        self.assertIn("Chưa có bằng chứng", dw)
        self.assertIn("frozen brief", dw)
        self.assertIn("shell: deny", dw)
        self.assertIn("report-design.svg", read("agents/forge.md"))
