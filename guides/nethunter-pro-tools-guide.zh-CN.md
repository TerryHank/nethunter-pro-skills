# NetHunter Pro 工具使用教程

**重点：Hijacker、NetHunter 工具箱及 Kali 常用诊断、抓包和离线分析工具。**

更新日期：2026-12-13。示例以原生 Kali / NetHunter Pro、Phosh 中文桌面为背景。通用命令可用于相应的 Kali 环境；涉及本工程社区适配的内容会单独标注。

本文的可复现练习围绕**手机自己启动的本地服务**和**本地样本文件**展开。`127.0.0.1` 表示当前手机，不需要另一台目标设备。

## 目录

1. [先分清系统、图形工具和命令行工具](#overview)
2. [工具地图：应该打开哪个工具](#map)
3. [准备终端、软件和权限](#prepare)
4. [Hijacker：界面、依赖与离线样本核验](#hijacker)
5. [NetHunter 工具箱：页面与本机管理练习](#nethunter)
6. [搭建本机 HTTP 练习环境](#lab)
7. [Nmap：核对本机监听端口](#nmap)
8. [tcpdump：记录本机练习流量](#tcpdump)
9. [Wireshark / TShark：阅读抓包结果](#wireshark)
10. [curl、DNS 和路由诊断](#network)
11. [OpenSSL：摘要与实验用证书](#openssl)
12. [文件、ELF 和日志分析](#files)
13. [软件安装、更新与 Python 环境](#packages)
14. [手机操作与硬件适配要点](#phone)
15. [常见问题与排错顺序](#troubleshooting)
16. [练习路线、验证范围与参考资料](#references)

<a id="overview"></a>
## 1. 先分清系统、图形工具和命令行工具

NetHunter Pro 是在兼容设备上直接运行的原生 Kali Linux。Android 上的 NetHunter、Lite、Rootless，以及 KeX 会话，属于另一套运行结构。当前手机桌面上的 **NetHunter 工具箱**，则是系统里的一个 Linux 图形应用，不等于操作系统本身。官方定义见 [NetHunter Pro 文档](https://www.kali.org/docs/nethunter-pro/) 与 [NetHunter 版本说明](https://www.kali.org/docs/nethunter/)。

本工程的手机属于 **Redmi K30 Ultra 社区适配环境**，不能把它的内核、驱动包和恢复方法直接套到其他型号。其他设备是否受到官方支持，应查当时的官方列表。

可以在手机“控制台”查看自己的环境：

```bash
cat /etc/os-release
uname -m
uname -r
dpkg --print-architecture
```

这台手机使用 ARM64 用户空间。软件包通常应选择 `arm64` 或架构无关的 `all`；`amd64` 是另一种 CPU 架构。Android 的 `.apk` 也不是原生 Kali 的 `.deb` 软件包。

<a id="map"></a>
## 2. 工具地图：应该打开哪个工具

| 想完成的工作 | 优先使用 | 本文练习或说明 |
|---|---|---|
| 认识无线图形面板、核对依赖和接口 | Hijacker | 第 4 节 |
| 认识 USB、蓝牙、网卡及自定义命令页面 | NetHunter 工具箱 | 第 5 节 |
| 确认自己的服务有没有监听端口 | `ss`、Nmap | 第 6、7 节 |
| 保存自己的本机测试流量 | tcpdump | 第 8 节 |
| 查看已有 PCAP 的协议和字段 | Wireshark、TShark、capinfos | 第 9 节 |
| 检查 HTTP 请求、状态码、响应头 | curl | 第 6、10 节 |
| 区分 DNS、路由和连接问题 | `dig`、`getent`、`ip`、`nmcli` | 第 10 节 |
| 计算文件摘要、查看证书 | OpenSSL、`sha256sum` | 第 11 节 |
| 确认文件类型和 ARM64 ELF 信息 | `file`、`readelf`、`strings` | 第 12 节 |
| 查看应用和服务的错误原因 | `journalctl`、`systemctl` | 第 12、15 节 |
| 安装或更新工具 | APT、dpkg | 第 13 节 |

图形面板能打开，只能证明应用及相应界面可以运行。无线接口、USB 功能、蓝牙组件和板级驱动应分别判断。工具页面显示某个按钮，也不等于这台手机已经具备该功能的完整硬件支持。

<a id="prepare"></a>
## 3. 准备终端、软件和权限

### 3.1 打开正确的终端

在 Phosh 应用列表打开“**控制台**”。本机使用的 GNOME Console 软件包名是 `gnome-console`，它的命令入口通常叫 `kgx`。

练习会用到两个或三个终端。可以打开多个标签页，或把部分命令留在一个窗口运行，再打开另一个控制台。

常用操作：

| 操作 | 方法 |
|---|---|
| 复制 / 粘贴终端文本 | 菜单、长按文本，或 `Ctrl+Shift+C` / `Ctrl+Shift+V` |
| 中断当前前台程序 | `Ctrl+C` |
| 补全文件名和命令 | `Tab` |
| 查看上一条命令 | 上方向键 |
| 查看当前目录 | `pwd` |
| 查看文件 | `ls -lah` |

`Ctrl+C` 在终端中通常用于中断程序，不是复制。服务管理器启动的后台服务，则应通过相应的服务命令管理。

### 3.2 检查 sudo

```bash
whoami
sudo -n true
```

`sudo -n true` 成功时不输出文字；如果显示“需要密码”，说明当前配置不允许这次无交互提权。可以再用普通 `sudo`，在本机提示处输入自己的口令。

免密 sudo 不意味着每条命令都要加 `sudo`。普通用户足以运行本章的 Python HTTP 服务、curl、TCP 连接检查和离线文件分析；抓取接口流量、安装软件等操作才涉及相应权限。

### 3.3 按章节准备工具

先检查是否已经安装：

```bash
command -v nmap tcpdump tshark capinfos curl openssl file readelf ss nmcli
```

缺少哪个工具，就安装对应软件包：

```bash
sudo apt update
sudo apt install nmap tcpdump tshark curl openssl file binutils iproute2
```

需要图形抓包阅读器时，软件包叫 `wireshark`。需要 `dig` 时，通常安装 `dnsutils`。已有完整 Kali 工具集的设备可能已经具备这些程序，无需重复安装。

本教程使用 tcpdump 保存练习流量，再以普通用户离线阅读文件。Wireshark 的实时捕获权限配置，与打开已有 PCAP 文件，是两件不同的事。

<a id="hijacker"></a>
## 4. Hijacker：界面、依赖与离线样本核验

### 4.1 确认是 Linux 版

本工程安装的是 **Hijacker 1.2 / GTK3** 图形应用。它与 Android 的同名 APK 有不同的安装路径、依赖和运行环境。

从桌面点“**Hijacker 应用**”。需要查看启动输出时，在**手机本地图形控制台**运行：

```bash
hijacker
```

普通 SSH 终端没有完整的图形会话环境时，直接启动 GUI 可能出现显示连接错误。这个现象本身不能证明软件没有安装。

### 4.2 认识当前中文版的页面

| 页面 / 控件 | 含义 | 应先核对的条件 |
|---|---|---|
| 网络列表 | Airodump-ng 相关图形页面 | 接口存在、驱动能力与数据来源 |
| 口令检查 | Aircrack-ng 相关本地文件页面 | 文件格式、输入文件可读性、依赖版本 |
| 无线测试 | MDK3 相关页面 | 接口与驱动支持、该操作对无线状态的影响 |
| 齿轮按钮 | 接口、筛选条件、信道等配置 | 当前选中的实际接口 |
| 保存采集数据 | 处理本次应用产生的数据文件 | 文件是否确实产生、保存位置是否可写 |
| 关于按钮 | 版本、作者与项目说明 | 使用的是哪一个 Linux 应用版本 |

这些页面的功能类别不同。网络列表不是通用 PCAP 阅读器；已有 PCAP 文件的协议核验，应使用下面介绍的 Wireshark / TShark。

### 4.3 配置字段应该怎么理解

| 配置项 | 解释 |
|---|---|
| 网络接口 | 应用选择的本机接口，不是网络名称 |
| 显示接入点 | 列表是否显示接入点记录 |
| 显示客户端 | 列表是否显示客户端记录 |
| 信道 | 无线信道字段，不等同于 IP 地址或 TCP 端口 |
| 全部 | 应用中的范围选项，不是硬件能力证明 |

先在控制台只读查看接口：

```bash
ip -br link
iw dev
iw list
```

`ip` 侧重链路状态；`iw dev` 列出当前无线接口；`iw list` 显示驱动声明的能力。驱动列出 `monitor`，也不能单凭这一行认定全部无线测试能力已在实机通过。

### 4.4 核对安装和依赖

```bash
dpkg-query -W hijacker python3-gi python3-psutil python3-pyperclip gir1.2-gtk-3.0
```

再检查图形框架能否被系统 Python 导入：

```bash
/usr/bin/python3 -c "import gi, psutil, pyperclip; gi.require_version('Gtk', '3.0'); from gi.repository import Gtk; print(Gtk.get_major_version())"
```

这里应能导入 GTK3。若正在使用 Python 虚拟环境，先核对解释器：

```bash
command -v python3
```

系统图形应用与自己项目的虚拟环境应分别排查。`gi` 相关问题通常先从发行版的 `python3-gi` 和对应 GTK typelib 查起。

### 4.5 已有无线样本时，先做离线格式核验

下面的 `OWN_CAPTURE.pcapng` 表示你自己已有的本地记录或可使用的教学样本。先看元数据：

```bash
file OWN_CAPTURE.pcapng
capinfos OWN_CAPTURE.pcapng
```

重点看封装类型、包数和采样时间。以太网抓包、Linux loopback 抓包和带 Radiotap 的 802.11 抓包不是同一种输入。

查看已有无线记录中的帧类型与信道频率字段：

```bash
tshark -r OWN_CAPTURE.pcapng -Y wlan -T fields -e frame.number -e wlan.fc.type -e wlan.fc.type_subtype -e radiotap.channel.freq
```

如果 `radiotap.channel.freq` 为空，可能是文件没有相应封装或字段，而不是软件必然出错。如果文件里没有 802.11 帧，`-Y wlan` 也会没有输出。

### 4.6 启动故障与界面故障分开看

本机曾有两类与界面相关的问题：

- `glycin` / SVG 图标加载失败：与提权后的主目录、缓存环境有关。
- 横屏后整窗文字变小：与应用最小窗口尺寸触发合成器缩放有关。

本工程分别修正了启动会话环境和自适应布局。独立的 [汉化资源与显示文字补丁](../localization/nethunter-tools-zh-cn/README.md) 则负责中文资源，不应与系统镜像混为一谈。

![Hijacker 中文界面](assets/nethunter-pro-tools/hijacker-zh.png)

<a id="nethunter"></a>
## 5. NetHunter 工具箱：页面与本机管理练习

### 5.1 打开和确认版本

本工程的 Linux 图形程序版本为 **NetHunter 1.9.2**。从桌面点“**NetHunter 工具箱**”。它的启动器路径为：

```bash
/usr/lib/in.fossfrog.nethunter/nhlauncher
```

这条命令也应在手机的本地图形控制台中使用。Android 版 NetHunter 的 chroot 管理菜单，不能直接当作这个 Linux 应用的菜单说明。

### 5.2 页面地图

| 页面 | 主要内容 | 与日常使用相关的重点 |
|---|---|---|
| 首页 | 版本、作者与功能介绍 | 先确认应用版本 |
| USB 工具 | 本机 USB 功能及设备描述配置 | 改变 USB 组合可能影响现有 USB 网络连接 |
| USB 脚本 | 文本编辑、打开、保存及执行入口 | 文件编辑和执行是不同动作 |
| 蓝牙工具 | 蓝牙接口和相关组件状态 | 普通耳机配对仍在系统蓝牙设置中操作 |
| MAC 地址 | 本机网络接口与地址字段 | 查看地址和修改地址分别判断 |
| 断连测试 | 无线接口相关操作面板 | 不是测试自己 HTTP 服务的必经步骤 |
| 自定义命令 | 添加自己的命令项 | 命令继承工具当前运行身份的权限 |

### 5.3 先认识自己的接口

```bash
ip -br address
ip -br link
```

常见名称可能包括 `lo`、`wlan0`、`usb0` 和蜂窝接口；具体名称以本机输出为准。

| 名称类别 | 常见用途 |
|---|---|
| `lo` | 本机回环，本文实验使用它 |
| 无线接口 | Wi-Fi 网络连接 |
| USB 网络接口 | 手机与电脑之间的管理链路 |
| 蜂窝接口 | 运营商数据连接 |

`127.0.0.1` 属于回环地址，和手机通过 Wi-Fi 获得的地址不同。手机与电脑用 SSH 连接时，要使用两端实际可互通的手机地址。

### 5.4 完成一个自定义命令练习

先在“自定义命令”页添加一项：

- 名称：`写入练习标记`
- 命令：下方这一行

```bash
printf 'NetHunter Pro tool demo\n' > /tmp/nethunter-pro-tool-demo.txt
```

保存后执行该项，再回到手机控制台验证：

```bash
cat /tmp/nethunter-pro-tool-demo.txt
```

应读到 `NetHunter Pro tool demo`。这个例子只是在本机临时目录创建一个标记文件。

此版本的自定义命令页不保证把命令的标准输出显示在页面中。因此，执行 `uname -r` 后页面没出现结果，不一定代表命令没有运行。需要阅读输出的命令，优先在控制台执行。

删除命令列表中的一行，也不等于回滚那条命令之前写入的文件或设置。

### 5.5 打开和保存文本

可以在脚本编辑页面打开自己准备的文本，修改内容后另存为新文件。这与发送输入的执行入口分别处理。

建议初次熟悉界面时用无个人内容的练习文本。保存后在控制台核对文件路径、内容和权限：

```bash
ls -l YOUR_TEXT_FILE.txt
cat YOUR_TEXT_FILE.txt
```

### 5.6 USB 和蓝牙页面的依赖判断

图形页面能够显示，不代表当前 USB 组合里已有所有设备节点。只读检查当前状态：

```bash
ip -br link
find /dev -maxdepth 1 -name 'hidg*' -print
systemctl is-active bluetooth
```

没有 `hidg` 节点，可能是当前没有配置相应 USB 功能，不能直接归结为整个内核完全不支持。普通耳机的连接与播放，应使用系统蓝牙和声音设置；蓝牙工具页的组件状态不能替代耳机功能测试。

![NetHunter 中文界面](assets/nethunter-pro-tools/nethunter-zh.png)

<a id="lab"></a>
## 6. 搭建本机 HTTP 练习环境

后面的 Nmap、tcpdump、TShark 和 curl 共用这个小实验。所有请求都访问当前手机的 `127.0.0.1:18080`。

### 6.1 准备测试文件

在控制台执行：

```bash
mkdir -p "$HOME/kali-tool-lab/www"
printf 'Hello NetHunter Pro\n' > "$HOME/kali-tool-lab/www/hello.txt"
```

这会创建一个普通文本文件。查看内容：

```bash
cat "$HOME/kali-tool-lab/www/hello.txt"
```

### 6.2 终端 A：启动自己的服务

```bash
python3 -m http.server 18080 --bind 127.0.0.1 --directory "$HOME/kali-tool-lab/www"
```

保留这个终端运行。服务绑定回环地址，不需要手机与其他设备互通。

如果出现 `Address already in use`，说明这个端口已有进程监听。先查清已有监听的归属，不要直接结束不认识的进程；也可以选择另一个空闲实验端口，并同步修改后面例子中的端口号。

### 6.3 终端 B：检查监听与请求

```bash
ss -ltn 'sport = :18080'
curl --fail --show-error http://127.0.0.1:18080/hello.txt
```

预期结果：

1. `ss` 显示 `127.0.0.1:18080` 的监听。
2. curl 返回 `Hello NetHunter Pro`。
3. 终端 A 出现这次本地 GET 请求的访问记录。

完成整组实验后，在终端 A 按 `Ctrl+C` 停止服务。再执行一次 `ss`，相应监听应消失。

<a id="nmap"></a>
## 7. Nmap：核对本机监听端口

本节使用 TCP connect 方式核对上一步自己启动的服务。它不要求为这次连接检查使用原始套接字权限；选项语义见 [Nmap 官方参考](https://nmap.org/book/man-port-scanning-techniques.html)。

### 7.1 检查实验端口

保持终端 A 的服务运行：

```bash
nmap -sT -p 18080 127.0.0.1
```

| 选项 | 含义 |
|---|---|
| `-sT` | 使用操作系统的 TCP 连接方式 |
| `-p 18080` | 本例只检查实验服务端口 |
| `127.0.0.1` | 当前手机 |

此时端口应显示 `open`。默认 `SERVICE` 栏可能是名称映射或 `unknown`，不能只凭这一栏认定服务的实际版本。

### 7.2 对照“服务运行”和“服务停止”

在终端 A 停止 Python 服务，再执行相同的命令。通常会看到 `closed`。然后重新启动服务，结果应再次变成 `open`。

这组对照帮助你理解：端口状态必须结合服务监听、连接结果和测试时间解释。

### 7.3 状态怎么读

| 状态 | 应如何理解 |
|---|---|
| `open` | 观察到了服务接受连接的证据 |
| `closed` | 可达的网络栈明确拒绝了该端口的连接 |
| `filtered` | 从当前路径不能得到足够响应，不能直接认定服务开启或关闭 |

如果 Nmap 与预期不一致，先对照：

```bash
ss -ltn 'sport = :18080'
curl -v http://127.0.0.1:18080/hello.txt
```

服务绑定到其他地址、进程已经退出、端口写错，都比“系统坏了”更常见。

<a id="tcpdump"></a>
## 8. tcpdump：记录本机练习流量

### 8.1 终端 B：开始记录

保持终端 A 的 Python 服务运行，在另一个控制台执行：

```bash
sudo tcpdump -i lo -nn -s 0 -w "$HOME/kali-tool-lab/loopback.pcap" 'tcp port 18080'
```

| 参数 | 说明 |
|---|---|
| `-i lo` | 选择回环接口，与本例的 `127.0.0.1` 对应 |
| `-nn` | 显示数字地址与端口，避免名称解析干扰阅读 |
| `-s 0` | 保存完整包，而不是刻意截短 |
| `-w` | 写入文件，此时终端不会像实时文字模式那样显示每个包 |
| `'tcp port 18080'` | 本次捕获过滤条件 |

### 8.2 终端 C：产生几次自己的请求

```bash
curl http://127.0.0.1:18080/hello.txt
curl -I http://127.0.0.1:18080/hello.txt
curl "http://127.0.0.1:18080/hello.txt?demo=pro"
```

然后在运行 tcpdump 的终端按 `Ctrl+C` 停止。它会报告捕获数量。

### 8.3 检查文件

```bash
ls -lh "$HOME/kali-tool-lab/loopback.pcap"
capinfos "$HOME/kali-tool-lab/loopback.pcap"
```

若文件由 root 创建而普通用户无法读取，可把**这个练习文件**交回当前用户：

```bash
sudo chown "$(id -un):$(id -gn)" "$HOME/kali-tool-lab/loopback.pcap"
```

若包数为零，依次检查：服务是否还在、curl 是否确实成功、接口是否为 `lo`、过滤端口是否与服务一致。

<a id="wireshark"></a>
## 9. Wireshark / TShark：阅读抓包结果

### 9.1 用图形界面打开

安装并打开 Wireshark，然后选择上一步的 `loopback.pcap`。常见界面有三部分：包列表、协议树、原始字节。

本例使用了非常用 HTTP 端口 `18080`。如果协议没有被识别为 HTTP，在“**分析 / Analyze → 解码为 / Decode As**”中，把该 TCP 端口按 HTTP 解码。

可以从显示过滤器开始：

```text
tcp.port == 18080
```

再看：

```text
http.request
```

选择一次 GET 请求，展开 HTTP 协议树，找到请求方法、URI 和 Host。选择对应响应，查看状态码、响应头与内容。

### 9.2 在小屏上用 TShark

先显示包摘要：

```bash
tshark -r "$HOME/kali-tool-lab/loopback.pcap"
```

明确指定实验端口按 HTTP 解码，再只显示请求：

```bash
tshark -r "$HOME/kali-tool-lab/loopback.pcap" -d tcp.port==18080,http -Y http.request
```

整理成字段形式：

```bash
tshark -r "$HOME/kali-tool-lab/loopback.pcap" -d tcp.port==18080,http -Y http.request -T fields -e frame.number -e http.request.method -e http.request.uri -e http.host
```

你应能看到自己刚才请求的 `/hello.txt` 或 `/hello.txt?demo=pro`。

### 9.3 捕获过滤器和显示过滤器不同

| 过滤器 | 例子 | 生效时间 |
|---|---|---|
| 捕获过滤器 | `tcp port 18080` | 采样时决定哪些包进入文件 |
| 显示过滤器 | `tcp.port == 18080` | 阅读时选择显示文件中的哪些记录 |

`-Y` 后面使用显示过滤器，`-r` 读取已有文件，`-d` 指定解码方式，`-T fields` 和 `-e` 选择输出字段。完整语义见 [TShark 官方手册](https://www.wireshark.org/docs/man-pages/tshark.html)。

### 9.4 常见误解

- 文件存在但没有 HTTP：先核对封装、实验端口和 Decode As。
- 应用返回成功但抓包为空：可能选错了接口。
- 包数与 curl 次数不同：一次请求会包含多个 TCP 包，不能把包数等同请求数。
- 局部包有校验和提示：还应考虑抓取位置、分段与校验和卸载，不能只凭一处提示判断链路损坏。

<a id="network"></a>
## 10. curl、DNS 和路由诊断

### 10.1 curl：按层检查本机 HTTP

```bash
curl -v http://127.0.0.1:18080/hello.txt
```

阅读顺序：连接地址和端口 → 请求方法 → HTTP 状态码 → 响应头 → 内容。

保存响应头和内容：

```bash
curl -D "$HOME/kali-tool-lab/headers.txt" -o "$HOME/kali-tool-lab/downloaded.txt" http://127.0.0.1:18080/hello.txt
```

比较内容是否一致：

```bash
sha256sum "$HOME/kali-tool-lab/www/hello.txt" "$HOME/kali-tool-lab/downloaded.txt"
```

两个摘要应一致。常见状态：`200` 表示成功返回；`404` 常表示服务存在但路径不存在；连接被拒绝通常发生在 HTTP 交互之前。

### 10.2 DNS：名称解析和连接分别判断

对日常使用的公开文档站点，可以检查系统解析结果：

```bash
getent ahosts www.kali.org
```

装有 `dnsutils` 时：

```bash
dig www.kali.org A
```

名称能解析，不等于相应服务一定能连接；HTTP 已成功，也不等于所有应用的代理设置完全相同。

### 10.3 查看自己手机的网络状态

```bash
nmcli device status
ip -br address
ip route
```

如果要判断手机到自己的电脑或网关会走哪条路：

```bash
ip route get COMPUTER_IP
```

把 `COMPUTER_IP` 换成自己电脑的当前地址。查看结果里的出口接口和源地址。

### 10.4 SSH 超时应该怎么查

在手机本机检查服务：

```bash
systemctl is-active ssh
ss -ltn 'sport = :22'
```

在 Windows 电脑检查到手机 SSH 端口的连接：

```powershell
Test-NetConnection PHONE_IP -Port 22
```

这里 `PHONE_IP` 是两端实际可互通的手机地址。即使两端都显示连上 Wi-Fi，也可能受访客网络、客户端隔离、不同网段路由或 VPN 路径影响。先核对地址和网络路径，再判断应用认证；超时与“密码错误”不是同一种故障。

通过当前网络连接手机时，重启相应网络连接可能中断 SSH。需要调整网络时，先安排一个能恢复连接的操作位置，例如手机本地控制台或另一条已验证的管理链路。

<a id="openssl"></a>
## 11. OpenSSL：摘要与实验用证书

### 11.1 计算摘要

```bash
openssl dgst -sha256 "$HOME/kali-tool-lab/www/hello.txt"
sha256sum "$HOME/kali-tool-lab/www/hello.txt"
```

两种显示格式可能不同，但摘要值应一致。摘要只能用于内容比对；还要知道用于比较的摘要来自哪里。

### 11.2 创建一次本机实验用的临时证书

在自己的实验目录操作：

```bash
mkdir -p "$HOME/kali-tool-lab/tls"
cd "$HOME/kali-tool-lab/tls"
openssl req -x509 -newkey rsa:2048 -noenc -keyout lab.key -out lab.crt -days 1 -subj '/CN=localhost'
```

这是一天有效的自签实验材料。`lab.key` 是私钥，`lab.crt` 是证书；练习用的无口令私钥，不应被当作正式服务的密钥管理方案。

只读查看证书：

```bash
openssl x509 -in lab.crt -noout -subject -issuer -dates
openssl x509 -in lab.crt -noout -fingerprint -sha256
```

`subject` 是证书主题，`issuer` 是签发者，`dates` 是有效期，指纹用于比对证书内容。自签证书的这些字段可读，不代表浏览器已经信任它。

本节不需要向系统或浏览器安装新的受信任根证书。命令参数见 [OpenSSL req 官方手册](https://docs.openssl.org/3.6/man1/openssl-req/)。

<a id="files"></a>
## 12. 文件、ELF 和日志分析

### 12.1 file：先判断文件类型

```bash
file "$HOME/kali-tool-lab/www/hello.txt"
file /usr/bin/ls
```

第一条应识别出文本；第二条用于观察系统自己提供的 ELF 程序。文件扩展名只是名字的一部分，实际类型要看文件内容。

对于下载的软件、抓包或压缩包，先确认类型、来源和架构，再决定下一步使用哪个工具。

### 12.2 readelf：只读查看本机程序结构

```bash
readelf -h /usr/bin/ls
readelf -l /usr/bin/ls
```

| 输出部分 | 关注什么 |
|---|---|
| ELF Header | 位数、字节序、架构、文件类型 |
| Program Headers | 程序装载段与解释器等声明 |
| Machine | 本机 ARM64 程序通常对应 AArch64 |

读取这些声明没有运行该文件，也不能仅凭这些声明判断它的完整运行行为。

### 12.3 strings：查找可打印字符串

```bash
strings -n 8 /usr/bin/ls
```

`-n 8` 选择至少 8 个字符的字符串。结果可以提供帮助文本、路径或符号线索，但字符串出现不等于相应功能一定被执行。

### 12.4 日志：把“看到的现象”变成可定位的问题

查看当前用户会话的最近日志：

```bash
journalctl --user -b -n 100 --no-pager
```

查看 SSH 服务日志：

```bash
sudo journalctl -b -u ssh -n 80 --no-pager
```

查看图形会话服务日志：

```bash
sudo journalctl -b -u phosh -n 100 --no-pager
```

| 选项 | 含义 |
|---|---|
| `-b` | 当前启动批次 |
| `-u NAME` | 选择一个服务 |
| `-n NUMBER` | 选择最近若干行 |
| `--no-pager` | 直接输出，便于手机阅读与保存 |

排错记录建议写清：发生时间、启动入口、完整错误行、是否可以稳定重现，以及改动前后的结果。公开提交日志时应省略口令、令牌、个人连接参数和设备唯一标识。

<a id="packages"></a>
## 13. 软件安装、更新与 Python 环境

### 13.1 搜索、查看、安装、确认

以一个需要的工具为例，先把 `PACKAGE_NAME` 换成真正的软件包名：

```bash
apt search PACKAGE_NAME
apt show PACKAGE_NAME
sudo apt install PACKAGE_NAME
dpkg-query -W PACKAGE_NAME
```

软件包名和可执行文件名不一定相同，例如本机 `gnome-console` 的入口是 `kgx`。安装成功后仍找不到桌面图标时，还要检查桌面入口和 Phosh 的应用筛选。

### 13.2 下载的 deb 文件

先确认架构和发布方提供的摘要：

```bash
dpkg --print-architecture
sha256sum APP_arm64.deb
```

安装本地文件时，`./` 表示当前目录中的文件：

```bash
sudo apt install ./APP_arm64.deb
```

这与从仓库安装一个名为 `APP_arm64.deb` 的包不同。APT 可以同时处理可从已配置仓库取得的依赖。

### 13.3 更新前看清变更

```bash
sudo apt update
apt list --upgradable
sudo apt -s full-upgrade
```

`-s` 是模拟，便于先阅读计划。决定实际执行时使用：

```bash
sudo apt full-upgrade
```

Kali 是滚动发行版，更新方式与仓库配置见 [Kali 更新说明](https://www.kali.org/docs/general-use/updating-kali/) 和 [APT 源说明](https://www.kali.org/docs/general-use/kali-apt-sources/)。

本工程还使用了 Mobian 发行组件和图形工具来源，并保留了板级内核、图形与硬件服务的本地构建件。涉及这些组件的更新，应同时保留当前可恢复材料，并在更新后复测相应功能。软件包版本与实际运行的本地构建版本可能不同。

查看当前源文件，而不是直接用别的镜像配置覆盖它们：

```bash
ls /etc/apt/sources.list.d
cat /etc/apt/sources.list
```

### 13.4 为自己的 Python 项目建立环境

项目依赖放在项目环境中，系统图形程序继续使用相应的系统解释器和发行版组件。需要虚拟环境时：

```bash
sudo apt install python3-venv
mkdir -p "$HOME/projects/tool-notes"
cd "$HOME/projects/tool-notes"
python3 -m venv .venv
. .venv/bin/activate
python -V
```

退出虚拟环境：

```bash
deactivate
```

如果系统 GTK 程序提示缺少 `gi`，应核对它实际用了哪个 Python、是否安装 `python3-gi` 以及对应 GTK 的 typelib，不应通过替换 `/usr/bin/python3` 来处理。

<a id="phone"></a>
## 14. 手机操作与硬件适配要点

### 14.1 找到已安装的应用

从底部打开应用概览或应用列表，搜索程序名。Phosh 会依据应用是否适合手机等条件筛选列表；本机还有“**显示全部应用**”开关。

常用入口：

| 应用 | 用途 |
|---|---|
| 控制台 | 运行本文命令、查看工具输出 |
| 设置 | Wi-Fi、移动网络、蓝牙、声音等系统选项 |
| 移动设备设置 | Phosh 手机界面与屏幕键盘等选项 |
| 传感器检测 / 指南针 | 本工程的只读传感器界面 |
| 相机 | 本机 Snapshot 图形入口 |
| 电源信息 / 功率控制 | 本工程的电量和功率面板 |

### 14.2 中文输入和终端输入

本机已配置简体中文和拼音输入环境。点击文本框后，通过屏幕键盘的语言或布局切换键选择中文拼音；输入拼音后点选候选。运行终端命令时切回便于输入半角符号的英文布局。

命令里的引号、斜杠、减号与空格需要保持原样。把中文引号粘进命令、把 `-` 改成其他横线，都可能改变语法。

### 14.3 旋转、分辨率和缩放

这台手机的当前面板模式为 **1080×2400、约 121.718 Hz**，全局输出缩放为 **3 倍**。

| 状态 | 旋转后的像素坐标范围 | 对应逻辑尺寸 |
|---|---|---|
| 竖屏 | 1080×2400 | 约 360×800 |
| 横屏 | 2400×1080 | 约 800×360 |

应用可用区域还会扣除状态栏、导航区域等。横屏截图宽高交换，并不意味着面板换成了另一种清晰度。

如果系统状态栏大小不变，而某个应用整窗文字变小，可能是应用的最小窗口尺寸触发了合成器的 `scale-to-fit`。本工程已为两个图形工具补充滚动布局，并调整 Hijacker 的过大最小高度；这与改变全局屏幕缩放是不同的修复。

本机的额外旋转过渡属于本地 Phoc 扩展。官方 Phoc 0.59 已有模式切换遮罩淡出，本工程继续参考 Android 居中旋转与缓动方式改善内容过渡。其他镜像的实际效果应按其合成器版本判断。

### 14.4 无线、USB、蓝牙与蜂窝分别验收

- Wi-Fi 能正常联网，不代表所有无线接口工作模式都已实测。
- USB 网络管理链路可用，不代表手机正作为 U 盘导出文件。
- 普通耳机配对和播放，应在系统蓝牙与声音设置中确认。
- 蜂窝数据、短信、普通语音和 VoLTE / VoNR 是不同功能，不能只凭状态栏网络图标推断全部可用。

本机已有相应板级服务和部分实测覆盖，但功能范围仍应查本工程的当前记录。尤其不要从别的手机驱动清单直接推断当前硬件能力。

### 14.5 相机、指纹、电池与温控

| 项目 | 使用时应区分的事实 |
|---|---|
| 相机 | 本机已有取帧与预览路径；软件 ISP 出图不等于原厂硬件 ISP 全部能力 |
| 指纹验证 | 应用内录入和匹配，与系统登录、锁屏和 sudo 认证分别处理 |
| 电量 | 是电量计和桌面服务的估计值，不等于已经测得电芯完整容量 |
| 功率面板 | 模型预算、输入限制和实测功率是不同读数 |
| 温控与挂起 | 短时测试不代表所有长时间待机、深睡恢复场景已验收 |

日常以已有的电源和温控策略使用。电池规格、原厂校准和安全存储不属于这份工具教程的可迁移配置。

<a id="troubleshooting"></a>
## 15. 常见问题与排错顺序

### 15.1 先定位问题属于哪一层

| 层次 | 问题举例 | 先看什么 |
|---|---|---|
| 应用 | 点图标闪退、Python 导入失败 | 程序入口、依赖与完整报错 |
| 图形会话 | 不能连接显示、窗口缩放异常 | 本机终端、Wayland 会话、窗口最小尺寸 |
| 服务 | SSH、蓝牙或网络服务没有运行 | `systemctl` 与该服务日志 |
| 接口 | 页面没有可选网卡或设备节点 | `ip`、`iw`、当前 USB 组合 |
| 驱动 / 固件 | 有接口但某功能不可用 | 内核、驱动绑定、日志与实机证据 |
| 外部条件 | 两台设备不能互通、耳机不支持某编码 | 网络路径、对端设备和协商状态 |

### 15.2 快速排错表

| 现象 | 检查顺序 |
|---|---|
| `command not found` | 核对包名与可执行文件名，再用 `command -v` 和 dpkg 确认 |
| `Permission denied` | 看当前用户、文件属主与权限；分别判断是否需要 sudo |
| GTK 导入失败 | 看解释器路径、`python3-gi` 和对应 GTK typelib |
| GUI 在 SSH 中报显示错误 | 回手机图形控制台核验启动，避免混用 root 与普通用户的会话环境 |
| `glycin` / 图标加载中止 | 核对启动身份、HOME 与缓存环境 |
| `Error creating proxy: The connection is closed` | 核对进程身份和 D-Bus 会话身份是否一致 |
| 横屏后只有应用字体变小 | 核对应用最小尺寸、滚动容器和合成器缩放 |
| tcpdump 没有记录 | 核对接口、端口、过滤器和是否确实产生了流量 |
| TShark 没有 HTTP 结果 | 核对抓包封装与 Decode As，尤其是本文的 18080 端口 |
| SSH 超时 | 核对可互通地址、路由和 22 端口；再处理认证问题 |
| 工具窗口正常但某页面没功能 | 分别核对组件、接口和硬件支持，保留实际错误输出 |

### 15.3 图形会话需要重新启动时

先保存工作。下面的操作会关闭当前图形会话中的应用窗口：

```bash
sudo systemctl restart phosh
```

适合从另一条仍可用的管理终端执行，并在之后确认桌面恢复。这个动作与整机重启不同。

### 15.4 保存自己的练习文件和配置

本文的样本放在 `~/kali-tool-lab/`。可以把整个目录作为自己的实验记录保存。用户配置与其他个人备份应存放在自己控制的位置，和准备公开发布的教程或汉化包分开。

例如备份当前用户的配置：

```bash
mkdir -p "$HOME/Backups"
tar -czf "$HOME/Backups/user-config-$(date +%F).tar.gz" -C "$HOME" .config
```

这个文件级备份不能代替完整系统和启动分区的恢复材料。本工程的社区适配还涉及板级内核、固件与设备专属资料，恢复时使用该机自己的版本记录。

<a id="references"></a>
## 16. 练习路线、验证范围与参考资料

### 16.1 建议的练习顺序

1. 打开两个图形工具，确认版本，认识页面与本机接口。
2. 用 NetHunter 自定义命令创建一次本地标记，再在控制台读回。
3. 启动第 6 节的回环 HTTP 服务，用 `ss` 和 curl 验证。
4. 用 Nmap 对照服务运行与停止的端口状态。
5. 用 tcpdump 保存同一组本机请求，再用 TShark 或 Wireshark 解码。
6. 比较源文件与下载文件的 SHA-256。
7. 查看一次本地实验用证书和系统 ELF 声明。
8. 练习记录“输入、实际输出、时间、解释”，形成自己的工具笔记。

### 16.2 本文对应的实际验证范围

- 实机环境已核对为原生 Kali / Phosh，两个 Linux 图形应用分别为 Hijacker 1.2 和 NetHunter 1.9.2。
- 本工程汉化包含 131 条译文；此前做过 65 项 GTK 文本核验与两个状态标签往返检查，并实际打开过中文版。
- 这些结果不等于已经执行或验收全部无线、USB、蓝牙操作。本文没有把按钮存在写成硬件能力证明。
- 本文的本机与离线练习是可按步骤复现的学习路径；版本、地址和硬件条件仍以读者自己的设备为准。

### 16.3 仓库内入口

- [汉化资源、界面补丁与下载](../localization/nethunter-tools-zh-cn/README.md)
- [Android 设备信息采集技能](../skills/android-device-inventory/SKILL.md)
- [原生 NetHunter Pro 安装评估技能](../skills/nethunter-pro-install/SKILL.md)
- [Phosh 日常应用开发技能](../skills/nethunter-pro-app/SKILL.md)

### 16.4 官方与上游资料

- [Kali NetHunter Pro](https://www.kali.org/docs/nethunter-pro/)
- [NetHunter 各版本与结构](https://www.kali.org/docs/nethunter/)
- [Kali APT 源](https://www.kali.org/docs/general-use/kali-apt-sources/)
- [更新 Kali](https://www.kali.org/docs/general-use/updating-kali/)
- [Phosh 项目](https://phosh.mobi/)
- [Phoc 0.59 输出处理源码](https://gitlab.gnome.org/World/Phosh/phoc/-/blob/v0.59.0/src/output.c)
- [Hijacker Linux 上游](https://github.com/Shubhamvis98/hijacker)
- [NetHunter Linux 上游](https://github.com/Shubhamvis98/nethunter-linux)
- [Nmap 官方手册](https://nmap.org/book/man.html)
- [tcpdump 手册](https://www.tcpdump.org/manpages/tcpdump.1.html)
- [TShark 手册](https://www.wireshark.org/docs/man-pages/tshark.html)
- [Wireshark 用户手册](https://www.wireshark.org/docs/wsug_html_chunked/)
- [OpenSSL 文档](https://docs.openssl.org/3.6/)

工具和界面会随版本更新。发现本文步骤与当前程序不一致时，先记录软件包版本和实际入口，再对照相应上游文档。

