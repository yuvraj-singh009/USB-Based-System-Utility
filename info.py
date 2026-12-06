"""System Health & Diagnostics Utility

Read-only inventory and diagnostics. It does not repair, delete, terminate, or
change system settings. Sensitive environment-variable values are never exported.

Install:  python -m pip install psutil
Run:      python info.py
Optional: python info.py --output ./reports
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import psutil

APP_NAME = "System Health & Diagnostics Utility"


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def run_command(args: list[str], timeout: int = 12) -> str | None:
    """Run a fixed, read-only OS query; return stdout or None on failure."""
    try:
        cp = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                             check=False, errors="replace", shell=False)
        if cp.returncode == 0 and cp.stdout.strip():
            return cp.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def bytes_to_gb(value: int | float | None) -> str:
    if value is None:
        return "Unavailable"
    return f"{value / (1024 ** 3):.2f} GB"


def safe_platform_details() -> dict[str, Any]:
    data: dict[str, Any] = {
        "operating_system": platform.system(),
        "os_release": platform.release(),
        "os_version": platform.version(),
        "hostname": platform.node(),
        "logged_in_user": getpass.getuser(),
        "python_version": platform.python_version(),
        "architecture": platform.architecture()[0],
        "machine_type": platform.machine(),
        "processor_description": platform.processor() or "Not reported by OS",
        "boot_time": dt.datetime.fromtimestamp(psutil.boot_time()).astimezone().isoformat(timespec="seconds"),
        "uptime": str(dt.timedelta(seconds=int(time.time() - psutil.boot_time()))),
    }
    if platform.system() == "Windows":
        for key, command in {
            "manufacturer_model": ["powershell", "-NoProfile", "-Command",
                "$c=Get-CimInstance Win32_ComputerSystem; \"$($c.Manufacturer) $($c.Model)\""],
            "bios": ["powershell", "-NoProfile", "-Command",
                "(Get-CimInstance Win32_BIOS).SMBIOSBIOSVersion"],
            "motherboard": ["powershell", "-NoProfile", "-Command",
                "$b=Get-CimInstance Win32_BaseBoard; \"$($b.Manufacturer) $($b.Product)\""],
        }.items():
            data[key] = run_command(command) or "Unavailable (permissions or OS support)"
    elif platform.system() == "Linux":
        data["manufacturer_model"] = "See /sys/class/dmi/id where supported"
    elif platform.system() == "Darwin":
        data["manufacturer_model"] = "Apple Mac (model details not queried)"
    return data


def cpu_details() -> dict[str, Any]:
    freq = psutil.cpu_freq()
    # First sample can be misleading; interval gives a useful measurement.
    per_core = psutil.cpu_percent(interval=1, percpu=True)
    return {
        "physical_cores": psutil.cpu_count(logical=False),
        "logical_cores": psutil.cpu_count(logical=True),
        "frequency_mhz_current": round(freq.current, 1) if freq else None,
        "frequency_mhz_min": round(freq.min, 1) if freq and freq.min else None,
        "frequency_mhz_max": round(freq.max, 1) if freq and freq.max else None,
        "total_usage_percent": round(sum(per_core) / len(per_core), 1) if per_core else None,
        "per_core_usage_percent": [round(x, 1) for x in per_core],
    }


def memory_details() -> dict[str, Any]:
    m, s = psutil.virtual_memory(), psutil.swap_memory()
    return {
        "total": bytes_to_gb(m.total), "used": bytes_to_gb(m.used),
        "available": bytes_to_gb(m.available), "usage_percent": m.percent,
        "swap_total": bytes_to_gb(s.total), "swap_used": bytes_to_gb(s.used),
        "swap_usage_percent": s.percent,
    }


def disk_details() -> list[dict[str, Any]]:
    rows = []
    for part in psutil.disk_partitions(all=False):
        # Avoid inaccessible optical/removable mount points and duplicate entries.
        try:
            u = psutil.disk_usage(part.mountpoint)
        except (PermissionError, OSError):
            continue
        rows.append({"device": part.device, "mountpoint": part.mountpoint,
                     "filesystem": part.fstype, "total": bytes_to_gb(u.total),
                     "used": bytes_to_gb(u.used), "free": bytes_to_gb(u.free),
                     "usage_percent": u.percent})
    return rows


def network_details() -> dict[str, Any]:
    interfaces: dict[str, Any] = {}
    stats = psutil.net_if_stats()
    for name, addrs in psutil.net_if_addrs().items():
        addresses = []
        for a in addrs:
            family = getattr(a.family, "name", str(a.family))
            # Include normal interface addresses, not packet/socket contents.
            if family in ("AF_INET", "AF_INET6", "AF_LINK", "AF_PACKET", "AddressFamily.AF_INET", "AddressFamily.AF_INET6"):
                addresses.append({"type": family, "address": a.address,
                                  "netmask": a.netmask, "broadcast": a.broadcast})
        st = stats.get(name)
        interfaces[name] = {"is_up": bool(st.isup) if st else None,
                            "speed_mbps": st.speed if st else None,
                            "addresses": addresses}
    return {"hostname": socket.gethostname(), "interfaces": interfaces}


def installed_applications() -> dict[str, Any]:
    """Inventory OS-level apps; does not inspect user files or browser data."""
    system = platform.system()
    apps: list[dict[str, str]] = []
    if system == "Windows":
        try:
            import winreg
            uninstall_paths = [
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            ]
            seen = set()
            for root, path in uninstall_paths:
                try:
                    key = winreg.OpenKey(root, path)
                except OSError:
                    continue
                with key:
                    count = winreg.QueryInfoKey(key)[0]
                    for i in range(count):
                        try:
                            subname = winreg.EnumKey(key, i)
                            with winreg.OpenKey(key, subname) as sub:
                                def val(name: str) -> str:
                                    try:
                                        return str(winreg.QueryValueEx(sub, name)[0]).strip()
                                    except OSError:
                                        return ""
                                name = val("DisplayName")
                                if not name or name.lower() in seen:
                                    continue
                                seen.add(name.lower())
                                apps.append({"name": name, "version": val("DisplayVersion") or "Unknown",
                                             "publisher": val("Publisher") or "Unknown"})
                        except OSError:
                            continue
        except ImportError:
            pass
    elif system == "Darwin":
        out = run_command(["system_profiler", "SPApplicationsDataType", "-detailLevel", "mini"], timeout=30)
        if out:
            # Keep output compact and avoid pretending this is a complete package database.
            apps = [{"name": line.strip(), "version": "See system_profiler", "publisher": "Unknown"}
                    for line in out.splitlines() if line.strip().endswith(":")][:500]
    elif system == "Linux":
        out = run_command(["dpkg-query", "-W", "-f=${binary:Package}\t${Version}\n"])
        if out:
            for line in out.splitlines():
                bits = line.split("\t", 1)
                apps.append({"name": bits[0], "version": bits[1] if len(bits) > 1 else "Unknown",
                             "publisher": "OS package manager"})
        else:
            out = run_command(["rpm", "-qa", "--qf", "%{NAME}\t%{VERSION}\n"])
            if out:
                for line in out.splitlines():
                    bits = line.split("\t", 1)
                    apps.append({"name": bits[0], "version": bits[1] if len(bits) > 1 else "Unknown",
                                 "publisher": "OS package manager"})
    apps.sort(key=lambda x: x["name"].lower())
    return {"count": len(apps), "items": apps,
            "note": "Inventory depends on OS package/registry sources and may omit portable apps."}


def python_packages() -> dict[str, Any]:
    # Use the interpreter running this scanner, not an unrelated `pip` on PATH.
    out = run_command([sys.executable, "-m", "pip", "list", "--format=json"], timeout=30)
    if not out:
        return {"count": 0, "items": [], "note": "Python package inventory unavailable."}
    try:
        items = json.loads(out)
        return {"count": len(items), "items": items}
    except json.JSONDecodeError:
        return {"count": 0, "items": [], "note": "Could not parse pip output."}


def process_details(limit: int = 30) -> dict[str, Any]:
    rows = []
    for p in psutil.process_iter(["pid", "name", "username", "memory_percent"]):
        try:
            info = p.info
            rows.append({"pid": info.get("pid"), "name": info.get("name") or "Unknown",
                         "username": info.get("username") or "Unavailable",
                         "memory_percent": round(info.get("memory_percent") or 0, 2)})
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    rows.sort(key=lambda x: x["memory_percent"], reverse=True)
    return {"total_processes_seen": len(rows), "top_by_memory": rows[:limit],
            "note": "Only the top processes by memory are shown; access restrictions may hide details."}


def gpu_details() -> dict[str, Any]:
    """Best-effort GPU inventory using built-in OS tools."""
    system = platform.system()
    output = None
    if system == "Windows":
        output = run_command(["powershell", "-NoProfile", "-Command",
                              "Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion,AdapterRAM | ConvertTo-Json -Compress"])
    elif system == "Linux":
        output = run_command(["sh", "-c", "command -v lspci >/dev/null 2>&1 && lspci | grep -Ei 'vga|3d|display'"])
    elif system == "Darwin":
        output = run_command(["system_profiler", "SPDisplaysDataType", "-detailLevel", "mini"], timeout=20)
    if not output:
        return {"status": "Unavailable", "details": "GPU details could not be queried on this OS."}
    try:
        parsed = json.loads(output)
        if isinstance(parsed, dict):
            parsed = [parsed]
        return {"status": "Detected", "devices": parsed}
    except json.JSONDecodeError:
        return {"status": "Detected", "details": output[:4000]}


def battery_details() -> dict[str, Any] | str:
    try:
        b = psutil.sensors_battery()
    except (OSError, NotImplementedError):
        return "Battery information unavailable on this device or OS."
    if b is None:
        return "No battery detected or battery information unsupported."
    return {"percent": b.percent, "plugged_in": b.power_plugged,
            "time_left_seconds": b.secsleft if b.secsleft >= 0 else None}


def connectivity_checks() -> list[dict[str, Any]]:
    checks = []
    # DNS check
    try:
        socket.getaddrinfo("example.com", 443, type=socket.SOCK_STREAM)
        checks.append({"check": "DNS resolution", "status": "PASS", "details": "example.com resolved successfully"})
    except OSError as e:
        checks.append({"check": "DNS resolution", "status": "FAIL", "details": str(e)})
    # Outbound TCP check; does not send credentials or application data.
    try:
        with socket.create_connection(("1.1.1.1", 443), timeout=4):
            checks.append({"check": "Internet TCP connectivity", "status": "PASS", "details": "TCP connection to 1.1.1.1:443 succeeded"})
    except OSError as e:
        checks.append({"check": "Internet TCP connectivity", "status": "FAIL", "details": str(e)})
    return checks


def diagnostic_findings(cpu: dict[str, Any], memory: dict[str, Any],
                        disks: list[dict[str, Any]], network: dict[str, Any],
                        connectivity: list[dict[str, Any]], battery: Any) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    def add(severity: str, area: str, issue: str, recommendation: str) -> None:
        findings.append({"severity": severity, "area": area, "issue": issue,
                         "recommendation": recommendation})

    usage = cpu.get("total_usage_percent")
    if usage is not None:
        if usage >= 90:
            add("WARNING", "CPU", f"High CPU utilization: {usage}%", "Review top CPU-consuming applications and repeat the scan after a few minutes.")
        elif usage >= 75:
            add("INFO", "CPU", f"Elevated CPU utilization: {usage}%", "Check whether a demanding task is expected.")
    mem = memory.get("usage_percent", 0)
    if mem >= 95:
        add("CRITICAL", "Memory", f"Very high RAM utilization: {mem}%", "Save work and investigate memory-heavy applications; consider closing unnecessary apps.")
    elif mem >= 85:
        add("WARNING", "Memory", f"High RAM utilization: {mem}%", "Review memory usage and background applications.")
    swap = memory.get("swap_usage_percent", 0)
    if swap >= 80:
        add("WARNING", "Swap", f"High swap utilization: {swap}%", "Check memory pressure and applications with high memory use.")
    for d in disks:
        pct = d.get("usage_percent", 0)
        if pct >= 95:
            add("CRITICAL", "Storage", f"{d['mountpoint']} is {pct}% full", "Review large files and free space carefully; do not delete files you do not recognize.")
        elif pct >= 85:
            add("WARNING", "Storage", f"{d['mountpoint']} is {pct}% full", "Plan a storage cleanup or move large personal files to appropriate storage.")
    up = [name for name, data in network.get("interfaces", {}).items()
          if data.get("is_up") and data.get("addresses")]
    if not up:
        add("WARNING", "Network", "No active network interface with an address was detected", "Check Wi-Fi/Ethernet connection and adapter settings.")
    for check in connectivity:
        if check["status"] == "FAIL":
            add("WARNING", "Network", f"{check['check']} failed: {check['details']}", "Check network connectivity, DNS settings, firewall or proxy configuration.")
    if isinstance(battery, dict) and battery.get("percent", 100) <= 15 and not battery.get("plugged_in"):
        add("WARNING", "Battery", f"Battery level is low: {battery['percent']}%", "Connect the charger soon.")
    if not findings:
        add("HEALTHY", "System", "No threshold-based issues detected by the available checks", "This is not a guarantee that every hardware or software fault is absent.")
    return findings


def collect_report() -> dict[str, Any]:
    cpu = cpu_details()
    memory = memory_details()
    disks = disk_details()
    network = network_details()
    connectivity = connectivity_checks()
    battery = battery_details()
    findings = diagnostic_findings(cpu, memory, disks, network, connectivity, battery)
    return {
        "report_metadata": {"utility": APP_NAME, "generated_at": now_iso(),
                            "scanner_version": "2.0", "mode": "read-only diagnostics"},
        "01_device_and_user": safe_platform_details(),
        "02_cpu": cpu,
        "03_memory": memory,
        "04_storage": disks,
        "05_network": network,
        "06_connectivity_tests": connectivity,
        "07_gpu": gpu_details(),
        "08_battery": battery,
        "09_diagnostic_findings": findings,
        "10_running_processes": process_details(),
        "11_installed_applications": installed_applications(),
        "12_python_packages": python_packages(),
        "13_privacy_and_scope": {
            "environment_variable_values": "NOT collected",
            "passwords_tokens_browser_data_wifi_keys": "NOT collected",
            "network_packet_contents": "NOT collected",
            "hardware_serial_numbers": "NOT collected",
            "note": "This tool gathers local inventory and basic health indicators only. It does not prove malware absence or perform a full hardware/OS integrity test."
        },
    }


def human_report(report: dict[str, Any]) -> str:
    lines = ["=" * 76, APP_NAME.upper(), "=" * 76,
             f"Generated: {report['report_metadata']['generated_at']}",
             f"Mode: {report['report_metadata']['mode']}", ""]
    def section(title: str, value: Any) -> None:
        lines.extend(["-" * 76, title, "-" * 76,
                      json.dumps(value, indent=2, ensure_ascii=False, default=str), ""])
    sections = [
        ("01 | DEVICE & USER INFORMATION", "01_device_and_user"),
        ("02 | CPU", "02_cpu"), ("03 | MEMORY", "03_memory"),
        ("04 | STORAGE", "04_storage"), ("05 | NETWORK ADAPTERS", "05_network"),
        ("06 | CONNECTIVITY TESTS", "06_connectivity_tests"),
        ("07 | GPU", "07_gpu"), ("08 | BATTERY", "08_battery"),
        ("09 | FAULTS / DIAGNOSTIC FINDINGS", "09_diagnostic_findings"),
        ("10 | RUNNING PROCESSES", "10_running_processes"),
        ("11 | INSTALLED APPLICATIONS", "11_installed_applications"),
        ("12 | PYTHON PACKAGES", "12_python_packages"),
        ("13 | PRIVACY & SCAN LIMITATIONS", "13_privacy_and_scope"),
    ]
    for title, key in sections:
        section(title, report[key])
    lines.extend(["=" * 76, "END OF REPORT", "=" * 76])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--output", default=".", help="Directory for report files (default: current directory)")
    args = parser.parse_args()
    out_dir = Path(args.output).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    report = collect_report()
    txt_path = out_dir / f"system_report_{stamp}.txt"
    json_path = out_dir / f"system_report_{stamp}.json"
    txt_path.write_text(human_report(report), encoding="utf-8")
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

    findings = report["09_diagnostic_findings"]
    counts = {level: sum(1 for f in findings if f["severity"] == level)
              for level in ("CRITICAL", "WARNING", "INFO", "HEALTHY")}
    print("\n" + "=" * 60)
    print(f"{APP_NAME} - SCAN COMPLETE")
    print("=" * 60)
    print(f"Device: {report['01_device_and_user']['hostname']}")
    print(f"User:   {report['01_device_and_user']['logged_in_user']}")
    print(f"CPU:    {report['02_cpu']['total_usage_percent']}%")
    print(f"RAM:    {report['03_memory']['usage_percent']}%")
    print("\nDIAGNOSTIC SUMMARY")
    for level, count in counts.items():
        print(f"  {level:<9}: {count}")
    for item in findings:
        print(f"  [{item['severity']}] {item['area']}: {item['issue']}")
    print("\nREPORT FILES")
    print(f"  Readable report: {txt_path}")
    print(f"  JSON report:     {json_path}")
    print("\nNote: This scanner reports indicators; it does not automatically repair issues.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nScan cancelled by user.", file=sys.stderr)
        raise SystemExit(130)
