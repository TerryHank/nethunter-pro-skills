"""Collect Android hardware and driver evidence over an existing ADB connection."""

import argparse
from collections import defaultdict
from datetime import datetime
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys


def find_adb(explicit):
    if explicit:
        return shutil.which(explicit) or (explicit if Path(explicit).is_file() else None)
    if found := shutil.which("adb"):
        return found
    sdk_dirs = [os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT")]
    if local := os.environ.get("LOCALAPPDATA"):
        sdk_dirs.append(str(Path(local) / "Android" / "Sdk"))
    executable = "adb.exe" if os.name == "nt" else "adb"
    for sdk in filter(None, sdk_dirs):
        path = Path(sdk) / "platform-tools" / executable
        if path.is_file():
            return str(path)
    return None


def adb_call(adb, *args, timeout):
    return subprocess.run([adb, *args], capture_output=True, timeout=timeout, check=False)


def choose_device(listing, args):
    ready = []
    unavailable = set()
    for line in listing.decode("utf-8", errors="replace").splitlines():
        words = line.split()
        if len(words) < 2 or words[0] in {"List", "*"}:
            continue
        if words[1] != "device":
            unavailable.add(words[1])
            continue
        attributes = dict(x.split(":", 1) for x in words[2:] if ":" in x)
        selectors = {"model": args.model, "device": args.device, "transport_id": args.transport_id}
        if all(value is None or attributes.get(name) == value for name, value in selectors.items()):
            ready.append((words[0], attributes))
    if not ready:
        hint = "请检查系统是否已启动、USB 调试授权及筛选条件。"
        if "unauthorized" in unavailable:
            hint += " ADB 检测到了尚未授权的设备。"
        raise RuntimeError(f"没有符合条件的已授权设备。{hint}")
    if len(ready) > 1:
        choices = "\n".join(
            f"  model={attrs.get('model', '?')} device={attrs.get('device', '?')} "
            f"transport_id={attrs.get('transport_id', '?')}"
            for _, attrs in ready
        )
        raise RuntimeError("有多个匹配设备，请指定 --model、--device 或 --transport-id。\n" + choices)
    serial, attributes = ready[0]
    # Use the physical target selected by ADB. Device IDs are not written to evidence.
    if transport := attributes.get("transport_id"):
        return ("-t", transport)
    return ("-s", serial)


def sections(output):
    result = defaultdict(list)
    key = None
    for line in output.decode("utf-8", errors="replace").splitlines():
        if re.fullmatch(r"@@[a-z_]+", line):
            key = line[2:]
        elif key and line.strip():
            result[key].append(line.strip())
    return result


def properties(lines, separator="="):
    return {
        key.strip(): value.strip()
        for key, value in (line.split(separator, 1) for line in lines if separator in line)
    }


def integers(lines, pattern):
    return {key: int(number) for key, number in re.findall(pattern, "\n".join(lines), re.M)}


def read_profile(data):
    mem = integers(data["memory"], r"^(\w+):\s*(\d+)\s+kB$")
    batt = integers(data["battery"], r"^(level|scale|voltage|temperature|status|health):\s*(-?\d+)$")
    if "temperature" in batt:
        batt["temperature_c"] = batt.pop("temperature") / 10
    if "voltage" in batt:
        batt["voltage_mv"] = batt.pop("voltage")
    for flag in ("AC powered", "USB powered", "Wireless powered"):
        value = properties(data["battery"], ":").get(flag)
        if value in ("true", "false"):
            batt[flag] = value == "true"

    mount = properties(data["storage"])
    storage = {"data_filesystem": mount.get("filesystem")}
    if mount.get("advertised_bytes", "").isdigit():
        storage["advertised_bytes"] = int(mount["advertised_bytes"])
    for row in data["storage"]:
        match = re.fullmatch(r"(\S+)\s+(\d+)\s+(\d+)\s+(\d+)\s+\d+%\s+(/data(?:/\S*)?)", row)
        if match:
            source, total, used, available, point = match.groups()
            storage.update(data_source=source, mount_point=point, total_kib=int(total),
                           used_kib=int(used), available_kib=int(available))
            break

    modes = []
    for line in dict.fromkeys(data["display"]):
        match = re.fullmatch(r"id=(\d+), width=(\d+), height=(\d+), fps=([\d.]+)", line)
        if match:
            mid, width, height, fps = match.groups()
            modes.append({"id": int(mid), "width": int(width), "height": int(height), "hz": float(fps)})
    policies = []
    for line in data["cpu_policy"]:
        parts = line.split("|")
        if len(parts) == 3 and parts[0].startswith("policy"):
            name, cpus, speed = parts
            policies.append({"policy": name, "related_cpus": cpus or None,
                             "max_khz": int(speed) if speed.isdigit() else None})
    system = data["system"]
    return {
        "captured_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "properties": properties(data["properties"]),
        "architecture": system[0] if system else None,
        "kernel_release": system[1] if len(system) > 1 else None,
        "online_cpus": next((v for v in system[2:] if re.fullmatch(r"[\d,-]+", v)), None),
        "selinux": next((v for v in system[2:] if v in {"Enforcing", "Permissive", "Disabled"}), None),
        "cpu_parts": integers(data["cpu"], r"^(0x[0-9a-fA-F]+)\s+(\d+)$"),
        "cpu_policies": policies,
        "memory_kib": mem,
        "storage": storage,
        "display": {"window_manager": [v for v in data["display"] if re.match(r"^(Physical|Override) ", v)],
                    "internal_display_modes": modes, "gles": next(iter(data["gpu"]), None)},
        "battery": batt,
        "camera_service_counts": integers(data["cameras"], r"^(Number of [^:]+):\s*(\d+)\b"),
        "sensors": [dict(zip(("type", "name"), (part.strip() for part in v.split("|", 1))))
                    for v in dict.fromkeys(data["sensors"]) if "|" in v],
        "android_hardware_features": sorted({row.removeprefix("feature:") for row in data["features"]}),
    }


def safe_node(name):
    # Sysfs nodes are useful for matching drivers, but MAC- and IP-like names are not needed.
    return bool(re.fullmatch(r"[A-Za-z0-9_.:@+-]{1,160}", name)
                and not re.search(r"(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}", name)
                and not re.fullmatch(r"(?:\d{1,3}\.){3}\d{1,3}", name))


def read_drivers(data):
    drivers = [line.split("|", 1) for line in data["drivers"] if "|" in line]
    bindings = []
    for line in data["bindings"]:
        bus, driver, node, compatible = line.split("|", 3)
        if safe_node(node):
            bindings.append({
                "bus": bus, "driver": driver, "node": node,
                "compatible": [x for x in compatible.split(";") if x],
            })
    return {
        "registrations": [dict(zip(("bus", "driver"), row)) for row in drivers],
        "visible_bindings": bindings,
        "loaded_modules": [dict(zip(("name", "size_bytes", "used_by"), line.split("|", 2)))
                           for line in data["loaded_modules"]],
        "visible_module_files": data["vendor_modules"],
        "visible_thermal_zone_types": data["thermal_zones"],
        "visible_power_supply_names": data["power_supplies"],
    }


def capture_config(adb, target, root, timeout):
    cmd = "cat /proc/config.gz"
    if root:
        cmd = f"su -c {shlex.quote(cmd)}"
    response = adb_call(adb, *target, "exec-out", cmd, timeout=timeout)
    if response.returncode or not response.stdout.startswith(b"\x1f\x8b"):
        return None
    with gzip.GzipFile(fileobj=io.BytesIO(response.stdout)) as stream:
        content = stream.read(4 * 1024 * 1024 + 1)
    if len(content) > 4 * 1024 * 1024 or not re.search(rb"(?m)^CONFIG_[A-Z0-9_]+=", content):
        raise ValueError("内核配置超出合理长度或不是预期格式。")
    return content


def save_json(path, data):
    path.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def collect(args):
    adb = find_adb(args.adb)
    if not adb:
        raise RuntimeError("未找到 ADB。请通过 --adb 指定 Android SDK Platform Tools 下的 adb。")
    listing = adb_call(adb, "devices", "-l", timeout=args.timeout)
    if listing.returncode:
        raise RuntimeError("adb devices -l 执行失败。请检查 ADB 服务。")
    target = choose_device(listing.stdout, args)
    script = Path(__file__).with_name("capture.sh").read_text(encoding="utf-8")

    result = adb_call(adb, *target, "shell", "-T", script + "\nbase_inventory\n", timeout=args.timeout)
    if result.returncode:
        raise RuntimeError("基础 ADB 采集未完成。请检查 USB 连接。")
    profile = read_profile(sections(result.stdout))
    if not profile["properties"].get("ro.product.model"):
        raise RuntimeError("无法读取机型属性。请确认目标已启动进入 Android。")
    profile["coverage"] = {"root_inventory": "not_requested", "driver_inventory": "not_requested"}
    driver_data = None
    config = None
    if args.drivers or args.root or args.hash_vendor:
        driver_script = script + "\nsection access\nid -u\ndriver_inventory\n"
        if args.hash_vendor:
            driver_script += "\nvendor_hashes\n"
        if args.root:
            driver_script = f"su -c {shlex.quote(driver_script)}"
        result = adb_call(adb, *target, "shell", "-T", driver_script, timeout=args.timeout)
        data = sections(result.stdout)
        root_verified = args.root and data["access"] == ["0"]
        if args.root:
            profile["coverage"]["root_inventory"] = "uid_0" if root_verified else "unavailable"
        if result.returncode or not data["drivers"] or (args.root and not root_verified):
            profile["coverage"]["driver_inventory"] = "unavailable"
        else:
            driver_data = read_drivers(data)
            profile["coverage"]["driver_inventory"] = "sysfs_visible"
            config = capture_config(adb, target, root_verified, args.timeout)
            profile["coverage"]["kernel_config"] = "captured" if config else "unavailable"
        if args.hash_vendor:
            hashes = [line for line in data["vendor_hashes"]
                      if re.fullmatch(r"[a-f0-9]{64}\s+/(?:vendor|vendor_dlkm|odm|odm_dlkm)/\S+", line)]
            profile["coverage"]["vendor_hash_paths"] = len(hashes)

    output = args.out.resolve()
    output.mkdir(parents=True, exist_ok=False)
    save_json(output / "phone-snapshot.json", profile)
    if driver_data is not None:
        save_json(output / "drivers.json", driver_data)
        if config is not None:
            (output / "kernel.config").write_bytes(config)
        if args.hash_vendor and hashes:
            (output / "vendor-sha256.txt").write_bytes(("\n".join(hashes) + "\n").encode("utf-8"))
    manifest = []
    for path in sorted(output.iterdir()):
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        manifest.append(f"{digest}  {path.name}\n")
    (output / "SHA256SUMS.txt").write_bytes("".join(manifest).encode("utf-8"))
    print(output)
    print(json.dumps(profile["coverage"], ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adb", help="path to Android SDK Platform Tools adb or adb.exe")
    parser.add_argument("--model", help="exact model field shown by adb devices -l")
    parser.add_argument("--device", help="exact device codename shown by adb devices -l")
    parser.add_argument("--transport-id", help="currently connected ADB transport ID")
    parser.add_argument("--out", type=Path, required=True, help="new local evidence directory")
    parser.add_argument("--drivers", action="store_true", help="include visible drivers, bindings and kernel config")
    parser.add_argument("--root", action="store_true", help="use previously authorized su for driver inventory")
    parser.add_argument("--hash-vendor", action="store_true", help="hash read-accessible vendor modules, firmware and HAL paths")
    parser.add_argument("--timeout", type=int, default=90, help="timeout per ADB call in seconds")
    args = parser.parse_args()
    try:
        collect(args)
    except subprocess.TimeoutExpired:
        parser.exit(1, "ADB 采集超时。请确认连接稳定，并检查是否有手机端的授权弹窗。\n")
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
