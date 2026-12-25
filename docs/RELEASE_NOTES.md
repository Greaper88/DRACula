# DRACula 0.1.5 security update

The desktop and Docker builds now check each DRAC HTTPS certificate and
remember the reported server service tag. Both apps show recent activity and
offer per-device IPMI security settings.

## Get the preview

- **Desktop** — Download [DRACula-0.1.5.jar](https://github.com/Greaper88/DRACula/releases/download/v0.1.5/DRACula-0.1.5.jar)
  and verify it against [SHA256SUMS](https://github.com/Greaper88/DRACula/releases/download/v0.1.5/SHA256SUMS).
  Launch with Java 17 or newer.
- **Docker** — Use `ghcr.io/greaper88/dracula:0.1.5` on Linux AMD64.
  See the [Compose configuration](https://github.com/Greaper88/DRACula/blob/v0.1.5/compose.release.yaml)
  and [dashboard setup](https://github.com/Greaper88/DRACula/blob/v0.1.5/README.md#web-app-published-docker-image).
  The container downloads its private Java runtime on first start.

## Before upgrading

- Back up the web data and credential key separately, or the desktop manager
  directory. New saved credentials are bound to the device and account. Older
  versions cannot read the updated format. Restore matching backups to roll back.
- Use a Linux x86-64 host with Landlock ABI 3 or later for DRAC 5 KVM. Other
  management features do not require Landlock. The viewer still requires
  compatible 32-bit libraries and the supported legacy device profile.
- Verify the first fingerprint independently on each installation. On login,
  check the tag in **Manage devices → Edit** against inventory. A changed
  certificate stops authentication. A changed tag needs a separate approval.
  Cancelling either keeps the previous pairing. KVM retries stop on mismatch.
- IPMI defaults to encrypted suites 17 and 3. Choose **IPMI only** to skip
  DRAC HTTPS or select suite 17 only for compatible devices. Enable legacy
  unencrypted LAN only on an isolated network if the device requires it.
- Check **Manage devices → Activity** for recent events. The Docker backend
  closes shared status connections on final sign-out. It limits request sizes,
  redacts validation errors and uses updated web dependencies.

Keep management traffic isolated. For remote administration use a VPN or an
MFA gateway and [HTTPS with secure WebSockets](https://github.com/Greaper88/DRACula/blob/v0.1.5/docs/https.md).
See the [security limits](https://github.com/Greaper88/DRACula/blob/v0.1.5/SECURITY.md)
for remaining risks and the dependency review.
