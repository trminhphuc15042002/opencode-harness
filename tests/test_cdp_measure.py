import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("cdp_qa", ROOT / "hermes" / "cdp_qa.py")
qa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(qa)


def spec(**props):
    return {"elements": [{"name": "Title", "selector": "h1", "props": props}]}


def page(**values):
    return {"elements": [{"values": values, "order": []}], "absent": []}


class CompareTests(unittest.TestCase):
    def result(self, prop, want, got, **extra):
        rows = qa.compare({**spec(**{prop: want}), **extra}, page(**{prop: got}))
        self.assertEqual(len(rows), 1)
        return rows[0][-1]

    def test_sizes_within_one_pixel(self):
        for prop, want, got, ok in (("font-size", "20px", "20px", True), ("font-size", "20px", "21px", True), ("font-size", "20px", "21.5px", False),
                                    ("width", 344, 344.6, True), ("width", 344, 346, False), ("padding", "16px 20px", "16px 20.5px", True),
                                    ("padding", "16px 20px", "16px", False), ("padding", "16px 20px", "20px 16px", False), ("x", -4, 4, False),
                                    ("width", "344", "344%", False), ("gap", "12px", "normal", False), ("line-height", "28px", "normal", False)):
            with self.subTest(prop=prop, want=want, got=got):
                self.assertEqual(self.result(prop, want, got), "pass" if ok else "FAIL")

    def test_colours_are_exact_in_any_notation(self):
        for want, got, ok in (("#1F2937", "rgb(31, 41, 55)", True), ("#1F2937", "rgb(31, 41, 56)", False), ("#fff", "rgb(255,255,255)", True),
                              ("#00000080", "rgba(0, 0, 0, 0.5)", True), ("#000000", "rgba(0, 0, 0, 0.5)", False), ("transparent", "rgba(0, 0, 0, 0)", True),
                              ("#fff", "rgba(255, 255, 255, 0)", False), ("#1F2937", "none", False), ("red", "rgb(255, 0, 0)", False)):
            with self.subTest(want=want, got=got):
                self.assertEqual(self.result("color", want, got), "pass" if ok else "FAIL")

    def test_texts_are_exact_apart_from_white_space(self):
        self.assertEqual(self.result("text", "Thêm đối tác", " Thêm\n đối tác "), "pass")
        self.assertEqual(self.result("text", "Thêm đối tác", "Thêm Đối tác"), "FAIL")
        self.assertEqual(self.result("text", "20px", "21px"), "FAIL")

    def test_fonts(self):
        self.assertEqual(self.result("font-family", "Inter", '"Inter", sans-serif'), "pass")
        self.assertEqual(self.result("font-family", "Inter", "Arial, Inter"), "FAIL")
        self.assertEqual(self.result("font-weight", "Semibold", "600"), "pass")
        self.assertEqual(self.result("font-weight", 600, "700"), "FAIL")

    def test_whatever_is_missing_fails(self):
        rows = qa.compare(spec(color="#fff", width=1), {"elements": [{"values": {"color": ""}}], "absent": []})
        self.assertEqual([r[-1] for r in rows], ["FAIL", "FAIL"])
        for got in ({"error": "0 visible matches", "hidden": 2}, {"error": "2 visible matches"}, {"error": "bad selector"}):
            rows = qa.compare(spec(width=1), {"elements": [got]})
            self.assertEqual((len(rows), rows[0][1], rows[0][-1]), (1, "selector", "FAIL"))
        self.assertEqual(qa.compare(spec(width=1), {})[0][-1], "FAIL")
        self.assertEqual(qa.compare({**spec(width=1), "absent": ["x"]}, page(width=1))[1][-1], "FAIL")

    def test_order_and_absent(self):
        s = {"elements": [{"selector": "form", "order": ["label", "input"]}], "absent": [".old"]}
        for order, count, want in (([1, 2], 0, ["pass", "pass"]), ([2, 1], 0, ["FAIL", "pass"]), ([1, -1], 1, ["FAIL", "FAIL"]), ([1, 1], 0, ["FAIL", "pass"]),
                                   ([1], 0, ["FAIL", "pass"])):
            with self.subTest(order=order):
                rows = qa.compare(s, {"elements": [{"values": {}, "order": order}], "absent": [count]})
                self.assertEqual([r[-1] for r in rows], want)

    def test_unusable_specs_are_refused(self):
        good = spec(width=1)
        self.assertEqual(qa.check_spec(good), "")
        bad = [[], {}, {"elements": []}, {"elements": [{"selector": "h1"}]}, {"elements": [{"props": {"width": 1}}]}, {**good, "tolerence": 1},
               {**good, "tolerance": 50}, {**good, "absent": ".x"}, {"elements": [{"selector": "h1", "prop": {"width": 1}}]},
               {"elements": [{"selector": "h1", "props": ["width"]}]}]
        for s in bad:
            with self.subTest(spec=s):
                self.assertNotEqual(qa.check_spec(s), "")

    def test_table_counts_failures_and_keeps_its_columns(self):
        text = qa.table([("a|b", "text", "x\ny", "z", "FAIL"), ("c", "width", 1, 1, "pass")])
        self.assertIn("Rows: 2, failed: 1", text)
        self.assertIn("| a\\|b | text | x y | z | FAIL |", text)


class MeasureCommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.file = Path(self.tmp.name, "spec.json")

    def run_measure(self, s, answer, *args):
        self.file.write_text(s if isinstance(s, str) else json.dumps(s), encoding="utf-8")
        out = io.StringIO()

        async def fake(*a, **k):
            return {}

        with mock.patch.object(qa, "cdp", fake), mock.patch.object(qa, "ev", lambda tab, js: answer), contextlib.redirect_stdout(out):
            return qa.measure(["measure", "T", str(self.file), *args]), out.getvalue()

    def test_exit_codes(self):
        self.assertEqual(self.run_measure(spec(width=10), json.dumps(page(width=10)))[0], 0)
        self.assertEqual(self.run_measure(spec(width=10), json.dumps(page(width=20)))[0], 1)
        for s, answer in (("not json", "{}"), ({"elements": []}, "{}"), (spec(width=1), None)):
            code, out = self.run_measure(s, answer)
            self.assertEqual(code, 2)
            self.assertIn("BLOCKED", out)
        self.assertEqual(self.run_measure(spec(width=10), "{}", "1440")[0], 2)
        self.assertEqual(self.run_measure(spec(width=10), "{}", "--out")[0], 2)

    def test_the_table_is_also_written_to_the_file(self):
        target = Path(self.tmp.name, "t.md")
        code, out = self.run_measure(spec(text="Đối tác"), json.dumps(page(text="Đối tác")), "1440x900", "--out", str(target))
        self.assertEqual(code, 0)
        self.assertEqual(target.read_text(encoding="utf-8").strip(), out.strip())
        self.assertIn("Đối tác", out)

    def test_the_spec_cannot_break_out_of_the_script(self):
        js = qa.MEASURE_JS % json.dumps({"elements": [{"selector": "a')]);alert(1)//"}]})
        self.assertIn('"a\')]);alert(1)//"', js)


if __name__ == "__main__":
    unittest.main()
