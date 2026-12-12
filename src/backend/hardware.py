from __future__ import annotations

import logging
import platform
import sys
from typing import Any, Dict, Optional

log = logging.getLogger("NadyaLauncher.hardware")


def _safe_call(fn, default=None):
    try:
        return fn()
    except Exception as e:
        log.warning("Hardware probe failed: %s", e)
        return default


def get_cpu_name() -> str:
    name = ""
    # py-cpuinfo may spawn subprocesses/multiprocessing; avoid in frozen builds to prevent spawn loops.
    if cpuinfo and not getattr(sys, "frozen", False):
        name = _safe_call(lambda: (cpuinfo.get_cpu_info() or {}).get("brand_raw", ""), "") or ""
    if not name and wmi:
        def _w():
            c = wmi.WMI()
            cpus = c.Win32_Processor()
            return cpus[0].Name.strip() if cpus else ""
        name = _safe_call(_w, "") or ""
    if not name:
        name = platform.processor() or platform.machine() or "Unknown CPU"
    return str(name).strip()


def get_gpu_names() -> list[str]:
    names: list[str] = []
    if GPUtil:
        names = _safe_call(lambda: [g.name for g in (GPUtil.getGPUs() or []) if getattr(g, "name", None)], []) or []
    if not names and wmi:
        def _w():
            c = wmi.WMI()
            out = []
            for vc in c.Win32_VideoController():
                n = (getattr(vc, "Name", "") or "").strip()
                if n:
                    out.append(n)
            return out
        names = _safe_call(_w, []) or []
    seen = set()
    uniq = []
    for n in names:
        if n not in seen:
            seen.add(n)
            uniq.append(n)
    return uniq


def get_total_ram_mb() -> int:
    import psutil
    return int(psutil.virtual_memory().total // (1024 * 1024))


def get_available_ram_mb() -> int:
    import psutil
    return int(psutil.virtual_memory().available // (1024 * 1024))


def _gpu_vram_mb() -> Optional[int]:
    if GPUtil:
        def _g():
            gpus = GPUtil.getGPUs() or []
            if not gpus:
                return None
            return int(max(getattr(g, "memoryTotal", 0) or 0 for g in gpus))
        val = _safe_call(_g, None)
        if val:
            return int(val)
    if wmi:
        def _w():
            c = wmi.WMI()
            vals = []
            for vc in c.Win32_VideoController():
                ram = getattr(vc, "AdapterRAM", None)
                if ram:
                    try:
                        vals.append(int(ram) // (1024 * 1024))
                    except Exception:
                        pass
            return max(vals) if vals else None
        val = _safe_call(_w, None)
        if val:
            return int(val)
    return None


def classify_tier(hw: Dict[str, Any]) -> str:
    ram = int(hw.get("ram_total_mb") or 0)
    cores = int(hw.get("cpu_cores_physical") or hw.get("cpu_cores_logical") or 1)
    gpu_names = [g.lower() for g in (hw.get("gpus") or [])]
    vram = hw.get("gpu_vram_mb") or 0
    cpu = (hw.get("cpu_name") or "").lower()

    low_gpu_tokens = ["intel hd", "intel uhd", "intel(r) hd", "intel(r) uhd", "gt 710", "gt 730", "gt 610",
                      "geforce 610", "geforce 710", "geforce 730", "geforce 820", "geforce 840",
                      "r5 graphics", "r7 graphics", "radeon r5", "radeon r7", "vega 3", "vega 6", "vega 8"]
    high_gpu_tokens = ["rtx 3060", "rtx 3070", "rtx 3080", "rtx 3090", "rtx 4060", "rtx 4070", "rtx 4080", "rtx 4090",
                       "rtx 2060", "rtx 2070", "rtx 2080", "rx 6600", "rx 6700", "rx 6800", "rx 6900", "rx 7600", "rx 7700", "rx 7800", "rx 7900",
                       "gtx 1080", "gtx 1070"]
    mid_gpu_tokens = ["gtx 1050", "gtx 1060", "gtx 1650", "gtx 1660", "rx 560", "rx 570", "rx 580", "rx 590", "rx 5500", "rx 5600", "arc a", "gtx 970", "gtx 980"]
    weak_cpu_tokens = ["pentium", "celeron", "atom", "athlon silver", "athlon gold 3", "a4-", "a6-", "e1-", "e2-"]

    is_weak_cpu = any(t in cpu for t in weak_cpu_tokens)
    is_low_gpu = any(any(t in g for t in low_gpu_tokens) for g in gpu_names) or (not gpu_names)
    is_high_gpu = any(any(t in g for t in high_gpu_tokens) for g in gpu_names)
    is_mid_gpu = any(any(t in g for t in mid_gpu_tokens) for g in gpu_names)

    if ram >= 16000 and (is_high_gpu or (vram and vram >= 6144)) and cores >= 6 and not is_weak_cpu:
        return "high"
    if ram <= 4096 or (is_weak_cpu and ram <= 8192) or (is_low_gpu and ram <= 8192):
        return "low"
    if is_high_gpu and ram >= 12000:
        return "high"
    if is_low_gpu:
        return "low"
    if is_mid_gpu or (8192 <= ram < 16000):
        return "medium"
    if ram >= 16000 and cores >= 4:
        return "high"
    return "medium"


def recommend_ram_mb(hw: Dict[str, Any]) -> int:
    total = int(hw.get("ram_total_mb") or 4096)
    tier = hw.get("recommended_profile") or classify_tier(hw)
    if tier == "low":
        if total <= 4096: return 1536
        if total <= 6144: return 2048
        return 3072
    if tier == "medium":
        if total <= 8192: return 3072
        if total <= 12288: return 4096
        return 6144
    if total <= 12288: return 4096
    if total <= 16384: return 6144
    if total <= 32768: return 8192
    return 10240


def detect_hardware() -> Dict[str, Any]:
    import psutil
    cpu_name = get_cpu_name()
    gpus = get_gpu_names()
    hw = {
        "cpu_name": cpu_name,
        "cpu_cores_physical": psutil.cpu_count(logical=False) or 1,
        "cpu_cores_logical": psutil.cpu_count(logical=True) or 1,
        "ram_total_mb": get_total_ram_mb(),
        "ram_available_mb": get_available_ram_mb(),
        "gpus": gpus,
        "gpu_vram_mb": _gpu_vram_mb(),
        "os": platform.platform(),
        "arch": platform.machine(),
    }
    hw["recommended_profile"] = classify_tier(hw)
    hw["recommended_ram_mb"] = recommend_ram_mb(hw)
    log.info("Hardware detected: CPU=%s RAM=%sMB GPUs=%s tier=%s", cpu_name, hw["ram_total_mb"], gpus, hw["recommended_profile"])
    return hw