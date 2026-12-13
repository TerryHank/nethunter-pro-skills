# Hijacker / NetHunter 简体中文汉化包

适用于 Linux / Phosh 上的 **Hijacker 1.2** 和 **NetHunter 1.9.2**。

提供 131 条中文译文、gettext 资源和仅涉及显示文字的补丁。已在本工程的原生 Kali 手机环境中打开两个中文版，并核验 65 项 GTK 控件和两个开始/停止状态标签。程序名、接口名和命令保持原文。

## 下载

- [v1.0.0 汉化包](dist/nethunter-tools-zh-cn-v1.0.0.zip)
- [压缩包 SHA-256](dist/SHA256SUMS.txt)
- [Hijacker 中文截图](screenshots/hijacker-zh.png)
- [NetHunter 中文截图](screenshots/nethunter-zh.png)

## 内容

- `translations/`：48 条 Hijacker、83 条 NetHunter 的可编辑 `.po`。
- `locale/zh_CN/LC_MESSAGES/`：对应的 `.mo`。
- `patches/`：零上下文的界面补丁，原文件及结果哈希见 `supported-sources.json`。
- `verification/`：离线补丁、编译、控件文本和状态标签验证记录。
- `screenshots/`：中文版实机画面。

这是已有应用的本地化增量，使用时需先安装对应版本及其依赖。包内提供译文与显示补丁，不打包应用后端、连接配置、账号凭据或手机数据。

## 应用译文

先备份目标版本的两个 Python/UI 文件，并对照 `supported-sources.json` 的原文件哈希。补丁路径以系统根目录为基准（`a/usr/lib/...`），使用支持零上下文的工具应用，例如 Git 的 `apply --unidiff-zero`。将 `locale/zh_CN/LC_MESSAGES/` 下两个 `.mo` 放到 `/usr/local/share/locale/zh_CN/LC_MESSAGES/`，随后重新打开应用。

Python 和 GtkBuilder 使用同一翻译域，按钮文字与依赖它的状态比较同步翻译。界面补丁不改变底层命令、参数或原始输出的查找词。此次离线验证把补丁应用到原始文件副本，确认结果与实机验证过的本地化文件逐字节一致。

应用版本升级可能覆盖改动，应先比较新版源码再适配。外部命令的任意原始输出不在全量翻译范围内；本仓库的验证范围是汉化和界面加载。

## 预览

| Hijacker | NetHunter |
| --- | --- |
| ![Hijacker 中文界面](screenshots/hijacker-zh.png) | ![NetHunter 中文界面](screenshots/nethunter-zh.png) |

## 许可

GNU GPL v3。上游来源、署名及汉化维护信息见 [NOTICE.md](NOTICE.md)。

## 2026-12-14 维护补充

汉化 v1.0.0 的原包保留不变。基于此中文版本追加的[横屏窗口布局增量](../../patches/tool-window-layout/README.zh-CN.md)和[启动会话修复记录](../../patches/tool-session/README.zh-CN.md)单独维护。先核对各自支持的原件摘要，再按实际需要应用；它们不改变工具后端操作。
