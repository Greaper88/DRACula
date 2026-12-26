# DRACula 0.1.4 security review

This historical review describes the tagged release. See the [0.1.5 changes](https://github.com/Greaper88/DRACula/releases/tag/v0.1.5) and [current security boundaries](../SECURITY.md) for the source checkout.

Reviewed 2026-12-24 (America/Chicago) against [v0.1.4, commit d5e0221](https://github.com/Greaper88/DRACula/tree/d5e0221cfccd102afe80a4c68888390e6e15610e).
This is a maintainer-facing, AI-assisted source and packaging review with
synthetic tests. It provides neither independent certification nor a penetration
test of a deployed network.

**Deployment decision.** Keep the preview on a dedicated management network.
For remote administration, restrict access through a VPN or MFA gateway and
use [HTTPS and WSS](https.md). Upgrade the web stack before widening access.
The original release remains unchanged. The revised Compose example and proxy
guide in this checkout require deployment by the operator.

## Findings to address first

Priority reflects impact and exposure in an out-of-band deployment. These are
engineering priorities, not CVSS scores.

### High · A saved password can follow a changed destination

The [web profile editor](../src/dracula/web_api.py#L200-L211) retains the saved
password if an edit omits it, including when the address or username changes.
A synthetic profile edit confirmed that the encrypted value stayed identical.
The [desktop form](../apps/desktop/java/dracula/Manager.java#L126-L141) prefills
the old password and the [vault test](../apps/desktop/tests/dracula/DeviceStoreTest.java)
explicitly checks that a moved profile can keep it. Saving alone does not log
in. A later connection can use that password on a different device.

This matters because [management login](../src/dracula/management.py#L16-L25)
attempts DRAC HTTPS before IPMI, even for IPMI-only devices. Both
[curl](../src/dracula/launcher.py#L48-L84) and the
[portable HTTPS client](../src/dracula/stdlib_http.py#L9-L35) accept any
certificate. A wrong IP, address reuse or an intercepted connection can expose
credentials. An IP-based confirmation cannot distinguish replacement hardware.

**Today**, close consoles, disconnect and add a fresh profile for a changed
target. Restrict egress and give each controller distinct credentials.
**Next**, require password re-entry on address or account changes in both apps,
bind saved secrets to profile identity, and offer explicit IPMI-only profiles.
Reject stale connection results if a profile changes during login. The
[connect handler](../src/dracula/web_api.py#L219-L224) currently saves the
connection after awaiting login without rechecking that profile. This last
point is a source observation, not a reproduced concurrency failure.

### High for remote access · Published web dependencies need updates

The release image contains FastAPI 0.118.0, Starlette 0.48.0 and websockets
15.0.1. Two availability advisories apply to components DRACula actually uses.

| Component | Exposure and response |
| --- | --- |
| [Starlette file responses](https://github.com/advisories/GHSA-7f5h-v6xp-fcq8) | [The home page and static files](../src/dracula/web_api.py#L485-L487) use affected code before login. Excessive CPU work can delay management access. The fix starts at 0.49.1, above [FastAPI 0.118.0's upper bound](https://github.com/fastapi/fastapi/blob/0.118.0/pyproject.toml#L788). Upgrade the pair together. The proxy example strips range headers for this site. |
| [WebSocket message buffering](https://github.com/python-websockets/websockets/security/advisories/GHSA-6m5v-9gmr-5665) | Uvicorn selects the affected websockets implementation. This issue requires an established connection. DRACula checks session and origin before accepting a console. Its application message limits take effect after frame assembly. Use a compatible patched stack, with websockets 17.4 or later for this issue, and retest both consoles. |

Choose currently maintained versions and recheck all advisories. A minimum
fix for one advisory can still have other issues. Keep gateway access controls
and container resource limits even after patching. The app checks the declared
HTTP body length, so enforce an actual 64 KiB request limit at the proxy too.
No denial-of-service traffic was sent.

### High impact if a worker is compromised · Shared host permissions

The [viewer supervisor](../src/dracula/console_session.py#L18-L47) gives each
web console a separate display and working directory. The [Docker image](../apps/web/Dockerfile)
runs the backend and child processes as the same user. Both the password store
and decryption key are mounted under that identity. Desktop Java runs under the
user's account on their display. A private JVM isolates legacy TLS settings
but has the file permissions of its parent. No worker compromise was demonstrated.

Run on a dedicated host with restricted egress. As a design change, give web
viewers a separate identity and filesystem with no access to the backend key,
profiles or other consoles. Pass only the current session's required material.

## Expected compatibility limits

- **KVM confidentiality.** The [launcher](../src/dracula/launcher.py#L230-L249)
  refuses profiles with viewer encryption enabled. The
  [legacy Java policy](../launcher/legacy-java.security) clears both TLS and
  certificate-path algorithm restrictions for the viewer JVM. A legacy
  [SSLv3 handshake](drac5-findings.md#launcher-bring-up-later-on-october-29)
  provides no assurance of full-session confidentiality. Keep sensitive input
  off untrusted links. The browser's WSS protection ends at the proxy.
  [TLS 1.0](https://www.rfc-editor.org/rfc/rfc8996.html) and
  [SSLv3](https://www.rfc-editor.org/rfc/rfc7568.html) are obsolete.
- **IPMI fallback.** [Status and power](../src/dracula/ipmi.py#L55-L78)
  try suites 17 and 3, then legacy LAN with MD5 for each privilege level.
  Legacy LAN lacks payload encryption. SOL uses only the encrypted RMCP+
  choices. Expose the selected transport and make legacy LAN an explicit
  per-profile choice. See the [ipmitool interface descriptions](https://manpages.debian.org/bookworm/ipmitool/ipmitool.1.en.html#LAN_INTERFACE).
- **Operator authority.** All signed-in sessions act as the same administrator.
  Normal setting and power reviews are single-use, owner-bound and expire after
  120 seconds. An authenticated administrator can request and confirm both
  steps. [Viewer power commands](../launcher/java/ReadOnlyViewer.java#L67-L73)
  have their own flow independent of the keyboard switch. Controller account
  permissions remain the way to enforce read-only access.

## Other findings

| Priority | Observation | Improvement |
| --- | --- | --- |
| Medium | The original release Compose file omitted the secure cookie, public origin and blocked-host variables. Source Compose passed them. | Use the [updated example](../compose.release.yaml). Check the browser cookie and origin rejection after deployment. The default remains loopback HTTP. |
| Medium | [Sign-out](../src/dracula/web_api.py#L175-L181) invalidates the cookie and closes owned workers. A synthetic test confirmed a shared status connection stayed open. The 15-minute status idle timer is independent of the eight-hour dashboard session. | Disconnect before logout. Consider closing idle connections on last logout and adding a shorter dashboard idle limit. Add sanitized records of sign-ins, approvals, outcomes and trust changes. |
| Medium | A validation error reflected an oversized, caller-supplied password in a 422 response on both login and profile creation in the local test stack. No stored secret was retrieved. Review cancellation and KVM routes include short-lived identifiers in paths. | Return fixed validation errors for sensitive inputs. Avoid raw request, response and path logging, including in proxies. |
| Medium | [Temporary device files](../src/dracula/launcher.py#L28-L60) and [viewer logs](../src/dracula/launcher.py#L279-L301) live under the persistent cache. Cleanup depends on normal exits. Extracted Java and [desktop support files](../apps/desktop/java/dracula/PortableDesktop.java#L87-L105) rely on local permissions after setup. | Use private ephemeral storage for session data. Restrict writes to executable caches, exclude them from backups and rebuild from trusted sources if tampering is suspected. |
| Medium | The [source packager](../scripts/build-release.py#L10-L18) includes untracked, nonignored files. [Release jobs](../.github/workflows/release.yml) have write permissions during build and tests. The base image, Debian packages and transitive Python dependencies can change between builds. | Package tracked release files only. Split read-only builds from publication, lock dependencies and scan the final image. Keep the Docker build allowlist and pinned action revisions. |
| Low | Private IPv4 literals remain in earlier Git blobs. None matched in the local v0.1.4 distribution files scanned. | Treat the historical metadata as public. Continue using documentation addresses. No history rewrite was performed. |

## Certificate continuity proposal

Certificate tracking can help on a closed network with self-signed controllers.
The current **Certificate** tab reads device-reported fields after login. It
does not authenticate the peer. A change can mean renewal, replacement, address
reuse or interception. An unchanged certificate cannot establish that a
particular physical card is still present.

1. Before sending any credential, display the SHA-256 fingerprint of the actual
   TLS leaf certificate. Prefer independent verification at enrollment. If an
   administrator accepts the first observation without verification, identify
   it as trust on first use. [OWASP explains the first-contact limitation](https://cheatsheetseries.owasp.org/cheatsheets/Pinning_Cheat_Sheet.html).
2. Store the accepted fingerprint and time per profile. Enforce it on the
   connection carrying the request, including status refresh, settings, power
   and KVM ticket renewal. A separate preliminary check leaves a gap.
3. On a mismatch, stop before sending credentials or cookies. Suspend retries
   and automatic IPMI fallback for that identity failure. Require an explicit
   review of the old and new fingerprints before replacing the stored value.
   Record the decision without secrets. Keep the old pin on cancellation.
4. Treat IPMI and the separate KVM transport independently. Checking DRAC HTTPS
   does not authenticate them or change their encryption.

## Evidence and scope

- Inspected the published Linux AMD64 image by digest
  `sha256:eca04122305feb1162afdad1e5e3084c3f1ecb9ecaf4360ccef280e48f3061ff`
  with networking disabled and no mounted data. The app code, web assets and
  Java adapter matched this checkout. The image ran as UID 1000 with empty
  data, key and cache directories.
- Compared all 22 installed Python distribution versions with
  [PyPI release advisory metadata](https://docs.pypi.org/api/json/#get-a-release).
  It flagged Starlette, cryptography, Pillow and pip. The upstream websockets
  advisory above was absent from that feed. Examples needing triage include
  [cryptography 46.0.5 wheels](https://github.com/advisories/GHSA-537c-gmf6-5ccf),
  [Pillow 12.1.1 TIFF handling](https://github.com/advisories/GHSA-xvh5-g6gv-559v)
  and [pip 25.0.1 archive handling](https://github.com/advisories/GHSA-4xh5-x5gv-qwph).
  The app uses Fernet and converts raw display pixels to JPEG. The cited TIFF
  path is unused and Python 3.12 avoids the cited pip fallback. Version matches
  alone do not establish a reachable application flaw.
- Checked the local release JAR and source archive against their checksum file.
  All 115 archived source files matched the tag and all 64 JAR payload hashes
  matched the embedded manifest. The six cached desktop dependencies matched
  their pinned hashes. Pattern checks covered 236 Git blobs and both local
  release artifacts for common token formats, private keys, credential URLs,
  ticket formats, private addresses and sensitive file names. No live secret
  was identified. Pattern checks can miss unknown formats.
- Ran `./scripts/check.sh` with cached dependencies in a disposable checkout.
  All 133 Python tests, 30 browser logic tests and six Java test programs
  passed, including the additional origin, cookie and WSS checks. Validated
  both Compose files with local defaults and HTTPS variables.
- Tested the [Nginx example](https.md) on loopback with a temporary trusted
  certificate, Uvicorn and synthetic consoles. TLS 1.3 login, secure cookie
  attributes, authenticated API reads, WSS KVM frames and SOL text, rejection
  of wrong origins and session invalidation passed. Repeated the test with
  the published image's app and dependencies (Starlette 0.48.0) after testing
  the checkout on the host (Starlette 0.50.0). Both used synthetic workers,
  HTTP and WebSocket clients, and disposable state. The image test started
  Uvicorn directly, skipping the Java download and device login.
- No live controller, customer deployment, vendor binary internals, real network
  traffic or external access controls were tested. This review did not exhaustively
  scan OS packages, JREs or all dependency advisories.
