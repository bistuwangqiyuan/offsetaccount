"""A minimal, synchronous Chrome DevTools Protocol driver.

Why this exists rather than ``chrome --headless --print-to-pdf``:

``--print-to-pdf`` prints when Chrome decides the page is done, which is the load
event plus an optional ``--virtual-time-budget``. Paged.js paginates
*asynchronously after* the load event, so the command-line path prints whatever
happens to be laid out at that instant. Measured on this document, the same
command produced a 1-page 1,112-byte PDF, a 2-page PDF and a 1-page 33 KB PDF on
consecutive runs — a race, and the failure mode is a silently truncated
deliverable rather than an error.

The protocol path removes the race: the page sets
``document.documentElement.dataset.pagination = 'complete'`` at the end of
pagination, this driver polls for that flag, and only then calls
``Page.printToPDF``. A document that never finishes paginating raises instead of
printing a fragment.

Scope is deliberately small — navigate, evaluate, print, screenshot. Anything
more would be reimplementing Playwright badly.
"""

from __future__ import annotations

import base64
import json
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import websocket

CHROME_CANDIDATES = (
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    Path("/usr/bin/google-chrome"),
    Path("/usr/bin/chromium"),
    Path("/usr/bin/chromium-browser"),
)

LAUNCH_FLAGS = (
    "--headless=new",
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-gpu",
    "--disable-extensions",
    "--disable-background-timer-throttling",
    "--disable-renderer-backgrounding",
    "--disable-backgrounding-occluded-windows",
    # The documents load fonts, stylesheets and SVG figures from sibling
    # directories, which file:// treats as cross-origin without this.
    "--allow-file-access-from-files",
    "--force-color-profile=srgb",
    "--font-render-hinting=none",
    "--hide-scrollbars",
)


class ChromeError(RuntimeError):
    pass


def find_chrome() -> Path:
    for candidate in CHROME_CANDIDATES:
        if candidate.exists():
            return candidate
    for name in ("chrome", "google-chrome", "chromium", "msedge"):
        found = shutil.which(name)
        if found:
            return Path(found)
    raise ChromeError(
        "No Chromium-based browser found. Install Google Chrome, or put it on "
        "PATH; the PDF stage needs it to run Paged.js and print."
    )


@dataclass
class Chrome:
    """A headless browser process with one page target attached.

    Used as a context manager so the process and its temporary profile are
    always cleaned up, including on exceptions.
    """

    port: int = 0
    launch_timeout: float = 30.0
    _proc: subprocess.Popen | None = None
    _profile: tempfile.TemporaryDirectory | None = None
    _ws: Any = None
    _next_id: int = 0

    # -- lifecycle ----------------------------------------------------------
    def __enter__(self) -> "Chrome":
        # ignore_cleanup_errors: Chrome can keep a handle on a profile log file
        # after exit on Windows. A leftover temp directory is harmless; an
        # interpreter-exit traceback from the finaliser would look like a failure
        # of the render itself.
        self._profile = tempfile.TemporaryDirectory(
            prefix="offset-chrome-", ignore_cleanup_errors=True
        )
        profile_dir = Path(self._profile.name)
        self._proc = subprocess.Popen(
            [
                str(find_chrome()),
                *LAUNCH_FLAGS,
                f"--user-data-dir={profile_dir}",
                f"--remote-debugging-port={self.port}",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        endpoint = self._await_endpoint(profile_dir)
        self._ws = websocket.create_connection(
            self._page_target(endpoint),
            # Pagination of a long document can occupy the renderer for tens of
            # seconds; a short socket timeout would look like a hang.
            timeout=180,
            max_size=None,
            suppress_origin=True,
        )
        return self

    def __exit__(self, *exc: object) -> None:
        if self._ws is not None:
            try:
                self._ws.close()
            except Exception:  # noqa: BLE001 - teardown must not mask the real error
                pass
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        if self._profile is not None:
            # Chrome sometimes still holds a lock file for a moment after exit.
            for _ in range(5):
                try:
                    self._profile.cleanup()
                    break
                except (OSError, PermissionError):
                    time.sleep(0.4)

    def _await_endpoint(self, profile_dir: Path) -> str:
        """Read the port Chrome actually bound from ``DevToolsActivePort``.

        Asking for port 0 and reading back the assignment avoids the classic
        "port already in use" flake when a previous run has not fully exited.
        """
        marker = profile_dir / "DevToolsActivePort"
        deadline = time.monotonic() + self.launch_timeout
        while time.monotonic() < deadline:
            if self._proc is not None and self._proc.poll() is not None:
                raise ChromeError(
                    f"Chrome exited during startup with code {self._proc.returncode}"
                )
            try:
                lines = marker.read_text(encoding="utf-8").splitlines()
            except OSError:
                # Windows denies the read while Chrome still has the file open for
                # writing, so a missing *or* locked marker simply means "not yet".
                lines = []
            if lines and lines[0].strip().isdigit():
                return f"http://127.0.0.1:{lines[0].strip()}"
            time.sleep(0.1)
        raise ChromeError("Chrome did not report a DevTools port within the timeout")

    def _page_target(self, endpoint: str) -> str:
        deadline = time.monotonic() + self.launch_timeout
        last_error: Exception | None = None
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(f"{endpoint}/json/list", timeout=5) as resp:
                    targets = json.loads(resp.read().decode("utf-8"))
                for target in targets:
                    if target.get("type") == "page" and target.get("webSocketDebuggerUrl"):
                        return target["webSocketDebuggerUrl"]
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                last_error = exc
            time.sleep(0.15)
        raise ChromeError(f"No DevTools page target available ({last_error})")

    # -- protocol -----------------------------------------------------------
    def call(self, method: str, params: dict | None = None, timeout: float = 180.0) -> dict:
        """Send one command and return its result, discarding unrelated events."""
        if self._ws is None:
            raise ChromeError("Chrome session is not open")
        self._next_id += 1
        message_id = self._next_id
        self._ws.send(json.dumps({"id": message_id, "method": method, "params": params or {}}))

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            raw = self._ws.recv()
            if not raw:
                continue
            message = json.loads(raw)
            if message.get("id") != message_id:
                continue  # an event, or the reply to an earlier command
            if "error" in message:
                raise ChromeError(f"{method} failed: {message['error']}")
            return message.get("result", {})
        raise ChromeError(f"{method} did not return within {timeout:.0f}s")

    def evaluate(self, expression: str, timeout: float = 60.0) -> Any:
        result = self.call(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True, "awaitPromise": True},
            timeout=timeout,
        )
        if result.get("exceptionDetails"):
            detail = result["exceptionDetails"]
            text = detail.get("exception", {}).get("description") or detail.get("text")
            raise ChromeError(f"page threw while evaluating: {text}")
        return result.get("result", {}).get("value")

    # -- page operations ----------------------------------------------------
    def open(self, path: Path, load_timeout: float = 120.0) -> None:
        """Navigate to a local file and wait for the load event."""
        self.call("Page.enable")
        self.call("Runtime.enable")
        self.call("Page.navigate", {"url": path.resolve().as_uri()})

        deadline = time.monotonic() + load_timeout
        while time.monotonic() < deadline:
            message = json.loads(self._ws.recv())
            if message.get("method") == "Page.loadEventFired":
                return
        raise ChromeError(f"page did not fire load within {load_timeout:.0f}s: {path.name}")

    def await_flag(
        self,
        expression: str,
        timeout: float = 300.0,
        poll: float = 0.25,
    ) -> None:
        """Poll a JavaScript predicate until true.

        Polling beats a fixed sleep because the wait is as long as the document
        needs and no longer, and because a document that never finishes fails
        loudly here instead of quietly producing a short PDF.
        """
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.evaluate(f"Boolean({expression})"):
                return
            time.sleep(poll)
        raise ChromeError(f"condition never became true within {timeout:.0f}s: {expression}")

    def print_pdf(self, destination: Path, timeout: float = 300.0) -> int:
        """Print the current page, honouring the CSS page size.

        ``preferCSSPageSize`` is essential: Paged.js sizes its page boxes from
        the ``@page`` rule, and letting Chrome impose US Letter instead would
        clip 17 mm off the bottom of every A4 page.
        """
        result = self.call(
            "Page.printToPDF",
            {
                "printBackground": True,
                "preferCSSPageSize": True,
                "displayHeaderFooter": False,
                "marginTop": 0,
                "marginBottom": 0,
                "marginLeft": 0,
                "marginRight": 0,
                "transferMode": "ReturnAsBase64",
            },
            timeout=timeout,
        )
        data = base64.b64decode(result["data"])
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        return len(data)

