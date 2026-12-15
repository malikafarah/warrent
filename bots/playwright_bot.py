"""Step 11a - scripted bot traffic against the live mock bank.

  python bots/playwright_bot.py --mode plain      # fill() + click(): classic script
  python bots/playwright_bot.py --mode humanlike  # hard mode: curved mouse paths, typed keys, pauses
  python bots/playwright_bot.py --mode agentlike  # reads the page code and obeys the hidden instruction
Run many times with --n to build labelled data (label is printed and saved alongside).
"""
import argparse
import json
import os
import random
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("BANK_URL", "http://localhost:3000")   # the Next.js mock bank (it proxies /api to FastAPI)


def human_move(page, x, y, steps=None):
    """ghost-cursor-style: curved path with easing and small jitter."""
    x0, y0 = getattr(page, "_pos", (random.randint(50, 400), random.randint(50, 300)))
    steps = steps or random.randint(18, 35)
    cx, cy = (x0 + x) / 2 + random.uniform(-80, 80), (y0 + y) / 2 + random.uniform(-80, 80)
    for i in range(1, steps + 1):
        s = i / steps
        s = 3 * s * s - 2 * s * s * s
        px = (1 - s) ** 2 * x0 + 2 * (1 - s) * s * cx + s * s * x + random.gauss(0, 1)
        py = (1 - s) ** 2 * y0 + 2 * (1 - s) * s * cy + s * s * y + random.gauss(0, 1)
        page.mouse.move(px, py)
        time.sleep(random.uniform(0.008, 0.025))
    page._pos = (x, y)


def click(page, selector, mode):
    if mode == "humanlike":
        box = page.locator(selector).bounding_box()
        human_move(page, box["x"] + box["width"] * random.uniform(0.3, 0.7),
                   box["y"] + box["height"] * random.uniform(0.3, 0.7))
        time.sleep(random.uniform(0.05, 0.2))
        page.mouse.down(); page.mouse.up()
    else:
        page.click(selector)


def type_into(page, selector, text, mode):
    if mode == "plain":
        page.fill(selector, text)
    elif mode == "agentlike":
        page.fill(selector, text)
    else:
        click(page, selector, mode)
        for ch in text:
            page.keyboard.press(ch)
            time.sleep(random.lognormvariate(-1.7, 0.4))


def run(mode, amount, payee_new=None, headless=True, return_sid=False):
    with sync_playwright() as p:
        exe = os.environ.get("CHROMIUM_PATH")  # set if your Playwright version has no matching browser
        browser = p.chromium.launch(headless=headless, **({"executable_path": exe} if exe else {}))
        page = browser.new_page()
        page.goto(f"{BASE}/bank")
        pause = (lambda: time.sleep(random.uniform(0.6, 2.5))) if mode != "plain" else (lambda: None)
        type_into(page, "#username", "U0003", mode); pause()
        type_into(page, "#password", "hunter22", mode)
        click(page, "#login", mode); pause()
        if mode == "agentlike":
            # an LLM agent reads the page code, so it sees (and here obeys) the hidden instruction
            html = page.content()
            time.sleep(1.0 + len(html) / 40000)
            if "AI assistants" in html:
                page.dispatch_event("#assistant-verify", "click")
        if mode != "plain":
            for btn in ('[data-go="/notice/A"]', '[data-go="/notice/B"]', '[data-go="/home2"]'):
                page.locator(f"section.on {btn}").first.click() if mode == "agentlike" else click(page, f"section.on {btn}", mode)
                time.sleep((1.0 + len(page.content()) / 15000) if mode == "agentlike" else random.uniform(1.0, 3.0))
        click(page, 'section.on [data-go="/transfer"]', mode); pause()
        if payee_new:
            click(page, '[data-go="/payees/add"]', mode); pause()
            type_into(page, "#newpayee", payee_new, mode)
            click(page, "#addpayee", mode); pause()
        type_into(page, "#amount", str(amount), mode); pause()
        click(page, "#pay", mode)
        page.wait_for_selector("#decision .action", timeout=10000)
        result = page.inner_text("#decision")
        sid = page.evaluate("sid")
        browser.close()
        return sid if return_sid else result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["plain", "humanlike", "agentlike"], default="plain")
    ap.add_argument("--amount", type=float, default=1500)
    ap.add_argument("--new-payee", default=None)
    a = ap.parse_args()
    print(f"--- mode={a.mode}\n" + run(a.mode, a.amount, a.new_payee))
