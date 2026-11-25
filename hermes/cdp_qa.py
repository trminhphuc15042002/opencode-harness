#!/usr/bin/env python3
"""Drive the Forge QA browser (Chromium on 127.0.0.1:9333) over CDP from a shell.

For OpenCode/OpenChamber `ui-qa`, which has no browser_exec helper. Start the
browser first: python E:/config_harmess/hermes/qa_browser.py ensure

    python cdp_qa.py tabs
    python cdp_qa.py new <url>                    -> prints the new tab id
    python cdp_qa.py goto <tab> <url>
    python cdp_qa.py eval <tab> "<js expression>"
    python cdp_qa.py fill <tab> "<css selector>" "<text>"   (focus + type + READ BACK; exit 1 if mismatch)
    python cdp_qa.py click <tab> "<css selector>"
    python cdp_qa.py shot <tab> <out.png> [WIDTHxHEIGHT]
    python cdp_qa.py measure <tab> <spec.json> [WIDTHxHEIGHT] [--out table.md]
        compares the page with design values in one call and prints a Markdown table; exit 0 = every row passes, 1 = a row
        fails, 2 = the spec is unusable. Spec: {"elements": [{"name": "Title", "selector": "h1", "props": {"text": "Đối tác",
        "font-size": "20px", "color": "#1F2937", "width": 344, "padding": "16px 20px"}, "order": ["label", "input"]}],
        "absent": ["input[name=legacy]"], "tolerance": 1}. `props` are CSS properties, or text, width, height, x, y, tag, src.

Every command targets one tab id, never the OpenChamber chat, so text can only
land in the page. `fill` refuses to type if the selector does not exist.
"""
import asyncio, base64, json, re, sys, urllib.parse, urllib.request

# Titles and page text are often non-ASCII (e.g. Vietnamese); a piped Windows stdout
# defaults to cp1252 and would raise UnicodeEncodeError.
for _s in (sys.stdout, sys.stderr):
    _s.reconfigure(encoding="utf-8", errors="replace")

BASE = "http://127.0.0.1:9333"


def http(path, method="GET"):
    req = urllib.request.Request(BASE + path, method=method)
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


async def cdp(tab, method, **params):
    import websockets  # here, so the comparison below can be used and tested without it
    ws_url = f"ws://127.0.0.1:9333/devtools/page/{tab}"
    async with websockets.connect(ws_url, max_size=64 * 1024 * 1024) as ws:
        await ws.send(json.dumps({"id": 1, "method": method, "params": params}))
        while True:
            msg = json.loads(await ws.recv())
            if msg.get("id") == 1:
                if "error" in msg:
                    raise RuntimeError(msg["error"])
                return msg["result"]


def ev(tab, js):
    r = asyncio.run(cdp(tab, "Runtime.evaluate", expression=js, returnByValue=True, awaitPromise=True))
    return r.get("result", {}).get("value")


BOX = ("width", "height", "x", "y")
MEASURE_JS = """(spec => JSON.stringify({
  elements: spec.elements.map(e => {
    let found;
    try { found = [...document.querySelectorAll(e.selector)]; } catch (err) { return {error: 'bad selector'}; }
    const visible = found.filter(n => n.getClientRects().length);
    if (visible.length !== 1) return {error: visible.length + ' visible matches', hidden: found.length - visible.length};
    const n = visible[0], box = n.getBoundingClientRect(), css = getComputedStyle(n), values = {};
    for (const p of Object.keys(e.props || {})) {
      values[p] = p === 'text' ? ('value' in n && n.tagName !== 'BUTTON' && n.tagName !== 'LI' ? n.value : n.innerText)
        : ['width', 'height', 'x', 'y'].includes(p) ? box[p] : p === 'tag' ? n.tagName.toLowerCase()
        : p === 'src' ? (n.currentSrc || n.src || '') : css.getPropertyValue(p);
    }
    const order = (e.order || []).map(q => { const k = n.querySelector(q); return k ? [...n.querySelectorAll('*')].indexOf(k) : -1; });
    return {values, order};
  }),
  absent: (spec.absent || []).map(q => [...document.querySelectorAll(q)].filter(n => n.getClientRects().length).length),
}))(%s)"""


def _colour(text):
    """#rrggbb or #rrggbbaa for any hex, rgb() or rgba() colour; None when it is not one."""
    t = text.strip().lower()
    m = re.fullmatch(r"#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})", t)
    if m:
        h = m.group(1)
        h = "".join(ch * 2 for ch in h) if len(h) < 6 else h
    elif m := re.fullmatch(r"rgba?\(([^)]*)\)", t):
        parts = [p for p in re.split(r"[\s,/]+", m.group(1).strip()) if p]
        if len(parts) not in (3, 4):
            return None
        try:
            alpha = 1.0 if len(parts) == 3 else float(parts[3].rstrip("%")) / (100 if parts[3].endswith("%") else 1)
            h = "".join(f"{round(float(p)):02x}" for p in parts[:3]) + f"{round(alpha * 255):02x}"
        except ValueError:
            return None
    elif t == "transparent":
        h = "00000000"
    else:
        return None
    if len(h) == 8 and h.endswith("ff"):
        h = h[:6]
    return "#000000 00" if h.endswith("00") and len(h) == 8 else "#" + h  # fully transparent: the colour does not matter


def _same(prop, want, got, tolerance):
    want, got = str(want).strip(), str(got).strip()
    if prop == "text":
        return re.sub(r"\s+", " ", want) == re.sub(r"\s+", " ", got)
    if _colour(want) or _colour(got):
        return _colour(want) is not None and _colour(want) == _colour(got)
    number = r"-?\d+(?:\.\d+)?"
    unit_w, unit_g = re.sub(number, "#", want.replace("px", "")), re.sub(number, "#", got.replace("px", ""))
    nums_w, nums_g = ([float(x) for x in re.findall(number, v)] for v in (want, got))
    if nums_w and (prop in BOX or "px" in want + got):
        return re.sub(r"\s+", " ", unit_w) == re.sub(r"\s+", " ", unit_g) and all(abs(a - b) <= tolerance for a, b in zip(nums_w, nums_g))
    clean = lambda v: re.sub(r"\s*,\s*", ",", re.sub(r"[\"']", "", v)).lower()
    if prop == "font-family":  # the design names one family, the page a fallback list
        return clean(got).split(",")[0] == clean(want).split(",")[0]
    if prop == "font-weight":
        names = {"normal": "400", "regular": "400", "medium": "500", "semibold": "600", "bold": "700"}
        return names.get(clean(want), clean(want)) == names.get(clean(got), clean(got))
    return clean(want) == clean(got)


def check_spec(spec):
    """What is wrong with the spec, or ''. A typo must not turn into rows that pass."""
    if not isinstance(spec, dict) or set(spec) - {"elements", "absent", "tolerance"}:
        return "the spec holds only elements, absent and tolerance"
    if not isinstance(spec.get("elements"), list) or not spec["elements"]:
        return "elements must be a non-empty list"
    if not isinstance(spec.get("tolerance", 1), (int, float)) or not 0 <= spec.get("tolerance", 1) <= 4:
        return "tolerance must be a number from 0 to 4"
    if not isinstance(spec.get("absent", []), list) or not all(isinstance(q, str) and q for q in spec.get("absent", [])):
        return "absent must be a list of selectors"
    for e in spec["elements"]:
        if not isinstance(e, dict) or set(e) - {"name", "selector", "props", "order"} or not e.get("selector"):
            return f"unusable element {e!r}"
        if not e.get("props") and not e.get("order"):
            return f"{e['selector']}: nothing to compare"
        if not isinstance(e.get("props", {}), dict) or not isinstance(e.get("order", []), list):
            return f"{e['selector']}: props must be an object and order a list"
    return ""


def compare(spec, page):
    """Rows (element, property, design, app, 'pass' or 'FAIL'). Anything not found, empty or not returned is a FAIL."""
    rows, tolerance = [], spec.get("tolerance", 1)
    for i, e in enumerate(spec["elements"]):
        name = e.get("name") or e["selector"]
        got = page["elements"][i] if i < len(page.get("elements", [])) else {"error": "not measured"}
        if got.get("error"):
            hidden = f" ({got['hidden']} hidden)" if got.get("hidden") else ""
            rows.append((name, "selector", e["selector"], got["error"] + hidden, "FAIL"))
            continue
        for prop, want in e.get("props", {}).items():
            value = got.get("values", {}).get(prop)
            missing = value is None or (str(value).strip() == "" and str(want).strip() != "")
            shown = "not returned" if missing else (round(value, 2) if isinstance(value, float) else value)
            rows.append((name, prop, want, shown, "pass" if not missing and _same(prop, want, value, tolerance) else "FAIL"))
        if e.get("order"):
            order = got.get("order") or []
            ok = len(order) == len(e["order"]) and -1 not in order and order == sorted(set(order))
            rows.append((name, "order", " > ".join(e["order"]), order, "pass" if ok else "FAIL"))
    for i, q in enumerate(spec.get("absent", [])):
        count = page.get("absent", [])[i] if i < len(page.get("absent", [])) else "not measured"
        rows.append((q, "absent", 0, count, "pass" if count == 0 else "FAIL"))
    return rows


def table(rows):
    cell = lambda v: re.sub(r"\s+", " ", str(v)).replace("|", "\\|")[:120]
    failed = sum(r[-1] != "pass" for r in rows)
    return "\n".join([f"Rows: {len(rows)}, failed: {failed}", "", "| Element | Property | Figma | App | Result |", "|---|---|---|---|---|",
                      *("| " + " | ".join(map(cell, r)) + " |" for r in rows)]) + "\n"


def viewport(tab, size):
    w, h = size.lower().split("x")
    asyncio.run(cdp(tab, "Emulation.setDeviceMetricsOverride", width=int(w), height=int(h), deviceScaleFactor=1, mobile=int(w) < 768))


def measure(a):
    out = None
    if "--out" in a:
        i = a.index("--out")
        out, a = a[i + 1] if i + 1 < len(a) else "", a[:i] + a[i + 2:]
    if len(a) not in (3, 4) or out == "" or (len(a) == 4 and not re.fullmatch(r"\d+x\d+", a[3], re.I)):
        print("usage: cdp_qa.py measure <tab> <spec.json> [WIDTHxHEIGHT] [--out table.md]"); return 2
    try:
        with open(a[2], encoding="utf-8-sig") as fh:
            spec = json.load(fh)
    except (OSError, ValueError) as exc:
        print(f"BLOCKED: {a[2]}: {exc}"); return 2
    wrong = check_spec(spec)
    if wrong:
        print(f"BLOCKED: {wrong}"); return 2
    asyncio.run(cdp(a[1], "Page.bringToFront"))
    if len(a) == 4:
        viewport(a[1], a[3])
    raw = ev(a[1], MEASURE_JS % json.dumps(spec))
    if not isinstance(raw, str):
        print("BLOCKED: the page did not answer"); return 2
    rows = compare(spec, json.loads(raw))
    text = table(rows)
    if out:
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    print(text)
    return 1 if any(r[-1] != "pass" for r in rows) else 0


def main(a):
    if not a:
        print(__doc__); sys.exit(2)
    cmd = a[0]
    if cmd == "shot" and len(a) < 3:
        print("usage: cdp_qa.py shot <tab> <out.png> [WIDTHxHEIGHT]"); sys.exit(2)
    if cmd == "tabs":
        for t in http("/json/list"):
            if t["type"] == "page":
                print(t["id"], t["url"], "|", t["title"])
    elif cmd == "new":
        t = http("/json/new?" + urllib.parse.quote(a[1], safe=":/?&=#%"), "PUT")
        print(t["id"])
    elif cmd == "goto":
        asyncio.run(cdp(a[1], "Page.bringToFront"))
        asyncio.run(cdp(a[1], "Page.navigate", url=a[2]))
    elif cmd == "eval":
        print(json.dumps(ev(a[1], a[2]), ensure_ascii=False))
    elif cmd in ("fill", "click"):
        tab, sel = a[1], a[2]
        asyncio.run(cdp(tab, "Page.bringToFront"))
        sj = json.dumps(sel)
        if not ev(tab, f"!!document.querySelector({sj})"):
            print("BLOCKED: selector not found, nothing typed"); sys.exit(2)
        if cmd == "click":
            ev(tab, f"document.querySelector({sj}).click()"); print("clicked"); return
        ev(tab, f"(()=>{{const e=document.querySelector({sj});e.focus();e.select&&e.select()}})()")
        if ev(tab, f"document.activeElement===document.querySelector({sj})") is not True:
            print("BLOCKED: element not focused, nothing typed"); sys.exit(2)
        asyncio.run(cdp(tab, "Input.insertText", text=a[3]))
        got = ev(tab, f"document.querySelector({sj}).value")
        ok = got == a[3]
        print("OK" if ok else "MISMATCH", "length_read_back=", len(got or ""))
        sys.exit(0 if ok else 1)
    elif cmd == "measure":
        sys.exit(measure(a))
    elif cmd == "shot":
        asyncio.run(cdp(a[1], "Page.bringToFront"))
        if len(a) > 3:
            viewport(a[1], a[3])
        r = asyncio.run(cdp(a[1], "Page.captureScreenshot", format="png"))
        open(a[2], "wb").write(base64.b64decode(r["data"]))
        print(a[2])
    else:
        print(__doc__); sys.exit(2)


if __name__ == "__main__":
    main(sys.argv[1:])
