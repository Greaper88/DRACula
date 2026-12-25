# Security and deployment limits

DRACula is a **single-administrator preview for an isolated out-of-band
management network**. Treat the host, browser, proxy, controller network and
each saved controller as trusted. Anyone who can use the dashboard can exercise
the privileges of its saved accounts. There are no per-user roles, built-in MFA
or durable per-operator audit records.

## Remote browser access

Keep Docker's published port on loopback. The app serves HTTP. For remote use,
follow the [HTTPS and secure WebSocket guide](docs/https.md). Require a VPN
or a gateway enforcing MFA before allowing outside access. Restrict the entire
site, including static files and WebSocket upgrades. Avoid direct Internet
exposure. The [0.1.4 review](docs/security-review-0.1.4.md) describes the older
release. The sections below describe the 0.1.5 desktop and Docker builds.

HTTPS protects the browser's requests, including credentials entered in forms.
Both consoles use WSS when the dashboard loads over HTTPS. The proxy terminates
that protection. Secure any upstream network hop separately.

## Device connections

| Path | What to assume in 0.1.5 |
| --- | --- |
| DRAC 5 management | The legacy client uses TLS 1.0 and checks the approved SHA-256 leaf fingerprint on each socket before transmitting HTTP data. It does not validate a CA chain, expiry or hostname. |
| DRAC 5 KVM | The supported profile requires `EncryptionEnabled=0`. The legacy viewer permits SSLv3 during authentication. Treat screen content and input as potentially observable on the controller network. The viewer JAR checksum verifies the program, not the controller. |
| IPMI status and power | Encrypted RMCP+ suites 17 and 3 are the default. Strict mode requires 17. The optional legacy policy also permits authenticated LAN with MD5 and no payload encryption. IPMI cannot verify a DRAC certificate. |
| Serial over LAN | SOL requests encrypted IPMI 2.0 RMCP+ only. Select **IPMI only** to skip HTTPS entirely. This also hides DRAC settings and KVM. |

Legacy compatibility stays in device-facing clients and the private viewer JVM.
Keep system TLS and Java policies intact. Restrict outbound access to approved
controllers and necessary runtime download sources. Use unique, least-privilege
device accounts and replace factory passwords. Both apps require new password
entry when changing an address or username on a profile with saved credentials.
Changing the address removes its trusted pairing. Removing a device and adding
it again also starts enrollment over.

### Verifying a controller and its server

1. On first connection, compare the full SHA-256 fingerprint with an independent
   record or one obtained over a known-good management connection. Cancel on
   doubt. Accepting an unverified first observation is trust on first use.
2. Approval permits login to that exact certificate. DRACula reads the server
   service tag from authenticated system information. It saves the fingerprint,
   tag if available and time after successful verification. Check the first tag
   against inventory in **Manage devices → Edit**. The desktop and web stores
   are independent.
3. Certificate changes stop requests before sending passwords, cookies or
   commands to that peer. After verifying a renewal, approve the new certificate.
   A changed or newly reported tag requires its own decision. Both reviews
   expire after two minutes. Cancelling either preserves the old pairing.
   A previously known tag that disappears, malformed data or ambiguous tags
   block the connection. Investigate the controller and inventory first.
4. Checks run on login, automatic reauthentication, system information reads
   and fresh KVM ticket logins. The app rechecks the tag before configuration
   submissions and power confirmations using DRAC status. A detected identity
   failure stops fallback and KVM retries. Reconnect to review. Check any
   in-flight operation independently before considering another submission.

Tags are reported by the authenticated controller and can be copied or wrong.
A matching pair cannot prove hardware ownership. There is no background scan
or cross-profile tracking. A healthy open KVM stream does not poll HTTPS.
DRAC HTTPS continuity cannot authenticate the separate video or IPMI channels.
Ordinary HTTPS outages can still cause IPMI fallback.

## Sessions, data and operator controls

- Web sessions last up to eight hours. Sign-out invalidates that browser session
  and stops its owned consoles. Device status connections are shared across
  logins and normally expire after 15 idle minutes. The last sign-out closes
  shared device connections. Use **Disconnect** to close a device sooner.
- The web backend needs access to both the encrypted passwords and their key.
  Separate Docker volumes permit separate backup controls. The desktop vault is
  optional and stays unlocked in the app once opened. Addresses, usernames and
  display names, service tags, fingerprints and local activity metadata are
  readable by the host account. Protect the host, runtime caches and backups.
  Private temporary cookies and viewer diagnostics can survive abrupt exits
  until temporary storage is cleared.
- **Manage devices → Activity** shows up to 100 recent events. The web app
  stores `activity.jsonl` under `/data`, the desktop under `state/manager`
  (source mode uses `.local/manager`). At about 512 KB one previous file is
  retained. Events include UTC time, target address or dashboard, operation
  category and outcome. They omit credentials, identifiers for sessions and
  tickets, field values, tags and fingerprints. These best-effort local logs
  can be changed or lost. They cannot attribute actions to individual operators.
- The private KVM JVM requires [Linux Landlock](https://www.kernel.org/doc/html/latest/userspace-api/landlock.html)
  ABI 3 or later. The filesystem policy allows selected runtime, system,
  display and per-session files. KVM fails closed if unavailable. The native
  display on desktop, network access, backend and trusted helpers remain
  separate risks. This is filesystem confinement within the same OS account.
  Use a dedicated unprivileged host and restrict egress.
- Both apps require explicit review for settings and power. Reviews limit
  operator mistakes. They do not prove controller identity or require a second
  approver. Console input starts off. Vendor KVM power menus have independent
  controls and confirmations. Use controller permissions for read-only access.

## Dependency review

A December 25, 2026 check of the image's 24 Python distributions against PyPI advisory
metadata flagged [Pillow ImageMath](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
in 13.0.0. No patched release was listed. The capture worker converts raw X11
pixels to JPEG and uses no ImageMath operations. The check cannot rule out other
issues in Python, the OS, Java or proprietary software.

## Private reporting

Report suspected issues privately to the maintainer through GitHub's private
vulnerability reporting feature if available. Otherwise request a private contact
without posting details. Include the affected version, platform and impact.
Use synthetic examples. Omit passwords, cookies, tickets, JNLP files, vaults,
keys, screenshots of live consoles, raw device responses and private addresses.
