# USB Based System Utility

A portable, USB-deployable Windows system information and basic
health-diagnostics utility built with Python. The goal is to let an IT
support technician or user carry the scanner on a USB flash drive,
connect it to a Windows computer, run the executable, and generate a
structured diagnostic report without installing Python on the target
computer.

> **Current scope:** This project performs read-only inventory and
> threshold-based checks. It does not automatically repair the system,
> remove files, terminate processes, or perform a full malware scan.

## Overview

USB Based System Utility collects useful device and operating-system
information, checks selected system-resource indicators, runs basic
network connectivity tests, and reports potential issues in a readable
format.

The scanner is designed for basic desktop support, IT support, and
first-level troubleshooting workflows. It can be packaged as a
standalone `.exe` using PyInstaller and carried on a USB drive.

## Key Features

### 1. Device and user information

-   Operating system, release, version, hostname, and logged-in username
-   System architecture and machine type
-   Processor description and Python runtime version
-   Boot time and system uptime
-   Best-effort manufacturer/model, BIOS, and motherboard information on
    Windows

### 2. CPU and memory monitoring

-   Physical and logical CPU core counts
-   CPU frequency where reported by the operating system
-   Total and per-core CPU utilization
-   Total, used, and available RAM
-   Swap usage

### 3. Storage information

-   Accessible disk partitions and mount points
-   Filesystem type
-   Total, used, and free storage
-   Disk utilization percentage

### 4. Network information and connectivity checks

-   Network adapter names and operational state
-   Local interface addresses and netmasks
-   Reported adapter speed where available
-   DNS resolution test for `example.com`
-   Outbound TCP connectivity test to `1.1.1.1:443`

### 5. Hardware information

-   Best-effort GPU information using operating-system tools
-   Battery percentage, charging state, and estimated remaining time
    where supported

### 6. Diagnostic findings

The utility evaluates selected indicators and creates findings with
severity labels: - `CRITICAL` - `WARNING` - `INFO` - `HEALTHY`

Current threshold checks include: \| Area \| Condition \| Finding \|
\|---\|---:\|---\| \| CPU \| 75% or higher \| INFO \| \| CPU \| 90% or
higher \| WARNING \| \| RAM \| 85% or higher \| WARNING \| \| RAM \| 95%
or higher \| CRITICAL \| \| Swap \| 80% or higher \| WARNING \| \| Disk
\| 85% or higher \| WARNING \| \| Disk \| 95% or higher \| CRITICAL \|
\| Battery \| 15% or lower while unplugged \| WARNING \|

These are configurable, indicative thresholds---not proof of a hardware
fault. A high reading may be temporary or expected for the workload.

### 7. Processes and installed applications

-   Total processes observed
-   Top processes by memory utilization
-   Installed application inventory from supported operating-system
    sources
-   Python package inventory for the Python environment running the
    scanner

On Windows, installed applications are read from common uninstall
registry locations. Portable applications and some per-user or managed
installations may not appear.

### 8. Structured reports

Each scan creates two timestamped files: -
`system_report_YYYYMMDD_HHMMSS.txt` --- human-readable diagnostic
report - `system_report_YYYYMMDD_HHMMSS.json` --- structured JSON report
for future analysis or dashboard integration

The report is organized into sections covering device/user details, CPU,
memory, storage, network, connectivity, GPU, battery, diagnostic
findings, processes, installed applications, Python packages, and
privacy/scope notes.

## How It Works

1.  The scanner collects local system information using Python's
    standard library, `psutil`, and read-only operating-system queries.
2.  It performs selected resource-threshold checks and basic DNS/TCP
    connectivity tests.
3.  It assigns severity labels to detected indicators.
4.  It writes a readable TXT report and a machine-readable JSON report.
5.  It prints a short diagnostic summary in the console.

The scanner does not make system configuration changes.

## Technology Stack

  -----------------------------------------------------------------------
  Technology                          Usage
  ----------------------------------- -----------------------------------
  Python 3                            Core application and diagnostic
                                      logic

  `psutil`                            CPU, memory, disk,
                                      network-interface, process, and
                                      battery information

  Python `platform`, `socket`, `os`,  OS, host, network, user, timestamp,
  `getpass`, `datetime`, `pathlib`    and file handling

  `subprocess`                        Fixed, read-only operating-system
                                      queries

  `winreg` (Windows standard library) Installed application inventory
                                      from Windows uninstall registry
                                      keys

  JSON                                Structured machine-readable reports

  PyInstaller                         Packaging the Python program as a
                                      standalone Windows executable

  USB flash drive                     Portable distribution and report
                                      storage
  -----------------------------------------------------------------------

## Run from Python (Development)

### Requirements

-   Python 3.10 or later recommended
-   `psutil`

### Setup

``` powershell
python -m pip install psutil
```

### Run a scan

``` powershell
python info.py
```

### Choose a report directory

``` powershell
python info.py --output .\reports
```

## Build the Windows EXE

Build the executable on a Windows machine for the Windows environment
you intend to support. PyInstaller is not a cross-compiler.

### 1. Install build dependency

``` powershell
python -m pip install psutil pyinstaller
```

### 2. Build a single-file console executable

``` powershell
pyinstaller --clean --onefile --console --name USBSystemUtility info.py
```

### 3. Find the executable

After the build completes:

``` text
dist/
└── USBSystemUtility.exe
```

The EXE bundles the Python runtime and required Python dependencies, so
Python does not need to be installed on the target Windows computer.

If using the included `info.spec` instead, build with:

``` powershell
pyinstaller --clean info.spec
```

The supplied spec currently names its executable `info.exe`. To use the
`USBSystemUtility.exe` name, update the `name` value in the spec before
building, or use the command above.

## Prepare the USB Drive

Copy the executable to the USB flash drive. A suggested layout is:

``` text
USB_DRIVE/
└── USBSystemUtility/
    ├── USBSystemUtility.exe
    └── reports/
```

### Diagnose another Windows computer

1.  Plug the USB drive into the computer with the owner's permission.
2.  Open the `USBSystemUtility` folder on the USB drive.
3.  Double-click `USBSystemUtility.exe`.
4.  Allow the scan to complete. A console window displays the summary.
5.  Check the generated TXT and JSON reports.

**Report location:** The current program's default output directory is
the process working directory (`.`). To explicitly save reports into the
USB folder, run it from PowerShell opened in the utility folder:

``` powershell
.\USBSystemUtility.exe --output .\reports
```

If you want reports to always be saved beside the executable when
double-clicked, update the program's default output-path handling to use
the executable's directory when packaged. The current source does not
yet guarantee that behavior for every launch method.

## Portability and Compatibility Notes

-   The executable is intended for Windows when built on Windows.
-   Build separately for other operating systems; a Windows `.exe` is
    not a Linux or macOS application.
-   The target computer does not need Python installed.
-   Some inventory fields may be unavailable due to OS version, missing
    system tools, permissions, or hardware support.
-   Running with appropriate permission may improve inventory
    completeness, but do not bypass an organization's security controls.
-   Windows SmartScreen, antivirus software, or removable-media policies
    may display warnings or block an unknown executable. Only run it
    where authorized and follow the computer owner's or organization's
    policy.
-   Do not assume every disk, application, process, driver, or hardware
    component will be detected.

## Privacy and Safety

This utility is designed for authorized, read-only troubleshooting.

It does **not** collect: - Passwords, saved Wi-Fi keys, browser
passwords, cookies, or authentication tokens - Environment-variable
values - Network packet contents - Hardware serial numbers

The report does include device and user information, local network
interface addresses, installed application names, and process
names/usernames. These may be sensitive. Obtain permission before
scanning another person's computer, explain what the report contains,
and share or store reports securely.

The utility does not: - Repair or modify system settings - Delete
files - Stop or terminate processes - Install software on the target
computer - Guarantee detection of malware, all faults, or all hardware
problems

## Project Structure

``` text
USB-Based-System-Utility/
├── info.py
├── info.spec
├── README.md
└── dist/
    └── USBSystemUtility.exe   # generated after building
```

The `build/` and `dist/` directories are generated by PyInstaller and do
not need to be committed if you do not want to store build artifacts in
Git.

## Future Enhancements

-   Graphical desktop dashboard with a Scan button and clear status
    indicators
-   Live CPU, RAM, disk, and network monitoring
-   Windows Event Viewer error and crash analysis
-   Startup application and boot-time analysis
-   Driver and Windows update checks
-   Expanded hardware and storage diagnostics
-   PDF export and comparison of reports across scans
-   Optional, permission-based repair recommendations with user
    confirmation

## GitHub Upload

Create a new GitHub repository named `USB-Based-System-Utility`, then
upload: - `info.py` - `info.spec` - `README.md`

Recommended `.gitignore`:

``` gitignore
__pycache__/
*.py[cod]
.venv/
venv/
build/
dist/
*.spec.bak
```

If you want the executable available to download from GitHub, publish it
as a GitHub Release asset rather than committing large generated
binaries into the source repository. Keep a copy of the tested
executable on your USB drive.

## Disclaimer

Use this utility only on computers you own or are explicitly authorized
to diagnose. The output is informational and should be interpreted by a
person with appropriate technical judgment. A `HEALTHY` result means
only that the checks implemented in this version did not identify a
threshold-based issue; it does not certify that the device is fault-free
or secure.
