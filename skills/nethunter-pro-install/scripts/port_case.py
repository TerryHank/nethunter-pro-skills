"""Local case notes and read-only consistency review. Python 3.10+."""
import argparse
import csv
import json
from pathlib import Path
import re
import sys
from image_info import inspect_image

IMAGE = dict(file="", role="", target="", target_kind="", mode="", slot=None, variant="",
             target_bytes=None, sha256="", source="", match=None, size_basis="auto",
             expanded_bytes=None, recovery="")
TEMPLATE = dict(
    device=dict(variant="", board="", architecture="", identity_evidence="", unique=None),
    route="unknown", support_evidence="", goal="", preserve_user_data=None, data_effect="unknown",
    user_data_plan="", boot_access="unknown", slot_scheme="unknown", recovery_plan="",
    artifacts=[IMAGE], observations=[])
CHECKS = [
    ("发行来源及安装目标", "核对发行清单、系统版本、内核和启动来源"),
    ("普通开机", "排除测试入口后按用户目标正常开机"),
    ("自主重启", "核对新启动编号、正常入口、关机至服务各阶段时间和主要服务"),
    ("根与数据持久性", "核对挂载及经授权的测试标记跨启动可读"),
    ("桌面、显示与输入", "普通用户可进入桌面并实际操作，检查旋转和触摸位置"),
    ("语言与键盘", "界面文案、中文显示、候选生成、触摸选字分开验证"),
    ("设置与指定应用", "从真实桌面入口打开并操作，确认用户要求的配置"),
    ("电源及热管理", "区分电量、USB 输入、电芯净值、协议和温度读回"),
    ("休眠唤醒", "分别记录回调、系统睡眠、实际唤醒和唤醒后服务"),
    ("无线连接", "按目标验证本机连接、断开和重连"),
    ("蜂窝通信", "识卡、注册、数据、通话和短信按授权分开验收"),
    ("扬声器与麦克风", "验证实际出声和本人同意的录放音"),
    ("蓝牙媒体与重连", "实际配对、耳机/音箱播放、断开重连及恢复输出"),
    ("蓝牙通话与耳机麦克风", "确认通话配置，回放和录音分别测量，恢复媒体配置"),
    ("后置相机", "逐个镜头验证取帧及应用预览"),
    ("前置与红外相机", "分别核对硬件、实际取帧及应用路径，不能沿用后摄结果"),
    ("传感器", "对照原厂清单，静态、动态和唤醒后分别采样"),
    ("图形加速", "确认实际设备、计算、渲染和窗口显示"),
    ("生物识别", "仅机主在场并授权时测试正例、反例及持久性"),
    ("NFC 与振动", "分开记录真实标签测试、内核振动回执与触感"),
    ("其他板载外设", "依据原机清单增减项目"),
    ("恢复与交付", "标明已备份范围、未覆盖项、回退验证和原件清单")]


def init(folder):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "case.json").write_text(json.dumps(TEMPLATE, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8")
    with (folder / "checks.csv").open("x", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["项目", "验证方法", "状态", "版本或启动批次", "时间", "证据路径", "未确认范围"])
        writer.writerows([item, method, "未测", "", "", "", ""] for item, method in CHECKS)
    return {"created": str(folder), "files": ["case.json", "checks.csv"]}


def integer(value):
    return type(value) is int and value > 0


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def review(folder):
    obj = json.loads((folder / "case.json").read_text(encoding="utf-8-sig"))
    if not isinstance(obj, dict) or not isinstance(obj.get("device"), dict):
        raise ValueError("case.json 缺少设备对象")
    flags, files, seen = [], [], set()
    def issue(code, note, index=None):
        flags.append(dict(code=code, artifact=index, message=note))
    dev = obj["device"]
    if dev.get("unique") is not True:
        issue("identity", "没有确认唯一目标")
    for field in ("variant", "board", "architecture", "identity_evidence"):
        if not nonempty(dev.get(field)):
            issue("identity", f"设备信息待核对 {field}")
    route = obj.get("route")
    if route not in ("official", "community"):
        issue("route", "仍处于适配、目标未知或无原生入口阶段")
    if obj.get("boot_access") not in ("supported", "unlocked"):
        issue("access", "原生启动入口未确认可用")
    for k in ("goal", "support_evidence", "recovery_plan"):
        if not nonempty(obj.get(k)):
            issue("evidence", f"缺少 {k} 记录")
    if obj.get("data_effect") not in ("preserve", "erase", "external", "mixed"):
        issue("impact", "数据影响待确认")
    preserve = obj.get("preserve_user_data")
    if preserve is not None and not isinstance(preserve, bool):
        issue("schema", "preserve_user_data 应为 JSON 布尔值或 null，不要加引号")
    if preserve is True and obj.get("data_effect") in ("erase", "mixed"):
        issue("conflict", "保留用户数据的目标与计划中的数据清除相冲突")
    if not nonempty(obj.get("user_data_plan")):
        issue("impact", "未记录用户数据覆盖或不涉及数据的理由")
    slot_scheme = obj.get("slot_scheme")
    artifacts = obj.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        issue("materials", "尚未提供安装材料")
        artifacts = []
    for i, row in enumerate(artifacts, 1):
        if not isinstance(row, dict):
            issue("schema", "材料条目应为对象", i)
            continue
        def flag(code, note):
            issue(code, note, i)
        for k in ("file", "role", "target", "mode", "source", "recovery"):
            if not nonempty(row.get(k)):
                flag("mapping", f"缺少 {k}")
        if nonempty(row.get("variant")) and row["variant"].strip() != str(dev.get("variant")).strip():
            flag("variant", "发布目标与实机变体名称不符，需核实是否有明确别名映射")
        if row.get("match") is not True:
            flag("match", "缺少该硬件变体与本材料相符的证据")
        kind = str(row.get("target_kind", "")).strip().lower()
        slot = str(row.get("slot") or "").strip().lower() or None
        mode = str(row.get("mode", "")).strip().lower()
        target = str(row.get("target", "")).strip()
        if kind not in ("disk", "partition", "logical", "file", "installer", "memory"):
            flag("target", "目标类型未识别")
        if kind == "disk" and obj.get("data_effect") == "preserve":
            flag("impact", "整盘操作将影响目标盘上的既有数据，请明确是哪块介质及其数据影响")
        if kind in ("partition", "logical"):
            suffix = re.fullmatch(r"(.+)_([ab])", target, re.IGNORECASE)
            if suffix and slot_scheme in ("ab", "virtual-ab"):
                target, explicit = suffix.group(1), suffix.group(2).lower()
                if slot != explicit:
                    flag("slot", "目标名称已包含槽位后缀，与槽位记录不一致")
                slot = explicit
            partition = target.rsplit("/", 1)[-1].lower()
            if partition in ("userdata", "data", "metadata") and (
                    preserve is True or obj.get("data_effect") == "preserve"):
                flag("conflict", "计划直接改写用户数据或加密元数据分区，与保留目标存在冲突")
            if slot_scheme not in ("single", "ab", "virtual-ab"):
                flag("slot", "分区槽位结构未确认")
            elif slot_scheme == "single" and slot not in (None, "", "shared"):
                flag("slot", "单槽分区与指定槽位矛盾")
            elif slot_scheme in ("ab", "virtual-ab") and slot not in ("a", "b", "shared", "managed"):
                flag("slot", "逐个目标核对槽位、共享或由安装器管理")
        if kind == "logical" and mode == "bootloader-fastboot":
            flag("mode", "逻辑分区通常需要用户空间 fastboot 或指定安装器，请核实文档")
        signature = (target, str(slot or "shared"))
        if signature in seen:
            flag("overlap", "多个步骤指向同一落点，核对覆盖次序及恢复依赖")
        seen.add(signature)
        if not nonempty(row.get("file")):
            continue
        try:
            result = inspect_image(folder / row["file"])
        except (OSError, ValueError) as exc:
            flag("file", f"无法核实该文件（{type(exc).__name__}），检查路径和格式")
            continue
        result["artifact"] = i
        files.append(result)
        expected = row.get("sha256")
        if not isinstance(expected, str) or not re.fullmatch("[a-fA-F0-9]{64}", expected):
            flag("hash", "缺少来自可信发布清单或本次构建记录的 SHA-256")
        elif result["sha256"] != expected.lower():
            flag("hash", "输入文件的 SHA-256 不符")
        hint = result["format_hint"]
        if hint in ("android-boot-magic", "vendor-boot-magic", "android-sparse") and kind == "disk":
            flag("layout", "映像提示与整盘目标不符，需查证介质布局")
        if hint == "possible-whole-disk" and kind in ("partition", "logical"):
            flag("layout", "发现磁盘签名，需排除把整盘映像写入分区")
        if (kind in ("partition", "logical") and mode in ("bootloader-fastboot", "fastbootd")
                and target.rsplit("/", 1)[-1].lower() in ("boot", "init_boot", "vendor_boot")
                and hint == "ext-family-magic"):
            flag("layout", "文件系统签名与该启动目标的预期结构不符，请核对发布说明")
        if kind in ("installer", "memory"):
            flag("manual", "安装器内部动作或临时内存布局须按目标文档另核")
            continue
        required = result["logical_bytes"]
        basis = row.get("size_basis", "auto")
        if basis == "raw" and hint == "unclassified":
            required = result["file_bytes"]
        elif basis == "expanded":
            claimed = row.get("expanded_bytes")
            if not integer(claimed) or (required is not None and claimed != required):
                flag("length", "提供的展开长度无效或与可计算值冲突")
            elif required is None:
                required = claimed
        elif basis not in ("auto", "raw"):
            flag("length", "长度计算依据无法识别")
        if hint in ("gzip","zip","xz","zstd","bzip2","7z","lz4","lz4-legacy","tar","cpio"):
            flag("container", "这是容器或压缩流，需核对工具输入和内部实际内容")
        result["bytes_for_comparison"] = required
        if not integer(required) or not integer(row.get("target_bytes")):
            flag("size", "实际写入长度或目标可用字节数缺失")
        elif required > row["target_bytes"]:
            flag("size", "展开后长度超出目标可用空间")
    return {"route": route, "artifacts": files, "findings": flags,
            "scope": "仅核对填写内容和文件。没有连接设备、验证签名来源、授予权限或执行写入。"}


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "inspect", "review"])
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        result = {"init": init, "inspect": inspect_image, "review": review}[args.action](args.path)
    except (OSError, ValueError) as err:
        print(f"未完成检查，{err}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if result.get("findings") else 0


if __name__ == "__main__":
    sys.exit(main())
