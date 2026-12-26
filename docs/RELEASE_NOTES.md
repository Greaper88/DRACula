# DRACula 0.1.6 — IPMI hardware overview

The desktop and web apps now show sensor health and recent trends for servers
with IPMI, including systems without a DRAC card. On a DRAC with IPMI, you can
use the new hardware pages alongside the existing graphical KVM and vendor tabs.

## What's new

- Open **Hardware → Health overview** to group sensors, search by name,
  filter by status and inspect controller thresholds. Unavailable readings
  appear separately from warnings and critical alerts.
- Refresh to add a point to each numeric trend. Both apps keep up to 30
  consecutive readings in memory for the current connection.
- **Auto-refresh every 60 seconds** is off by default. It pauses when you
  leave the overview, skips overlapping reads and switches off when you
  disconnect or change devices.
- **System → Chassis** and **Hardware → FRU inventory** show the power,
  fault, board and product information your controller reports. These
  pages and the health overview are read-only. Available pages vary by device.
- Selecting **IPMI only** skips DRAC HTTPS without a fallback warning.
  Sessions without power privileges show read-only access.

## Get the preview

- **Desktop** — Download [DRACula-0.1.6.jar](https://github.com/Greaper88/DRACula/releases/download/v0.1.6/DRACula-0.1.6.jar)
  and verify it against [SHA256SUMS](https://github.com/Greaper88/DRACula/releases/download/v0.1.6/SHA256SUMS).
  Launch with Java 17 or newer. For IPMI, install `ipmitool` on your PATH.
- **Docker** — Use `ghcr.io/greaper88/dracula:0.1.6` on Linux AMD64.
  See the [Compose configuration](https://github.com/Greaper88/DRACula/blob/v0.1.6/compose.release.yaml)
  and [dashboard setup](https://github.com/Greaper88/DRACula/blob/v0.1.6/README.md#web-app-published-docker-image).
  The image includes `ipmitool` and downloads its private Java runtime on first start.

## Before upgrading

Back up the web data and credential key separately, or the desktop manager
directory. If upgrading from before 0.1.5, review the
[credential and identity changes](https://github.com/Greaper88/DRACula/releases/tag/v0.1.5).
Restore matching backups to roll back.

IPMI defaults to encrypted RMCP+ suites 17 and 3. DRAC 5 KVM requires a Linux
x86-64 host with Landlock ABI 3 or later, compatible 32-bit libraries and the
supported legacy viewer configuration. Keep management traffic isolated. For
remote administration use a VPN or an MFA gateway and
[HTTPS with secure WebSockets](https://github.com/Greaper88/DRACula/blob/v0.1.6/docs/https.md).
Review the [security limits](https://github.com/Greaper88/DRACula/blob/v0.1.6/SECURITY.md)
and [validation results](https://github.com/Greaper88/DRACula/blob/v0.1.6/docs/release-validation.md#016-release-checks).
