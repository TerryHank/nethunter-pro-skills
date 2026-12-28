# Redmi K30 至尊纪念版的 QC 2.0 充电策略

适用对象为已移植到原生 Linux 的 Xiaomi cezanne。仓库保存本机使用的电源策略、测试和测量汇总。这里没有刷机镜像，也没有自动启用直充的安装器。

## 输入功率与电荷泵复核

[本次功率实测与原厂直充路径](POWER.md)记录了输入电流与电池电流分开调整后的结果。最高记录来自此前同一组合的受控试验。新版本只在已经确认的 QC2 9 V 主充电路径上，为手机运行时的额外用电调整输入额度。未解锁 33 W，也没有让 BQ25968 在固定电压下启泵。

## 为什么约六成电量时回到了 5 V

旧策略还在升流时，电芯端电压依次达到 4.228、4.284、4.319、4.322 V。旧策略在 4.284 V 继续把电池充电电流设置从 1.6 A 提到 1.8 A。达到项目已有的 4.32 V 退出点后，服务结束 QC2 会话。旧版实测 9 V 连续约 43 秒，退出时桌面约 60%，稍后显示约 62%。电量百分比没有用作这个判断。带载端电压受电流、温度和电池状态影响，无法由这组读数单独判定电池健康度。

## 原厂对照

ReA 从原厂 MIUI V14.0.5.0.SJNCNXM 的 ARM64 Image 验证了充电管理器、XMUSB350、MT6360 和 BQ2597X 的编译选项。随后用 Capstone 核对关键指令，并解析同版 overlay。文件偏移和哈希只适用于该版本。对照用的两个开源文件均核验过 Git blob，公开源码与出厂内核仍可能有差异。

- [小米 SwitchCharging2 源码](https://github.com/MiCode/Xiaomi_Kernel_OpenSource/blob/9be022c0db171ac622e528752410d613c0e4e64d/drivers/power/supply/mediatek/charger_cezanne/mtk_switch_charging2.c#L1035-L1115)中，QC2 复检后按高压允许状态选择 5 V 或 9 V。Image 偏移 0xf1a240 和 0xf1a248 对应复检和选择分支。QC3 系列和 PPS 的直充入口另有电量、温区和完成状态判断。0xf1a04c 和 0xf1a310 均与 89 比较，与开源实现的低于 90% 条件相符。不能把这个条件套给 QC2。
- [普通充电限流](https://github.com/MiCode/Xiaomi_Kernel_OpenSource/blob/9be022c0db171ac622e528752410d613c0e4e64d/drivers/power/supply/mediatek/charger_cezanne/mtk_switch_charging2.c#L277-L342)中，QC2 候选输入上限为 1.5 A。候选值还会由状态、温度和其他限流策略调整。它不能作为实时输入或电芯额定参数。
- [小米分段电流策略](https://github.com/MiCode/Xiaomi_Kernel_OpenSource/blob/9be022c0db171ac622e528752410d613c0e4e64d/drivers/power/supply/mediatek/charger_cezanne/mtk_charger.c#L1732-L1815)按电芯电压控制充电电流，并用回差避免来回切换。0xf03d20 对应可选分支。该 overlay 的 fragment@64 选择 SwitchCharging2，分段点为 4.25 V 和 4.45 V，未声明 enable_cv_step。内核含有可选的 100 mA 渐降逻辑，不能据此认定它在这台出厂 ROM 上启用。
- [同型号荣耀头公开实测](https://www.chongdiantou.com/archives/1740620857632.html)列出了 QC 2.0。手机上的协议判断以实机双路 VBUS 为准。该组合没有实测到 QC3 系列或 PPS 直充入口。33 W 未验收，未打开电荷泵，也未套用原厂 4.45 V 或 4.48 V 的电芯目标。

## 本次适配

固定 QC2 请求和电池侧限流分开管理。只在新接入、正向识别为独立充电器、没有数据会话和 PD 协商时检查 QC。已确认专用充电源时，可临时断开未连接的 USB gadget，退出时恢复。只在看到 HVDCP、稳定的 QC2 和两路实测电压都匹配后升流。对已连接的 USB 数据、PD 和直充路径不发 QC2 升压命令。

本机沿用 4.35 V 和 2 A 电池保护边界，QC2 的基础电流表最高设置输入 1.1 A 和电池侧 1.8 A。负载补偿只在端口同时报告 1.5 A、双路电压确认有效、温控额度允许时工作，输入最高受 1.5 A 约束，不提高电池侧上限。实际电流由充电芯片和负载共同决定。新策略给当前电量计留出 14 秒反馈时间，达到 4.25 V 时暂停升流，达到 4.28 V 时优先降低电流。降流后电压需低于 4.20 V 才重新尝试升流。电芯到 4.32 V、健康或温控异常、失去有效供电等情况仍触发退出。退出后等实际电压恢复到 5 V 范围，再按普通充电路径处理。上述参数为本机适配值，未照搬原厂的高电流档位。

## 首次分段降流验收（上一版）

荣耀 HN-200500C07，普通 USB-A 转 USB-C 数据线。重插手机端后由常驻服务自动升压。以下为亮屏操作结束后、屏幕关闭期间的连续有效区间，结束点为停止采样，充电服务继续运行。

| 读数 | 结果 |
|---|---|
| 双路传感器确认的 QC 2.0 9 V | 506 组，连续 505 秒，未缺测 |
| 实测输入电压 | 8.725 至 8.883 V，两路最大差 0.044 V |
| 手机端平均输入 / 峰值 | 5.299 W / 5.889 W |
| 电芯平均净功率 / 电荷计数增量 | 4.675 W / 155.37 mAh |
| 桌面电量 / 最高电池温度 | 68.351% 至 74.861% / 22.4 °C |
| 第 443 秒的电流调整 | 电芯 4.280 V 时，电池电流设定 1.2 A 降至 1.1 A，输入限流 0.80 A 降至 0.75 A |

退出条件未触发。降流后仍观测约 62 秒，电芯回落至 4.258 V，9 V 档持续。实测证明当前电量段可在充电过程中减流并维持 QC2。功率不能按 9 V 乘电池电流计算，也不能把桌面电量差当作容量测量。新旧测试的起始电量及负载不同，不以时长之比推断充电速度提升倍数。

[查看脱敏汇总](measurements.json) · [查看原厂静态核对结果](stock-policy.json)

## 文件与复核

- `wall.py` 对应手机的 `/usr/local/sbin/k30-wall-charge`。配套 `k30-wall-charge.service` 原样保留，旧描述仍写 5 V。依赖本机已有的 cezanne-battery-guard、cezanne-thermal、USB gadget、cezanne-pd-input、pyudev 和特定 sysfs。缺少这些组件时不能直接移植。
- `pd-hook.patch` 记录现有 PD 交接点。旧文件 SHA-256 以 f5f40146 开头，应用补丁后与实机以 02d8aa79 开头的文件完全一致。已装过该补丁的设备无需重复应用。
- `rollback.sh` 默认只核对当前版本、原备份及单元哈希。仅在这次保留了 v4 备份的安装环境支持显式回退。已在手机上执行检查，未实际回退。无需改写电量计。
- `rea-config.json` 和 `stock-policy.json` 是脱敏后的配置与交叉核对结果。原厂文件需由持有者自行提供。只读核对命令使用 Capstone 5.0.7，参数依次为未压缩的原厂内核和第一张 DTBO overlay。
- `observe.py` 在这台手机上只读采样，默认不发布原始记录。`analyze.py` 按连续有效区间计算功率，遇到缺测、拔线、协议变化或时间跳跃会断开区间，避免把相隔的几段拼成一次连续快充。测量使用手机端 ADC 和电量计，未使用外接功率计。

在此目录内执行离线测试和原厂对照

```sh
python3 -B -m unittest -v test_wall test_analyze
python3 -B verify_stock.py Image dtbo-overlay-00.dtb
```

在已配置的手机上复测并保留本地原始数据

```sh
umask 077
python3 -IBu observe.py 600 > session.jsonl
python3 -IB analyze.py session.jsonl
```

电脑和 K30 上各 38 项测试通过。故障、温控、PD 和接电脑的分支用模拟文件系统验证。实机范围仅为本次荣耀头、普通线及表中电量区间，未进行零至满电、重启、其他充电头或另一块电池的验收。
