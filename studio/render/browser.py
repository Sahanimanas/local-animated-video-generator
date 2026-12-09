"""Record an AI scene page (studio/scenes/CONTRACT.md) frame by frame in headless Edge or Chrome.

The browser is driven over the DevTools protocol through a small standard-library WebSocket client (no new
dependencies). For each frame: `__seek(t)` (awaited), read `window.__errors`, `Page.captureScreenshot`; the
JPEG/PNG frames go to FFmpeg as an image pipe from a separate thread, so capturing and encoding overlap.

    segment_html(plan, start, end, out, encoder)   one frame range -> a video-only segment (a child process)
    still_html(plan, t, out_png)                   one picture (Claude looks at these to check its scenes)
    stills(plan, times, out_dir)                   several pictures in one browser session

Long videos can have one page per chapter (plan["pages"], CONTRACT.md): the same kit and TIMING, each page
drawing its own chapter; page_for(plan, t) picks the page and the recorder switches pages in the same tab.

The browser is always ended with its whole process tree (taskkill /T), so no msedge.exe is left behind.
"""
from __future__ import annotations

import base64
import json
import os
import queue
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]

READY_TIMEOUT = 60.0   # page load + fonts + scene.js building everything
SEEK_TIMEOUT = 20.0    # one __seek(t); a kit seek should take a few ms


class PageError(RuntimeError):
    """The scene page reported errors (window.__errors) or broke the contract."""


def find_browser(override: str | None = None) -> str:
    for cand in ([override] if override else []) + BROWSERS:
        if cand and Path(cand).exists():
            return cand
    for name in ("msedge", "chrome", "google-chrome", "chromium"):
        found = shutil.which(name)
        if found:
            return found
    raise RuntimeError("No Edge or Chrome found to record the scene page.")


# ---------------------------------------------------------------------- a minimal WebSocket client (RFC 6455)
def encode_frame(payload: bytes, opcode: int = 0x1, mask: bytes | None = None, fin: bool = True) -> bytes:
    """A client frame: always masked (clients must mask)."""
    mask = mask if mask is not None else os.urandom(4)
    head = bytearray([(0x80 if fin else 0) | opcode])
    n = len(payload)
    if n < 126:
        head.append(0x80 | n)
    elif n < 65536:
        head.append(0x80 | 126)
        head += struct.pack(">H", n)
    else:
        head.append(0x80 | 127)
        head += struct.pack(">Q", n)
    head += mask
    masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload)) if n < 4096 else _xor(payload, mask)
    return bytes(head) + masked


def _xor(data: bytes, mask: bytes) -> bytes:
    n = len(data)
    key = int.from_bytes((mask * (n // 4 + 1))[:n], "big")
    return (int.from_bytes(data, "big") ^ key).to_bytes(n, "big")


def decode_frame(buf: bytes) -> tuple[bool, int, bytes, int] | None:
    """Parse one frame from the start of `buf`: (fin, opcode, payload, bytes used), or None if incomplete."""
    if len(buf) < 2:
        return None
    b0, b1 = buf[0], buf[1]
    fin, opcode, masked, n = bool(b0 & 0x80), b0 & 0x0F, bool(b1 & 0x80), b1 & 0x7F
    pos = 2
    if n == 126:
        if len(buf) < 4:
            return None
        n = struct.unpack(">H", buf[2:4])[0]
        pos = 4
    elif n == 127:
        if len(buf) < 10:
            return None
        n = struct.unpack(">Q", buf[2:10])[0]
        pos = 10
    mask = b""
    if masked:
        if len(buf) < pos + 4:
            return None
        mask, pos = buf[pos:pos + 4], pos + 4
    if len(buf) < pos + n:
        return None
    payload = buf[pos:pos + n]
    if masked:
        payload = _xor(payload, mask) if n else b""
    return fin, opcode, payload, pos + n


class WebSocket:
    def __init__(self, url: str, timeout: float = 30.0):
        u = urllib.parse.urlparse(url)
        self.sock = socket.create_connection((u.hostname, u.port or 80), timeout=timeout)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        key = base64.b64encode(os.urandom(16)).decode()
        path = u.path + (f"?{u.query}" if u.query else "")
        req = (f"GET {path} HTTP/1.1\r\nHost: {u.hostname}:{u.port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
        self.sock.sendall(req.encode())
        resp = b""
        while b"\r\n\r\n" not in resp:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("WebSocket handshake failed")
            resp += chunk
        head, _, rest = resp.partition(b"\r\n\r\n")
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise ConnectionError(f"WebSocket handshake refused: {head[:200]!r}")
        self.buf = rest

    def send_text(self, text: str) -> None:
        self.sock.sendall(encode_frame(text.encode("utf-8"), 0x1))

    def recv_text(self) -> str:
        parts: list[bytes] = []
        while True:
            fr = decode_frame(self.buf)
            while fr is None:
                chunk = self.sock.recv(1 << 20)
                if not chunk:
                    raise ConnectionError("The browser closed the DevTools connection")
                self.buf += chunk
                fr = decode_frame(self.buf)
            fin, op, payload, used = fr
            self.buf = self.buf[used:]
            if op == 0x9:  # ping -> pong
                self.sock.sendall(encode_frame(payload, 0xA))
                continue
            if op == 0xA:
                continue
            if op == 0x8:
                raise ConnectionError("The browser closed the DevTools connection")
            parts.append(payload)
            if fin:
                return b"".join(parts).decode("utf-8")

    def close(self) -> None:
        try:
            self.sock.sendall(encode_frame(b"", 0x8))
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


class CDP:
    """Synchronous DevTools calls on one page target."""

    def __init__(self, ws_url: str):
        self.ws = WebSocket(ws_url)
        self.next_id = 0
        self.events: list[dict] = []

    def call(self, method: str, params: dict | None = None, timeout: float = 30.0) -> dict:
        self.next_id += 1
        mid = self.next_id
        self.ws.sock.settimeout(timeout)
        self.ws.send_text(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self.ws.recv_text())
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error'].get('message')}")
                return msg.get("result", {})
            if "method" in msg and len(self.events) < 200:
                self.events.append(msg)

    def evaluate(self, expression: str, timeout: float = 30.0):
        r = self.call("Runtime.evaluate", {"expression": expression, "awaitPromise": True, "returnByValue": True,
                                           "timeout": int(timeout * 1000)}, timeout=timeout + 5)
        if "exceptionDetails" in r:
            d = r["exceptionDetails"]
            text = (d.get("exception") or {}).get("description") or d.get("text") or "exception"
            raise PageError(text.split("\n")[0][:300])
        return (r.get("result") or {}).get("value")

    def close(self) -> None:
        self.ws.close()


# ---------------------------------------------------------------------- the browser process
class Browser:
    def __init__(self, width: int, height: int, exe: str | None = None, gpu: bool = False):
        self.exe = find_browser(exe)
        self.profile = tempfile.mkdtemp(prefix="studio-rec-")
        args = [self.exe, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={self.profile}",
                "--hide-scrollbars", "--mute-audio", "--no-first-run", "--no-default-browser-check",
                "--disable-extensions", "--allow-file-access-from-files", "--force-device-scale-factor=1",
                f"--window-size={width},{height}", "--disable-background-timer-throttling",
                "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows",
                "--disable-features=Translate,MediaRouter,OptimizationHints", "--font-render-hinting=none"]
        args += ["--enable-gpu", "--use-angle=d3d11"] if gpu else ["--disable-gpu"]
        args.append("about:blank")
        self.proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, creationflags=_NO_WINDOW)
        try:
            self.port = self._read_port(Path(self.profile) / "DevToolsActivePort")
        except BaseException:
            self.kill()  # never leave a browser behind
            raise

    def _read_port(self, port_file: Path) -> int:
        t0 = time.time()
        while True:
            try:  # the browser may still be writing it (a sharing violation on Windows): retry
                text = port_file.read_text(errors="ignore") if port_file.exists() else ""
                lines = text.split()
                if len(lines) >= 2:
                    return int(lines[0])
            except (OSError, ValueError):
                pass
            if self.proc.poll() is not None or time.time() - t0 > 30:
                raise RuntimeError("The headless browser did not start.")
            time.sleep(0.05)

    def new_page(self) -> CDP:
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/json/new?about:blank", method="PUT")
        with urllib.request.urlopen(req, timeout=15) as r:
            target = json.loads(r.read())
        return CDP(target["webSocketDebuggerUrl"])

    def kill(self) -> None:
        if self.proc.poll() is None:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)], capture_output=True,
                               creationflags=_NO_WINDOW)
            else:  # pragma: no cover
                self.proc.kill()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
        shutil.rmtree(self.profile, ignore_errors=True)


def file_url(path: str | Path) -> str:
    return Path(path).resolve().as_uri() + "#record"


def page_for(plan: dict, t: float) -> str:
    """The scene page drawing time `t`: the last of plan["pages"] (chapter pages, sorted by start) whose start is
    <= t, else plan["visuals"] (one page for the whole video, or t before the first start)."""
    chosen = plan.get("visuals")
    for p in plan.get("pages") or []:
        if float(p.get("start", 0.0)) <= t + 1e-6:  # a frame time i/fps equal to a start, give or take rounding
            chosen = p["index"]
        else:
            break
    return str(chosen)


class Recorder:
    """One browser, one page with the scene loaded, ready to seek and capture. With chapter pages
    (plan["pages"]), load() switches the same browser tab to another chapter's page."""

    def __init__(self, plan: dict, fmt: str = "jpeg", quality: int = 92, strict: bool = True, at: float = 0.0):
        """strict: raise PageError on any page error. Not strict (stills for Claude): collect them in .errors
        and keep going as far as the page allows. at: the first time it will seek (picks the chapter page)."""
        self.W, self.H = int(plan["width"]), int(plan["height"])
        self.fmt, self.quality, self.strict = fmt, quality, strict
        self.errors: list[str] = []
        self.multi = len(plan.get("pages") or []) > 1
        self.index = ""  # the page loaded now
        first = page_for(plan, at)
        if not Path(first).is_file():  # before starting a browser
            raise PageError(f"the scene page {first} does not exist")
        self.browser = Browser(self.W, self.H, plan.get("browser"), gpu=bool(plan.get("browser_gpu")))
        try:
            self.page = self.browser.new_page()
            self.page.call("Page.enable")
            self.page.call("Runtime.enable")
            self.page.call("Log.enable")  # files that fail to load (kit.js, scene.js) arrive as log entries
            self.page.call("Emulation.setDeviceMetricsOverride",
                           {"width": self.W, "height": self.H, "deviceScaleFactor": 1, "mobile": False})
            self.page.call("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 0, "g": 0, "b": 0, "a": 1}})
            self.load(first)
        except Exception:
            self.close()
            raise

    def load(self, index: str) -> None:
        """Open the scene page `index` in this tab and wait until it is ready (same checks as the first page).
        Errors of the page left behind are not counted against this one. A missing file raises PageError."""
        if not Path(index).is_file():
            raise PageError(f"the scene page {index} does not exist")
        if self.index:  # mark the old document, so the ready wait cannot see its __ready / __seek
            try:
                self.page.evaluate("window.__studioOld = true", timeout=5)
            except (PageError, RuntimeError, OSError):
                pass
        self.page.events.clear()  # the old page's exceptions and log errors
        self.index = str(index)
        r = self.page.call("Page.navigate", {"url": file_url(index)})
        if r.get("errorText"):
            self._fail(f"opening the page failed: {r['errorText']}")
        self._wait_ready()

    def _where(self, msg: str) -> str:
        """With chapter pages, say which chapter (its folder) an error came from."""
        return f"{Path(self.index).parent.name}: {msg}" if self.multi and self.index else msg

    def _fail(self, msg: str) -> None:
        msg = self._where(msg)
        if self.strict:
            raise PageError(msg)
        if msg not in self.errors:
            self.errors.append(msg)

    def _browser_errors(self) -> list[str]:
        """Uncaught exceptions and failed loads the browser reported (they happen before the kit can catch them)."""
        out = []
        for ev in self.page.events:
            prm = ev.get("params", {})
            if ev.get("method") == "Runtime.exceptionThrown":
                d = prm.get("exceptionDetails", {})
                desc = (d.get("exception") or {}).get("description") or d.get("text") or "exception"
                where = f" ({Path(urllib.parse.unquote(d.get('url', ''))).name}:{d.get('lineNumber', 0) + 1})" if d.get("url") else ""
                out.append(desc.splitlines()[0][:240] + where if desc else "exception" + where)
            elif ev.get("method") == "Log.entryAdded" and prm.get("entry", {}).get("level") == "error":
                e = prm["entry"]
                name = Path(urllib.parse.unquote(e.get("url", ""))).name
                out.append(f"{e.get('text', 'error')[:200]}{': ' + name if name else ''}")
        return out

    def _wait_ready(self) -> None:
        t0 = time.time()
        while True:  # navigation is async: wait until the page defines __ready and __seek
            if self.page.evaluate("!window.__studioOld && typeof window.__ready !== 'undefined'"
                                  " && typeof window.__seek === 'function'"):
                break
            errs = (self.page.evaluate("window.__studioOld ? [] : (window.__errors || []).slice(0, 3)") or [])                 + self._browser_errors()
            if errs and self.strict:
                self._fail("; ".join(map(str, errs)))
            if time.time() - t0 > (READY_TIMEOUT if not errs else 3.0):
                for e in errs:
                    self._fail(str(e))
                self._fail("the page never defined window.__ready / window.__seek (did kit.js and scene.js load?)")
                return
            time.sleep(0.05)
        left = max(5.0, READY_TIMEOUT - (time.time() - t0))
        try:
            self.page.evaluate("Promise.resolve(window.__ready).then(() => true)", timeout=left)
        except (PageError, RuntimeError, OSError) as e:
            self._fail(f"window.__ready failed: {e}")
        self.check_errors()

    def check_errors(self) -> None:
        errs = self.page.evaluate("(window.__errors || []).slice(0, 10)") or []
        if errs:
            if self.strict:
                self._fail("; ".join(map(str, errs[:3])))
            for e in errs:
                self._fail(str(e))

    def seek(self, t: float) -> None:
        try:
            errs = self.page.evaluate(
                f"Promise.resolve(window.__seek({t:.6f})).then(() => (window.__errors || []).slice(0, 10))",
                timeout=SEEK_TIMEOUT)
        except (PageError, RuntimeError, OSError) as e:
            if self.strict:
                raise PageError(self._where(f"__seek({t:.3f}) failed: {e}")) from None
            self._fail(f"__seek({t:.3f}) failed: {e}")
            return
        if errs:
            if self.strict:
                self._fail("; ".join(map(str, errs[:3])))
            for e in errs:
                self._fail(str(e))

    def capture(self) -> bytes:
        params = {"format": self.fmt, "captureBeyondViewport": False, "fromSurface": True, "optimizeForSpeed": True,
                  "clip": {"x": 0, "y": 0, "width": self.W, "height": self.H, "scale": 1}}
        if self.fmt == "jpeg":
            params["quality"] = self.quality
        return base64.b64decode(self.page.call("Page.captureScreenshot", params, timeout=30)["data"])

    def close(self) -> None:
        try:
            if getattr(self, "page", None):
                self.page.close()
        finally:
            self.browser.kill()


# ---------------------------------------------------------------------- entry points used by __main__.py
def frame_time(i: int, fps: int) -> float:
    return i / fps


def page_rank(plan: dict, t: float) -> int:
    """The position in plan["pages"] of the page for `t` (0 without chapter pages)."""
    return sum(1 for p in plan.get("pages") or [] if float(p.get("start", 0.0)) <= t + 1e-6)


def segment_html(plan: dict, start: int, end: int, out: str, encoder: str, encoder_args, fmt: str = "jpeg") -> int:
    """Record frames [start, end) to a video-only segment. Prints @@SEG progress and @@ERROR on a page error."""
    fps = int(plan["fps"])
    codec = "mjpeg" if fmt == "jpeg" else "png"
    cmd = [plan["ffmpeg"], "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", codec, "-framerate", str(fps),
           "-i", "-", "-an", *encoder_args(encoder), "-pix_fmt", "yuv420p", "-r", str(fps), out]
    frames_q: queue.Queue = queue.Queue(maxsize=48)
    err: list[str] = []

    with open(out + ".log", "w", encoding="utf-8") as log:
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=log, stderr=log, creationflags=_NO_WINDOW)

        def feed() -> None:
            while True:
                data = frames_q.get()
                if data is None:
                    break
                try:
                    ff.stdin.write(data)
                except (BrokenPipeError, OSError):
                    err.append("FFmpeg stopped reading frames")
                    break
            try:
                ff.stdin.close()
            except OSError:
                pass

        writer = threading.Thread(target=feed, daemon=True)
        writer.start()
        rec = None
        code = 1
        try:
            rec = Recorder(plan, fmt, at=frame_time(start, fps))
            for i in range(start, end):
                t = frame_time(i, fps)
                index = page_for(plan, t)
                if index != rec.index:  # the range crosses into another chapter's page
                    rec.load(index)
                rec.seek(t)
                frames_q.put(rec.capture())
                if err:
                    break
                if (i - start) % 10 == 9:
                    print(f"@@SEG {i - start + 1}", flush=True)
        except PageError as e:
            print(f"@@ERROR Scene page error: {e}", flush=True)
            err.append(str(e))
        except Exception as e:  # browser died, protocol error...
            print(f"@@ERROR Recording the scene page failed: {type(e).__name__}: {e}", flush=True)
            err.append(str(e))
        finally:
            if rec:
                rec.close()
            frames_q.put(None)
            writer.join(timeout=120)
            code = ff.wait()
    if err:
        return 1
    print(f"@@SEG {end - start}", flush=True)
    return 0 if code == 0 and Path(out).exists() else 1


def still_html(plan: dict, t: float, out: str) -> None:
    rec = Recorder(plan, "png", at=t)
    try:
        rec.seek(t)
        Path(out).write_bytes(rec.capture())
    finally:
        rec.close()


def stills(plan: dict, times: list[float], out_dir: Path, layout: dict | None = None) -> tuple[list[Path], list[str]]:
    """One browser session, a full-size PNG per time: (paths, page errors). Page errors (load, timeouts,
    window.__errors) are returned, not raised; only a browser that cannot start raises. If `layout` is a dict,
    the kit's layout audit (K.check(): overlaps, text in the caption bar, off-stage) at each time is put in it."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    # chapter pages: visit the times page by page (each page loaded once), file names keep the given order
    order = sorted(range(len(times)), key=lambda k: (page_rank(plan, times[k]), k))
    try:  # RuntimeError if no browser: the caller's problem
        rec = Recorder(plan, "png", strict=False, at=times[order[0]] if times else 0.0)
    except PageError as e:  # e.g. the page file is missing
        return [], [str(e)]
    made: dict[int, Path] = {}
    try:
        for k in order:
            t = times[k]
            index = page_for(plan, t)
            if index != rec.index:
                try:
                    rec.load(index)
                except PageError as e:  # a chapter page missing: its stills are skipped, the others still made
                    if str(e) not in rec.errors:
                        rec.errors.append(str(e))
                    continue
            rec.seek(t)
            p = out_dir / f"still_{k:02d}_{t:.2f}.png"
            try:
                p.write_bytes(rec.capture())
                made[k] = p
            except (RuntimeError, OSError) as e:
                rec._fail(f"capturing t={t:.2f} failed: {e}")
            if layout is not None:
                try:
                    found = rec.page.evaluate(
                        "(window.K && typeof K.check === 'function') ? K.check().map(String).slice(0, 8) : []")
                    if found:
                        layout[f"{t:.2f}"] = found
                except (RuntimeError, OSError, ConnectionError):
                    pass
        rec.check_errors()
    except (ConnectionError, OSError) as e:
        rec._fail(f"the browser stopped: {e}")
    finally:
        rec.close()
    return [made[k] for k in sorted(made)], rec.errors  # in the order the times were given
