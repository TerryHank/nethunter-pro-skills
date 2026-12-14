# 小米 8 Pro · v6 前置与红外相机

本次在 equuleus 实机验证。内核版本为 `5.12.15-postmarketos-qcom-sdm845`，延续 [v5 的设备树和模块](../DEPLOY.zh-CN.md)。v6 没有改动内核主体，更新了设备树、启动环境中的 CAMSS 模块和系统分区中的相机组件。

## 在手机上使用

- 拍彩色照片时，打开「彩色相机」，点「切换镜头」切换前后摄，点「拍照」将当前帧保存为 JPEG。独立应用默认从前置开始，以 720p 预览帧保存，未启用全分辨率拍照。S5K3T1 前置使用 2592 × 1940 模式，IMX363 后置使用 4032 × 3024 模式。两路都验证过 1280 × 720 彩色输出。
- 查看红外模组时，关闭普通相机，再打开「红外相机」。独立预览读取 OV9282 的 1280 × 800 RAW10，显示环境光下的黑白画面。只有主动点「拍照」才会把 PNG 写入图片目录。测试模式只统计显示帧数。
- 红外模组没有控制补光器。暗处可能全黑，本轮也没有实现人脸识别、解锁、深度图、第二颗后摄、自动对焦或 OIS。前后彩色预览仍使用 libcamera 通用调校，未做色准或画质标定。

## 为什么分开独立入口

红外模组原厂寄存器表的尾段要求外部同步。本机以自由运行模式读取前 112 项，关闭对同步脉冲的依赖。系统相机无法协商该单色 RAW10 格式。`61-equuleus-cameras.conf` 仅移除 WirePlumber 为 OV9282 创建的无效彩色输入项。独立应用直接使用第二条硬件通道 CSID1、VFE1 和本机的 `/dev/video3`，保持前后彩色预览的 CSID0 和 VFE0 链路。其他板型需要重新读取媒体拓扑。

## 公开文件与离线复现

下面的命令在本案例根目录运行，输出到临时目录。需要已准备好的匹配内核构建目录、设备树工具和机主自己的 v5 镜像。参见[内核准备](../DEPLOY.zh-CN.md)。原厂模块、寄存器表、校准、镜像和照片均未上传。

```sh
out=$(mktemp -d)
python3 -B v6/board.py "$out/equuleus-v6.dtb"
mkdir "$out/cam" "$out/sensors"
cp source/cam/* "$out/cam/"
cp v6/camss-*.c v6/imx363.c "$out/cam/"
cp v6/Makefile v6/equuleus-cameras.c "$out/sensors/"
for dir in cam sensors
do
  make -C "$KERNEL" M="$out/$dir" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- CONFIG_VIDEO_QCOM_CAMSS=m modules
done
aarch64-linux-gnu-strip --strip-debug "$out/cam/qcom-camss.ko" "$out/cam/imx363.ko" "$out/sensors/equuleus-cameras.ko"
python3 -B v6/profile.py "$LOCAL_SENSOR_MODULES" "$out/profiles"
python3 -B v6/assemble.py --baseline "$V5_IMAGE" --dtb "$out/equuleus-v6.dtb" --modules "$out/cam" --output "$out/v6.img"
```

- `LOCAL_SENSOR_MODULES` 是本机原厂 QTI 格式相机模组文件所在目录，输入命名为 `s5k3t1.bin` 和 `ov9282.bin`。仅支持已验证的文件布局和芯片 ID，生成文件需留在本机。
- `board.py` 从本案例的 v5 DTB 生成设备树。`assemble.py` 仅离线组装，校验 v5 基线并替换启动内存盘内的 CAMSS 模块，保留原始启动参数。内核模块的工具链和构建路径可能影响二进制摘要。
- 系统需同步更新 `/lib/modules/$(uname -r)/updates/` 中的三个模块、模块索引、`/usr/lib/firmware/equuleus/` 中的两份可读配置以及系统维护的启动文件。仅替换启动镜像无法完成适配。
- `ir-view` 对应 `/usr/local/bin/equuleus-ir`，权限 0755。`local.equuleus.IR.desktop` 放在 `/usr/local/share/applications/`，WirePlumber 配置放在 `/etc/wireplumber/wireplumber.conf.d/`。`color-view` 对应 `/usr/local/bin/equuleus-color`，权限 0755。`local.equuleus.Color.desktop` 同样放在 `/usr/local/share/applications/`。应用依赖 GTK 4、libadwaita、PyGObject、v4l-utils、PipeWire 和 GStreamer 的 pipewiresrc、videoconvert 与 fdsink。
- 回退时一起恢复 v5 的设备树、启动镜像、CAMSS 和模块索引，停用 v6 的相机入口和对应配置。机主应保留本机可启动的基线。

## 验证与限制

[实测统计](verification.json)记录本机写入读回、正常启动、原始帧差异及音频统计。在新版驱动下，两轮「前→后→前→后→前」测试均完成，每次切换后实际显示 12 帧，两轮之间红外窗口也显示 12 帧。共计 120 帧彩色、12 帧红外，未保存照片，未实测相册写入。两个应用从桌面启动时都固定使用 GTK 的 GL 渲染器。实测通过桌面入口打开并关闭两个预览后，媒体服务仍在运行。原系统相机 Snapshot 曾显示前后视频流，也复现过停在加载圈的情况，仍保留在系统中。测试时复现了两次 IMX363 首次复位的 CCI 超时。后续驱动在断电后等待 12 毫秒，只在首次软复位遭遇超时时再等 20 毫秒重试一次。复测两款新应用时前后摄均可用，后续日志仍出现过 CCI 超时，尚不能认定底层超时完全消失。分类试验期间桌面和 WirePlumber 曾异常退出，试验配置已撤回。另一次黑屏后由机主重新开机，没有足够日志确认黑屏原因。以上均未计为长期稳定性通过。

蓝牙播放此前由机主听音确认。耳机上行依然没有通过。CVSD 和 mSBC 两个配置都测试了，传给应用的录音采样全部为零，控制器的 SCO 接收计数也没有增加。同型号控制器的临时语音配置没有改善，已撤回并恢复原厂配置。没有用内置麦克风替代耳机，也没有保存录音。

原厂 GF9118 组件依赖 Android Binder、Goodix 设备接口和高通 QSEE。当前原生系统缺少完整依赖。没有录入、读取或转换指纹模板。[libfprint 设备表](https://fprint.freedesktop.org/supported-devices.html)和[社区 Goodix SPI 项目](https://github.com/wrobelda/goodix-fp-spi-linux)尚不能证明此型号可以使用。
