# 小米 8 Pro 原生 NetHunter Pro 适配案例

2026 年 12 月 14 日更新。实机为 **Xiaomi Mi 8 Pro / 屏幕指纹版，代号 equuleus，6 GB RAM、128 GB 级 UFS**。基于官方 Kali NetHunter Pro 2026.3 SDM845 用户空间，使用这台手机此前能够启动的 5.12.15 内核主体，修正设备树、模块、固件加载和桌面服务。普通小米 8 的 dipper 和探索版 ursa 分别属于其他板型。

这是一次已实刷的社区适配记录。官方 SDM845 包没有 equuleus 专用启动镜像，原内核的全部定制源码来源尚未确认。这里提供本轮修改的模块源码、设备树、运行配置和验收数据。完整系统镜像和机主资料保留在本机，发布范围见 [exclusions.json](verification/exclusions.json)。

## v6 更新

[相机使用、源码与离线复现](v6/README.zh-CN.md) · [验证结果](v6/verification.json)。v5 仍保留作可回退的基线。

## 当前结果

| 项目 | 实测结果与边界 |
|---|---|
| 原生启动 | 从手机 boot 与 userdata 普通启动，根为 ext4 可写。v5 和 v6 启动镜像均已写入并读回核对 |
| 重启与关机 | v3 连续三次普通重启通过，关机阶段 3.48、16.74、17.04 秒。加入外围驱动后 v5 普通重启通过，关机 22.43 秒，新系统图形目标在约 13.65 秒就绪。有线网络取得地址与 SSH 恢复共约 72 秒，包含 Windows 枚举和 DHCP 时间 |
| 电量与充电 | PMI8998 电量计与 UPower 均能读到百分比、温度、电压和充电状态，实测电量从 65% 持续升至 74%。修复错误的电流符号扩展，没有修改充电器和温控策略。3000 mAh 为原厂设计容量 |
| 声音 | 内置扬声器与麦克风实测检出两段不同频率的声音，音频总线反复超时已修复。听筒与蜂窝通话没有实测 |
| 屏幕与图形 | 1080×2248、60 Hz、逻辑缩放 3，Wayland EGL 使用 FD630。熄屏唤醒可用。没有可用的标准背光接口，亮度调节仍有限制 |
| 自动旋转 | 实体传感器已有数据，补充桌面转角应用并修正 X、Y 轴方向。最初画面反向，经校准后机主确认握持方向一致。物理采样记录实际转角 0↔3，缩放始终 3。临时投影测试用的 udev 文件已删除 |
| 光线与接近 | 实机返回 tsl2584 光感、vl53l0_tof 接近传感器，遮挡测试光照约 3.3–98.5 lux，靠近状态 true/false 均出现。接近值曾短时跳变，未做完整距离精度标定 |
| 相机 | [v6 相机适配与验证](v6/README.zh-CN.md)覆盖 IMX363 后置主摄、S5K3T1 前置自拍与 OV9282 红外单色成像。红外使用独立应用。未实现红外补光、人脸解锁、副摄、自动对焦与 OIS |
| NFC | PN553 可上电、关闭和重复启动轮询，neard 用户应用显示检测到标签。未保存标签内容。没有支付、门禁仿真或安全元件功能验收 |
| 振动 | 设备枚举为 pmi8998_haptics。两次短脉冲时寄存器由空闲切到工作再恢复，驱动电压使用原厂 2552 mV 范围。播放 IRQ 计数为 0，触感强弱仍需人工评价 |
| 蓝牙 | 补齐 rfcomm、bnep 并恢复耳机通话服务。Bose 耳机已经配对、连接，A2DP 测试音发送成功，机主确认耳机中能够听到测试音，断开后重新连接成功。耳机麦克风两种通话配置采样均为零，SCO 接收计数未增加，仍未通过 |
| Wi-Fi 与定位 | Wi-Fi 已关联并能在重启后自动重连。GPS 接口测试收到 NMEA 报文，没有记录坐标或验证定位精度。没有插 SIM，蜂窝服务保留缺卡提示 |
| 触控、按键与温度 | FTS 输入事件可见，实际操作和机主握持反馈已参与验收。8 核在线、23 个温度节点可读。触控边缘、多点精度和所有按键组合未做完整测试 |
| 指纹 | 原厂组件指向 Goodix GF9118 屏下光学方案。现有原生内核和 libfprint 缺少匹配的完整驱动，原厂组件依赖 Android HAL 与可信执行环境。尚未修复，没有采集指纹样本 |
| 中文、设置和登录 | 官方中文资源已启用，GNOME 设置与移动设置已安装，设置固定在桌面第一位。GTK 使用 OpenGL 以避开本机 Vulkan 报错。机主要求的上滑免 PIN 和 kali 免密 sudo 已实测并持久化 |

![中文桌面与设置入口](images/settings-home-v5.png)

## 关键修复

1. 用户空间与内核 ABI 必须配套。此前旧启动镜像中的内核和 initramfs 模块不一致，本次沿用已验证的设备内核并配入匹配模块。
2. 通用 droid-juicer 没有本板配置，却在桌面前等待。用本板固件提取完成标记与默认服务衔接。Plymouth 随后出现独立的启动等待，正常引导加入 `plymouth.enable=0`。
3. USB 脚本写 `ifname` 时返回 I/O 错误。改为先读取内核分配的名称，提供 RNDIS 与普通串口登录。
4. WCD934x 的 SIDO 降电问题导致 SLIMBus 超时，连带让 ALSA 保存状态等到超时。回移 Linux [db6dd1bee63d](https://github.com/torvalds/linux/commit/db6dd1bee63d1d88fbddfe07af800af5948ac28e)。TAS2557 与本机 I²C、DMA、供电、复位及 UCM 配置一并适配。
5. SDM845 的 SLPI 没有普通 SMMU 上下文，需要独立 CMA 区域、正确的 SCM 共享权限和 rpmsg DMA mask。补齐驱动与设备树后，hexagonrpcd 可从本机私有目录提供传感器配置，服务不再占满 CPU，处理器也不再循环崩溃。
6. udev 只把 SDSP 标为传感器提供端，声明 accel、proximity、light、compass。Phosh 排在传感器服务之后启动。旋转调用使用该版 Phosh 真正应用配置的模式 2，X、Y 轴校准见 [规则](runtime/81-equuleus-sensors.rules)。
7. GNOME 图形目标停止后，有时初始化进程未退出。只在图形会话已经停止时补发正常退出信号，避免系统等待 90 秒。后续新设置应用的 Vulkan 错误曾另一次拖住关机，通过 per-user `GSK_RENDERER=gl` 解决。

## 复用材料

- [设备树源码](board/equuleus-v5.dts)与[编译结果](board/equuleus-v5.dtb)，只适用于本案例基线。
- [模块](modules/)与[对应修改源码](source/)，版本固定为 `5.12.15-postmarketos-qcom-sdm845`。模块均在这台实机加载过，不适合其他内核 ABI。
- [运行脚本和测试](runtime/)，包括固件提取、USB、传感器、旋转、NFC 应用、会话退出和 UCM。文件名与目标落点见 [部署说明](DEPLOY.zh-CN.md)。
- [离线启动镜像组装](runtime/assemble_boot.py)接受自己的 equuleus 基线镜像、设备树和模块目录，不连接手机。用本次 v3 基线重新组装，得到与正式 v5 完全一致的 SHA-256。
- [文件清单](FILELIST.json)和[测试数据](verification/)，包括失败与修复边界。

v5 启动镜像摘要为 `70a8d4807c4182de10a0b268005669dbf4a5dcca750ee03a48318a6da97951d1`，大小 32,542,720 字节。独立组装需要机主保留的 v3 基线，完整镜像没有公开上传。公开设备树并不等于完整可刷固件包。

## 前方红外组件

这台 equuleus 属于红外相机配合照明的人脸方案。机内有 OV9282 红外相机相关组件，原厂设备树有独立的 IR 相机、电源和红外发光控制。Mi 8 Pro 的[发布资料](https://www.mobigyaan.com/xiaomi-mi-8-pro)将其与使用 3D 结构光的 Explorer Edition 区分。

另外，实机传感器服务返回 ST 的 `vl53l0_tof`，它属于 ToF 测距、接近功能。[ST VL53L0X](https://www.st.com/en/imaging-and-photonics-solutions/vl53l0x.html)是这类单点激光测距器。接近传感器存在，不能据此判定手机具有 3D 人脸深度摄像头。当前公开适配没有实现红外人脸解锁。

## 来源与许可

模块以 [SDM845 Linux e4e9e58aa623](https://gitlab.com/sdm845-mainline/linux/-/tree/e4e9e58aa623cd23295fef29ee66b491a53224cd) 为头文件及基础，CAMSS 来自 Linux v5.15，IMX363 来自 SDM845 社区内核分支。参考 [TAS2557 与 Mi 8 移植](https://github.com/taygoth/dipper-mainline-port) 的驱动和启动顺序，再依据 equuleus 原厂引脚修正。[LineageOS equuleus 原厂设备树](https://github.com/LineageOS/android_kernel_xiaomi_sdm845/blob/lineage-21/arch/arm64/boot/dts/qcom/equuleus-p0.dtsi)提供硬件连接证据。传感器文件服务来自 [hexagonrpc](https://github.com/linux-msm/hexagonrpc/tree/3702396f3ef64a9e56af3aabc4d926f7007dd7ea)。

保留各源码 SPDX 与版权信息，Linux 与库许可证随 [source](source/) 提供。没有把其他手机的校准、固件或账户加入案例。
