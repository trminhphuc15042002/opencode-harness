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
    python cdp_qa.py shot <tab> <out.png> [WIDTHxHEIGHT]      (the size holds for that one call)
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


async def session(tab, calls):
    """Several CDP calls on one connection: a viewport override ends with the connection that set it."""
    import websockets  # here, so the comparison below can be used and tested without it
    out = []
    async with websockets.connect(f"ws://{urllib.parse.urlsplit(BASE).netloc}/devtools/page/{tab}", max_size=64 * 1024 * 1024) as ws:
        for n, (method, params) in enumerate(calls, 1):
            await ws.send(json.dumps({"id": n, "method": method, "params": params}))
            while True:
                msg = json.loads(await ws.recv())
                if msg.get("id") == n:
                    if "error" in msg:
                        raise RuntimeError(msg["error"])
                    out.append(msg["result"])
                    break
    return out


async def cdp(tab, method, **params):
    return (await session(tab, [(method, params)]))[0]


def evaluate(js):
    return "Runtime.evaluate", {"expression": js, "returnByValue": True, "awaitPromise": True}


def sized(size):
    """Calls that set the viewport and wait until the page has laid itself out in it; the last one returns its width.

    Scrollbars are hidden, because a design frame has none. `clientWidth` is the layout width: `innerWidth` grows
    when a mobile page overflows sideways, and that page must be measured, not refused.
    """
    if not size:
        return []
    w, h = map(int, size.lower().split("x"))
    return [("Emulation.setScrollbarsHidden", {"hidden": True}),
            ("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": w < 768}),
            evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => "
                     "r([document.documentElement.clientWidth, document.documentElement.scrollWidth]))))")]


def page_width(results):
    """[layout width, content width] from the last call of `sized`."""
    value = results[-1].get("result", {}).get("value")
    return value if isinstance(value, list) and len(value) == 2 else [None, None]


def wrong_size(size, results):
    """'' when the page really has the wanted width, else what it has."""
    if not size or page_width(results)[0] == int(size.lower().split("x")[0]):
        return ""
    return f"the page is {page_width(results)[0]} wide, not {size.lower().split('x')[0]} (a missing viewport meta tag?)"


def ev(tab, js):
    r = asyncio.run(cdp(tab, "Runtime.evaluate", expression=js, returnByValue=True, awaitPromise=True))
    return r.get("result", {}).get("value")


BOX = ("width", "height", "x", "y")
MEASURE_JS = """(spec => JSON.stringify({
  elements: spec.elements.map(e => {
    let found;
    try { found = [...document.querySelectorAll(e.selector)]; } catch (err) { return {error: 'bad selector'}; }
    const seen = n => n.getClientRects().length && (!n.checkVisibility || n.checkVisibility({opacityProperty: true, visibilityProperty: true}));
    const visible = found.filter(seen);
    if (visible.length !== 1) return {error: visible.length + ' visible matches', hidden: found.length - visible.length};
    const n = visible[0], box = n.getBoundingClientRect(), css = getComputedStyle(n), values = {};
    for (const p of Object.keys(e.props || {})) {
      values[p] = p === 'text' ? (n.type === 'password' ? '(password)' : n.tagName === 'SELECT' ? [...n.selectedOptions].map(o => o.label).join(', ')
          : 'value' in n && n.tagName !== 'BUTTON' && n.tagName !== 'LI' ? n.value : n.innerText)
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
    return "#00000000" if h.endswith("00") and len(h) == 8 else "#" + h  # fully transparent: the hue does not matter


NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
COLOURS = re.compile(r"transparent|#[0-9a-f]{3,8}\b|rgba?\([^)]*\)", re.I)
# The only properties where a pixel either way is rounding. A border, a font size or letter spacing is never "about right".
LAYOUT = re.compile(r"(width|height|x|y|top|right|bottom|left|inset.*|(min|max)-(width|height)|padding.*|margin.*|(row-|column-)?gap)")
FOUR = ("padding", "margin", "border-radius", "border-width", "inset")


def _canonical(prop, value):
    """Comparable form: colours as hex, zero spelled one way, four-value shorthands written out."""
    text = re.sub(r"\s+", " ", str(value).strip())
    text = COLOURS.sub(lambda m: _colour(m.group()) or m.group(), text)
    text = re.sub(r"\s*,\s*", ",", re.sub(r"[\"']", "", text)).lower()
    if prop == "letter-spacing" and text == "normal":
        text = "0px"
    if prop == "box-shadow":  # computed style puts the colour first, a design usually last
        text = ",".join(" ".join(sorted(layer.split(" "), key=lambda t: not t.startswith("#"))) for layer in text.split(","))
    if prop in FOUR and "/" not in text:
        parts = text.split(" ")
        if 1 <= len(parts) <= 4:
            parts += [parts[0]] * (2 - len(parts)) if len(parts) < 2 else []
            parts += [parts[0]] if len(parts) == 2 else []
            parts += [parts[1]] if len(parts) == 3 else []
            text = " ".join(parts)
    return text


def _same(prop, want, got, tolerance):
    if prop == "text":
        return re.sub(r"\s+", " ", str(want).strip()) == re.sub(r"\s+", " ", str(got).strip())
    want, got = _canonical(prop, want), _canonical(prop, got)
    if prop == "font-family":  # the design names one family, the page a fallback list
        return got.split(",")[0] == want.split(",")[0]
    if prop == "font-weight":
        names = {"normal": "400", "regular": "400", "medium": "500", "semibold": "600", "bold": "700"}
        return names.get(want, want) == names.get(got, got)
    if want == got:
        return True
    if COLOURS.search(want) or COLOURS.search(got):  # exact, except that a transparent colour has no hue
        return False
    strip = lambda v: NUMBER.sub("#", v.replace("px", ""))
    if strip(want) != strip(got):
        return False
    allowed = tolerance if LAYOUT.fullmatch(prop) else 0.05
    return all(abs(float(a) - float(b)) <= allowed for a, b in zip(NUMBER.findall(want), NUMBER.findall(got)))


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
    cell = lambda v: re.sub(r"([\\\\|<`])", r"\\\1", re.sub(r"[\s\x00-\x1f]+", " ", str(v))[:120])
    failed = sum(r[-1] != "pass" for r in rows)
    return "\n".join([f"Rows: {len(rows)}, failed: {failed}", "", "| Element | Property | Figma | App | Result |", "|---|---|---|---|---|",
                      *("| " + " | ".join(map(cell, r)) + " |" for r in rows)]) + "\n"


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
    size = a[3] if len(a) == 4 else ""
    results = asyncio.run(session(a[1], [("Page.bringToFront", {}), *sized(size), evaluate(MEASURE_JS % json.dumps(spec))]))
    wrong = wrong_size(size, results[:-1])
    if wrong:
        print(f"BLOCKED: {wrong}"); return 2
    raw = results[-1].get("result", {}).get("value")
    if not isinstance(raw, str):
        print("BLOCKED: the page did not answer"); return 2
    rows = compare(spec, json.loads(raw))
    if size:
        wide, content = page_width(results[:-1])
        rows.append(("page", "no sideways overflow", wide, content, "pass" if content <= wide else "FAIL"))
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
        size = a[3] if len(a) > 3 else ""
        results = asyncio.run(session(a[1], [("Page.bringToFront", {}), *sized(size), ("Page.captureScreenshot", {"format": "png"})]))
        wrong = wrong_size(size, results[:-1])
        if wrong:
            print(f"BLOCKED: {wrong}"); sys.exit(2)
        with open(a[2], "wb") as fh:
            fh.write(base64.b64decode(results[-1]["data"]))
        print(a[2])
    else:
        print(__doc__); sys.exit(2)


if __name__ == "__main__":
    main(sys.argv[1:])
