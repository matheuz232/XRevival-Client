"""The window of the launchers: a web server only for this computer (random port and key) and Edge in application mode, without dependencies.
An Api has methods do_NAME(data) -> dict, state(), busy() and file(route, query). When something cannot be done it raises UserError.
changed() wakes up the page, which receives state() through /events."""

import ctypes
import json
import mimetypes
import os
import secrets
import subprocess
import threading
import time
import traceback
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import paths
from launcher import i18n
from launcher.i18n import t

WEB = os.path.join(paths.ROOT, "launcher", "web")
PROFILE = paths.state("window_profile")  # window locks and WebView2 profile stay with the portable folder
HIDDEN = 0x08000000
UPLOAD_LIMIT = 8 << 20
DAY = "max-age=86400"
AGAIN = "FR_WINDOW_AGAIN"
KINDS = {  # Windows does not always have them right
    ".js": "text/javascript",
    ".css": "text/css",
    ".html": "text/html; charset=utf-8",
    ".gltf": "model/gltf+json",
    ".bin": "application/octet-stream",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".json": "application/json",
}


class UserError(Exception):
    """something to tell the user: the key of a text and its values"""

    def __init__(self, key, **values):
        super().__init__(t(key, **values))


def inside(base, route):
    """Absolute path inside base, or None if the route escapes its directory."""
    if not isinstance(route, str) or "\\0" in route:
        return None
    try:
        root = os.path.realpath(base)
        target = os.path.realpath(os.path.join(base, route))
        normalized_root, normalized_target = os.path.normcase(root), os.path.normcase(target)
        return target if normalized_target != normalized_root and os.path.commonpath((normalized_root, normalized_target)) == normalized_root else None
    except (OSError, ValueError):
        return None


def content_length(value):
    """A bounded HTTP request must never let malformed headers escape the handler."""
    try:
        size = int(value)
    except (TypeError, ValueError):
        return None
    return size if size >= 0 else None


def _handler(window):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "window"
        sys_version = ""

        def log_message(self, *a):
            pass

        def from_here(self):
            """against web pages from outside that point to this address"""
            return self.headers.get("Host") == f"127.0.0.1:{window.port}"

        def reply(self, code, body, kind="application/json", cache="no-store"):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def json(self, value, code=200):
            self.reply(code, json.dumps(value, ensure_ascii=False).encode())

        def do_GET(self):
            try:
                self.serve()
            except (ConnectionError, TimeoutError):
                self.close_connection = True

        def serve(self):
            url = urllib.parse.urlsplit(self.path)
            route, query = urllib.parse.unquote(url.path), dict(urllib.parse.parse_qsl(url.query))
            if not self.from_here():
                return self.json({}, 403)
            if route in ("/events", "/alive"):
                if not secrets.compare_digest(query.get("k", "").encode(), window.key.encode()):
                    return self.json({}, 403)
                return self.json({"name": window.name}) if route == "/alive" else self.events()
            if route == "/strings.json":
                return self.json({"language": i18n.language(), "chosen": i18n.chosen(), "languages": i18n.available(), "strings": i18n.strings()})
            cache = DAY
            if route.startswith("/assets/"):
                f = inside(paths.ASSETS, route.removeprefix("/assets/"))
            elif route.startswith(("/img", "/thumbnail/")):
                try:
                    f = window.api.file(route, query)
                except Exception as e:
                    return self.json({"error": str(e)}, 503)
            else:
                f, cache = inside(WEB, f"{window.name}.html" if route == "/" else route[1:]), "no-store"
            if not f or not os.path.isfile(f):
                return self.json({}, 404)
            with open(f, "rb") as h:
                body = h.read()
            self.reply(200, body, KINDS.get(os.path.splitext(f)[1]) or mimetypes.guess_type(f)[0] or "application/octet-stream", cache)

        def events(self):
            self.close_connection = True
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            with window.lock:
                window.watching += 1
            seen = -1
            try:
                while True:
                    with window.lock:
                        if window.version == seen:
                            window.lock.wait(2)
                        fresh, seen = window.version != seen, window.version
                    self.wfile.write(b"data: " + json.dumps(window.api.state(), ensure_ascii=False).encode() + b"\n\n" if fresh else b": alive\n\n")
                    self.wfile.flush()
                    time.sleep(0.05)
            finally:
                with window.lock:
                    window.watching -= 1
                    window.last_seen = time.time()

        def do_POST(self):
            size = content_length(self.headers.get("Content-Length"))
            known = secrets.compare_digest(self.headers.get("X-Key", "").encode(), window.key.encode())
            if not self.from_here() or not known:
                self.close_connection = True
                return self.json({}, 403)
            if size is None:
                self.close_connection = True
                return self.json({"error": "Invalid Content-Length."}, 400)
            if size > UPLOAD_LIMIT:
                self.close_connection = True
                return self.json({"error": "Request body is too large."}, 413)
            body = self.rfile.read(size)
            url = urllib.parse.urlsplit(self.path)
            name = url.path.strip("/")
            if name == "language":
                i18n.choose(json.loads(body).get("code", ""))
                window.changed()
                return self.json({})
            action = getattr(window.api, "do_" + name, None)
            if not action:
                return self.json({"error": t("error.unknown_request")}, 404)
            try:
                if self.headers.get("Content-Type", "").startswith("image/"):
                    result = action(body, **dict(urllib.parse.parse_qsl(url.query)))
                else:
                    result = action(json.loads(body or b"{}"))
            except UserError as e:
                result = {"error": str(e)}
            except Exception as e:
                traceback.print_exc()
                result = {"error": t("error.internal", what=f"{type(e).__name__}: {e}")}
            self.json(result or {})

    return Handler


class _Server(ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True


def address(name):
    """of the window with that name, or None if it is not open"""
    try:
        d = paths.load_json(os.path.join(PROFILE, name + ".json"), {})
        base = f"http://127.0.0.1:{int(d['port'])}/"
        with urllib.request.urlopen(base + "alive?k=" + d["key"], timeout=2) as r:
            return base + "#" + d["key"] if json.load(r).get("name") == name else None
    except (OSError, ValueError, KeyError):
        return None


class Window:
    """name = the page, web/NAME.html. Only one of each at a time: opening it again shows the one already open"""

    def __init__(self, name, api, width=1500, height=940):
        self.name, self.api, self.size = name, api, (width, height)
        port, _, key = os.environ.pop(AGAIN, "0").partition(" ")  # after an update, those of the page that is already open
        self.taken_over, self.key = bool(key), key or secrets.token_urlsafe(18)
        self.version = self.watching = 0
        self.lock = threading.Condition()
        self.last_seen = time.time()
        self.server = _Server(("127.0.0.1", int(port)), _handler(self))
        self.port = self.server.server_port
        self.url = f"http://127.0.0.1:{self.port}/#{self.key}"
        self.open_file = os.path.join(PROFILE, name + ".json")
        api.changed, api.restart = self.changed, self.restart

    def changed(self):
        with self.lock:
            self.version += 1
            self.lock.notify_all()

    def _focus_existing(self):
        """Bring the already-running portable WebView window to the foreground."""
        if not paths.PORTABLE:
            return False
        user32 = ctypes.windll.user32
        user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
        user32.FindWindowW.restype = ctypes.c_void_p
        hwnd = user32.FindWindowW(None, "XRevival")
        if not hwnd:
            return False
        user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
        return True

    def _prepare_webview_runtime(self, runtime):
        """Grant the WebView2 sandbox identities read access to the fixed runtime on Windows 10+."""
        marker = paths.state("webview2_acl.json")
        runtime = os.path.abspath(runtime)
        saved = paths.load_json(marker, {})
        if isinstance(saved, dict) and saved.get("runtime") == runtime and saved.get("ready") is True:
            return

        system_root = os.environ.get("SystemRoot", r"C:\Windows")
        icacls = os.path.join(system_root, "System32", "icacls.exe")
        if not os.path.isfile(icacls):
            raise FileNotFoundError("The Windows icacls utility is required to prepare the bundled WebView2 sandbox permissions.")
        for sid in ("S-1-15-2-2", "S-1-15-2-1"):
            command = [icacls, runtime, "/grant", f"*{sid}:(OI)(CI)(RX)", "/T", "/C"]
            result = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=180, creationflags=HIDDEN)
            if result.returncode:
                detail = (result.stderr or result.stdout).strip().splitlines()
                raise OSError("Could not prepare the bundled WebView2 runtime permissions: " + (detail[-1] if detail else str(result.returncode)))
        paths.save_json(marker, {"runtime": runtime, "ready": True})

    def _show(self, url):
        if os.environ.get("FR_WINDOW_TEST"):
            return print(url, flush=True)
        if paths.PORTABLE:
            runtime = os.path.join(paths.ROOT, "Runtime", "WebView2")
            executable = os.path.join(runtime, "msedgewebview2.exe")
            if not os.path.isfile(executable):
                raise FileNotFoundError(f"Bundled WebView2 runtime is missing: {executable}")
            if runtime.startswith("\\\\"):
                raise OSError("XRevival Portable must be extracted to a local drive. WebView2 Fixed Version does not support network or UNC paths.")
            self._prepare_webview_runtime(runtime)
            os.environ["WEBVIEW2_BROWSER_EXECUTABLE_FOLDER"] = runtime
            os.environ["WEBVIEW2_USER_DATA_FOLDER"] = paths.state("WebView2")
            os.makedirs(os.environ["WEBVIEW2_USER_DATA_FOLDER"], exist_ok=True)
            import webview

            webview.create_window("XRevival", url, width=self.size[0], height=self.size[1], min_size=(1080, 720), background_color="#0b0d12")
            webview.start(gui="edgechromium", debug=False)
            return
        folders = [os.environ.get(k, "") for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
        edge = next(filter(os.path.isfile, (os.path.join(f, "Microsoft", "Edge", "Application", "msedge.exe") for f in folders)), None)
        if not edge:
            return webbrowser.open(url)
        options = ["--no-first-run", "--no-default-browser-check", "--disable-features=msEdgeSidebarV2,Translate,msUndersideButton", "--disable-sync"]
        profile = os.path.join(PROFILE, "window_" + self.name)
        subprocess.Popen([edge, "--app=" + url, "--user-data-dir=" + profile, "--window-size=%d,%d" % self.size, *options])

    def restart(self):
        """Restart after an update; portable WebView windows must be recreated by the new process."""
        self.server.shutdown()
        self.server.server_close()
        env = dict(os.environ)
        if not paths.PORTABLE:
            env[AGAIN] = f"{self.port} {self.key}"
        else:
            env.pop(AGAIN, None)
        subprocess.Popen([paths.python_executable(), "-m", "launcher." + self.name], cwd=paths.ROOT, env=env)
        os._exit(0)

    def open(self):
        url = None if self.taken_over else address(self.name)
        if url:
            return None if self._focus_existing() else self._show(url)
        paths.save_json(self.open_file, {"port": self.port, "key": self.key})
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        if not self.taken_over:
            if paths.PORTABLE:
                # pywebview owns the main thread and returns only when its window closes.
                self.last_seen = time.time()
                self._show(self.url)
                self.last_seen = time.time()
            else:
                self._show(self.url)
                self.last_seen = time.time() + 25  # allow the external browser to attach
        else:
            self.last_seen = time.time() - 5
        while self.watching or time.time() - self.last_seen < 4 or self.api.busy():
            time.sleep(1)
        try:
            os.remove(self.open_file)
        except OSError:
            pass


def ask_folder(title, start):
    """Use the native Windows folder picker; no Tkinter or separate Python process."""
    from ctypes import wintypes

    BIF_RETURNONLYFSDIRS, BIF_EDITBOX, BIF_NEWDIALOGSTYLE = 0x0001, 0x0010, 0x0040
    BFFM_INITIALIZED, BFFM_SETSELECTIONW = 1, 0x0467

    class BrowseInfo(ctypes.Structure):
        _fields_ = [
            ("hwndOwner", wintypes.HWND),
            ("pidlRoot", ctypes.c_void_p),
            ("pszDisplayName", wintypes.LPWSTR),
            ("lpszTitle", wintypes.LPCWSTR),
            ("ulFlags", wintypes.UINT),
            ("lpfn", ctypes.c_void_p),
            ("lParam", wintypes.LPARAM),
            ("iImage", ctypes.c_int),
        ]

    send_message = ctypes.windll.user32.SendMessageW
    send_message.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    send_message.restype = ctypes.c_ssize_t
    selection = ctypes.create_unicode_buffer(start or "")
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HWND, wintypes.UINT, wintypes.LPARAM, wintypes.LPARAM)

    @callback_type
    def callback(hwnd, message, _param, data):
        if message == BFFM_INITIALIZED and start:
            send_message(hwnd, BFFM_SETSELECTIONW, 1, data)
        return 0

    display = ctypes.create_unicode_buffer(32768)
    info = BrowseInfo()
    info.pszDisplayName = ctypes.cast(display, wintypes.LPWSTR)
    info.lpszTitle = title
    info.ulFlags = BIF_RETURNONLYFSDIRS | BIF_EDITBOX | BIF_NEWDIALOGSTYLE
    info.lpfn = ctypes.cast(callback, ctypes.c_void_p)
    info.lParam = ctypes.addressof(selection) if start else 0

    shell = ctypes.windll.shell32
    shell.SHBrowseForFolderW.restype = ctypes.c_void_p
    shell.SHBrowseForFolderW.argtypes = [ctypes.POINTER(BrowseInfo)]
    pidl = shell.SHBrowseForFolderW(ctypes.byref(info))
    if not pidl:
        return ""
    try:
        shell.SHGetPathFromIDListW.argtypes = [ctypes.c_void_p, wintypes.LPWSTR]
        shell.SHGetPathFromIDListW.restype = wintypes.BOOL
        return display.value if shell.SHGetPathFromIDListW(pidl, display) else ""
    finally:
        free = ctypes.windll.ole32.CoTaskMemFree
        free.argtypes = [ctypes.c_void_p]
        free.restype = None
        free(ctypes.c_void_p(pidl))


def ask_file(title, start, save=False):
    """Use the native Windows file picker without adding a GUI toolkit dependency."""
    from ctypes import wintypes

    class OpenFileName(ctypes.Structure):
        _fields_ = [
            ("lStructSize", wintypes.DWORD),
            ("hwndOwner", wintypes.HWND),
            ("hInstance", wintypes.HINSTANCE),
            ("lpstrFilter", wintypes.LPCWSTR),
            ("lpstrCustomFilter", wintypes.LPWSTR),
            ("nMaxCustFilter", wintypes.DWORD),
            ("nFilterIndex", wintypes.DWORD),
            ("lpstrFile", wintypes.LPWSTR),
            ("nMaxFile", wintypes.DWORD),
            ("lpstrFileTitle", wintypes.LPWSTR),
            ("nMaxFileTitle", wintypes.DWORD),
            ("lpstrInitialDir", wintypes.LPCWSTR),
            ("lpstrTitle", wintypes.LPCWSTR),
            ("Flags", wintypes.DWORD),
            ("nFileOffset", wintypes.WORD),
            ("nFileExtension", wintypes.WORD),
            ("lpstrDefExt", wintypes.LPCWSTR),
            ("lCustData", wintypes.LPARAM),
            ("lpfnHook", ctypes.c_void_p),
            ("lpTemplateName", wintypes.LPCWSTR),
            ("pvReserved", ctypes.c_void_p),
            ("dwReserved", wintypes.DWORD),
            ("FlagsEx", wintypes.DWORD),
        ]

    filename = ctypes.create_unicode_buffer(32768)
    file_filter = "XRevival settings (*.json)\0*.json\0All files (*.*)\0*.*\0\0"
    flags = 0x00080000 | 0x00000800 | 0x00000008  # explorer, path must exist, do not change directory
    flags |= 0x00000002 if save else 0x00001000  # overwrite prompt / file must exist
    info = OpenFileName()
    info.lStructSize = ctypes.sizeof(info)
    info.lpstrFilter = file_filter
    info.nFilterIndex = 1
    info.lpstrFile = filename
    info.nMaxFile = len(filename)
    info.lpstrInitialDir = start
    info.lpstrTitle = title
    info.Flags = flags
    info.lpstrDefExt = "json"

    dialog = ctypes.windll.comdlg32
    function = dialog.GetSaveFileNameW if save else dialog.GetOpenFileNameW
    function.argtypes = [ctypes.POINTER(OpenFileName)]
    function.restype = wintypes.BOOL
    return filename.value if function(ctypes.byref(info)) else ""
