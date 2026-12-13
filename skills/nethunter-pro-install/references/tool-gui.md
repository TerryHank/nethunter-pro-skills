# Hijacker 与 NetHunter 启动和简体中文修复

用于原生 Linux 上已安装的桌面应用。先确认平台、安装来源、版本和真实入口。可在已有系统中直接修复这一层。验收只操作窗口、菜单、文件选择器与可离线验证的显示状态。用户请求的系统安装和硬件验收仍按[主流程](sop.md)推进。

## 从用户实际点开的入口复现

1. 在当前桌面用户会话里查应用 ID、实际生效的 `.desktop`、`Exec`、`TryExec`、`DBusActivatable`，依次确认包版本、启动器、Python 解释器、UI 文件、图标、翻译目录以及文件归属与哈希。检查用户目录的同名入口是否覆盖系统入口。选择与软件包实际版本一致的测试靶点。
2. 已有图形自动化时使用同一应用图标，捕获窗口、进程退出状态和本次 stderr。密钥、密码、USB 序列号和应用连接配置留在设备私有环境。需要 sudo 交互时由机主在设备侧确认。终端诊断用来定位差异，最终回到真实图标验收。
3. 按报错命中下表的最小检查。缺依赖再按[软件清单](software.md)补齐当前发行版里的对应包。一次只改变一个能解释故障的变量，保留复现日志和原件。

| 报错或现象 | 第一轮诊断与处理 |
|---|---|
| 图标消失、点开毫无反应或 `File not found` | 核对有效入口、依赖与 `Exec` 目标。对候选文件跑 `desktop-file-validate`。有启动器叠加时先定位哪个实际生效，再处理对应文件 |
| `ModuleNotFoundError: gi`、GI namespace unavailable | 用实际解释器确认 Python、PyGObject、Gtk/Adw namespace 与主版本。先模拟安装对应的发行版依赖。按应用真实需要选择 GTK 3 或 GTK 4 和对应 GIR |
| `glycin` SVG 加载失败、`ensure_surface_for_gicon` 中止 | 核对应用文件是否完好，以及提权后实际 UID、HOME、`XDG_RUNTIME_DIR` 与显示身份。已实测的 K30 案例由提权后的 HOME 仍指向普通用户触发，切到 root HOME 即解决。保留图片沙箱，验证原版和译后窗口都能加载图标 |
| `Error creating proxy: The connection is closed` 或退出卡住 | 查发起代理的进程 UID，检查是否误继承普通用户总线或临时目录。现有 root GTK 程序的可回退修复是使用 root 所有的 HOME、独立运行目录和独立 D-Bus，会话只连接当前已确认的显示 socket。只调整所需可信环境变量，保留应用 stderr 与退出码。D-Bus 握手管道的写端应随启动阶段结束关闭，避免交给长驻日志进程 |
| GTK 主循环仍在跑但黑屏，日志含 `VK_ERROR_DEVICE_LOST` | 先查真实图形后端与驱动日志。若该版本实际支持用 OpenGL 且作为对照已证实有效，优先在本应用入口局部设置并通过真正图标重测。确认窗口能关掉及系统能正常重启 |
| 英文回退、混合文本或标签切换后错误 | 确认实际运行版本、语言环境、域名与 `.mo` 位置。按下一节核对 GtkBuilder、Python 词条、动态状态以及窗口尺寸。桌面语言环境和应用自身译文分别验证 |

启动器与会话修复可参考[已实测会话辅助脚本](https://github.com/TerryHank/nethunter-pro-skills/tree/main/patches/tool-session)。其中路径、UID、应用 ID 与该案例绑定。部署前对照当前设备，先备份改动对象和权限，需要提权时沿用用户已批准的登录方式。相关机制见 [D-Bus 会话文档](https://dbus.freedesktop.org/doc/dbus-run-session.1.html)。

## 应用简体中文并检查版本差异

1. 先独立取得当前版本的正常启动结果，再对照[本项目公开汉化包](https://github.com/TerryHank/nethunter-pro-skills/tree/main/localization/nethunter-tools-zh-cn)的基线核对真实应用的 Python/UI 文件。已测试配对为 Hijacker 1.2 和 NetHunter 1.9.2。逐个对照 `supported-sources.json` 的原件哈希。若版本或摘要不同，从该版本源码提取相关可见文本，重做翻译补丁并更新对应清单。
2. 使用应用原有域，或为该应用单独准备 gettext 域。确保界面标记为可翻译，GtkBuilder 在装入 UI 前绑定同一域，Python 的显示字符串和动态状态来自同一译文。用在程序判断中的内部状态、资源 ID、路径、参数或原始输出匹配词保持稳定。若旧版本按按钮显示文字比较，验证翻译后两侧取同一译文，或在 GUI 行为保持一致的前提下改用内部状态。
3. 对实际源码副本先做补丁 dry-run。使用仓库零上下文 Git 补丁时用 `git -c core.autocrlf=false apply --check --unidiff-zero <补丁>`，核对落点和换行方式。应用后复核预期摘要。用 `msgfmt --check --check-format -o <输出.mo> <输入.po>` 校验并编译，核对格式占位符、编码、域以及指定语言目录。Python 用语法检查，UI 用目标 GTK 版本加载检查。保留 `.po`、`.mo`、最小补丁、原件摘要和回退步骤。[GNU msgfmt](https://www.gnu.org/software/gettext/manual/html_node/msgfmt-Invocation.html) [GtkBuilder](https://docs.gtk.org/gtk4/class.Builder.html)
4. 候选在本地副本无差异后，按受影响的文件范围部署，核对实际路径、权限、摘要和包版本。发现横屏裁切、字变小或按钮无法触达时读回物理模式、逻辑缩放和实际窗口尺寸；检查 GtkBuilder 固定高度、滚动容器及换行，仅修改需要的布局。可参考[中文基线上的布局增量](https://github.com/TerryHank/nethunter-pro-skills/tree/main/patches/tool-window-layout)。

## 验收和留档

- 两个应用分别从桌面图标打开、关闭并重新打开，确认没有崩溃、代理报错或残留进程。用窗口截图和脱敏 stderr 分别保存证据。若只测了一个应用，另一项保留未测。
- 简体中文下逐项检查页签、主要按钮、长中文提示、文件对话框和动态状态。开始/停止的显示往返可在 UI 样本里模拟，不启用后端功能。确认窄窗口和横竖屏滚动，在实际桌面入口重测。
- 日后升级重新比对包版本、真实入口和原文件摘要。回退只恢复本次涉及的启动器、UI 或译文，保留后来由软件包更新的其他文件。记录成功的版本、修改文件、已实测的界面和仍待处理的报错。已装系统的一项界面修复不自动要求重刷。
