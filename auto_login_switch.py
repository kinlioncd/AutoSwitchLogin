"""倒计时到点后把屏幕交给登录界面：锁屏（不注销、不关程序），别人可登别的账号。"""
import ctypes
import datetime as dt
import os
import subprocess
import sys
import time
import tkinter as tk
import winreg

GA_PARENT = 1
GCL_HICON = -14
GCL_HICONSM = -34
SC_CLOSE = 0xF060
MF_BYCOMMAND = 0x0000
MF_GRAYED = 0x0001
MF_ENABLED = 0x0000
NO_CONSOLE = 0xFFFFFFFF
TH32CS_SNAPPROCESS = 0x2
PROCESS_ALL_ACCESS = 0x1F0FFF  # Win11 的任务管理器拒绝只给 TERMINATE 的句柄（实测 err=5），必须给全权限
KILL_INTERVAL = 0.2  # 跟 tick 一样密，任务管理器最多闪一下就没掉
POLICY_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System"
POLICY_VALUE = "DisableTaskMgr"

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
shell32 = ctypes.windll.shell32

shell32.IsUserAnAdmin.restype = ctypes.c_bool
shell32.ShellExecuteW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
                                  ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_int]
shell32.ShellExecuteW.restype = ctypes.c_void_p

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
kernel32.CreateToolhelp32Snapshot.argtypes = [ctypes.c_uint, ctypes.c_uint]
kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_ssize_t
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
kernel32.OpenProcess.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_uint]
kernel32.OpenProcess.restype = ctypes.c_void_p
kernel32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
kernel32.TerminateProcess.restype = ctypes.c_int


class ProcessEntry32W(ctypes.Structure):
    # 实测偏移：pid 在第 3 个字段（偏移 8），不是文档里写的 th32Priority 之后
    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("cntUsage", ctypes.c_uint32),
        ("th32ProcessID", ctypes.c_uint32),
        ("th32Priority", ctypes.c_int32),
        ("th32DefaultHeapID", ctypes.c_void_p),
        ("th32ModuleID", ctypes.c_uint32),
        ("cntThreads", ctypes.c_uint32),
        ("th32ParentProcessID", ctypes.c_uint32),
        ("th32PriClassBase", ctypes.c_int32),
        ("th32Flags", ctypes.c_uint32),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


kernel32.Process32FirstW.argtypes = [ctypes.c_ssize_t, ctypes.POINTER(ProcessEntry32W)]
kernel32.Process32NextW.argtypes = [ctypes.c_ssize_t, ctypes.POINTER(ProcessEntry32W)]


def taskmgr_pids():
    """正在运行的 taskmgr.exe 的 pid 集合。"""
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == -1:
        return set()
    entry = ProcessEntry32W()
    entry.dwSize = ctypes.sizeof(ProcessEntry32W)
    pids = set()
    scan = kernel32.Process32FirstW(snap, ctypes.byref(entry))
    while scan:
        if entry.szExeFile.lower() == "taskmgr.exe":
            pids.add(entry.th32ProcessID)
        scan = kernel32.Process32NextW(snap, ctypes.byref(entry))
    kernel32.CloseHandle(snap)
    return pids


def kill_taskmgr(pids=None):
    """把正在跑的任务管理器关掉 —— Win11 的任务栏右键绕过策略（实测），所以只能进程级拦。
    pids 给了就只关那批（自测用，别碰用户自己开的窗口）。"""
    target = taskmgr_pids() if pids is None else pids & taskmgr_pids()
    for pid in target:
        handle = kernel32.OpenProcess(PROCESS_ALL_ACCESS, 0, pid)
        if handle:
            kernel32.TerminateProcess(handle, 1)
            kernel32.CloseHandle(handle)
    return target


def is_admin():
    return shell32.IsUserAnAdmin()


def taskmgr_policy_on():
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, POLICY_KEY) as key:
            return winreg.QueryValueEx(key, POLICY_VALUE)[0] == 1
    except OSError:
        return False


def set_taskmgr_policy(disabled):
    """HKLM 机器级策略（要管理员）。禁用中从 Win+R、双击 taskmgr 都会被系统挡下；
    注意机器级会影响这台电脑上的所有用户账号。"""
    key = winreg.CreateKey(winreg.HKEY_LOCAL_MACHINE, POLICY_KEY)
    winreg.SetValueEx(key, POLICY_VALUE, 0, winreg.REG_DWORD, 1 if disabled else 0)
    winreg.CloseKey(key)


def ensure_elevated():
    """启动时提权一次（一次 UAC），之后开始/锁屏恢复都不用再弹窗。
    HKCU 的 Policies\\System 被系统 ACL 挡着只能读，所以只能走 HKLM。"""
    if is_admin() or "--selftest" in sys.argv:
        return
    args = " ".join(f'\"{a}\"' for a in sys.argv[1:])
    if getattr(sys, "frozen", False):
        target, params = sys.executable, args
    else:
        target, params = sys.executable, f'\"{os.path.abspath(__file__)}\"' + (f" {args}" if args else "")
    if shell32.ShellExecuteW(None, "runas", target, params, None, 1) > 32:
        sys.exit(0)
    report("没拿到管理员权限：不能禁用任务管理器，这次不启动")
    sys.exit(1)


def restore_if_stale():
    """上次进程被强杀没来得及恢复的话，启动时顺手把禁用状态清掉。"""
    if is_admin() and taskmgr_policy_on():
        set_taskmgr_policy(False)
        report("清掉了上次残留的任务管理器禁用状态")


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
        self.last_kill = 0.0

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

        # 布局算完就把尺寸冻住：之后的倒计时文案不许把窗口撑大
        self.root.update()
        self.root.grid_propagate(False)
        self.root.geometry(f"{self.root.winfo_width()}x{self.root.winfo_height()}")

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
        set_taskmgr_policy(True)
        kill_taskmgr()
        self.last_kill = time.monotonic()
        self.set_running(True)
        self.tick()

    def tick(self):
        now = time.monotonic()
        left = self.deadline - now
        if left <= 0:
            self.fire()
            return
        secs = int(left)
        self.countdown.config(text=(
            f"{secs // 3600:02d}:{secs % 3600 // 60:02d}:{secs % 60:02d} 剩余"
            f" · 将于 {self.fire_at:%H:%M} 触发"))
        self.root.after(200, self.tick)
        # 先排好下一轮再拦，拦截万一出错也不会把倒计时断掉
        if now - self.last_kill >= KILL_INTERVAL:
            self.last_kill = now
            kill_taskmgr()

    def fire(self):
        set_taskmgr_policy(False)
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

        # tick 真跑一轮：拦一次任务管理器，倒计时还得继续，而且窗口尺寸不许变
        size = (self.root.winfo_width(), self.root.winfo_height())
        self.set_running(True)
        self.deadline = time.monotonic() + 60
        self.fire_at = dt.datetime.now() + dt.timedelta(minutes=1)
        self.last_kill = 0.0
        self.status.config(text="清掉了上次残留的任务管理器禁用状态")
        self.tick()
        self.root.update()
        assert "剩余" in self.countdown.cget("text"), "tick 没更新倒计时显示"
        assert self.running, "tick 跑完之后倒计时状态没了"
        assert (self.root.winfo_width(), self.root.winfo_height()) == size, \
            f"开始之后窗口尺寸变了：{size} → {(self.root.winfo_width(), self.root.winfo_height())}"
        self.set_running(False)

        # 任务管理器：策略写 1 要读回 1、写回 0 要读回 0；再真开一个，确认检测认得、并且能关掉
        assert not taskmgr_policy_on(), "启动时没清掉残留的禁用状态"
        fresh = set()
        if is_admin():
            set_taskmgr_policy(True)
            assert taskmgr_policy_on(), "注册表写 HKLM DisableTaskMgr=1 没生效"
            set_taskmgr_policy(False)
            assert not taskmgr_policy_on(), "注册表写回 0 没生效"

            before = taskmgr_pids()
            subprocess.Popen(["taskmgr.exe"])
            for _ in range(40):
                fresh = taskmgr_pids() - before
                if fresh:
                    break
                time.sleep(0.1)
            assert fresh, "开起来的任务管理器没被检测到（Win11 的进程名变了？）"
            kill_taskmgr(fresh)
            for _ in range(40):
                if not taskmgr_pids() & fresh:
                    break
                time.sleep(0.1)
            assert not taskmgr_pids() & fresh, "关不掉自己开的任务管理器（Win11 的 UI 保护？提权也不行？）"
        else:
            report("非管理员：跳过策略读写和「开+关任务管理器」自测（提权跑 --selftest 才有完整自测）")

        assert not taskmgr_policy_on(), "自测把禁用状态留在了注册表里"
        self.on_close()
        report(f"selftest ok  hwnd={hwnd}  任务管理器检测+关掉={sorted(fresh)}")


if __name__ == "__main__":
    ensure_elevated()
    restore_if_stale()
    app = App()
    if "--selftest" in sys.argv:
        app.selftest()
    else:
        app.root.mainloop()
