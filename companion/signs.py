"""signs.py GAME_PID: two small signs over the game, "F  Pick up WEAPON" and what the person running the server has to say.
They never take the focus or the mouse: the keyboard is only read while the game is in front. The helper writes what they show in state/."""

import ctypes
import os
import sys
import time
import tkinter as tk
from ctypes import wintypes as W

import paths
from companion.prepare import ask

NEAR, NOTICE, INSIDE = paths.state("near.txt"), paths.state("notice.txt"), paths.state("inside.txt")
KEY_F = 0x46
NOTICE_LASTS = 8
DARK, LIGHT, YELLOW = "#10161f", "#ffffff", "#ffd23c"
NO_FOCUS = 0x08000000 | 0x20 | 0x80 | 0x80000  # no activation, clicks go through, not in the task bar, layered


def text_of(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def changed(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0


class Signs:
    def __init__(self, pid):
        self.pid = pid
        self.user, self.kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
        u, k = self.user, self.kernel
        u.SetProcessDPIAware()
        u.GetForegroundWindow.restype = u.GetParent.restype = W.HWND
        u.GetParent.argtypes = [W.HWND]
        u.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
        u.GetWindowRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT)]
        u.GetWindowLongW.argtypes = [W.HWND, ctypes.c_int]
        u.SetWindowLongW.argtypes = [W.HWND, ctypes.c_int, ctypes.c_long]
        u.GetAsyncKeyState.restype = ctypes.c_short
        k.OpenProcess.restype = W.HANDLE
        k.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
        self.game = k.OpenProcess(0x100000, False, pid)
        self.root = tk.Tk()
        self.root.withdraw()
        self.pick_up = self.sign(DARK, 0.85, size=15, fg=LIGHT, padx=16, pady=7)
        self.notice = self.sign(YELLOW, 0.9, size=16, fg=YELLOW, padx=22, pady=10, wraplength=760, border=2)
        self.near, self.pressed, self.seen = "", False, time.time()

    def sign(self, background, opacity, size, border=0, **options):
        window = tk.Toplevel(self.root)
        window.overrideredirect(True)
        window.attributes("-topmost", True, "-alpha", opacity)
        window.configure(bg=background)
        window.withdraw()
        label = tk.Label(window, font=("Segoe UI", size, "bold"), bg=DARK, **options)
        label.pack(padx=border, pady=border)
        window.update_idletasks()
        handle = self.user.GetParent(window.winfo_id())
        self.user.SetWindowLongW(handle, -20, self.user.GetWindowLongW(handle, -20) | NO_FOCUS)
        return window, label

    def show(self, sign, text, game_window, height):
        window, label = sign
        if label["text"] != text:
            label.config(text=text)
            window.update_idletasks()
        r = W.RECT()
        self.user.GetWindowRect(game_window, ctypes.byref(r))
        window.geometry(f"+{(r.left + r.right - window.winfo_reqwidth()) // 2}+{r.top + (r.bottom - r.top) * height // 100}")
        window.deiconify()
        window.attributes("-topmost", True)

    def tick(self):
        if self.kernel.WaitForSingleObject(self.game, 0) == 0:
            return self.root.destroy()
        front, owner = self.user.GetForegroundWindow(), W.DWORD()
        self.user.GetWindowThreadProcessId(front, ctypes.byref(owner))
        playing = owner.value == self.pid and os.path.exists(INSIDE)
        self.near = text_of(NEAR) if playing else ""
        if self.near:
            self.show(self.pick_up, "F   " + self.near, front, 68)
        elif self.pick_up[0].winfo_viewable():
            self.pick_up[0].withdraw()
        pressed = bool(self.user.GetAsyncKeyState(KEY_F) & 0x8000)
        if pressed and not self.pressed and self.near:
            ask("pick_up", patience=2)
        self.pressed = pressed
        said = changed(NOTICE)
        if playing and said > self.seen and time.time() - said < NOTICE_LASTS:
            self.show(self.notice, text_of(NOTICE), front, 20)
        elif self.notice[0].winfo_viewable():
            self.notice[0].withdraw()
        self.root.after(40, self.tick)


if __name__ == "__main__":
    signs = Signs(int(sys.argv[1]))
    signs.tick()
    signs.root.mainloop()
