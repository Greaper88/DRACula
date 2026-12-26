# DRACula — Dell DRAC 5 KVM and IPMI management

Manage Dell DRAC 5 and IPMI controllers from your browser or desktop. DRACula
opens the legacy KVM console and IPMI Serial over LAN (SOL), reads hardware
status, and provides reviewed settings and power controls.

**[0.1.6 public preview](https://github.com/Greaper88/DRACula/releases/tag/v0.1.6)**
adds an IPMI hardware overview, sensor trends, optional 60-second refresh
and field-replaceable unit (FRU) inventory to both apps.
Read the [upgrade notes](docs/RELEASE_NOTES.md) and back up your profiles
and credential keys before switching versions.

Docker supports Linux AMD64. The desktop ships as one executable JAR with
automatic backend setup. Hardware validation currently covers Linux x86-64.

**Before connecting a controller**, put DRACula on an isolated out-of-band
management network. The dashboard gives one administrator control of all saved
devices. Both apps ask you to verify the DRAC certificate's SHA-256 fingerprint
before the first login and remember the reported service tag with it. The
supported DRAC 5 KVM profile requires viewer encryption to be off.
See [security limits](SECURITY.md)
and the [0.1.4 security review](docs/security-review-0.1.4.md).

## Device security

Choose **Manage devices → Edit** to inspect a trusted fingerprint, service tag
and acceptance time or to select **IPMI only**. A changed certificate or tag
requires a new review. A new IP address clears the old pairing. Address or
username changes require fresh credentials. Use **Manage devices → Activity**
to see recent events. Each installation keeps its own records.

IPMI defaults to encrypted RMCP+ suites 17 and 3. A strict option limits it
to suite 17. Unencrypted LAN fallback requires explicit opt-in. KVM
requires Linux x86-64 with Landlock ABI 3 or later on the host.

## What works

- Multiple saved devices, encrypted credential storage, and capability-based tabs.
- DRAC 5 status, sensors, logs and supported configuration fields.
- Local settings drafts with an exact-change review, confirmation and readback.
- Confirmed power controls, including IPMI fallback and graceful shutdown.
- Legacy Java KVM in a desktop window or a browser stream, with automatic recovery
  using saved credentials and a fresh JNLP after a disconnect.
- Optional keyboard/mouse control, initially off; reconnecting turns input off.
- IPMI Serial over LAN in both apps with an explicit keyboard input switch.
- Dark and light themes in both apps. The browser console fits the available space.

IPMI-only devices show the supported status and power pages. DRAC KVM and vendor
configuration are hidden when unavailable. Redfish, firmware flashing,
virtual-media mounting, log clearing and controller resets are not implemented.

## IPMI hardware overview

Choose **Manage devices → IPMI only** for a standard BMC, including a server
without a DRAC card. Use the BMC's management address and enable IPMI over LAN
on the controller before connecting. Docker includes `ipmitool`. The desktop
app needs it on the system PATH. With a DRAC and IPMI at the same address,
leave **IPMI only** unchecked to keep the vendor tabs and graphical KVM.

- **Hardware → Health overview** groups detected sensors by type. Filter by
  group or status, search by name, and inspect a sensor's reported limits.
  Missing readings stay separate from warnings and critical alerts.
- **Refresh** adds a point to each numeric trend. For hands-free monitoring,
  enable **Auto-refresh every 60 seconds** on the health overview. It starts
  off, pauses when you leave the overview, and resets when you disconnect or
  switch devices. Slow reads skip the next tick. The last 30 consecutive
  readings stay in memory for the device connection.
- **System → Chassis** shows reported power and fault indicators.
  **Hardware → FRU inventory** lists available field-replaceable units, board
  and product details. Controllers with limited IPMI support may only expose
  a few pages.

These pages are read-only. A low RPM alert reflects the controller's thresholds.
Check the installed fan's specifications before diagnosing a failure. Speed
alone cannot identify the fan model or its control method.

## Web app: published Docker image

Use [`ghcr.io/greaper88/dracula:0.1.6`](https://github.com/Greaper88/DRACula/pkgs/container/dracula)
on Linux AMD64. Save [compose.release.yaml](compose.release.yaml) as
`compose.yaml` or copy the following configuration.

```yaml
services:
  dracula:
    image: ghcr.io/greaper88/dracula:0.1.6
    platform: linux/amd64
    init: true
    ports:
      - "127.0.0.1:8788:8080"
    environment:
      DRACULA_PUBLIC_ORIGIN: "${DRACULA_PUBLIC_ORIGIN:-}"
      DRACULA_SECURE_COOKIES: "${DRACULA_SECURE_COOKIES:-0}"
      DRACULA_BLOCKED_HOSTS: "${DRACULA_BLOCKED_HOSTS:-}"
    volumes:
      - dracula-data:/data
      - dracula-keys:/keys
      - dracula-cache:/app/.local
    tmpfs:
      - /tmp:rw,noexec,nosuid,size=256m
    read_only: true
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    pids_limit: 256
    mem_limit: 1g
    cpus: 2
    restart: unless-stopped
volumes:
  dracula-data:
  dracula-keys:
  dracula-cache:
```

Create your own dashboard password, then start:

```sh
docker compose run --rm dracula python3 -m dracula.web_setup
docker compose up -d
```

For local use on the Docker host, open [http://localhost:8788](http://localhost:8788).
There is **no default password**. For remote access, keep the loopback binding
and follow the [HTTPS and secure WebSocket guide](docs/https.md) before signing
in. Use a VPN or an access gateway with MFA. Never forward the HTTP port directly.
The first start downloads and verifies a private Java runtime from Azul. Later
starts reuse the cache. The image contains neither Java nor Dell's viewer.
See [web setup](apps/web/README.md) for LAN access, persistence and source builds.

Both apps start with an empty device list. Use **Manage devices → Add device**,
enter the controller's address and credentials, select it, then choose **Connect**.
A saved profile never connects automatically.

## Desktop app: one executable JAR

Download **[DRACula-0.1.6.jar](https://github.com/Greaper88/DRACula/releases/download/v0.1.6/DRACula-0.1.6.jar)**
and [SHA256SUMS](https://github.com/Greaper88/DRACula/releases/download/v0.1.6/SHA256SUMS)
from [Releases](https://github.com/Greaper88/DRACula/releases/tag/v0.1.6).
Install Java 17 or newer, then double-click the JAR where your OS associates JAR
files with Java. The equivalent command is:

```sh
java -jar DRACula-0.1.6.jar
```

No source checkout or separate Python installation is needed. First launch
extracts the shared core and downloads a checksum-pinned private Python backend.
The launcher selects Windows, macOS or Linux on x64/ARM64. Published-JAR backend
setup passed on Windows, macOS and Linux hosted runners. Hardware access outside
Linux x86-64 remains unverified. Profiles live in the
OS's per-user app data directory, rather than inside the JAR.

Legacy DRAC 5 KVM currently runs only on verified Linux x86-64 and needs compatible
32-bit system libraries. Its private Java runtime is downloaded on first console
use. Desktop IPMI needs `ipmitool` on PATH; Docker includes it. See
[desktop setup](apps/desktop/README.md) for compatibility and source-build details.

## Management and console behavior

Reading status does not apply settings or send power commands. Supported settings
are staged locally; **Apply changes…** shows the exact device and proposed changes
before a separate confirmation. Power actions have their own review. The legacy
KVM viewer retains its original menus and confirmations.

Console input starts disabled. Enable it explicitly to control a machine;
**Ctrl+Alt+Shift** releases capture. Closing the console stops its worker and
reconnect attempts. A healthy KVM connection survives DRAC web-login expiry.

**Open SOL** appears next to KVM when the selected controller reports enabled
Serial over LAN over encrypted IPMI 2.0. It opens the server's serial terminal
with keyboard input off. Set up BIOS serial redirection to the controller for
firmware output. For an operating system login, the OS must also use that serial
port. Closing the terminal releases the session opened by DRACula.

The browser's HTTPS connection ends at your proxy. Device protocols retain their
own security limits, including legacy IPMI LAN fallback for status and power.
See [security notes](SECURITY.md) before entering sensitive data in a console.

## Development and release checks

```sh
python3 -m venv .venv
.venv/bin/pip install -r apps/web/requirements-test.txt
PYTHON_BIN=.venv/bin/python ./scripts/check.sh
```

The checks use synthetic devices, require JDK 17+ and Node.js 24+, and do not
contact hardware. Node is a development dependency only; neither app requires a
Node server. See [release validation](docs/release-validation.md) for build checks
and [runtime notices](apps/web/THIRD_PARTY.md) for third-party distribution details.

- [Architecture](docs/architecture.md)
- [Dell DRAC 5 KVM and Serial over LAN setup on a PowerEdge 1950](docs/drac5-kvm-sol.md)
- [DRAC 5 field mapping](docs/drac5-fields.md)
- [Changelog](CHANGELOG.md)
- [Roadmap](docs/roadmap.md)

## License and contributions

DRACula's original code and documentation use the [Apache License 2.0](LICENSE).
See [NOTICE](NOTICE), [third-party notices](THIRD_PARTY_NOTICES.md) and
[contributing guidance](CONTRIBUTING.md). AI-assisted contributions require the
disclosure format in [AGENTS.md](AGENTS.md).

## Trademarks and affiliation

DRACula is an independent, open-source project. “DRAC” refers to Dell Remote
Access Controller and is used in the project name to identify hardware the
software is designed to work with. DRACula is not affiliated with, endorsed by,
or sponsored by Dell Technologies.

Dell Technologies, Dell, and other Dell trademarks are trademarks of Dell Inc.
or its subsidiaries.
