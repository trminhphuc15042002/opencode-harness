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
        for prop, want, got, ok in (("font-size", "20px", "20px", True), ("font-size", "20px", "20.02px", True), ("font-size", "14px", "13px", False),
                                    ("width", 344, 344.6, True), ("width", 344, 346, False), ("padding", "16px 20px", "16px 20.5px", True),
                                    ("padding", "16px 20px", "16px", False), ("padding", "16px 20px", "20px 16px", False), ("x", -4, 4, False),
                                    ("width", "344", "344%", False), ("gap", "12px", "normal", False), ("line-height", "28px", "normal", False)):
            with self.subTest(prop=prop, want=want, got=got):
                self.assertEqual(self.result(prop, want, got), "pass" if ok else "FAIL")

    def test_one_pixel_is_for_layout_only(self):
        for prop, want, got, ok in (
                ("border-top-width", "1px", "0px", False), ("outline-width", "1px", "0px", False), ("letter-spacing", "0.8px", "0px", False),
                ("letter-spacing", "0px", "normal", True), ("border-radius", "8px", "8px 8px 8px 8px", True), ("border-radius", "8px", "7px", False),
                ("border", "1px solid #E5E7EB", "1px solid rgb(229, 231, 235)", True), ("border", "1px solid rgb(229, 231, 235)", "0px solid rgb(228, 230, 236)", False),
                ("box-shadow", "rgba(0, 0, 0, 0.9) 0px 1px 2px 0px", "rgba(0, 0, 0, 0.05) 0px 1px 2px 0px", False),
                ("box-shadow", "#0000000d 0px 1px 2px 0px", "rgba(0, 0, 0, 0.05) 0px 1px 2px 0px", True),
                ("box-shadow", "0px 1px 2px 0px rgba(0, 0, 0, 0.05)", "rgba(0, 0, 0, 0.05) 0px 1px 2px 0px", True),
                ("box-shadow", "0px 1px 2px 0px rgba(0, 0, 0, 0.05)", "rgba(0, 0, 0, 0.05) 0px 1px 3px 0px", False),
                ("padding", "16px 20px", "16px 20px 16px 20px", True), ("padding", "16px", "16px 16px 17px 16px", True), ("padding-left", "16px", "18px", False),
                ("margin", "0px", "0px 4px", False), ("line-height", "20px", "19px", False), ("font-weight", "600", "500", False), ("opacity", "1", "0.5", False)):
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
        self.assertIn("| a\\\\\\| b \\<!-- |", qa.table([("a\\| b <!--", "text", "", "", "FAIL")]))


class MeasureCommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.file = Path(self.tmp.name, "spec.json")
        self.width = [1440, 1440]

    def run_measure(self, s, answer, *args):
        self.file.write_text(s if isinstance(s, str) else json.dumps(s), encoding="utf-8")
        out = io.StringIO()

        async def fake(tab, calls):
            self.calls = calls
            return [{"result": {"value": self.width}} for _ in calls[:-1]] + [{"result": {"value": answer}}]

        with mock.patch.object(qa, "session", fake), contextlib.redirect_stdout(out):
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

    def test_size_and_measurement_share_one_connection_and_a_wrong_width_is_blocked(self):
        self.assertEqual(self.run_measure(spec(width=10), json.dumps(page(width=10)), "1440x900")[0], 0)
        self.assertEqual([m for m, _ in self.calls], ["Page.bringToFront", "Emulation.setScrollbarsHidden", "Emulation.setDeviceMetricsOverride",
                                                          "Runtime.evaluate", "Runtime.evaluate"])
        self.width = [1440, 1460]
        code, out = self.run_measure(spec(width=10), json.dumps(page(width=10)), "1440x900")
        self.assertEqual(code, 1)
        self.assertIn("| page | no sideways overflow | 1440 | 1460 | FAIL |", out)
        self.width = [978, 978]
        code, out = self.run_measure(spec(width=10), json.dumps(page(width=10)), "390x844")
        self.assertEqual(code, 2)
        self.assertIn("978", out)

    def test_the_table_is_also_written_to_the_file(self):
        target = Path(self.tmp.name, "t.md")
        code, out = self.run_measure(spec(text="Đối tác"), json.dumps(page(text="Đối tác")), "1440x900", "--out", str(target))
        self.assertEqual(code, 0)
        self.assertEqual(target.read_text(encoding="utf-8").strip(), out.strip())
        self.assertIn("Đối tác", out)

    def test_the_spec_cannot_break_out_of_the_script(self):
        js = qa.MEASURE_JS % json.dumps({"elements": [{"selector": "a')]);alert(1)//"}]})
        self.assertIn('"a\')]);alert(1)//"', js)


def find_browser():
    import glob
    import os
    places = [r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              *glob.glob(os.path.expanduser("~/AppData/Local/ms-playwright/chromium-*/chrome-win*/chrome.exe")), "/usr/bin/chromium", "/usr/bin/google-chrome"]
    return next((p for p in places if os.path.exists(p)), None)


@unittest.skipUnless(find_browser() and importlib.util.find_spec("websockets"), "needs a Chromium browser and websockets")
class LiveMeasureTests(unittest.TestCase):
    PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width"><style>body{margin:0}
    h1{font:600 20px/28px Arial;color:#1f2937;width:344px;padding:16px 20px;box-sizing:border-box;margin:0;border:0}.w{width:100%}
    .hid{display:none}.ghost{opacity:0}</style><h1>Thêm  đối tác</h1><div class=w>x</div><form><label>TK</label><input class=t value="6429">
    <select><option value=1>Một<option value=2 selected>Hai</select><input type=password value=secret></form>
    <p class=hid>x</p><p class=ghost>x</p><button>Lưu</button><button>Hủy</button>"""

    @classmethod
    def setUpClass(cls):
        import socket
        import subprocess
        import time
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        html = Path(cls.tmp.name, "p.html")
        html.write_text(cls.PAGE, encoding="utf-8")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        cls.proc = subprocess.Popen([find_browser(), "--headless=new", f"--remote-debugging-port={port}", f"--user-data-dir={cls.tmp.name}/u", "--no-first-run",
                                     "--window-size=1000,700", "--remote-allow-origins=*", html.as_uri()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.base, qa.BASE = qa.BASE, f"http://127.0.0.1:{port}"
        for _ in range(60):
            with contextlib.suppress(Exception):
                cls.tab = next(t["id"] for t in qa.http("/json/list") if t["type"] == "page" and t["url"].startswith("file"))
                if qa.ev(cls.tab, "document.readyState") == "complete":
                    return
            time.sleep(0.5)
        cls.tearDownClass()
        raise unittest.SkipTest("the browser did not start")

    @classmethod
    def tearDownClass(cls):
        qa.BASE = cls.base
        cls.proc.kill()
        cls.proc.wait(10)
        cls.tmp.cleanup()

    def measure(self, s, *args):
        path = Path(self.tmp.name, "s.json")
        path.write_text(json.dumps(s), encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = qa.measure(["measure", self.tab, str(path), *args])
        return code, out.getvalue()

    def one(self, selector, *args, **props):
        return self.measure({"elements": [{"selector": selector, "props": props}]}, *args)

    def test_a_matching_page_passes(self):
        code, out = self.one("h1", **{"text": "Thêm đối tác", "font-size": "20px", "font-weight": "Semibold", "line-height": "28px", "color": "#1F2937",
                                      "width": 344, "padding": "16px 20px", "font-family": "Arial", "border-top-width": "0px"})
        self.assertEqual(code, 0, out)

    def test_wrong_hidden_ambiguous_or_unknown_elements_fail(self):
        for selector in ("button", "p.hid", "p.ghost", "h1[[", "nav"):
            with self.subTest(selector=selector):
                self.assertEqual(self.one(selector, tag="button")[0], 1)
        self.assertEqual(self.one("h1", **{"border-top-width": "1px"})[0], 1)
        self.assertEqual(self.one("h1", color="#1F2938")[0], 1)

    def test_texts_of_controls(self):
        self.assertEqual(self.one("input.t", text="6429")[0], 0)
        self.assertEqual(self.one("select", text="Hai")[0], 0)
        code, out = self.one("input[type=password]", text="secret")
        self.assertEqual(code, 1)
        self.assertNotIn("secret |", out.split("| text |")[1].split("|", 1)[1])

    def test_the_viewport_is_the_one_asked_for(self):
        for size, width in (("390x844", 390), ("820x1180", 820), ("1440x900", 1440)):
            with self.subTest(size=size):
                code, out = self.one(".w", size, width=width)
                self.assertEqual(code, 0, out)
                png = Path(self.tmp.name, "s.png")
                with contextlib.redirect_stdout(io.StringIO()):
                    qa.main(["shot", self.tab, str(png), size])
                self.assertEqual(int.from_bytes(png.read_bytes()[16:20], "big"), width)

    def load(self, body, head='<meta name=viewport content="width=device-width, initial-scale=1">'):
        path = Path(self.tmp.name, "other.html")
        path.write_text(f"<!doctype html><meta charset=utf-8>{head}<style>body{{margin:0}}.w{{width:100%}}</style>{body}", encoding="utf-8")
        import time
        old = qa.ev(self.tab, "location.href")
        self.addCleanup(self.go, old)
        self.go(path.as_uri() + f"?{time.monotonic()}")

    def go(self, url):
        import asyncio
        import time
        asyncio.run(qa.cdp(self.tab, "Page.navigate", url=url))
        for _ in range(50):
            if qa.ev(self.tab, "location.href") == url and qa.ev(self.tab, "document.readyState") == "complete":
                return
            time.sleep(0.1)
        self.fail("the page did not load")

    def test_a_tall_page_has_no_scrollbar_in_the_way(self):
        self.load("<div class=w style='height:4000px'>x</div>")
        self.assertEqual(self.one(".w", "1440x900", width=1440)[0], 0)

    def test_an_overflowing_page_is_measured_captured_and_failed(self):
        self.load("<div class=w>x</div><span style='position:absolute;left:1000px;width:1px'>x</span>")
        code, out = self.one(".w", "390x844", width=390)
        self.assertEqual(code, 1)
        self.assertIn("| .w | width | 390 | 390 | pass |", out)
        self.assertRegex(out, r"\| page \| no sideways overflow \| 390 \| 1\d{3} \| FAIL \|")
        png = Path(self.tmp.name, "o.png")
        with contextlib.redirect_stdout(io.StringIO()):
            qa.main(["shot", self.tab, str(png), "390x844"])
        self.assertTrue(png.is_file())

    def test_a_page_without_a_viewport_meta_tag_is_blocked_on_mobile(self):
        self.load("<div class=w>x</div>", head="")
        code, out = self.one(".w", "390x844", width=390)
        self.assertEqual(code, 2)
        self.assertIn("viewport meta", out)

    def test_order_and_absent(self):
        self.assertEqual(self.measure({"elements": [{"selector": "form", "order": ["label", ".t", "select"]}], "absent": [".hid"]})[0], 0)
        self.assertEqual(self.measure({"elements": [{"selector": "form", "order": [".t", "label"]}]})[0], 1)
        self.assertEqual(self.measure({"elements": [{"selector": "form", "order": ["label"]}], "absent": ["h1"]})[0], 1)


if __name__ == "__main__":
    unittest.main()
