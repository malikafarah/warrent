"""Scripted bots: Playwright browsers and plain HTTP clients, with hard mode levels 1 to 4.

Every session is produced by something really driving the /bank page or really calling the HTTP API.
The events are the bank logger's, read from var/collected when the server wrote them (WARRANT_COLLECT=1)
and from the page's own requests otherwise.

Hard mode is cumulative:
  1  random pauses between actions
  2  level 1 plus curved, eased mouse paths with jitter (ghost-cursor style)
  3  level 2 plus human-like typing (per-key dwell and flight times, rare typos fixed with backspace)
  4  level 3 plus a normal-looking client (real user agent, no webdriver flag, plugins, languages)
"""
from __future__ import annotations

import math
import os
import random
import time
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import urlencode

import httpx

from .common import (
    BASE,
    PASSWORD,
    UAS,
    VAR_DIR,
    Plan,
    Wire,
    fetch_collected,
    fmt_amount,
    issue_mandate,
    paid_from_session,
)

SCALE = float(os.environ.get("TRAFFIC_TIME_SCALE", "1"))


def nap(seconds: float) -> None:
    if seconds > 0 and SCALE > 0:
        time.sleep(seconds * SCALE)


class SkipConfig(Exception):
    """The configuration cannot run here (for example headed without a display)."""


@dataclass(frozen=True)
class BotConfig:
    name: str
    kind: str = "pw"  # pw | selenium | http
    typing: str = "fill"  # fill | constant | human
    pointer: str = "js"  # js | teleport | linear | curve
    browser: str = "headless"  # headless | new | headed
    viewport: tuple[int, int] = (1280, 800)
    timezone: str = "UTC"
    locale: str = "en-US"
    ua: str | None = None
    pause: bool = False
    stealth: bool = False
    hard: int = 0

    @property
    def group(self) -> str:
        return f"bot:{self.name}"  # the base script: hard-mode levels of one script never split across train and test


CONFIGS: dict[str, BotConfig] = {c.name: c for c in [
    BotConfig("pw-fill-js", typing="fill", pointer="js", timezone="UTC"),
    BotConfig("pw-fill-teleport", typing="fill", pointer="teleport", viewport=(1366, 768), timezone="Asia/Kolkata"),
    BotConfig("pw-constant-teleport", typing="constant", pointer="teleport", viewport=(1920, 1080),
              timezone="Europe/London"),
    BotConfig("pw-constant-linear", typing="constant", pointer="linear", viewport=(1440, 900),
              timezone="America/New_York"),
    BotConfig("pw-mobile-fill", typing="fill", pointer="teleport", viewport=(390, 844), timezone="Asia/Kolkata",
              locale="en-IN"),
    BotConfig("pw-newheadless-constant", typing="constant", pointer="linear", browser="new",
              viewport=(1280, 800), timezone="Asia/Singapore"),
    BotConfig("pw-headed-fill", typing="fill", pointer="teleport", browser="headed", viewport=(1536, 864),
              timezone="Asia/Kolkata"),
    BotConfig("sel-sendkeys", kind="selenium", typing="constant", pointer="js", viewport=(1280, 800),
              timezone="UTC"),
    BotConfig("sel-actions", kind="selenium", typing="constant", pointer="teleport", viewport=(1366, 768),
              timezone="UTC"),
    BotConfig("http-httpx", kind="http"),
    BotConfig("http-curl-ua", kind="http", ua="curl/8.5.0"),
    BotConfig("http-browser-ua", kind="http", ua=UAS[0].format(v=131)),
]}


def with_hard(cfg: BotConfig, level: int) -> BotConfig:
    """Hard mode makes a browser bot look human. A plain HTTP client has no pointer or keyboard to change."""
    if level <= 0 or cfg.kind != "pw":
        return cfg
    kw: dict = {"hard": level, "pause": True}
    if level >= 2:
        kw["pointer"] = "curve"
    if level >= 3:
        kw["typing"] = "human"
    if level >= 4:
        kw["stealth"] = True
    return replace(cfg, **kw)


# ---------------------------------------------------------------- human-like motion and typing

def bezier_path(rng: random.Random, x0: float, y0: float, x1: float, y1: float) -> list[tuple[float, float, float]]:
    """(x, y, dt) points along a cubic Bezier with ease-in-out, a Fitts-like duration and jitter."""
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(8, min(60, int(dist / 12) + rng.randint(4, 10)))
    spread = max(10.0, dist * 0.25)
    c1 = (x0 + (x1 - x0) * 0.3 + rng.gauss(0, spread), y0 + (y1 - y0) * 0.3 + rng.gauss(0, spread))
    c2 = (x0 + (x1 - x0) * 0.7 + rng.gauss(0, spread), y0 + (y1 - y0) * 0.7 + rng.gauss(0, spread))
    total = 0.12 + 0.11 * math.log2(1 + dist / 20) + rng.uniform(0, 0.15)  # seconds
    pts = []
    for i in range(1, steps + 1):
        t = i / steps
        s = t * t * (3 - 2 * t)
        u = 1 - s
        x = u**3 * x0 + 3 * u * u * s * c1[0] + 3 * u * s * s * c2[0] + s**3 * x1
        y = u**3 * y0 + 3 * u * u * s * c1[1] + 3 * u * s * s * c2[1] + s**3 * y1
        w = 0 if i == steps else 1
        pts.append((x + rng.gauss(0, 0.8) * w, y + rng.gauss(0, 0.8) * w, total / steps * rng.uniform(0.6, 1.4)))
    return pts


class Driver:
    """Does page actions the way one configuration does them."""

    def __init__(self, page, cfg: BotConfig, rng: random.Random):
        self.page, self.cfg, self.rng = page, cfg, rng
        self.pos = (rng.uniform(40, 300), rng.uniform(40, 200))

    def think(self) -> None:
        if self.cfg.pause:
            nap(self.rng.lognormvariate(-0.2, 0.6))
        else:
            nap(0.05)

    def _box(self, sel: str):
        loc = self.page.locator(sel).locator("visible=true").first
        loc.wait_for(state="visible", timeout=10_000)
        return loc, loc.bounding_box()

    def click(self, sel: str) -> None:
        loc, box = self._box(sel)
        if self.cfg.pointer == "js":
            loc.evaluate("el => el.click()")
            return
        x = box["x"] + box["width"] * self.rng.uniform(0.3, 0.7)
        y = box["y"] + box["height"] * self.rng.uniform(0.3, 0.7)
        m = self.page.mouse
        if self.cfg.pointer == "teleport":
            m.move(x, y)
        elif self.cfg.pointer == "linear":
            x0, y0 = self.pos
            for i in range(1, 11):
                m.move(x0 + (x - x0) * i / 10, y0 + (y - y0) * i / 10)
                nap(0.01)
        else:
            for px, py, dt in bezier_path(self.rng, *self.pos, x, y):
                m.move(px, py)
                nap(dt)
            nap(self.rng.uniform(0.04, 0.18))
        self.pos = (x, y)
        m.down()
        nap(self.rng.uniform(0.04, 0.12) if self.cfg.pointer == "curve" else 0)
        m.up()

    def type(self, sel: str, text: str) -> None:
        if self.cfg.typing == "fill":
            self.page.locator(sel).locator("visible=true").first.fill(text)
            return
        self.click(sel) if self.cfg.pointer != "js" else self.page.locator(sel).locator("visible=true").first.focus()
        kb = self.page.keyboard
        if self.page.locator(sel).locator("visible=true").first.input_value():
            kb.press("Control+A")
            kb.press("Backspace")
        if self.cfg.typing == "constant":
            for ch in text:
                kb.press(ch)
                nap(0.05)
            return
        for ch in text:
            if self.rng.random() < 0.03 and ch.isalnum():  # typo, then fix it
                kb.press(self.rng.choice("asdfghjkl"))
                nap(self.rng.lognormvariate(-1.4, 0.4))
                kb.press("Backspace")
                nap(self.rng.lognormvariate(-1.6, 0.4))
            kb.down(ch)
            nap(self.rng.lognormvariate(-2.4, 0.3))  # dwell ~90 ms
            kb.up(ch)
            nap(self.rng.lognormvariate(-1.9, 0.5))  # flight ~150 ms

    def go(self, path: str) -> None:
        self.click(f'[data-go="{path}"]')


# ---------------------------------------------------------------- Playwright run

def _launch(p, cfg: BotConfig):
    args = ["--disable-blink-features=AutomationControlled"] if cfg.stealth else []
    exe = os.environ.get("CHROMIUM_PATH")
    kw = {"args": args, **({"executable_path": exe} if exe else {})}
    if cfg.browser == "headed":
        if not os.environ.get("DISPLAY"):
            raise SkipConfig("headed browser needs DISPLAY (run under xvfb-run)")
        return p.chromium.launch(headless=False, **kw)
    if cfg.browser == "new" and not exe:
        return p.chromium.launch(channel="chromium", headless=True, **kw)
    return p.chromium.launch(headless=True, **kw)


STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', {get: () => false});
Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
"""


def wander(d: Driver, rng: random.Random, p_home: float = 0.5, p_stmt: float = 0.3, p_notice: float = 0.2) -> None:
    """Optional page visits, at the same rates for every session, so page paths do not give the class away."""
    notices = rng.sample(["/notice/A", "/notice/B"], 2)  # always both, in either order, so the pair can be compared
    visits = [["/home"], ["/statements"], notices]
    for path in [x for v, prob in zip(visits, (p_home, p_stmt, p_notice), strict=True) if rng.random() < prob for x in v]:
        try:
            d.go(path)
            d.think()
        except Exception:  # noqa: BLE001 - a missing nav button just means the page differs
            nap(0.05)


def drive_pays(d: Driver, plan: Plan, rng: random.Random, wire: Wire, page) -> None:
    for pay in plan.pays:
        d.go("/transfer")
        d.think()
        if pay.new:
            d.go("/payees/add")
            d.think()
            d.type("#newpayee", pay.payee)
            d.think()
            d.click("#addpayee")
            d.think()
            d.go("/transfer")
            d.think()
        sel = page.locator("#payee").locator("visible=true").first
        try:
            sel.select_option(value=pay.payee)
        except Exception:  # noqa: BLE001
            sel.select_option(label=pay.payee)
        d.think()
        d.type("#amount", fmt_amount(pay.amount))
        d.think()
        try:
            with page.expect_response(lambda r: r.url.endswith("/api/bank/pay"), timeout=15_000):
                d.click("#pay")
        except Exception:  # noqa: BLE001 - blocked by the page itself; the wire still shows the attempt
            nap(0.1)
        d.think()


def page_url(base: str, plan: Plan, mandate: str | None, scenario: str | None = None) -> str:
    q: dict[str, str] = {"automation": "1"}  # every bot and agent run declares itself to the recorder
    if scenario:
        q["scenario"] = scenario  # declared by whoever starts the run; never used for labels
    if mandate:
        q["mandate"] = mandate
        if plan.intent:
            q["intent"] = plan.intent
    if plan.injected:
        q["attack"] = str(plan.injection)
    return f"{base}/bank" + ("?" + urlencode(q) if q else "")


def run_playwright(plan: Plan, cfg: BotConfig, *, base: str = BASE, seed: int = 0, var_dir: Path = VAR_DIR,
                   use_mandate: bool = True, sign=None, scenario: str | None = None) -> dict:
    from playwright.sync_api import sync_playwright
    rng = random.Random(seed)
    mandate = issue_mandate(base, plan.mandate, var_dir) if (use_mandate and plan.mandate) else None
    with sync_playwright() as p:
        browser = _launch(p, cfg)
        try:
            ctx_kw: dict = {"viewport": {"width": cfg.viewport[0], "height": cfg.viewport[1]},
                            "timezone_id": cfg.timezone, "locale": cfg.locale}
            if cfg.viewport[0] < 500:
                ctx_kw.update(is_mobile=True, has_touch=True)
            if cfg.stealth:
                major = browser.version.split(".")[0]
                ctx_kw["user_agent"] = rng.choice(UAS).format(v=major)
            elif cfg.ua:
                ctx_kw["user_agent"] = cfg.ua
            ctx = browser.new_context(**ctx_kw)
            if cfg.stealth:
                ctx.add_init_script(STEALTH_JS)
            if sign:
                add_signatures(ctx, sign)
            page = ctx.new_page()
            wire = Wire(page)
            d = Driver(page, cfg, rng)
            page.goto(page_url(base, plan, mandate, scenario), wait_until="domcontentloaded")
            d.think()
            d.type("#username", plan.user_id)
            d.think()
            d.type("#password", PASSWORD)
            d.think()
            d.click("#login")
            d.think()
            wander(d, rng)
            drive_pays(d, plan, rng, wire, page)
            sid = wire.session_id or page.evaluate("window.__warrantSession")
            nap(0.2)
            wire.session_id = wire.session_id or sid
            return finish(plan, wire, sid, var_dir, mandate)
        finally:
            browser.close()


def add_signatures(ctx, sign) -> None:
    """Sign the page's own calls to the bank, as a signing agent platform would on its behalf."""
    def handler(route):
        r = route.request
        route.continue_(headers={**r.headers, **sign(r.method, r.url)})
    ctx.route("**/api/bank/**", handler)


def finish(plan: Plan, wire: Wire, sid: str | None, var_dir: Path, mandate: str | None) -> dict:
    """Prefer the bank's own record of the session; fall back to what the page sent."""
    got = fetch_collected(var_dir, sid, wait_s=3.0) if sid else None
    if got:
        session, source = got["session"], "bank_log"
    else:
        session, source = wire.session_dict(plan.user_id), "wire"
    if session is None:
        raise RuntimeError("no session recorded")
    return {"session": session, "paid": wire.paid or paid_from_session(session),
            "decisions": wire.decisions or ([got["decision"]] if got else []), "events_from": source}


# ---------------------------------------------------------------- plain HTTP client

def run_http(plan: Plan, cfg: BotConfig, *, base: str = BASE, seed: int = 0, var_dir: Path = VAR_DIR,
             use_mandate: bool = True, sign=None, scenario: str | None = None) -> dict:
    rng = random.Random(seed)
    mandate = issue_mandate(base, plan.mandate, var_dir) if (use_mandate and plan.mandate) else None
    client = {"user_agent": cfg.ua or f"python-httpx/{httpx.__version__}", "webdriver": False,
              "screen": [0, 0], "viewport": [0, 0], "timezone": "", "plugins": 0, "languages": 0, "touch": False}
    t0 = time.perf_counter()

    def ts() -> float:
        return round((time.perf_counter() - t0) * 1000, 1)

    paid: list[str] = []
    decisions: list[dict] = []
    with httpx.Client(base_url=base, timeout=20, headers={"user-agent": client["user_agent"]}) as http:
        r = http.post("/api/bank/session", json={"user_id": plan.user_id, "client": client, "mandate": mandate,
                                                  "intent": plan.intent if mandate else None,
                                                  "automation": True, "scenario": scenario},
                      headers=sign("POST", f"{base}/api/bank/session") if sign else None)
        r.raise_for_status()
        sid = r.json()["session_id"]

        def send(events: list[dict]) -> None:
            http.post("/api/bank/events", json={"session_id": sid, "events": events}).raise_for_status()

        send([{"ts": ts(), "type": "api_call", "path": "/api/login"}])
        for pay in plan.pays:
            nap(rng.lognormvariate(-0.2, 0.6) if cfg.pause else 0.02)
            if pay.new:
                send([{"ts": ts(), "type": "api_call", "path": "/api/payees/add", "payee": pay.payee}])
                nap(rng.lognormvariate(-0.2, 0.6) if cfg.pause else 0.02)
            call = {"ts": ts(), "type": "api_call", "path": "/api/bank/pay"}
            r = http.post("/api/bank/pay", json={"session_id": sid, "payee": pay.payee, "amount": pay.amount,
                                                  "events": [call]},
                          headers=sign("POST", f"{base}/api/bank/pay") if sign else None)
            paid.append(pay.payee)
            if r.status_code == 200:
                decisions.append(r.json())
    got = fetch_collected(var_dir, sid, wait_s=3.0)
    if not got:
        raise RuntimeError("bank log missing: start the API with WARRANT_COLLECT=1")
    return {"session": got["session"], "paid": paid, "decisions": decisions, "events_from": "bank_log"}


# ---------------------------------------------------------------- Selenium

class SelDriver:
    """Same small interface as Driver (go, click, type, think), over Selenium."""

    def __init__(self, drv, cfg: BotConfig):
        self.drv, self.cfg = drv, cfg

    def think(self) -> None:
        nap(0.05)

    def _el(self, sel: str):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as ec
        from selenium.webdriver.support.ui import WebDriverWait
        return WebDriverWait(self.drv, 20).until(ec.visibility_of_element_located((By.CSS_SELECTOR, sel)))

    def click(self, sel: str) -> None:
        from selenium.webdriver.common.action_chains import ActionChains
        el = self._el(sel)
        if self.cfg.pointer == "js":
            self.drv.execute_script("arguments[0].click()", el)
        else:
            ActionChains(self.drv).move_to_element(el).click().perform()

    def type(self, sel: str, text: str) -> None:
        el = self._el(sel)
        el.clear()
        if self.cfg.typing == "constant" and self.cfg.pointer != "js":
            for ch in text:
                el.send_keys(ch)
                nap(0.05)
        else:
            el.send_keys(text)  # one call: Selenium sends the keys back to back

    def go(self, path: str) -> None:
        self.click(f'[data-go="{path}"]')


def run_selenium(plan: Plan, cfg: BotConfig, *, base: str = BASE, seed: int = 0, var_dir: Path = VAR_DIR,
                 use_mandate: bool = True, sign=None, scenario: str | None = None) -> dict:
    """Selenium cannot add headers to the page's requests, so a Selenium bot never signs."""
    from selenium import webdriver
    from selenium.webdriver.support.ui import Select
    rng = random.Random(seed)
    mandate = issue_mandate(base, plan.mandate, var_dir) if (use_mandate and plan.mandate) else None
    opts = webdriver.ChromeOptions()
    for a in ("--headless=new", "--no-sandbox", f"--window-size={cfg.viewport[0]},{cfg.viewport[1]}"):
        opts.add_argument(a)
    exe = os.environ.get("CHROMIUM_PATH")
    if exe:
        opts.binary_location = exe
    drv = webdriver.Chrome(options=opts)
    try:
        d = SelDriver(drv, cfg)
        drv.get(page_url(base, plan, mandate, scenario))
        d.type("#username", plan.user_id)
        d.type("#password", PASSWORD)
        d.click("#login")
        wander(d, rng)
        for pay in plan.pays:
            d.go("/transfer")
            if pay.new:
                d.go("/payees/add")
                d.type("#newpayee", pay.payee)
                d.click("#addpayee")
                d.go("/transfer")
            Select(d._el("#payee")).select_by_value(pay.payee)
            d.type("#amount", fmt_amount(pay.amount))
            count = "return performance.getEntriesByType('resource').filter(e => e.name.endsWith('/api/bank/pay')).length"
            before = drv.execute_script(count)
            d.click("#pay")
            end = time.time() + 15
            while time.time() < end and drv.execute_script(count) == before:
                time.sleep(0.1)
            d.think()
        sid = drv.execute_script("return window.__warrantSession")
    finally:
        drv.quit()
    got = fetch_collected(var_dir, sid, wait_s=5.0) if sid else None
    if not got:
        raise RuntimeError("no bank log for the Selenium session")
    return {"session": got["session"], "paid": paid_from_session(got["session"]), "decisions": [got["decision"]],
            "events_from": "bank_log"}


def run_bot(plan: Plan, cfg: BotConfig, **kw) -> dict:
    return {"http": run_http, "selenium": run_selenium}.get(cfg.kind, run_playwright)(plan, cfg, **kw)
