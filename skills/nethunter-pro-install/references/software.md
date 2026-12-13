# 按安装路线准备软件

## 先盘点，再补缺项

```text
python scripts/host_check.py --workspace <案例目录> --profile fastboot --tool-dir <Platform-Tools目录>
python scripts/host_check.py --workspace <案例目录> --profile port --volume build=<构建目录> --volume backup=<备份目录>
```

从计划实际执行的宿主运行。Windows 能找到 `wsl` 只证明启动器存在，仍要在指定发行版复核构建工具和版本。每个路径先解析实际卷，分别预算下载、解包、原件、构建和读回占用。结果中的 `missing_candidates` 是待核实的工具候选。能复用已有受信工具就记录其绝对路径与版本。缺少的便携工具从官方来源准备到该任务的工具目录，经发布者校验或签名验证后直接按路径调用。只有实际所需且没有可替代路径的驱动、系统级依赖或管理员操作才走系统安装。代理完成当前授权内的安装与复验。

| 路线 | 工具和依赖 | 核对方法 |
|---|---|---|
| 全部 | Python 3.10+，下载工具或已有下载器，SHA-256 工具。按包格式选 `tar`、`xz`、`gzip`、`unzip`、`zstd` | Python 可运行，真实压缩格式能读。来源摘要与本地哈希匹配。签名用原文档指定的工具与密钥核对 |
| Android 或恢复清点 | 官方 Platform-Tools 的 `adb`，必要时设备厂商的签名 USB 驱动，或原生 Linux 中相应 udev 权限 | `adb version`、`adb devices -l` 和目标只读属性可核对，机主在设备端确认调试授权。恢复环境与 Android 模式分别验证 |
| Fastboot 安装 | 同一份官方 Platform-Tools 中的 `fastboot`。Windows 使用当前 VID/PID/模式对应的签名驱动，或在确需时使用 WSL 2 与 `usbipd-win` | `fastboot --version`、`fastboot devices`、指定设备 `getvar product`，按落点确认 bootloader fastboot 或 fastbootd。跨 USB 模式需重枚举。工具版本更换要记录缘由并重测 |
| 已运行原生系统 | OpenSSH 客户端 `ssh`，文件传输视路径选 `scp` 或 `sftp`。USB 网络、串口或已有本地控制台提供维护入口 | 用已核实的主机密钥确认设备，查询内核和根挂载；传输测试文件或读取目标前后摘要。换地址时重新核验身份 |
| 外置介质或厂商安装器 | 当前发布说明指定工具。外置盘核对 `lsblk`/`Get-Disk` 等同类工具；按映像格式需要准备 `simg2img`、`e2fsprogs` | 确认磁盘和分区容量，检查输入是物理整盘还是分区内容。核对本版工具是否支持目标格式及展开长度 |
| 内核、DTB、initramfs 或模块适配 | `git`、`make`、`patch`、`pkg-config`、`bc`、`bison`、`flex`、`cpio`、`dtc`（含 `fdtget`/`fdtput`），按源码选择交叉 GCC/binutils 或 Clang/LLVM。Debian 系常见包为 `build-essential`、`device-tree-compiler`、`gcc-aarch64-linux-gnu`、`libssl-dev`、`libelf-dev`，配置需要 BTF 时准备 `dwarves` | 从对应内核源码和 `.config` 判断依赖。核对编译器目标、内核 release、符号/版本、签名要求和模块路径。`modules_prepare` 不生成所需的 `Module.symvers` 时取匹配的构建产物。只有源码确实用到 Meson/Ninja 才准备这些工具 |
| 启动包与稀疏映像 | 与目标布局匹配的 AOSP `mkbootimg`/`unpack_bootimg` 或维护者工具。按需选 `simg2img`/`img2simg`、`e2fsck`/`tune2fs`，以及本版压缩工具 | 核对头部版本、卷大小、逻辑大小、压缩算法、文件系统特性。使用沙盒文件验证解包与重组；稀疏/完整镜像各自用正确的读回依据 |

来源入口为 [Android 官方 Platform-Tools](https://developer.android.com/tools/releases/platform-tools)、[OEM USB 驱动](https://developer.android.com/studio/run/oem-usb)、[WSL USB 转发](https://learn.microsoft.com/windows/wsl/connect-usb)、[Linux 外部模块构建](https://docs.kernel.org/kbuild/modules.html) 和 [Kali NetHunter Pro](https://www.kali.org/docs/nethunter-pro/)。每次以当前适用发布文档为准。项目内曾验证成功的版本可用于回退，但需要对应当前工具兼容性和设备模式证据。

## 原生目标按功能安装

先读 `/etc/os-release`、`uname -m`、`uname -r` 和包管理器来源。优先使用目标现有签名软件源并模拟本次包变更。缺网时用宿主按目标架构和版本下载与可信仓库对应的包，核实摘要及依赖，分批传输和安装。安装后以包版本、实际加载模块、服务和真实入口复验。不要为补一个组件把整个发行版升级，或引入另一个发行版的系统包。以下是 Debian/Kali 系常见候选名称，先查目标版本实际包含关系。

| 要验证的功能 | 常见目标包或诊断命令 |
|---|---|
| GUI、设置与中文 | 已选图形会话，GNOME 设置候选 `gnome-control-center`，Phosh 移动设置候选 `phosh-mobile-settings`。中文使用已有 `locales`、CJK 字体及应用语言包，确需输入法才安装同发行版支持的输入框架和引擎 |
| Hijacker / NetHunter 界面诊断与汉化 | 按实际启动器和包依赖核对 Python、`python3-gi`、对应 GTK 主版本的 GIR typelibs、图片加载组件和 D-Bus 会话工具。检查 `.desktop` 用 `desktop-file-utils`，校验 `.po` 用 GNU `gettext` 的 `msgfmt`。先从系统仓库模拟安装缺失的同版包，完整流程见[应用修复](tool-gui.md) |
| 电源与传感器 | `upower`、`iio-sensor-proxy`，另按实机决定传感器协处理器服务与同机固件。命令可用 `upower`、`monitor-sensor`、`busctl` |
| 网络与蓝牙 | 复用现有网络管理服务，按需 `network-manager`、`iw`、`rfkill`、`iproute2`、`bluez`。蜂窝按机型需要 `modemmanager`、QMI/QRTR 组件 |
| 音频与耳机 | `alsa-utils` 与实机匹配的 UCM，图形会话使用其音频服务。如为 PipeWire，核对 `pipewire`、`wireplumber`、`libspa-0.2-bluetooth` 及 `pw-play`、`pw-record`、`wpctl` |
| 图形、摄像头和外设 | `v4l-utils`（查询 `media-ctl`、`v4l2-ctl`），按发行版选择 libcamera 工具、所需 IPA、GStreamer 插件和实际相机应用。NFC、指纹和振动在有匹配底层驱动后再选用户空间服务，软件包本身不能证明已支持 |
| 维护与采集 | 需要模块和启动包回查时用 `kmod`、本发行版 initramfs 工具。使用现有 `journalctl`、`systemctl`、`udevadm`、`findmnt` 等检查加载时序、路径和重启结果 |

宿主驱动与 WSL转发都必须限定到本次设备，不调整其他进程使用的 USB 设备。回退版本、签名、日志、空间和工具安装结果写入案例。诊断缺少命令时先检查发行版替代命令，只有确有需要才新增软件。

### 缺项处理的执行顺序

1. 在本机现有案例的工具目录和 `PATH` 查找。把可信的项目内副本通过 `--tool-dir` 加到诊断，并用它的绝对路径执行版本查询。多套 Platform-Tools 并存时在本任务固定一套，不替换全局版本。
2. 官方 ZIP 直接解包到任务工具目录，保留发布地址、版本和校验证据。Windows 无法只读枚举时先区分 USB 整个消失、设备可见但未绑定驱动、目标模式变了和目标已有进程占用。依照设备厂商或系统发布者的说明补装正确签名驱动。改用 WSL 转发前核对单个目标的 USB 归属，转发发生变化时再确认设备。
3. Linux 缺构建包时先在实际构建发行版执行包管理器的模拟安装。如为 APT，先用 `apt-get -s install <该环境缺失的包>` 核对目标包、移除和升级项，再安装该子集。已有镜像足以运行的路线跳过编译工具。第三方依赖须有明确来源与版本。
4. 在原生手机安装用户空间包时同样先模拟并保存本次计划。安装后用本次实际环境重新查询版本并运行相关功能，失败读服务日志。桌面更新和板级固件按设备与构建版本切分部署，便于定位和回退。
