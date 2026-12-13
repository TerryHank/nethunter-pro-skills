# Phoc 0.59.0 旋转动画补丁，revision 4

2026-12-14：在一台原生 Kali/Phosh 手机完成实屏测试，机主接受当前效果。仅此设备的经验，不是 Kali/Phosh 官方功能或跨机型保证。源码版本标识保留 `cezanne-rotation4`，用于和已构建实测版本对应，不携带机主身份或连接参数。

## 内容和适用范围

- `rotation4.patch`：6 个源文件的合成器及内嵌 wlroots GLES2 改动。
- `distribution.patch`：对应 Kali/Debian 源包的上游修复，必须先应用。
- `upstream/`：摘要已核对的官方 Phoc 原始源码包，包含所需的 wlroots 子项目源码。
- `sources.json`：输入及 6 个结果文件摘要、官方来源和打补丁顺序。
- `prepare.py`：解包到新的工作目录、检查并应用补丁、核对结果；可选编译，不安装、不改变正在运行的桌面。
- `verification.json`：24 项原生测试、隔离测试及实屏呈现的汇总。日志中的长帧保留，不宣称绝对无卡顿。
- `LICENSES/`、`debian-copyright`、`NOTICE.md`：上游许可与署名。

适用于这里固定的 Phoc 0.59.0、发行版补丁和内嵌 wlroots 0.20.2。GLES2 路径加入 GPU 纹理旋转、阻尼弹簧、反向时角速度延续、场景缓存及实际呈现统计。其他合成器、不同源版本、其他 renderer 和显示驱动需另行移植与实测。动画仍遵从系统动画开关；不通过改变物理模式或全局 scale 实现过渡。

## 可复现准备与构建

Python 3.10 以上和 Git 即可离线准备源码。在本目录运行，输出目录必须是新的目录：

```sh
python3 prepare.py --out ./work-rotation4
```

在匹配的 Linux 构建环境先核对 `meson.build` 和发行版构建依赖，按实际需要安装缺项。ARM64 原生构建和交叉构建不是同一流程。依赖齐全后，可直接准备并构建：

```sh
python3 prepare.py --out ./native-build-rotation4 --build --jobs 2
cd native-build-rotation4/phoc-0.59.0
LC_ALL=C.UTF-8 xvfb-run -a -s '-screen 0 1280x1024x24 -noreset' meson test -C build --print-errorlogs --num-processes 2
```

`-noreset` 保持测试显示的 X11 atom 状态；此前不保留该状态会使一个测试环境用例失败。不要据此跳过真实编译错误。记录实际编译器、依赖版本、构建日志和输出摘要。

## 部署与回退

先检查 `build/src/phoc --version`、动态依赖和目标架构。在目标机把构建结果放到独立版本目录，保留系统 `/usr/bin/phoc`。使用该版本 `phosh-session` 已有的 `~/.phoshdebug` / `COMPOSITOR` 覆盖机制前，阅读实际启动脚本并备份整个用户配置；其他桌面使用它自己的正式机制。

仅修改本次负责的 COMPOSITOR 设置。切换需要重启图形会话，会关闭窗口；它不是整机重启。保留已有管理通道和上一版选择器，若新桌面未正常就绪，恢复之前配置并重新启动图形会话。不要覆盖发行版二进制、删除整个配置，或套用本机原来的 SSH、用户和路径。

验收正常方向、左右横屏、返回、快速反向、输出关开、触摸和唤醒。分别记录物理模式、逻辑 scale、首帧延迟、呈现间隔 p50/p95/max。录屏增加负载，因此也测不录屏情况。最后由机主确认实际观感，结束临时录屏和空闲抑制器。

本包只提供源码与构建入口，未包含能在其他手机上直接安装的二进制或刷机镜像。
