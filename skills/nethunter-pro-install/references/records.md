# 离线记录与检查

需要统一交接时，在技能根目录运行下列命令。参数路径可用绝对路径，示例中的相对路径从当前工作目录解析。

```text
python scripts/port_case.py init ./phone-case
python scripts/port_case.py inspect ./phone-case/input.img
python scripts/port_case.py review ./phone-case
```

`init` 只创建新目录、`case.json` 和 `checks.csv`。每台设备用独立档案，用户已有记录时打开现有目录，避免覆盖。映像由项目提供，脚本不下载文件。CSV 是验收起点，按设备能力和本轮范围增减行。

需要断点续作时运行 `python scripts/sop_progress.py template --goal install`，将输出按 UTF-8 保存为对应案例的 `progress.json`。可选 `assess`、`install`、`repair`、`restore`。阶段使用 `pending`、`running`、`blocked`、`verified`、`not-applicable`，只有 `pending` 可留空 `note`。在 `note` 写本阶段的证据路径、在跑的任务或阻塞原因。不适用要么由本轮范围决定，要么有设备能力证据。

执行长任务或真实写入前，将 `active_job` 设为含 `stage`、`operation`、`log` 的对象。完成并核实后再设回 `null`。阶段标为 `running` 或存在 `active_job` 时，续作先查原进程和结果，之后才考虑重做。`sop_progress.py review <案例目录>` 只读记录，目的是提示续作位置。发现已有工程没有进度文件就读其当前日志和实机；发现记录已完成仍需对照用户目标和验收表。这些状态由现场证据填写，不由脚本授权或自动判断。

## 填写 case.json

| 字段 | 值的含义 |
|---|---|
| device.variant、board、architecture | 当前硬件变体、设备代号或板级标识、内核目标架构。没有代号时写可区分硬件版本的其他事实 |
| device.identity_evidence、unique | 脱敏证据位置，以及是否唯一确定目标。未确认用 null |
| route、support_evidence | official、community、research、unsupported 或 unknown。填写支持文档地址、发布时间、版本及实机适用依据 |
| goal、preserve_user_data、data_effect | 写清试启动、共存、普通开机或恢复等目标。要保留机主的数据时写 true，未知写 null。影响分别用 preserve（保留）、erase（清除）、external（覆盖外置介质）、mixed（部分清除）或 unknown |
| user_data_plan、recovery_plan | 真实数据覆盖、缺项、外部副本、恢复入口与恢复风险。未触及用户数据时说明判断根据 |
| boot_access | supported 表示有明确的可用原生入口，unlocked 表示已核实解锁且有适用路径。其他值留作待查 |
| slot_scheme | single、ab、virtual-ab、unknown。整盘、文件和临时启动无需为了填表假设 Android 分区 |
| artifacts | 仅记录实际交给安装工具的输入，每个落点按真实顺序一条。仅供追溯的原包、构建中间件和校验值另记入 observations，避免误报重复写入 |
| observations | 按时间追加本轮实测、上轮结果、当前授权影响范围和证据路径。不要写口令或设备唯一号 |

## 填写 artifacts 每条记录

- `file` 相对路径从 case.json 所在目录解析，也可使用本机绝对路径。仅填写可信的本地普通文件。不会自动读取设备节点或从工具输出猜测目标。不要将陌生人的记录直接作为本机文件读取清单。
- `role` 描述材料作用。`target` 写核实后的具体目标，`target_kind` 选择 disk、partition、logical、file、installer 或 memory。安装器及内存布局需要人工对照设备文档。
- `mode` 记录真实工具和环境。引导器 fastboot 记为 bootloader-fastboot，用户空间记为 fastbootd，专用流程按实际记录。`slot` 取 a、b、shared、managed 或 null。managed 表示发布工具明确负责选槽。
- `target_bytes` 是当前落点允许的字节数，文件目标用实际可分配空间，不能把介质总容量填给单个分区。十六进制输出先换成十进制整数。自定义安装器、临时内存目标可留 null。
- `source` 记录发布者、版本、适用变体和验证证据。可在 `variant` 填写发布清单给出的目标变体，文字不一致时会提示核实别名。`match` 填写基于这些证据的匹配结论，未查清时保留 null。`sha256` 写入来自可信清单或已复核构建记录的预期值，仅计算送检文件自身的哈希不能验证来源。
- `size_basis` 默认 auto。已由文档与格式工具核实的未识别裸文件可选 raw。另有核实的实际写入长度时可选 expanded 并填写整数 `expanded_bytes`，不能用它覆盖可计算的映像长度。容器仍需根据发布说明拆分检查。
- `recovery` 记录该动作失败时要恢复的版本、依赖、验证方法及数据影响。

## 解释输出

命令行输出使用 UTF-8。引导映像只按 [AOSP mkbootimg 头部定义](https://android.googlesource.com/platform/system/tools/mkbootimg/+/refs/heads/main/mkbootimg.py) 核对已知版本的基础长度及主要段对齐，不校验设备树内容、所有可选段、引导签名或启动兼容性。分区别名、厂商特殊数据区、共享介质、加密与安装器隐式擦除仍须人工查证。

`inspect` 计算 SHA-256、文件长度和格式线索。普通头部匹配仅是线索，需由同版本工具核对头部和签名。[Android 稀疏格式](https://android.googlesource.com/platform/system/core/+/refs/heads/main/libsparse/sparse_format.h)按 v1.0 块结构计算逻辑长度，不展开内容、不校验 CRC。未知格式、压缩流、尾部附加数据和其他版本只交给支持该格式的工具另核，不能用压缩体积代替实际写入容量。

`review` 输出各文件计算结果和差异，退出码 0 表示已实现的检查未发现差异，1 表示有待核实项，2 表示无法完成检查。重复目标可能是文档规定的分阶段动作，需要解释。工具不判断型号字符串真伪、不验证用户授权、不校验签名链，也不检查实际连接状态。现场情况有变化时重新采样。
