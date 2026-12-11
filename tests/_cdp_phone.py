"""검증 공통: Chrome DevTools 프로토콜로 휴대폰 화면을 흉내 내 페이지를 열고 측정·스크린샷한다 (T-30).

데스크톱 Chrome은 창 폭을 390px로 줘도 약 500px 아래로는 배치하지 않아 휴대폰 폭 확인이 안 된다.
그래서 Emulation.setDeviceMetricsOverride(mobile=True)로 실제 휴대폰 뷰포트(390×844)를 만든다.
"""
from __future__ import annotations

import asyncio
import base64
import json
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets

CHROME_CANDIDATES = [
    shutil.which("chrome"),
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]
PORT = 9333


def find_browser() -> str:
    browser = next((p for p in CHROME_CANDIDATES if p and Path(p).exists()), None)
    assert browser, "Chrome/Edge 실행 파일을 찾을 수 없습니다."
    return browser


class Page:
    def __init__(self, ws):
        self.ws, self.n = ws, 0

    async def send(self, method: str, **params):
        self.n += 1
        my_id = self.n
        await self.ws.send(json.dumps({"id": my_id, "method": method, "params": params}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == my_id:
                if "error" in msg:
                    raise RuntimeError(msg["error"])
                return msg.get("result", {})

    async def eval(self, expr: str):
        res = await self.send("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        return res.get("result", {}).get("value")

    async def wait_for(self, expr: str, timeout: float = 60.0) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            if await self.eval(expr):
                return True
            await asyncio.sleep(0.5)
        return False

    async def screenshot(self, path: Path, full: bool = False) -> None:
        params = {"format": "png"}
        if full:
            params["captureBeyondViewport"] = True
            h = await self.eval("document.querySelector('[data-testid=\"stMain\"]')?.scrollHeight || document.body.scrollHeight")
            w = await self.eval("window.innerWidth")
            params["clip"] = {"x": 0, "y": 0, "width": w, "height": h, "scale": 1}
        data = (await self.send("Page.captureScreenshot", **params))["data"]
        path.write_bytes(base64.b64decode(data))


async def _run(url: str, ua: str, width: int, height: int, mobile: bool, steps):
    browser = find_browser()
    with tempfile.TemporaryDirectory() as profile:
        proc = subprocess.Popen(
            [browser, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={profile}",
             f"--remote-debugging-port={PORT}", "--hide-scrollbars", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            ws_url = None
            for _ in range(60):
                try:
                    targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
                    ws_url = next(t["webSocketDebuggerUrl"] for t in targets if t["type"] == "page")
                    break
                except Exception:  # noqa: BLE001 — 브라우저 기동 대기
                    time.sleep(0.5)
            assert ws_url, "Chrome DevTools 연결 실패"
            async with websockets.connect(ws_url, max_size=50_000_000) as ws:
                page = Page(ws)
                await page.send("Emulation.setDeviceMetricsOverride", width=width, height=height,
                                deviceScaleFactor=1, mobile=mobile)
                await page.send("Emulation.setUserAgentOverride", userAgent=ua)
                await page.send("Page.enable")
                await page.send("Page.navigate", url=url)
                return await steps(page)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()


def run_phone(url: str, ua: str, steps, width: int = 390, height: int = 844, mobile: bool = True):
    """휴대폰(또는 PC) 뷰포트로 url을 열고 async steps(page)를 실행해 그 결과를 돌려준다."""
    return asyncio.run(_run(url, ua, width, height, mobile, steps))


OVERFLOW_JS = "document.documentElement.scrollWidth - window.innerWidth"
