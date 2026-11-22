# AutoSwitchLogin（自动切到登录界面）

倒计时到点之后，把屏幕交给 Windows 11 的登录界面：**不注销、不关闭正在运行的程序**。

## 它做什么

- 设一个倒计时（单位：分钟），到点调用 `LockWorkStation()`，弹出登录界面
- 你的会话只是**断开**而不是注销：所有正在运行的程序继续跑，别人可以从登录界面选另一个账号登进来用这台机器
- 你重新登回自己的账号，这个程序还在，可以直接关掉

## 为什么不用注销

注销会杀掉你正在跑的东西（下载、编译、未保存的文档）。锁屏只是把会话断开，程序不死，屏幕让出去给别人用。

## 用法

1. 双击 `dist/AutoSwitchLogin.exe`（Windows 11，无需安装运行环境，单文件约 9MB）——启动会弹一次 UAC，点「是」
2. 输入框默认是 15 分钟。下面 10 / 15 / 20 / 30 四个快捷按钮**只是把数字填进输入框**，还是要点「开始」才会开始倒计时
3. 点「开始」时如果任务管理器正开着，会被顺手关掉
4. 开始后：「开始」和快捷按钮变灰、输入框只读，标题栏的关闭按钮 `×` 会灰掉、Alt+F4 也没用；窗口尺寸不会变，界面只在下面那行显示倒计时。期间任务管理器不许运行 —— `Ctrl+Shift+Esc`、Win+R 里的 `taskmgr`、双击 `taskmgr.exe` 都会被告知已禁用，右键任务栏调出来的也会被立刻关掉
5. 期间用任务管理器的「结束任务」也杀不掉这个窗口：它跑在提权上下文里，普通权限的任务管理器会拒绝访问
6. 到点自动锁屏，出现登录界面；此时窗口重新变回可以关闭，任务管理器也恢复正常

## 怎么挡住任务管理器

两层，因为单靠策略不够：

1. **机器级策略**：写 `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System\DisableTaskMgr`，`Ctrl+Shift+Esc`、Win+R、双击 `taskmgr.exe` 都会被告知已禁用。要管理员 —— 这就是启动那一次 UAC。不用 `HKCU` 的同一把键是因为 Windows 把 `HKCU\...\Policies\System` 的 ACL 设成当前用户只能读（防恶意软件），普通权限写不进去。
2. **进程级拦截**：倒计时期间每 0.2 秒把 `taskmgr.exe` 终止掉。实测 Win11 右键任务栏那条能绕过策略（策略只挡快捷键、Win+R、双击），所以必须靠这一层；已经开着的窗口也靠这一层关。Win11 的任务管理器拒绝只带 `PROCESS_TERMINATE` 的句柄（实测 `ERROR_ACCESS_DENIED`），必须用 `PROCESS_ALL_ACCESS`，而这也只有提权才拿得到。

两个后果，都是有意这么定的：

- **策略是机器级的，会影响这台电脑上所有用户账号**，包括别人登进去的那个账号，倒计时期间那边也没有任务管理器
- 如果这个程序被强杀（来不及恢复），禁用状态会留在注册表里；**下次启动这个程序会顺手把它清掉**
- 拦截只在倒计时期间跑：没点「开始」的时候不动任务管理器

## 一个边界

如果你在倒计时期间**已经手动切到别的账号**，到点时检测到你的会话已断开，就什么都不做：不会去抢别人正在使用的屏幕。

## 从源码打包

```bash
pip install pyinstaller pillow
python make_icon.py          # 生成 clock.ico（16/24/32/48/64/128/256 全尺寸）
python -m PyInstaller --noconfirm --onefile --windowed --name AutoSwitchLogin \
  --icon=clock.ico --add-data "clock.ico;." auto_login_switch.py
```

产物在 `dist/AutoSwitchLogin.exe`。

## 自测

```bash
python auto_login_switch.py --selftest
```

验证图标已生效、倒计时期间窗口关不掉、输入框只接受 1-1440 的整数分钟。**不会真的锁屏**，可以放心跑。
