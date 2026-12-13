# NetHunter Pro 手机技能集

## 下一台手机从这里开始（2026-12-14 更新）

[新设备快速开始](guides/next-phone-quickstart.zh-CN.md) · [三个独立 Skill 一次下载](dist/nethunter-pro-starter.zip) · [本轮维护记录](guides/maintenance-20261214.zh-CN.md)

安装 Skill 新增只读主机检查、原生桌面采样、断线续作和桌面维护经验；应用 Skill 补充旋转布局与实屏验证。另附[Phoc 旋转源码及构建入口](patches/phoc-0.59.0-rotation4/README.zh-CN.md)、[源码包](dist/phoc-0.59.0-rotation4-source.zip)、[窗口布局增量](patches/tool-window-layout/README.zh-CN.md)和[启动会话修复](patches/tool-session/README.zh-CN.md)。保留已有汉化及详细工具教程。

组合 ZIP 中是三个互相独立的技能目录，可解压到 Codex 的 skills 目录；同名旧版先比较和备份。不新增 MCP，不包含跨型号通用镜像或私人连接配置。新机优先复用对应型号的成熟支持，无法保证任意设备一次实刷成功。

新设备安装按[执行 SOP](skills/nethunter-pro-install/references/sop.md)推进，并按[软件清单](skills/nethunter-pro-install/references/software.md)补齐工具。遇到 Hijacker / NetHunter 点不开或中文显示异常，使用[桌面应用修复 SOP](skills/nethunter-pro-install/references/tool-gui.md)。离线验证用 `python -B scripts/verify_release.py --tests`，包含 26 项安装记录、4 项诊断和 7 项 SOP 续作测试。[本次验证范围](verification/install-sop-20261214.json)

这里有三个可以独立安装的 Codex 技能，分别用于 Android 设备清点、原生移动 Linux 安装评估和 Phosh 日常应用开发。每个 ZIP 只包含一个完整的技能目录。

| 任务 | 使用说明和源码 | 下载 |
|---|---|---|
| 读取自己授权的 Android 手机硬件、系统和驱动信息 | [android-device-inventory](skills/android-device-inventory/SKILL.md) | [设备清点 ZIP](dist/android-device-inventory.zip) |
| 判断设备的原生系统支持情况，整理备份、安装步骤和验收证据 | [nethunter-pro-install](skills/nethunter-pro-install/SKILL.md) | [系统安装 ZIP](dist/nethunter-pro-install.zip) |
| 制作中文触屏应用，验证布局、持久化、升级与回退 | [nethunter-pro-app](skills/nethunter-pro-app/SKILL.md) | [应用开发 ZIP](dist/nethunter-pro-app.zip) |

## 安装到 Codex

1. 从上表下载需要的 ZIP，或直接从 `skills/` 取出相应的完整目录。
2. 将技能目录放入 `$CODEX_HOME/skills/`。未指定 CODEX_HOME 时，Windows 默认使用 `%USERPROFILE%\.codex\skills\`，Linux 和 macOS 默认使用 `~/.codex/skills/`。若已有同名技能，先对比内容并备份需要保留的改动。
3. 核对目录层级。以应用开发技能为例，入口应为 `skills/nethunter-pro-app/SKILL.md`。回到 Codex 新会话，使用下方任一示例。

## 调用示例

- `$android-device-inventory` 请只读清点我已授权的手机，整理设备资料和驱动清单，注明未能读取的项目。
- `$nethunter-pro-install` 请先确认这台手机的硬件变体、支持情况和保留数据的恢复方案，只做可行性评估。
- `$nethunter-pro-app` 请做一个中文计数器，支持撤销、保存和重新打开后读回，提供源码与安装包。

## 适用范围

设备清点需要 Python 3.11 或以上和已获机主授权的 Android 调试连接。安装评估与应用生成工具使用 Python 3.10 或以上。接口与语言包因系统版本而异。手机图形应用运行需要 Python、PyGObject、GTK4 和图形会话。

安装技能可以复用已有设备档案。没有现成适配时，应先调查具体硬件和启动条件。技能包不包含刷机镜像、设备专属参数、逆向平台或厂商固件。可选的离线硬件复核流程按需使用已有工具。

## 校验

对照 [SHA256SUMS](SHA256SUMS) 校验 ZIP 和源码。在支持 GNU coreutils 的环境中，可在仓库根目录执行 `sha256sum -c SHA256SUMS`。Windows 可用 `Get-FileHash -Algorithm SHA256 .\dist\nethunter-pro-app.zip` 计算单个文件的摘要。

## 应用简体中文资源

[Hijacker / NetHunter 汉化目录](localization/nethunter-tools-zh-cn/README.md)：131 条译文、显示文字补丁、中文实机截图和验证记录。

[下载 v1.0.0 汉化包](localization/nethunter-tools-zh-cn/dist/nethunter-tools-zh-cn-v1.0.0.zip) · [SHA-256](localization/nethunter-tools-zh-cn/dist/SHA256SUMS.txt)。此目录是已有应用的本地化增量，与上面的 Codex 技能包分开使用。

## 工具使用教程（中文）

[阅读 NetHunter Pro 工具使用教程](guides/nethunter-pro-tools-guide.zh-CN.md)。16 章、900 多行，重点为 Hijacker、NetHunter 工具箱，以及 Nmap、tcpdump、Wireshark/TShark、curl、OpenSSL、文件检查和日志分析。练习使用本机服务与离线样本，并给出结果解释和排错步骤。

## 小米 8 Pro 实机案例

[阅读 equuleus 安装、驱动与验收案例](cases/xiaomi-equuleus-20261214/README.zh-CN.md)。包含电量、声音、相机、传感器、旋转校准、NFC、蓝牙、中文桌面及重启记录，指纹和未通过项目如实保留。
