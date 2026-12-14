# 复现与落点

这套材料针对 equuleus 的已验证 5.12.15 基线。原厂 Android 中的 HAL、其他机型和其他内核 ABI 需要重新评估。案例没有提供跨设备通用刷机包。

[v6 前置与红外相机](v6/README.zh-CN.md)使用下面的 v5 作为输入。v6 的设备树、CAMSS、前后相机模块和本机配置需要配套更新。

## v5 编译与镜像

1. 取 SDM845 Linux 提交 `e4e9e58aa623cd23295fef29ee66b491a53224cd`，将 `source/baseline-kernel.config` 作为初始配置，使用 AArch64 GCC 11 和 `ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-` 执行 `olddefconfig modules_prepare`。本案例没有重新编译全部内核，缺失的专用触控、面板源码仍由机主的已有启动基线提供。
2. 内核配置启用模块 `BT_RFCOMM`、`BT_BNEP`、`NFC_NXP_NCI`、`NFC_NXP_NCI_I2C`，以及 `BT_RFCOMM_TTY`。蓝牙模块从基础内核的 `net/bluetooth/rfcomm`、`net/bluetooth/bnep` 目录构建。NFC 核心从 `drivers/nfc/nxp-nci` 构建，I²C 部分使用 `source/proto5/i2c.c`。
3. 外部模块源分别在 `source/cam`、`source/proto5`、`source/eqperiph` 和 `source/local`。CAMSS 从 Linux v5.15 回移，IMX363 与 CCI 辅助函数按 5.12 的 V4L2 API 调整。WCD934x 的基础文件来自上述内核提交，应用 `source/wcd934x-sido.patch` 后，以 `wcd934x.o` 和 `wcd-clsh-v2.o` 组成外部 `snd-soc-wcd934x` 模块。
4. `source/reference-board-builder.py --case <本机案例目录> --kernel-source <内核源码目录>` 展示完整设备树增量和组装经过，输入遵循本工程的 `build` 文件布局。它的 v3 输入仍是机主私有基线。也可用 `dtc -I dts -O dtb -o equuleus-v5.dtb board/equuleus-v5.dts` 重编设备树。
5. 离线组装不访问手机，示例为 `python runtime/assemble_boot.py --baseline <equuleus-v3.img> --dtb board/equuleus-v5.dtb --modules modules --output <新的输出.img>`。本次独立组装所得摘要与正式 v5 一致。组装程序不会擦除、刷写或重启。

所有 `.ko` 必须保持与实际内核结构和版本匹配。现成模块已在本案例的实机加载，完整源内核的定制出处仍有缺口。复用时以临时启动、模块加载、图形呈现与自主重启逐层验证。

## 原生系统运行文件

| 公开文件 | 手机上的落点 |
|---|---|
| `modules/*.ko` | `/usr/lib/modules/5.12.15-postmarketos-qcom-sdm845/updates/`，随后运行 `depmod -a` |
| `equuleus-usb-composite` | `/usr/local/sbin/equuleus-usb-composite`，可执行 |
| `equuleus-firmware-setup` | `/usr/local/sbin/equuleus-firmware-setup`，可执行，由本机已有固件服务运行 |
| `50-equuleus-firmware.conf` | `/etc/systemd/system/droid-juicer.service.d/50-equuleus-firmware.conf` |
| `equuleus-sdsp.service` | `/etc/systemd/system/equuleus-sdsp.service`，正常目标启用 |
| `sensor-start` | `/usr/local/libexec/equuleus/sensor-start`，可执行 |
| `81-equuleus-sensors.rules` | `/etc/udev/rules.d/81-equuleus-sensors.rules` |
| `60-equuleus-sensors.conf` | `/etc/systemd/system/phosh.service.d/60-equuleus-sensors.conf` |
| `rotation` 与 `rotation.service` | `/usr/local/libexec/equuleus/rotation` 和 `/etc/systemd/user/equuleus-rotation.service`，由实际图形用户启用 |
| `73-equuleus-camera.rules`、`73-equuleus-haptics.rules` | `/etc/udev/rules.d/` 下同名文件 |
| `Equuleus.conf` | `/usr/share/alsa/ucm2/conf.d/sdm845/Xiaomi Mi 8 Pro.conf` |
| `HiFi.conf` | `/usr/share/alsa/ucm2/Xiaomi/equuleus/HiFi.conf` |
| `equuleus-finish-session` | `/usr/local/libexec/equuleus/equuleus-finish-session`，可执行 |
| `50-equuleus-finish.conf` | `/etc/systemd/user/gnome-session-restart-dbus.service.d/50-equuleus-finish.conf` |
| `50-equuleus-locale.conf` | `/etc/systemd/system/phosh.service.d/50-equuleus-locale.conf` |
| `equuleus-nfc` 与 `local.equuleus.Nfc.desktop` | `/usr/local/bin/equuleus-nfc` 和 `/usr/local/share/applications/local.equuleus.Nfc.desktop` |

还需 `rfcomm`、`bnep` 和 `system_heap` 的 modules-load 配置，以及发行版的 neard、UPower、GNOME 设置、移动设置、PipeWire 相机插件和 libcamera 软件 ISP。设置相关软件包的版本与校验值在 [settings-packages.json](verification/settings-packages.json)。

`hexagonrpcd` 使用上游提交 `3702396f3ef64a9e56af3aabc4d926f7007dd7ea`。旧版 FastRPC UAPI 的 `reserved` 字段与新版 `attr` 字段需要按本内核头文件适配。二进制落点为 `/usr/local/libexec/equuleus/hexagonrpcd`。

## 本机固件与传感器配置

固件只从当前手机原厂分区只读挂载中提取，落在内核设备树请求的路径。SDSP 还需要原机的传感器注册文件，保存在权限为 root-only 的 `/usr/local/share/equuleus-pro/ssc`。

| SDSP 目录 | 只读来源 |
|---|---|
| `sensors/config` | 原厂 vendor 的 `etc/sensors/config` |
| `sensors/registry` | 原厂 persist 的 `sensors/registry/registry`，复制到当前 Linux 私有目录 |
| `sensors/sns_reg.conf` | 原厂 vendor 的 `etc/sensors/sns_reg_config` |
| `socinfo` | 本机 `/sys/devices/soc0` |

此过程没有修改原厂 persist 分区。注册文件、校准、固件、序列号和账户不能从本案例复制到另一台手机。

## 桌面与验收

- 系统与 Phosh 设置 `LANG=zh_CN.UTF-8`、`LANGUAGE=zh_CN:zh`，原有语言包和字体直接使用。
- per-user 环境加入 `GSK_RENDERER=gl`，覆盖设置应用的桌面与 D-Bus 启动环境。需要从实际桌面入口打开并检查，单独在终端运行成功不足以证明入口可用。
- 把 `org.gnome.Settings.desktop` 插入 `sm.puri.phosh favorites` 的第一项。GNOME 设置和 `mobi.phosh.MobileSettings.desktop` 分别提供系统设置与移动桌面设置。
- 机主要求上滑免 PIN，使用 `sm.puri.phosh.lockscreen require-unlock=false`。免密 sudo 是这台机主的独立选择，公开案例不会默认更改另一台手机的提权策略。
- `check_orientation.py` 应在已有图形用户会话中运行，结合实际握持测量。`check_camera.py` 在内存中取帧并只输出统计。`check_nfc.py` 只检查控制器状态，测试后恢复关闭。`check_vibration.py` 检查短脉冲期间寄存器，不等价于触感验收。`check_bluetooth.py` 只操作当前唯一已配对并连接的耳机，暂时切换通话模式并恢复 A2DP。

测试脚本不会替代现场配件和人工反馈，尤其是指纹、支付、定位精度、听筒和其他摄像头。
