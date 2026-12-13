# 下一台手机安装 NetHunter Pro：快速开始

更新：2026-12-14。目标是减少重复调查、保留已知正常基线、安装后一次完成约定范围的验证；不是“任何手机一遍必成”的刷机包。Kali 仍只为部分设备提供原生支持，每次按[官方支持与安装说明](https://www.kali.org/docs/nethunter-pro/)和当前板型维护者资料确认。

## 1. 安装技能

下载仓库 `dist/` 中需要的 ZIP，解压到 Codex 的 skills 目录。未自定义 CODEX_HOME 时，Windows 是 `%USERPROFILE%\.codex\skills\`，Linux/macOS 是 `~/.codex/skills/`。同名旧技能先比较并备份；不要多套一层目录。

只下载一次可用[三个 Skill 组合 ZIP](../dist/nethunter-pro-starter.zip)，解压后是三个独立目录。也可按需单独下载：

| 技能 | 用途 | 下载 |
|---|---|---|
| [nethunter-pro-install](../skills/nethunter-pro-install/SKILL.md) | 原生系统识别、安装、驱动与桌面验收、故障续作 | [ZIP](../dist/nethunter-pro-install.zip) |
| [android-device-inventory](../skills/android-device-inventory/SKILL.md) | Android 阶段只读清点，可按需调用 | [ZIP](../dist/android-device-inventory.zip) |
| [nethunter-pro-app](../skills/nethunter-pro-app/SKILL.md) | Phosh 普通触屏应用、中文、布局、持久化和发布 | [ZIP](../dist/nethunter-pro-app.zip) |

本次未新增 MCP。可选的现有逆向工具保持独立，基础安装流程不依赖它。

## 2. 在新会话直接这样说

> 使用 $nethunter-pro-install，从现有连接自动识别我的手机，复用该型号已发布的适配和现有资料，帮我完成 NetHunter Pro 原生安装、中文桌面和所需硬件验收。先读已有授权与数据保留要求，集中确认真正缺失的信息，保留正常启动基线、源码和回退材料。

补充是否保留原系统/个人数据，以及你真正需要的功能。只在设备信息影响方案、个人动作必须现场完成或操作影响超出现有授权时再补问。密码、密钥和设备安全存储留在私有环境，不写到公开 issue 或配置模板。

## 3. 自动流程及验证

| 阶段 | 代理要完成的工作 | 验证依据 |
|---|---|---|
| 识别与选路 | 确认唯一设备、变体、当前系统、官方/社区/研究路线 | 当前采样与对应板型发布说明，不靠型号相似 |
| 主机准备 | 只读检查工具、磁盘和已有任务；按实际缺项准备 | 工具可用、构建空间、原件与校验可复用 |
| 备份及恢复 | 记录已覆盖和未覆盖数据，确认约定恢复入口 | 原件摘要、独立副本与真实恢复能力 |
| 映像和落点 | 对照架构、分区/槽位、压缩后展开长度和材料来源 | inspect/review 加发布说明人工复核 |
| 试启动与安装 | 从正常基线逐步推进，记录每次实际动作 | 内核→PID 1→根来源→桌面→持久性，不只看工具返回 |
| 桌面与硬件 | 中文、触摸、旋转、网络、供电及所需外设 | 实测、模拟、部分通过和未测分别标注 |
| 收尾 | 保存当前加载版本、源码、证据和回退；清理临时测试 | 归档摘要、读回和机主反馈 |

Skill 中的两个新增只读脚本只提供诊断，不增加统一刷机门槛：电脑上运行 `host_check.py --workspace <已有工程>`；进入原生系统后，把 `desktop_probe.py` 传到目标并以现有桌面用户执行。脚本不会远程连接、刷写、唤醒、解锁或更改显示。

## 4. 已吸收的实机经验

- 横竖屏文字变小先区分输出 scale 和应用 scale-to-fit；修复过大的 GTK 最小布局，再核对同一字形大小。
- root GTK 启动要核对 HOME、运行目录、Wayland 和 D-Bus 身份；不靠关闭图片沙箱解决加载错误。
- 中文翻译同步 Python、GtkBuilder 和动态状态比较，升级后重新匹配源码。
- 动画要测实际呈现和首帧延迟，快速反向保留速度，并让机主确认观感。
- 免密 sudo、自动登录和锁屏偏好按当前机主授权选择，不从旧手机自动复制。
- 已验证的[Phoc 旋转补丁](../patches/phoc-0.59.0-rotation4/README.zh-CN.md)固定了源码版本，供匹配环境选用，不是所有新机的默认组件。

修复详情见[本轮维护记录](maintenance-20261214.zh-CN.md)。系统装好后的工具学习见[详细中文工具教程](nethunter-pro-tools-guide.zh-CN.md)，汉化资源见[汉化目录](../localization/nethunter-tools-zh-cn/README.md)。

## 5. 什么可以承诺

可以复用流程、来源、补丁、检查工具和可恢复的正常基线，减少本工程已遇到的重复问题。不能用离线测试或单台手机的通过记录保证另一型号的引导、显示、基带、相机或电源全部可用；没有成熟内核支持时，工作仍属于移植。

## 可参考的实机适配

[小米 8 Pro / equuleus 案例](../cases/xiaomi-equuleus-20261214/README.zh-CN.md)记录已验证版本和未完成的硬件。新手机先比对板型和内核支持，再选择路线。案例中的原厂固件与校准仅在对应手机提取。

## 安装、修复与续作 SOP

执行前按[软件清单](../skills/nethunter-pro-install/references/software.md)盘点工具与实际工作卷，选择[执行路线](../skills/nethunter-pro-install/references/sop.md)。已有案例先查现场和最近的回执，用 `sop_progress.py review` 找到尚待核实的动作，再完成本轮验收。Hijacker 或 NetHunter 启动、图形会话和简体中文问题走[桌面应用修复 SOP](../skills/nethunter-pro-install/references/tool-gui.md)。
