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

Every command targets one tab id, never the OpenChamber chat, so text can only
land in the page. `fill` refuses to type if the selector does not exist.
"""
import asyncio, base64, json, sys, urllib.parse, urllib.request
import websockets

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
    elif cmd == "shot":
        asyncio.run(cdp(a[1], "Page.bringToFront"))
        if len(a) > 3:
            w, h = a[3].lower().split("x")
            asyncio.run(cdp(a[1], "Emulation.setDeviceMetricsOverride", width=int(w), height=int(h), deviceScaleFactor=1, mobile=int(w) < 768))
        r = asyncio.run(cdp(a[1], "Page.captureScreenshot", format="png"))
        open(a[2], "wb").write(base64.b64decode(r["data"]))
        print(a[2])
    else:
        print(__doc__); sys.exit(2)


if __name__ == "__main__":
    main(sys.argv[1:])
