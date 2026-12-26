# Changelog

## 0.1.6 — IPMI hardware overview

- Add an IPMI health overview to both apps with sensor groups, status filters,
  controller thresholds and in-memory trends for up to 30 numeric readings.
- Offer an optional 60-second auto-refresh while the hardware overview is
  visible. Manual refresh remains the default.
- Show chassis status and field-replaceable unit inventory when available.
  Preserve DRAC features while viewing IPMI hardware.
- Distinguish intentional IPMI-only connections from HTTP fallback, and show
  read-only access when the IPMI session lacks power control privileges.

## 0.1.5 — security improvements

- Review the DRAC HTTPS certificate before login and track the server service
  tag with it. Stop on identity changes, including during KVM reconnect.
- Require fresh credentials for changed addresses and usernames. Offer explicit
  IPMI-only connections, encrypted defaults and per-device transport choices.
- Add recent activity in both device managers, restrict the viewer JVM with
  Linux Landlock and move session files out of persistent runtime caches.
- Update and pin the web stack, redact validation errors, limit request sizes
  and close shared status sessions after the last dashboard sign-out.
- Document the HTTPS and WSS reverse proxy and remaining legacy network risks.
  Read the [0.1.5 upgrade notes](https://github.com/Greaper88/DRACula/releases/tag/v0.1.5) before upgrading.

## 0.1.4 — Serial over LAN

- Add **Open SOL** beside **Open KVM** in the web and desktop apps when an
  authenticated controller reports enabled SOL over encrypted IPMI 2.0.
- Render the serial terminal in view-only mode with an explicit keyboard input
  switch. Closing the terminal releases its own SOL session.
- Add an About dialog in both apps and document DRACula's independent status
  and Dell trademark attribution.

## 0.1.3 — desktop KVM startup fix

- Check desktop KVM's native Java graphics and fonts before allocating a device
  session. Download and verify a missing 32-bit Xtst library privately in the
  portable launcher, retaining its license and leaving host packages untouched.
- Show prerequisite failures directly in the desktop console dialog instead of
  retrying them as though a remote connection had dropped.

## 0.1.2 — initial public preview

The 0.1.0 and 0.1.1 source candidates were not published as packages. Clean CI
checks exposed an IPMI test fixture depending on a host helper and a mismatch
between the Node test command and Node 22. Fixtures now mock helper discovery,
a missing-helper regression is included, and development checks use Node 24.

- Shared Python core for a Linux desktop manager and Docker-hosted web dashboard.
- User-configured devices with encrypted credentials; fresh installs start empty.
- One executable Java 17+ desktop JAR with embedded shared core and pinned private
  Python downloads for Windows, macOS and Linux x64/ARM64.
- Published GHCR image, copyable Compose deployment, release assets and checksums.
- Apache 2.0 licensing, retained dependency notices and required AI disclosure.
- DRAC 5 status/configuration tabs and capability-based IPMI fallback.
- Staged settings with confirmation and readback; confirmed power operations.
- Isolated legacy Java KVM, automatic fresh-JNLP recovery, connection status and
  optional keyboard/mouse input that starts disabled.
- Browser capture cropped to the viewer, responsive scaling and stale-frame input
  protection. Fixed clipping after height-only browser resizing.
- Dark/light themes in both apps.

Preview limits: Linux AMD64 Docker; desktop execution verified on Linux x86-64,
with Windows/macOS/ARM runtime selection prepared but hardware unverified. Legacy
KVM currently remains Linux x86-64 only; desktop IPMI needs ipmitool. No Redfish,
SOL, firmware updates or virtual media mounting. Hardware video-mode transitions during POST remain unverified;
resolution changes through the web stream were tested with generated frames.
