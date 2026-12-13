# 从未知手机建立设备档案

## 先查资料，再选唯一设备

1. 从已有订单型号、设置页面、设备档案、原厂包元数据、维护者文档中找商品型号、产品代号、地区或运营商版本、主板修订、SoC、内核支持架构和存储变体。营销名相同也可能存在不同板卡。资料相互矛盾时列出两种解释及可证伪的读取方式。
2. 识别当前入口。已授权 Android、引导加载器、用户空间 fastboot、独立恢复环境、原生 Linux、可移除介质和厂商专用安装器分别处理。不要要求所有手机都有 ADB、可换卡或某种第三方 Recovery。用户只提供离线文件时先做离线工作。
3. 已授权的 Android 可以使用 `$android-device-inventory`，按其 SKILL.md 获取只读设备和驱动清单。若已有可靠资料或没有该技能，按下文读取最小必要事实。不要把 Android Root、USB 调试授权和引导解锁合并判断。
4. 只有原厂固件、已交付内核或设备树存在决定性缺口时，才在有合法来源的本地副本上使用 `$reverse-engineer-anything`。仅核实硬件识别、文件版本、设备树、内存布局与接口依赖。输出物是证据位置、文件摘要、差异、置信度和还需要实测的项目。工具不可用时用公开源码、已解包的设备树和官方文档交叉验证。无需复制原技能、安装无关工具、读取机密数据或绕过保护。
5. 将临时选机标记只留在执行环境。多台设备时先选唯一目标并将选择传给后续工具。模式切换后重新确认物理端口与设备身份。标识可能变化，不自动采用列表首项。未经授权或设备列表为空时，先处理线缆、驱动、USB 归属或系统确认。

## 只读采样渠道

下列是按需选择的查询，不是必须执行的顺序。实机不存在相应接口时改用该平台支持的等价证据。选择器由执行时获取，命令示意中的大写标记不能直接当成实值。

| 场景 | 证据与解释 |
|---|---|
| 已授权 Android | 用 `adb devices -l` 在本机识别目标，通过 `adb -s TARGET shell getprop PROPERTY` 逐项读取下列公开属性，不收集整份属性表 |
| 已经处于 fastboot | 用 `fastboot devices` 确认目标，再以 `fastboot -s TARGET getvar VARIABLE` 逐项查询。保留退出码，兼顾标准错误中的正常输出。未知变量保持未知 |
| 原生 Linux 已启动 | 核对 `uname -m`、`uname -r`、设备树 model 和 compatible、`findmnt -no SOURCE,FSTYPE,OPTIONS /`、`lsblk -b -o NAME,TYPE,SIZE,FSTYPE,MOUNTPOINTS`。映射设备、循环文件或可移动介质需追到实际来源 |
| 只剩恢复环境 | 分开记录恢复环境内核、可访问的实际分区、原系统资料和数据解密能力。恢复环境使用的设备代号可能是移植者的构建目标 |
| 原生支持外部启动或专用安装器 | 以平台维护者的介质类型、启动优先级、存储容量和板级版本为准。确认电脑系统盘、外接盘与手机导出的存储分别是什么 |
| 无公开原生入口 | 查明是否存在厂商允许的启动方式及匹配内核。缺少时留在兼容性评估，不尝试规避激活、签名、账号或启动锁 |

Android 可按需读取 `ro.product.model`、`ro.product.device`、`ro.product.vendor.device`、`ro.board.platform`、`ro.soc.model`、`ro.product.cpu.abilist`、`ro.build.version.release`、`ro.build.version.security_patch`、`ro.boot.slot_suffix`、`ro.boot.dynamic_partitions`、`ro.virtual_ab.enabled`、`ro.boot.flash.locked` 和 `ro.boot.verifiedbootstate`。某些属性会缺失，需与原厂资料及引导器报告交叉印证。不要从应用支持的 ABI 单独推断启动架构。

fastboot 相关变量按平台支持选择 `product`、`is-userspace`、`current-slot`、`slot-count`、`unlocked`，以及针对已知目标的 `has-slot:PARTITION`、`is-logical:PARTITION`、`partition-size:PARTITION`。容量按字节保存，正确解析十六进制。不使用批量查询导出无关设备标识。

## 支持证据及主机准备

- 先查 [NetHunter Pro 官方设备和安装说明](https://www.kali.org/docs/nethunter-pro/)，另查对应设备维护者的发布版本、硬件修订及问题页。只在普通 Android 支持列表出现，不能推断具备原生 Pro 支持。相同 SoC、同系列商品名或相同 CPU 架构只提供研究线索。
- 区分发布映像、针对整块介质的磁盘镜像、分区镜像、内核与设备树、启动容器、根文件系统压缩档、增量包和证据目录。记录每件材料的原始来源、日期、版本、作用及摘要。暂时不能联网时以可验证的本地记录推进，标注时效。
- Windows、Linux、macOS 对同一 USB 设备的模式切换处理不同。虚拟机和 WSL 场景先检查谁持有设备、重枚举后是否仍转发，保持一个实际写入端。保存文件前解析目录、链接和外置盘真实指向。估算下载、展开、构建、备份和校验同时占用的空间。
- 构建根文件系统优先使用能保留 Linux 所有者、模式、符号链接、文件名大小写与扩展属性的环境。导出时使用保留属性的归档并回读验证。无须把某种宿主系统设成硬性依赖。

适用时查阅 [Android 设备连接](https://developer.android.com/tools/adb)、[引导锁状态](https://source.android.com/docs/core/architecture/bootloader/locking_unlocking)、[fastbootd](https://source.android.com/docs/core/architecture/bootloader/fastbootd) 和 [动态分区](https://source.android.com/docs/core/ota/dynamic_partitions)。
