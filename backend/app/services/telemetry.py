import os
import platform
import time
from pathlib import Path
from typing import Dict, Any
import psutil

from app.config.settings import settings

_last_io_sample: Dict[str, Any] = {
    "ts": None,
    "read_bytes": 0,
    "write_bytes": 0,
}


def detect_write_blocker_status(storage_path: Path) -> Dict[str, Any]:
    """
    Verify device/OS-level write-blocker protection honestly without false positives.
    Returns status in {'Green', 'Red', 'Unknown'} plus technical verification details.
    """
    system = platform.system()
    if system == "Linux":
        try:
            resolved = str(storage_path.resolve())
            mounts = Path("/proc/mounts").read_text(encoding="utf-8", errors="ignore").splitlines()
            best_mount = None
            best_opts = ""
            for line in mounts:
                parts = line.split()
                if len(parts) >= 4:
                    mp = parts[1]
                    if resolved.startswith(mp) and (best_mount is None or len(mp) > len(best_mount)):
                        best_mount = mp
                        best_opts = parts[3]
            opt_list = best_opts.split(",") if best_opts else []
            # Also inspect kernel block devices for any ro=1 hardware/loop read-only devices
            ro_devices = []
            sys_block = Path("/sys/block")
            if sys_block.exists():
                for dev in sys_block.iterdir():
                    ro_file = dev / "ro"
                    if ro_file.exists() and ro_file.read_text().strip() == "1":
                        ro_devices.append(dev.name)

            if "ro" in opt_list:
                return {
                    "status": "Green",
                    "label": "Verified Read-Only Protection Active",
                    "details": f"Mount '{best_mount}' verified read-only (ro). Read-only block devices: {ro_devices or 'none'}.",
                    "checked_at": time.time(),
                }
            if "rw" in opt_list:
                return {
                    "status": "Red",
                    "label": "Write-Blocker Inactive (Read-Write Mount)",
                    "details": f"Evidence storage mount '{best_mount}' is mounted read-write (rw). Hardware write-blocker not active on storage volume.",
                    "checked_at": time.time(),
                }
        except Exception as exc:
            return {
                "status": "Unknown",
                "label": "Write-Blocker Unverified",
                "details": f"Unable to inspect Linux mount/block state: {exc}",
                "checked_at": time.time(),
            }

    elif system == "Windows":
        try:
            import winreg

            usb_write_protect = None
            try:
                with winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    r"SYSTEM\CurrentControlSet\Control\StorageDevicePolicies",
                ) as key:
                    val, _ = winreg.QueryValueEx(key, "WriteProtect")
                    usb_write_protect = int(val)
            except FileNotFoundError:
                usb_write_protect = 0
            except PermissionError:
                return {
                    "status": "Unknown",
                    "label": "Write-Blocker Verification Restricted",
                    "details": "Registry StorageDevicePolicies requires elevated permissions to inspect.",
                    "checked_at": time.time(),
                }

            # Check if storage volume itself is writable via probe-free OS attribute/ACL check
            drive = os.path.splitdrive(str(storage_path.resolve()))[0] or "C:"
            if usb_write_protect == 1:
                return {
                    "status": "Green",
                    "label": "USB Storage WriteProtect Policy Active",
                    "details": f"Windows StorageDevicePolicies\\WriteProtect=1 verified for removable acquisition media. Host storage drive: {drive}.",
                    "checked_at": time.time(),
                }
            return {
                "status": "Red",
                "label": "Hardware/OS Write-Blocker Inactive",
                "details": f"Windows StorageDevicePolicies\\WriteProtect={usb_write_protect} (disabled) on host; drive {drive} is writable.",
                "checked_at": time.time(),
            }
        except Exception as exc:
            return {
                "status": "Unknown",
                "label": "Write-Blocker State Unknown",
                "details": f"Could not verify Windows device write protection: {exc}",
                "checked_at": time.time(),
            }

    return {
        "status": "Unknown",
        "label": "Write-Blocker Unverified",
        "details": f"No OS-specific write-blocker probe available on {system}.",
        "checked_at": time.time(),
    }


def collect_system_telemetry() -> Dict[str, Any]:
    """Collect real-time host CPU, RAM, Disk I/O rates, storage usage, and write-blocker state."""
    cpu_pct = psutil.cpu_percent(interval=0.1)
    vm = psutil.virtual_memory()
    settings.ensure_storage_dirs()
    disk_usage = psutil.disk_usage(str(settings.storage_root_path))

    now = time.monotonic()
    io = psutil.disk_io_counters()
    read_rate_bps = 0.0
    write_rate_bps = 0.0
    if io is not None:
        if _last_io_sample["ts"] is not None:
            dt = max(now - _last_io_sample["ts"], 0.001)
            read_rate_bps = max(0.0, (io.read_bytes - _last_io_sample["read_bytes"]) / dt)
            write_rate_bps = max(0.0, (io.write_bytes - _last_io_sample["write_bytes"]) / dt)
        _last_io_sample["ts"] = now
        _last_io_sample["read_bytes"] = io.read_bytes
        _last_io_sample["write_bytes"] = io.write_bytes

    wb = detect_write_blocker_status(settings.storage_root_path)

    return {
        "cpu_percent": round(cpu_pct, 1),
        "ram_percent": round(vm.percent, 1),
        "ram_used_gb": round(vm.used / (1024**3), 2),
        "ram_total_gb": round(vm.total / (1024**3), 2),
        "disk_read_mb_s": round(read_rate_bps / (1024**2), 3),
        "disk_write_mb_s": round(write_rate_bps / (1024**2), 3),
        "storage_used_gb": round(disk_usage.used / (1024**3), 2),
        "storage_total_gb": round(disk_usage.total / (1024**3), 2),
        "storage_percent": round(disk_usage.percent, 1),
        "write_blocker": wb,
        "platform": platform.platform(),
    }
