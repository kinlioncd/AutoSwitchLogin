"""倒计时到点后把屏幕交给登录界面：锁屏（不注销、不关程序），别人可登别的账号。"""
import ctypes
import datetime as dt
import os
import sys
import time
import tkinter as tk

GA_PARENT = 1
GCL_HICON = -14
GCL_HICONSM = -34
SC_CLOSE = 0xF060
MF_BYCOMMAND = 0x0000
MF_GRAYED = 0x0001
MF_ENABLED = 0x0000
NO_CONSOLE = 0xFFFFFFFF

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
user32.GetAncestor.restype = ctypes.c_void_p
user32.GetSystemMenu.argtypes = [ctypes.c_void_p, ctypes.c_bool]
user32.GetSystemMenu.restype = ctypes.c_void_p
user32.GetMenuState.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint]
user32.GetMenuState.restype = ctypes.c_uint
user32.EnableMenuItem.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint]
user32.EnableMenuItem.restype = ctypes.c_int
user32.GetClassLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
user32.GetClassLongPtrW.restype = ctypes.c_void_p
kernel32.ProcessIdToSessionId.argtypes = [ctypes.c_uint, ctypes.POINTER(ctypes.c_uint)]
kernel32.ProcessIdToSessionId.restype = ctypes.c_int
kernel32.WTSGetActiveConsoleSessionId.restype = ctypes.c_uint


def console_is_mine():
    """屏幕是不是被本会话占着。别人账号正用着屏幕时 False，别去抢他的桌面。"""
    session = ctypes.c_uint(0)
    if not kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(session)):
        return True
    console = kernel32.WTSGetActiveConsoleSessionId()
    return console == NO_CONSOLE or console == session.value


def icon_path():
    """exe 里图标被打包进临时目录（sys._MEIPASS），源码运行时用同目录的 clock.ico。"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(base, "clock.ico")
    return path if os.path.exists(path) else None


def report(msg):
    out = sys.stdout or sys.stderr
    if out:
        out.write(msg + "\n")


class App:
    PRESETS = (10, 15, 20, 30)

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("自动切到登录界面")
        self.root.resizable(False, False)
        self.running = False
        self.deadline = 0.0
        self.fire_at = None

        self.status = tk.Label(self.root, text="输入分钟数，点开始", anchor="w")
        self.status.grid(row=0, column=0, columnspan=4, sticky="w", padx=12, pady=(12, 6))

        self.entry = tk.Entry(self.root, width=6, justify="center")
        self.entry.grid(row=1, column=0, columnspan=2, padx=(12, 4), ipady=2)
        self.entry.insert(0, "15")
        tk.Label(self.root, text="分钟").grid(row=1, column=2, sticky="w")
        self.start_btn = tk.Button(self.root, text="开始", width=8, command=self.start)
        self.start_btn.grid(row=1, column=3, padx=(12, 12), ipady=2)

        self.countdown = tk.Label(self.root, text="", anchor="w")
        self.countdown.grid(row=2, column=0, columnspan=4, sticky="w", padx=12, pady=6)

        self.quick = []
        for i, minutes in enumerate(self.PRESETS):
            btn = tk.Button(self.root, text=f"{minutes} 分钟", command=lambda m=minutes: self.fill(m))
            pad = (12, 6) if i == 0 else ((6, 12) if i == len(self.PRESETS) - 1 else 6)
            btn.grid(row=3, column=i, sticky="ew", padx=pad, pady=(0, 12))
            self.quick.append(btn)

        ico = icon_path()
        if ico:
            self.root.iconbitmap(default=ico)

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def hwnd(self):
        wid = self.root.winfo_id()
        return user32.GetAncestor(wid, GA_PARENT) or wid

    def fill(self, minutes):
        self.entry.delete(0, "end")
        self.entry.insert(0, str(minutes))

    def parse(self, text):
        text = text.strip()
        if text.isdigit() and 0 < int(text) <= 1440:
            return int(text)
        return None

    def set_running(self, running):
        self.running = running
        self.start_btn.config(state="disabled" if running else "normal",
                              text="已开始" if running else "开始")
        self.entry.config(state="disabled" if running else "normal")
        for btn in self.quick:
            btn.config(state="disabled" if running else "normal")
        # 标题栏的 X 真的变灰，Alt+F4 也被 WM_DELETE_WINDOW 吞掉
        user32.EnableMenuItem(user32.GetSystemMenu(self.hwnd(), False),
                              SC_CLOSE, MF_GRAYED if running else MF_ENABLED)
        user32.DrawMenuBar(self.hwnd())

    def start(self):
        minutes = self.parse(self.entry.get())
        if minutes is None:
            self.status.config(text="请输入 1-1440 的整数分钟")
            return
        self.deadline = time.monotonic() + minutes * 60
        self.fire_at = dt.datetime.now() + dt.timedelta(minutes=minutes)
        self.set_running(True)
        self.tick()

    def tick(self):
        left = self.deadline - time.monotonic()
        if left <= 0:
            self.fire()
            return
        secs = int(left)
        self.countdown.config(text=(
            f"{secs // 3600:02d}:{secs % 3600 // 60:02d}:{secs % 60:02d} 剩余"
            f" · 将于 {self.fire_at:%H:%M} 触发"))
        self.root.after(200, self.tick)

    def fire(self):
        if console_is_mine():
            user32.LockWorkStation()
            self.countdown.config(text="已锁屏 · 现在可以关闭这个窗口")
        else:
            self.countdown.config(text="你的会话已断开，没去锁别人的屏幕")
        self.set_running(False)

    def on_close(self):
        if not self.running:
            self.root.destroy()

    def selftest(self):
        self.root.update()
        hwnd = self.hwnd()
        assert hwnd, "拿不到窗口句柄"
        assert icon_path(), "找不到 clock.ico（打包要带 --add-data clock.ico）"
        assert user32.GetClassLongPtrW(hwnd, GCL_HICON) or user32.GetClassLongPtrW(hwnd, GCL_HICONSM), \
            "窗口没设图标，任务栏还是默认图"
        self.fill(25)
        assert self.parse(self.entry.get()) == 25
        assert self.parse("abc") is None and self.parse("0") is None and self.parse("9999") is None
        self.set_running(True)
        assert user32.GetMenuState(user32.GetSystemMenu(hwnd, False), SC_CLOSE, MF_BYCOMMAND) & MF_GRAYED, \
            "开始后的关闭按钮没有变灰"
        self.on_close()
        assert self.root.winfo_exists(), "倒计时中窗口被关掉了"
        self.set_running(False)
        assert not user32.GetMenuState(user32.GetSystemMenu(hwnd, False), SC_CLOSE, MF_BYCOMMAND) & MF_GRAYED, \
            "触发后关闭按钮没恢复"
        self.on_close()
        report(f"selftest ok  hwnd={hwnd}")


if __name__ == "__main__":
    app = App()
    if "--selftest" in sys.argv:
        app.selftest()
    else:
        app.root.mainloop()
