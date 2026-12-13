section() { printf '\n@@%s\n' "$1"; }

base_inventory() {
    section properties
    for key in ro.product.brand ro.product.manufacturer ro.product.model ro.product.marketname \
        ro.product.device ro.product.name ro.product.vendor.device ro.boot.hwc ro.boot.hwversion \
        ro.soc.model ro.soc.manufacturer ro.hardware ro.board.platform ro.product.cpu.abilist \
        ro.product.first_api_level ro.build.version.release ro.build.version.sdk \
        ro.build.version.security_patch ro.build.version.incremental ro.build.fingerprint \
        ro.build.type ro.miui.ui.version.name ro.mi.os.version.name ro.boot.flash.locked \
        ro.boot.verifiedbootstate ro.boot.vbmeta.device_state ro.boot.slot_suffix \
        ro.build.ab_update ro.boot.dynamic_partitions ro.crypto.state ro.crypto.type; do
        printf '%s=%s\n' "$key" "$(getprop "$key")"
    done

    section system
    uname -m
    uname -r
    cat /sys/devices/system/cpu/online
    getenforce 2>/dev/null
    section cpu
    awk -F: '/^CPU part[ \t]*:/ {gsub(/[ \t]/,"",$2); count[$2]++} END {for (p in count) print p, count[p]}' /proc/cpuinfo
    section cpu_policy
    for policy in /sys/devices/system/cpu/cpufreq/policy*; do
        [ -d "$policy" ] || continue
        printf '%s|%s|%s\n' "${policy##*/}" "$(cat "$policy/related_cpus" 2>/dev/null)" "$(cat "$policy/cpuinfo_max_freq" 2>/dev/null)"
    done
    section memory
    grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree):' /proc/meminfo
    section storage
    df -k /data
    awk '$2 == "/data" {print "filesystem=" $3; exit}' /proc/mounts
    dumpsys -t 8 mount 2>/dev/null | sed -n 's/.*Internal storage .*total size: \([0-9]*\).*/advertised_bytes=\1/p' | head -n 1
    section display
    wm size
    wm density
    dumpsys -t 8 display 2>/dev/null | grep 'DisplayDeviceInfo' | grep -iE 'type INTERNAL|FLAG_DEFAULT_DISPLAY|built-in' | head -n 1 | grep -oE 'id=[0-9]+, width=[0-9]+, height=[0-9]+, fps=[0-9.]+'
    section gpu
    dumpsys -t 8 SurfaceFlinger 2>/dev/null | grep -i 'GLES:' | head -n 1
    section battery
    dumpsys -t 6 battery 2>/dev/null | grep -E '^[[:space:]]*(AC powered|USB powered|Wireless powered|status|health|level|scale|voltage|temperature):'
    section features
    pm list features | grep -E '^feature:android\.hardware\.'
    section cameras
    dumpsys -t 8 media.camera 2>/dev/null | grep -E '^Number of (camera devices|normal camera devices|public camera devices visible to API1):'
    section sensors
    dumpsys -t 8 sensorservice 2>/dev/null | awk -F'|' '/^[[:space:]]*0x[[:xdigit:]]+\)/ && NF >= 2 && !/WAKE_UP/ {t=$1; sub(/^[^)]*\)[ \t]*/,"",t); print t "|" $2}'
}

driver_inventory() {
    section drivers
    for driver in /sys/bus/*/drivers/*; do
        [ -d "$driver" ] || continue
        bus="${driver#/sys/bus/}"
        printf '%s|%s\n' "${bus%/drivers/*}" "${driver##*/}"
    done
    section bindings
    for dev in /sys/bus/*/devices/*; do
        [ -L "$dev/driver" ] || continue
        driver=$(readlink "$dev/driver")
        bus="${dev#/sys/bus/}"
        compatible=
        if [ -r "$dev/of_node/compatible" ]; then
            compatible=$(tr '\000' ';' < "$dev/of_node/compatible" 2>/dev/null)
        fi
        printf '%s|%s|%s|%s\n' "${bus%/devices/*}" "${driver##*/}" "${dev##*/}" "$compatible"
    done
    section loaded_modules
    awk '{print $1 "|" $2 "|" $4}' /proc/modules 2>/dev/null
    section vendor_modules
    for path in /vendor/lib/modules/*.ko /vendor_dlkm/lib/modules/*.ko /odm/lib/modules/*.ko /odm_dlkm/lib/modules/*.ko /system_dlkm/lib/modules/*.ko; do
        if [ -e "$path" ]; then printf '%s\n' "$path"; fi
    done
    section thermal_zones
    for zone in /sys/class/thermal/thermal_zone*; do
        if [ -r "$zone/type" ]; then cat "$zone/type"; fi
    done
    section power_supplies
    for supply in /sys/class/power_supply/*; do
        if [ -d "$supply" ]; then printf '%s\n' "${supply##*/}"; fi
    done
}

vendor_hashes() {
    section vendor_hashes
    for path in /vendor/lib/modules/* /vendor_dlkm/lib/modules/* /odm/lib/modules/* /odm_dlkm/lib/modules/* \
        /vendor/firmware/* /vendor/bin/hw/* /vendor/lib64/hw/* /vendor/lib/hw/*; do
        [ -f "$path" ] || continue
        target=$(readlink -f "$path" 2>/dev/null) || continue
        case "$target" in
            /vendor/*|/vendor_dlkm/*|/odm/*|/odm_dlkm/*|/system/*|/system_ext/*)
                sha256sum "$path" 2>/dev/null ;;
        esac
    done
}
