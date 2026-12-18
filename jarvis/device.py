"""Facts about this Jetson (read-only), and starting a system update in a terminal window on its screen."""
import os
import platform
import shutil
import socket
import subprocess
import time
from pathlib import Path


def _read(path: str) -> str:
    try:
        return Path(path).read_text(errors="replace").strip().rstrip("\x00")
    except OSError:
        return ""


def _run(cmd: list[str], timeout: int = 10) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _gb(kb: int) -> str:
    return f"{kb / 1024 / 1024:.1f} GB"


def _meminfo() -> dict[str, int]:
    out = {}
    for line in _read("/proc/meminfo").splitlines():
        key, _, rest = line.partition(":")
        if rest.strip():
            out[key] = int(rest.split()[0])
    return out


def _os_name() -> str:
    for line in _read("/etc/os-release").splitlines():
        if line.startswith("PRETTY_NAME="):
            return line.split("=", 1)[1].strip('"')
    return platform.system()


def info() -> str:
    lines = [f"Device: {_read('/proc/device-tree/model') or platform.machine()} ({socket.gethostname()})",
             f"System: {_os_name()}, kernel {platform.release()}"]
    l4t = _run(["dpkg-query", "-W", "-f=${Version}", "nvidia-l4t-core"])
    if l4t:
        lines.append(f"Jetson Linux (L4T): {l4t.split('-')[0]}")
    up = float((_read("/proc/uptime") or "0").split()[0])
    lines.append(f"Up for: {int(up // 86400)} d {int(up % 86400 // 3600)} h {int(up % 3600 // 60)} min")
    load = (_read("/proc/loadavg") or "0 0 0").split()[:3]
    lines.append(f"CPU: {os.cpu_count()} cores, load {' / '.join(load)} (1 / 5 / 15 min)")
    gpu = _read("/sys/devices/platform/gpu.0/load")
    if gpu.isdigit():
        lines.append(f"GPU busy: {int(gpu) / 10:.0f}%")
    m = _meminfo()
    if m:
        used = m["MemTotal"] - m.get("MemAvailable", 0)
        lines.append(f"Memory: {_gb(used)} used of {_gb(m['MemTotal'])} (shared by CPU and GPU)")
        if m.get("SwapTotal"):
            lines.append(f"Swap: {_gb(m['SwapTotal'] - m.get('SwapFree', 0))} used of {_gb(m['SwapTotal'])}")
    temps = []
    for z in sorted(Path("/sys/class/thermal").glob("thermal_zone*")):
        t = _read(f"{z}/temp")
        if t.lstrip("-").isdigit() and int(t) > 0:
            temps.append(f"{_read(f'{z}/type').replace('-thermal', '')} {int(t) / 1000:.0f}°C")
    if temps:
        lines.append("Temperatures: " + ", ".join(temps))
    power = _run(["nvpmodel", "-q"]).splitlines()
    if power:
        lines.append(power[0].replace("NV Power Mode", "Power mode"))
    seen = set()
    for mount in ["/", str(Path.home()), "/media", "/mnt"]:
        try:
            st = os.statvfs(mount)
        except OSError:
            continue
        if st.f_fsid in seen:
            continue
        seen.add(st.f_fsid)
        total, free = st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize
        lines.append(f"Disk {mount}: {(total - free) / 1e9:.0f} GB used of {total / 1e9:.0f} GB ({free / 1e9:.0f} GB free)")
    addrs = _run(["hostname", "-I"]).split()
    if addrs:
        lines.append("IP addresses: " + ", ".join(a for a in addrs if ":" not in a)[:200])
    lines.append(f"Checked at {time.strftime('%Y-%m-%d %H:%M')}")
    return "\n".join(lines)


def updates() -> str:
    """Packages with a newer version, as of the last `apt update` (needs no password)."""
    out = _run(["apt", "list", "--upgradable"], timeout=30)
    pkgs = [line.split("/")[0] for line in out.splitlines() if "/" in line and "upgradable" in line]
    stamp = Path("/var/lib/apt/periodic/update-success-stamp")
    lists = Path("/var/lib/apt/lists")
    when = stamp if stamp.exists() else lists
    age = time.strftime("%Y-%m-%d %H:%M", time.localtime(when.stat().st_mtime)) if when.exists() else "unknown"
    if not pkgs:
        return f"No updates waiting (package list last refreshed {age})."
    shown = ", ".join(pkgs[:40]) + (f", and {len(pkgs) - 40} more" if len(pkgs) > 40 else "")
    return f"{len(pkgs)} packages can be updated (package list last refreshed {age}): {shown}"


UPDATE_SCRIPT = (
    "echo 'JARVIS: updating the system. Your password is asked for here (by sudo).'; echo; "
    "sudo apt update && sudo apt upgrade; "
    "echo; read -rp 'Finished. Press Enter to close this window.' _"
)


def start_update() -> str:
    """Opens a terminal on the Jetson's screen running apt update + upgrade (VK types the sudo password there)."""
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        raise RuntimeError("No desktop found to open a terminal on. Run: sudo apt update && sudo apt upgrade")
    if shutil.which("gnome-terminal"):
        cmd = ["gnome-terminal", "--title=JARVIS system update", "--", "bash", "-c", UPDATE_SCRIPT]
    elif shutil.which("xterm"):
        cmd = ["xterm", "-T", "JARVIS system update", "-e", "bash", "-c", UPDATE_SCRIPT]
    else:
        raise RuntimeError("No terminal app found. Run: sudo apt update && sudo apt upgrade")
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return "Opened a terminal on the Jetson's screen: type your password there to start the update"
