#!/usr/bin/env python3
# MIT License
# Copyright (c) 2026 Online Tech Support LLC
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

import argparse
import json
import os
import queue
import random
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("MEULER_DATA", ROOT / "data")).expanduser()

LOGIN_URL = "https://www.tiktok.com/login"
HOME_URL = "https://www.tiktok.com/"

CHAT_SELECTORS = [
    'div[contenteditable="true"]',
    'textarea[placeholder*="comment" i]',
    'textarea[placeholder*="message" i]',
    '[data-e2e="chat-input"]',
]
SEND_SELECTORS = [
    '[data-e2e="comment-post"]',
    'button:has-text("Send")',
    'button[aria-label*="Send" i]',
]
LIKE_SELECTORS = [
    '[data-e2e="like-icon"]',
    '[data-e2e="like-btn"]',
    'button[aria-label*="Like" i]',
    '.css-1if2uwl-DivLikeBtnIcon',
]


def find_browser(explicit=""):
    """Locate the Chromium executable to launch.

    Order: --browser, MEULER_BROWSER, SCRAPLING_EXECUTABLE_PATH, then (on
    Windows) a chrome-win folder unzipped next to this script. Returns None to
    let Scrapling use the Chromium it installed itself.
    """
    for value in (explicit, os.environ.get("MEULER_BROWSER"),
                  os.environ.get("SCRAPLING_EXECUTABLE_PATH")):
        if value:
            path = Path(value).expanduser()
            if path.is_dir():
                path = path / "chrome.exe"
            if not path.is_file():
                raise RuntimeError(f"browser not found: {path}")
            return path
    if os.name != "nt":
        return None
    for base in (ROOT / "chromium", ROOT / "chrome-win", ROOT / "chrome-win64",
                 DATA / "chromium"):
        for pattern in ("chrome.exe", "*/chrome.exe", "*/*/chrome.exe"):
            for hit in sorted(base.glob(pattern)):
                if hit.is_file():
                    return hit
    return None


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def human_sleep(low, high):
    time.sleep(random.uniform(low, high))


class Meuler:
    def __init__(self, user="", live_url="", headless=False, min_gap=15.0,
                 profile_dir=None, state_file=None, browser_path="", timezone=""):
        self.user = str(user or "").strip().lstrip("@")
        self.live_url = str(live_url or "").strip()
        self.headless = bool(headless)
        self.min_gap = max(0.0, float(min_gap))
        self.browser_path = str(browser_path or "").strip()
        self.timezone = str(timezone or "").strip()
        self.profile_dir = Path(profile_dir or DATA / "profile").expanduser()
        self.state_file = Path(state_file or DATA / "session.json").expanduser()

        self.q = queue.Queue()
        self.lock = threading.Lock()
        self.status = {
            "ok": True,
            "logged_in": False,
            "login_watch": False,
            "browser_open": False,
            "live_url": self.target_live_url(),
            "user": self.user,
            "last_error": "",
            "last_activity": "",
            "activity_count": 0,
            "min_gap": self.min_gap,
            "profile_dir": str(self.profile_dir),
            "state_file": str(self.state_file),
        }
        self.session = None
        self.context = None
        self.page = None
        self.last_activity_at = 0.0
        self.login_watch = False
        self.stop_event = threading.Event()
        self.thread = None
        self.failed = False

    def log(self, message):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {message}", flush=True)

    def update(self, **values):
        with self.lock:
            self.status.update(values)

    def snapshot(self):
        with self.lock:
            return dict(self.status)

    def target_live_url(self):
        if self.live_url:
            return self.live_url
        if self.user:
            return f"https://www.tiktok.com/@{self.user}/live"
        return ""

    def start(self):
        self.thread = threading.Thread(target=self._loop, name="meuler-browser", daemon=True)
        self.thread.start()

    def submit(self, kind, payload=None, timeout=120):
        if self.thread is None or not self.thread.is_alive():
            return {"ok": False, "error": "browser is not running: "
                    + (self.snapshot().get("last_error") or "unknown error")}
        box = {}
        done = threading.Event()
        self.q.put((kind, payload or {}, box, done))
        if not done.wait(timeout):
            return {"ok": False, "error": "request timed out"}
        return box.get("result", {"ok": False, "error": "no result"})

    def stop(self):
        self.stop_event.set()
        # The browser must be closed by its own thread (Playwright is not
        # thread-safe), so wait for it. This also frees the profile folder,
        # which Windows keeps locked while chrome.exe is still running.
        if self.thread is not None and self.thread is not threading.current_thread():
            self.thread.join(timeout=20)

    # ---- browser lifecycle -------------------------------------------------

    def _loop(self):
        try:
            self._open_browser()
            self._boot_page()
            while not self.stop_event.is_set():
                if self.login_watch:
                    self._poll_login()
                try:
                    kind, payload, box, done = self.q.get(timeout=0.35)
                except queue.Empty:
                    continue
                try:
                    result = self._dispatch(kind, payload)
                except Exception as exc:  # keep the server alive on page hiccups
                    self.log(f"{kind} failed: {exc}")
                    self.update(last_error=str(exc))
                    result = {"ok": False, "error": str(exc)}
                box["result"] = result
                done.set()
        except Exception as exc:
            self.failed = True
            self.log(f"browser loop stopped: {exc}")
            self.update(browser_open=False, last_error=str(exc))
        finally:
            self._close_browser()

    def _close_browser(self):
        try:
            if self.session:
                self.session.close()
        except Exception:
            pass
        self.session = self.context = self.page = None
        self.update(browser_open=False)

    def _dispatch(self, kind, payload):
        if kind == "login":
            return self._cmd_login()
        if kind == "activity":
            return self._cmd_activity(payload)
        if kind == "chat":
            return self._cmd_activity({"text": payload.get("text", ""), "likes": 0})
        if kind == "like":
            return self._cmd_activity({"text": "", "likes": payload.get("likes", payload.get("count", 1))})
        if kind == "goto":
            self._navigate(self.target_live_url())
            return {"ok": True, "url": self.page.url}
        if kind == "debug":
            counts = {}
            for selector in CHAT_SELECTORS + SEND_SELECTORS + LIKE_SELECTORS:
                try:
                    counts[selector] = self.page.locator(selector).count()
                except Exception as exc:
                    counts[selector] = f"error: {exc}"
            return {"ok": True, "url": self.page.url, "title": self.page.title(), "counts": counts}
        return {"ok": False, "error": f"unknown command {kind}"}

    def _open_browser(self):
        from scrapling.fetchers import StealthySession

        if self.session and self.context:
            try:
                if self.page and not self.page.is_closed():
                    return
                self.page = self.context.pages[0] if self.context.pages else self.context.new_page()
                return
            except Exception:
                self.session = None
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        exe = find_browser(self.browser_path)
        if exe:
            os.environ["SCRAPLING_EXECUTABLE_PATH"] = str(exe)
            self.log(f"using Chromium at {exe}")
        self.session = StealthySession(
            headless=self.headless,
            user_data_dir=str(self.profile_dir),
            locale="en-US",
            timezone_id=self.timezone or None,  # None = this PC's own time zone
            timeout=45000,
            hide_canvas=True,
            allow_webgl=True,
            block_ads=False,
        )
        self.session.start()
        self.context = self.session.context
        if self.state_file.exists():
            try:
                self.context.set_storage_state(str(self.state_file))
            except Exception as exc:
                self.log(f"could not load saved state: {exc}")
        self.page = self.context.pages[0] if self.context.pages else self.context.new_page()
        self.update(browser_open=True)
        self.log("Chromium launched")

    def _boot_page(self):
        self._logged_in()  # refresh status
        if self.snapshot()["logged_in"]:
            self.log("saved TikTok login found")
            if self.target_live_url():
                try:
                    self._navigate(self.target_live_url())
                except Exception as exc:
                    self.log(f"could not open live page yet: {exc}")
            return
        self.log("no TikTok login yet; opening login page")
        self._cmd_login()

    def _cmd_login(self):
        self.login_watch = True
        self.update(login_watch=True, last_error="")
        self._navigate(LOGIN_URL)
        self.log("sign in in the Chromium window; the session will save automatically")
        return {"ok": True, "action": "login page opened", "url": self.page.url}

    def _logged_in(self):
        try:
            cookies = self.context.cookies()
        except Exception:
            return False
        found = any(
            c.get("name") in ("sessionid", "sessionid_ss") and c.get("value")
            for c in cookies
        )
        self.update(logged_in=found)
        return found

    def _poll_login(self):
        if self._logged_in():
            self.login_watch = False
            self._save_state()
            self.update(login_watch=False, last_error="")
            self.log("TikTok login saved")
            if self.target_live_url():
                try:
                    self._navigate(self.target_live_url())
                except Exception as exc:
                    self.log(f"could not open live page after login: {exc}")

    def _save_state(self):
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.context.storage_state(path=str(self.state_file))
        try:
            os.chmod(self.state_file, 0o600)
        except OSError:
            pass
        self.update(logged_in=True, state_file=str(self.state_file))

    def _navigate(self, url):
        if not url:
            raise RuntimeError("no live URL or TikTok username configured")
        self.log(f"opening {url}")
        self.page.goto(url, wait_until="domcontentloaded", timeout=45000)
        human_sleep(1.5, 2.8)

    # ---- human-like actions -----------------------------------------------

    def _first_visible(self, selectors, timeout=10.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            for selector in selectors:
                try:
                    loc = self.page.locator(selector).first
                    if loc.count() and loc.is_visible():
                        return loc
                except Exception:
                    continue
            self.page.wait_for_timeout(200)
        return None

    def _human_click(self, locator):
        try:
            locator.scroll_into_view_if_needed(timeout=3000)
        except Exception:
            pass
        try:
            box = locator.bounding_box()
        except Exception:
            box = None
        if box and box.get("width", 0) > 0 and box.get("height", 0) > 0:
            x = box["x"] + box["width"] * random.uniform(0.28, 0.72)
            y = box["y"] + box["height"] * random.uniform(0.28, 0.72)
            self.page.mouse.move(x, y, steps=random.randint(8, 20))
            human_sleep(0.06, 0.2)
            self.page.mouse.click(x, y)
        else:
            locator.click(timeout=5000)

    def _ensure_live(self):
        target = self.target_live_url()
        if not target:
            raise RuntimeError("no --user or --live-url configured")
        if "/live" not in (self.page.url or ""):
            self._navigate(target)

    def _do_likes(self, count):
        done = 0
        for _ in range(count):
            like = self._first_visible(LIKE_SELECTORS, 8.0)
            if like is None:
                raise RuntimeError("like button not found on the live page")
            self._human_click(like)
            done += 1
            human_sleep(0.28, 0.95)
        return done

    def _do_chat(self, text):
        box = self._first_visible(CHAT_SELECTORS, 10.0)
        if box is None:
            raise RuntimeError("chat box not found on the live page")
        self._human_click(box)
        human_sleep(0.18, 0.42)
        try:
            self.page.keyboard.press("Control+A")
            self.page.keyboard.press("Backspace")
        except Exception:
            pass
        # Vary the typing rhythm a little so it does not look machine-timed.
        remaining = text
        while remaining:
            chunk = remaining[:random.randint(1, 4)]
            self.page.keyboard.type(chunk, delay=random.randint(65, 190))
            remaining = remaining[len(chunk):]
            human_sleep(0.03, 0.14)
        human_sleep(0.18, 0.48)
        self.page.keyboard.press("Enter")
        human_sleep(0.35, 0.7)
        # If Enter did not send, press the visible send button.
        try:
            leftover = box.inner_text().strip()
        except Exception:
            leftover = ""
        if leftover:
            send = self._first_visible(SEND_SELECTORS, 1.5)
            if send is not None:
                self._human_click(send)
                human_sleep(0.35, 0.7)
        return text

    def _cmd_activity(self, payload):
        text = str(payload.get("text") or "").strip()
        try:
            likes = max(0, min(10, int(payload.get("likes", payload.get("count", 0)) or 0)))
        except (TypeError, ValueError):
            likes = 0
        if not text and likes == 0:
            return {"ok": False, "error": "send text and/or likes"}
        if not self._logged_in():
            self.login_watch = True
            self.update(login_watch=True)
            try:
                self._navigate(LOGIN_URL)
            except Exception:
                pass
            return {"ok": False, "error": "not logged in; sign in in the Chromium window"}

        self._ensure_live()
        waited = 0.0
        gap = self.min_gap - (time.time() - self.last_activity_at)
        if gap > 0:
            waited = gap + random.uniform(0.0, min(2.0, gap * 0.25))
            time.sleep(waited)

        steps = []
        if likes:
            steps.append("likes")
        if text:
            steps.append("chat")
        random.shuffle(steps)

        likes_done = 0
        chat_done = ""
        for step in steps:
            if step == "likes":
                likes_done = self._do_likes(likes)
                human_sleep(0.5, 1.4)
            else:
                chat_done = self._do_chat(text)
                human_sleep(0.5, 1.3)

        self.last_activity_at = time.time()
        self.update(
            last_activity=now_iso(),
            activity_count=self.snapshot()["activity_count"] + 1,
            last_error="",
        )
        return {"ok": True, "text": chat_done, "likes": likes_done, "waited": round(waited, 2)}


class Handler(BaseHTTPRequestHandler):
    server_version = "MeulerStream/1.0"

    def log_message(self, fmt, *args):
        self.server.meuler.log(f"{self.address_string()} {fmt % args}")

    def _json(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0:
            return {}
        raw = self.rfile.read(min(length, 32768))
        try:
            body = json.loads(raw.decode())
            return body if isinstance(body, dict) else {}
        except Exception:
            return {}

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/status", "/health"):
            self._json(200, self.server.meuler.snapshot())
        else:
            self._json(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        body = self._read_json()
        meuler = self.server.meuler
        if path == "/login":
            result = meuler.submit("login", timeout=45)
        elif path == "/activity":
            result = meuler.submit("activity", body, timeout=150)
        elif path == "/chat":
            result = meuler.submit("chat", body, timeout=120)
        elif path == "/like":
            result = meuler.submit("like", body, timeout=120)
        elif path == "/debug":
            result = meuler.submit("debug", timeout=30)
        else:
            self._json(404, {"ok": False, "error": "not found"})
            return
        self._json(200 if result.get("ok") else 409, result)


def build_parser():
    p = argparse.ArgumentParser(description="Meuler Stream Server")
    p.add_argument("action", nargs="?", choices=("serve", "login"), default="serve",
                   help="serve the HTTP API (default) or sign in once")
    p.add_argument("--user", default=os.environ.get("MEULER_TIKTOK_USER", ""),
                   help="TikTok handle whose LIVE room to act in")
    p.add_argument("--live-url", default=os.environ.get("MEULER_LIVE_URL", ""),
                   help="explicit TikTok LIVE URL (overrides --user)")
    p.add_argument("--port", type=int, default=int(os.environ.get("MEULER_PORT", "4195")))
    p.add_argument("--min-gap", type=float, default=float(os.environ.get("MEULER_MIN_GAP", "15")),
                   help="minimum seconds between activity requests")
    p.add_argument("--headless", action="store_true", help="hide Chromium (login needs a visible window)")
    p.add_argument("--profile-dir", default=str(DATA / "profile"))
    p.add_argument("--state-file", default=str(DATA / "session.json"))
    p.add_argument("--browser", default=os.environ.get("MEULER_BROWSER", ""),
                   help="path to chrome.exe (default: chromium folder next to meuler.py)")
    p.add_argument("--timezone", default=os.environ.get("MEULER_TIMEZONE", ""),
                   help="IANA time zone for the browser, e.g. America/Phoenix (default: this PC's)")
    p.add_argument("--timeout", type=float, default=300.0, help="login wait timeout in seconds")
    return p


def make_meuler(args):
    return Meuler(
        user=args.user,
        live_url=args.live_url,
        headless=args.headless,
        min_gap=args.min_gap,
        profile_dir=args.profile_dir,
        state_file=args.state_file,
        browser_path=args.browser,
        timezone=args.timezone,
    )


def run_login(args):
    m = make_meuler(args)
    m.start()
    m.submit("login", timeout=45)
    print("Sign in to TikTok in the Chromium window. Waiting for the session...", flush=True)
    deadline = time.time() + max(10.0, args.timeout)
    while time.time() < deadline and not m.stop_event.is_set():
        if not m.thread.is_alive():
            m.log("Chromium could not be started: " + (m.snapshot().get("last_error") or "unknown error"))
            return 1
        if m.snapshot()["logged_in"]:
            time.sleep(0.5)
            m.log(f"login saved to {m.state_file}")
            m.stop()
            return 0
        time.sleep(0.4)
    m.log("timed out waiting for login")
    m.stop()
    return 1


def run_serve(args):
    m = make_meuler(args)
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as exc:
        print(f"Could not use port {args.port}: {exc}\n"
              "Meuler is probably already running. Close the other window, "
              "or pick another port with --port.", flush=True)
        return 1
    httpd.meuler = m
    m.start()

    def watch_browser():
        m.thread.join()
        if not m.stop_event.is_set():
            httpd.shutdown()

    threading.Thread(target=watch_browser, daemon=True).start()
    m.log(f"Meuler Stream Server on http://127.0.0.1:{args.port} (live: {m.target_live_url() or 'not set'})")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        m.stop()
    if m.failed:
        print("Chromium could not be started: " + (m.snapshot().get("last_error") or "unknown error")
              + "\nClose any leftover Chromium windows and run setup.bat again if this keeps happening.",
              flush=True)
        return 1
    return 0


def main():
    parser = build_parser()
    args = parser.parse_args()
    if args.action == "login":
        raise SystemExit(run_login(args))
    raise SystemExit(run_serve(args))


if __name__ == "__main__":
    main()
