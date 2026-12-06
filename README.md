# Studio Brightness Tray

> 一个跨平台的小工具：在 **Windows / macOS / Linux** 的系统托盘（菜单栏 / 状态栏）里，像调节音量一样调节 **Apple Studio Display** 的亮度。

![platforms](https://img.shields.io/badge/platforms-Windows%20%7C%20macOS%20%7C%20Linux-blue)
![python](https://img.shields.io/badge/python-3.9%2B-green)

## 为什么需要它

Apple Studio Display 在 Windows 上不暴露标准的 DDC/CI 亮度接口，系统设置里也没有亮度滑块。它的亮度实际是通过 **USB HID 私有协议**控制的。本项目实现了这个协议，并把亮度控制做成了原生托盘体验：

- 🖱️ 点击托盘图标弹出简洁的亮度面板（太阳图标 + 百分比 + 滑块）
- 🎚️ 拖动滑块时亮度**实时渐变**，且拖动过程流畅不卡顿
- ⚙️ 右键菜单支持亮度 ±10%、开机自启、退出
- 🖤 面板跟随系统深/浅色主题，纯白太阳图标，高 DPI 清晰锐利
- 🔄 单实例运行，Explorer 重启后自动恢复托盘图标

## 支持平台

| 平台 | 托盘实现 | 状态 |
|------|----------|------|
| Windows 10/11 | 原生 Win32 自绘托盘（无第三方 GUI 依赖） | ✅ 完整支持，可打包为独立 exe |
| macOS | 原生 Cocoa 菜单栏（pyobjc） | ✅ 支持 |
| Linux | AppIndicator3 状态栏（PyGObject） | ✅ 支持 |

亮度控制核心基于 `hidapi`，三个平台共用同一套协议实现。

## 安装

### Windows（推荐使用 exe）

直接下载 Releases 里的 `StudioBrightnessTray.exe`，双击运行即可，无需安装 Python。首次运行后可在右键菜单开启「开机自启」。

### 从源码运行

```bash
pip install hidapi

# Windows（托盘）
python main.py

# macOS（菜单栏）
pip install pyobjc-framework-Cocoa
python main.py

# Linux（状态栏）
sudo apt install python3-gi gir1.2-appindicator3-0.1 libhidapi-hidraw0
pip install hidapi
python main.py
```

命令行模式（适合脚本 / 调试）：

```bash
python main.py get        # 读取当前亮度
python main.py set 60     # 设置为 60%
python main.py up 10      # 调高 10%
python main.py down 10    # 调低 10%
```

## 打包为独立 exe（Windows）

```bash
pip install pyinstaller
python build_exe.py
```

产物在 `dist/StudioBrightnessTray.exe`，单文件、自带图标，可直接分发。

## Lume 控制中心集成（便携版）

如果使用 [Lume](https://github.com/HloongDev/Lumedesktop)，可以让 Lume 控制中心自带的「显示器亮度」滑块直接控制 Studio Display（Lume 原生只支持 DDC/CI 和 WMI，对 Studio Display 无效）。

无需改 Lume 任何文件，仓库 `portable/` 下提供了单文件便携安装器：

```
StudioBrightnessLumeSetup.exe              # 一键安装（自动探测 Lume 目录）
StudioBrightnessLumeSetup.exe status       # 查看安装状态
StudioBrightnessLumeSetup.exe uninstall    # 完整卸载，还原所有改动
```

安装内容（无需管理员权限）：

1. **桥接服务** `StudioBrightnessBridge.exe` 安装到 `%LOCALAPPDATA%\StudioBrightnessBridge`，注册开机自启并启动。服务通过 USB HID 读写亮度，对外提供 `127.0.0.1:37821` HTTP 接口和文件通道。
2. **Dock 置顶托盘** `LumeDockTop.exe` 安装到同一目录并注册自启。托盘图标一键开关「Dock 总在最前面」，开启后 Lume 桌面 Dock（含毛玻璃底板）浮于所有窗口之上；状态保存在 `dock_top.txt`。
3. **dxva2 代理 DLL** 放到 Lume 目录。Lume 调用 `GetMonitorBrightness` / `SetMonitorBrightness` 时被代理拦截并转发给桥接服务。若目录已有同名 DLL 会先备份为 `.backup`。

安装完成后重启 Lume，控制中心亮度滑块即生效。构建方式：`python build_portable.py`（需要 PyInstaller 与 TinyCC）。

### Dock 始终置顶的实现

Lume 会主动把桌面 Dock 压回应用窗口之下，并且其窗口过程（`WM_WINDOWPOSCHANGING`）会改写一切外部置顶调用，普通 `SetWindowPos(HWND_TOPMOST)` 无效。代理 DLL 因此在 Lume 进程内做了两件事：

1. **子类化 Dock 窗口**：通过 `WH_GETMESSAGE` 钩子进入 Dock 窗口线程，替换窗口过程；开关开启时拦截 `WM_WINDOWPOSCHANGING` 并强制 `HWND_TOPMOST`，绕过 Lume 的层级重写，另由 watcher 线程每秒补偿置顶。
2. **IAT Hook**：patch 全进程模块导入表中的 `user32!SetWindowPos`，丢弃针对 Dock 窗口的降层调用作为双重保险。

关闭开关时恢复原窗口过程与正常层级，行为与 Lume 原生完全一致。

## 工作原理

Studio Display 通过 USB 暴露一个厂商自定义的 HID 接口（VID `0x05AC`、interface `7`）。向其发送 7 字节的 Feature Report（Report ID `1` + 4 字节小端亮度原值 + 2 字节填充）即可设置亮度，读取同名 Report 可获取当前亮度。

亮度原值范围 `400 ~ 60000` 线性映射到 `0% ~ 100%`。程序持有常开的 HID 句柄，并把写入放到后台线程、合并连续请求，因此拖动滑块时既能实时反映亮度变化，又不会阻塞 UI。

## 项目结构

```
studio-brightness-tray/
├── main.py             # 统一入口，按平台分发
├── brightness_core.py  # 跨平台亮度核心（HID 协议）
├── tray_win.py         # Windows 原生托盘
├── tray_mac.py         # macOS 菜单栏
├── tray_linux.py       # Linux 状态栏
├── lume_bridge.py      # Lume 桥接服务（HTTP + 文件通道）
├── LumeDockTop.py      # Dock 置顶托盘开关
├── dxva2_proxy.c       # dxva2 代理 DLL（亮度转发 + Dock 置顶 hook）
├── portable_setup.py   # Lume 集成单文件安装器
├── build_bridge.py     # 桥接服务打包脚本
├── build_proxy.py      # 代理 DLL 构建脚本
├── build_dock_top.py   # Dock 置顶托盘打包脚本
├── build_portable.py   # 便携安装器打包脚本
├── portable/           # 便携版发行包（zip）
├── assets/             # 图标资源
├── build_exe.py        # Windows 托盘打包脚本
└── README.md
```

## 许可

MIT License - 自由使用、修改与分发。
