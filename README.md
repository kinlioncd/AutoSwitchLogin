# AutoSwitchLogin（自动切到登录界面）

倒计时到点之后，把屏幕交给 Windows 11 的登录界面：**不注销、不关闭正在运行的程序**。

## 它做什么

- 设一个倒计时（单位：分钟），到点调用 `LockWorkStation()`，弹出登录界面
- 你的会话只是**断开**而不是注销：所有正在运行的程序继续跑，别人可以从登录界面选另一个账号登进来用这台机器
- 你重新登回自己的账号，这个程序还在，可以直接关掉

## 为什么不用注销

注销会杀掉你正在跑的东西（下载、编译、未保存的文档）。锁屏只是把会话断开，程序不死，屏幕让出去给别人用。

## 用法

1. 双击 `dist/AutoSwitchLogin.exe`（Windows 11，无需安装运行环境，单文件约 9MB）
2. 输入框默认是 15 分钟。下面 10 / 15 / 20 / 30 四个快捷按钮**只是把数字填进输入框**，还是要点「开始」才会开始倒计时
3. 开始后：「开始」和快捷按钮变灰、输入框只读，标题栏的关闭按钮 `×` 会灰掉、Alt+F4 也没用 —— 界面里没法取消，也没法关闭（真要进一步只能从任务管理器结束进程）
4. 到点自动锁屏，出现登录界面；此时窗口重新变回可以关闭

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
