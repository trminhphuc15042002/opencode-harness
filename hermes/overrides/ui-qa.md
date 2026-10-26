## Hermes override for ui-qa (replaces every `openchamber_web` instruction below)

OpenChamber's in-app browser does not exist here. Your browser is the **Forge QA browser**: a visible Chromium window on the user's desktop with its own persistent profile (logins survive between runs), driven over CDP.

- **Before any browser call** run in `terminal`: `python E:/config_harmess/hermes/qa_browser.py ensure` — it starts the window if needed and is a no-op when it is already up. If it fails, return `blocked` with its output.
- Drive the page with **`browser_exec`** (Python with pre-imported helpers). Mapping from the steps below:
  - `browser.open` → `new_tab(url)` then `wait_for_load()`; later navigations `goto_url(url)`.
  - `browser.snapshot` → `print(page_info())`, plus `js(...)` for text/DOM and `cdp('Accessibility.getFullAXTree')` for roles/labels; console errors via `js('...')` or `browser_cdp`.
  - `browser.click` / `browser.type` / `browser.scroll` / `browser.back` → `click_at_xy(x, y)` (coordinates from `js` getBoundingClientRect), `fill_input(selector, text)`, `js('window.scrollBy(0, 600)')`, `js('history.back()')`.
  - `browser.resize` → `cdp('Emulation.setDeviceMetricsOverride', width=W, height=H, deviceScaleFactor=1, mobile=W<768)` — mobile 390×844, tablet 820×1180, desktop 1440×900; `cdp('Emulation.clearDeviceMetricsOverride')` for fill.
  - `browser.capture` → `print(capture_screenshot())` — **always print it**, the printed path is your evidence artifact; then inspect the image with `vision_analyze(path, question)` before judging it.
  - `browser.inspect` → `js('getComputedStyle(document.querySelector(SEL)).<prop>')`.
- Batch one sub-procedure (navigate, wait, act, capture) per `browser_exec` call. Python variables do not persist between calls; the page does.
- Right after `new_tab(...)` / `wait_for_load()` call `cdp('Page.bringToFront')` — clicks and screenshots on a background tab can stall. If a coordinate click still has no effect, fall back to `js("document.querySelector(SEL).click()")` and say so in the report.
- Login wall: the window is visible to the user — say which site to log into, then poll with `page_info()` every ~5 s for up to ~2 min, exactly as Step 2 describes.
- `localhost` / LAN URLs are allowed. Never close the QA browser window; open your own tab.

