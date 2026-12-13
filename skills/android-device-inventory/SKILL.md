---
name: android-device-inventory
description: 通过 ADB 只读采集指定 Android 手机的型号、SoC、内存、存储、屏幕、相机、系统与启动状态。适用于制作手机设备档案、清点驱动与固件、使用 ReA 复核设备证据或调研 Linux 硬件兼容性。也可整理已有采样。
---

# Android 手机信息采集

1. **选定实机。** 首选现有 Android SDK Platform Tools。ADB 同时看到多台设备时，按用户指定的型号和设备代号匹配。无法唯一匹配时，向用户确认目标。脚本接受 `--model`、`--device`、`--transport-id`，对应 `adb devices -l` 中的字段。设备序列号和连接地址只用于 ADB 的内部选机，从证据及反馈中省略。
2. **采集和复核。** 使用 [collect_phone.py](scripts/collect_phone.py) 输出到项目内一个新目录。脚本要求 Python 3.11 或更新版本，支持 Windows、Linux 和 macOS 的 ADB。已有证据时，优先读对应文件及采样日期。用户需要当前状态时再连接实机。
3. **整理档案。** 根据 JSON 和证据说明，分别标注实机采样、Android 声明特性、厂商规格和未验证项。交付设备摘要、采样文件和 SHA-256 清单。对照型号、内核版本、容量单位和采样时间，检查摘要与原始证据是否一致。

在 Windows PowerShell 中可从常规安装位置调用脚本。若 Platform Tools 已在 PATH 或 SDK 目录中，可省略 `--adb`。

```powershell
$skillPath = Join-Path $env:USERPROFILE '.codex\skills\android-device-inventory'
python (Join-Path $skillPath 'scripts\collect_phone.py') --adb '<adb.exe 路径>' --out '.\outputs\phone-inventory'
```

- 基础采集读取已授权的 Android ADB Shell。观察机型、平台、CPU、内存、用户分区、屏幕模式、GPU、相机枚举、传感器、电池状态、Android 系统和引导属性。
- 需要驱动清单时加 `--drivers`。需要比较厂商模块、固件或 HAL 文件时加 `--hash-vendor`，仅对限定目录内可读的文件计算 SHA-256。系统权限不足时记录覆盖范围。
- 已获得用户授权并需要读取受保护的驱动证据时，加 `--root` 使用现有 `su`。以 UID 0 回显确认实际有 Root，未读到时保留基础档案。Root 状态和 Bootloader 状态是独立事实。
- 只使用读取命令。USB 调试和 Root 授权由设备所有者控制。脚本不改写设置、分区或应用，也不会采集 IMEI、账号、无线网络名称、照片和应用数据。
- 需要核对设备树、原厂二进制和公开源码时，阅读 [驱动证据复核](references/driver-evidence.md)。ReA 用于离线分析和对照，无需成为基础采集的依赖。

设备报告要区分标称 RAM、`MemTotal`、采样时 `MemAvailable` 和交换空间。设备标称存储、`/data` 总容量与可用容量分别列出并注明单位。相机 API 的枚举数不代表镜头数。Android 中出现驱动绑定或系统功能声明，只能证明观察到当前状态。其他操作系统的兼容性须有对应环境的实机证据。

## 转入原生系统时

本技能采集的是 Android 当前环境。完成原生系统启动后，不默认 ADB 或 Android 的 HAL 仍存在；按实际桌面和已有授权通道继续采样。把原机清单作为对照，逐项记录 Linux 驱动绑定、服务响应和真实功能。不要把 Android 声明的功能直接填成新系统通过，也不要把原机校准、安全存储或用户配置放入通用发布包。
