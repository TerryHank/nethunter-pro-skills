# GTK 横屏布局增量

在已发布的中文基线上追加：Hijacker 1.2 的 3 个页面、NetHunter 1.9.2 的 7 个页面改为可滚动容器，说明允许换行，Hijacker 不必要的最小高度 400 降为 180。仅涉及布局，没有后端命令或操作流程变化。许可 GPL-3.0-or-later，上游署名见 UPSTREAM-NOTICE.md。

先核对 supported-sources.json 的 before 摘要并备份这 3 个文件。对源码副本使用 `git -c core.autocrlf=false apply --check --unidiff-zero layout.patch`，去掉 --check 后应用，再核对 after 摘要。关闭此命令的自动行尾转换，确保 Windows 上也能逐字节复现。补丁路径以系统根目录为基准；新版本需重新适配，不能使用 --reject 部分应用后声称完成。反向补丁加 --reverse，仅撤回本增量，不撤回已有译文。实际部署按用户授权处理文件权限，重新点开应用验证。

样本字形高度记录在 font-size-measurement.json：原来竖/横/竖为 41/32/32 像素，修改后为 41/41/41。输出 scale 与物理模式保持不变。此数据仅对应已测试手机和文字样本。
