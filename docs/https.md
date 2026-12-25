# HTTPS and secure WebSockets for Docker

Use this setup for **one administrator** connecting through a private management
network or VPN. Put the proxy on the Docker host. For access from outside the
LAN, restrict ingress to the VPN or use an identity-aware gateway that enforces
MFA on the entire site, including both WebSocket handshakes. Do not put a plain
password-only dashboard on the public Internet.

| Connection | Protection in this example |
| --- | --- |
| Browser to Nginx | HTTPS for login, profiles, settings, power, status and static files. WSS for KVM frames, SOL text and console input. |
| Nginx to DRACula | Plain HTTP and WebSockets on the same host through the loopback-published port. The proxy can read this traffic. |
| DRACula to controllers | Separate legacy connections. Keep this network isolated. See [device security limits](../SECURITY.md). |

If the proxy is on another machine, protect the entire upstream hop with a
private encrypted tunnel or authenticated TLS to a second proxy on the Docker
host. Keep the backend off untrusted container networks too.

## 1. Configure the app

Use the [published Compose file](../compose.release.yaml) or the source
`compose.yaml`. Keep the host binding at `127.0.0.1:8788`. In the same directory
as your Compose file, add these settings to the project's private `.env` file.

```dotenv
DRACULA_PUBLIC_ORIGIN=https://management.example.com
DRACULA_SECURE_COOKIES=1
```

Use the browser's exact HTTPS origin, including any nondefault port. Serve at
the root of a dedicated hostname. Omit paths and trailing slashes. The origin
controls checks on mutating HTTP requests and WebSocket connections. The cookie
setting marks the dashboard session Secure. Neither setting installs a certificate
or redirects HTTP.

**Already using the original 0.1.4 example?** Its service omitted the
`environment` section. Copy that section from the linked Compose file into
your existing service so Docker passes the variables to the app. Keep the same
project name, directory and volumes. Recreate the service during a maintenance
window because this closes active sessions. For the published file saved as
`compose.yaml`, use `docker compose up -d`. For `compose.release.yaml`, use
`docker compose -f compose.release.yaml up -d`. On a fresh install follow
[password setup](../README.md#web-app-published-docker-image) first.

## 2. Terminate TLS on the management host

This example assumes an existing VPN or firewall rule limiting access. In the
Nginx `http` context, replace the example hostname, bind address and certificate
paths. Bind to the management or VPN interface only. Use a certificate trusted
by your browser, including a private CA if appropriate. Keep the private key
on the proxy. Do not expose a second HTTP login endpoint.

```nginx
map $http_upgrade $dracula_connection {
    default upgrade;
    ''      close;
}

server {
    listen 192.0.2.10:443 ssl;
    server_name management.example.com;
    ssl_certificate     /etc/nginx/tls/management.fullchain.pem;
    ssl_certificate_key /etc/nginx/tls/management.key;
    ssl_protocols TLSv1.2 TLSv1.3;

    if ($host != management.example.com) { return 421; }
    client_max_body_size 64k;
    add_header Strict-Transport-Security "max-age=86400" always;

    location / {
        proxy_pass http://127.0.0.1:8788;
        proxy_http_version 1.1;
        proxy_set_header Host $http_host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $dracula_connection;
        proxy_set_header Range "";
        proxy_set_header If-Range "";
        proxy_read_timeout 300s;
        proxy_cache off;
        access_log off;
    }
}
```

Preserve the browser's original `Origin` header. Replacing it with the expected
value would defeat the app's origin check. The dashboard has no need for byte
ranges. Removing those headers mitigates a
[Starlette availability issue in 0.1.4](security-review-0.1.4.md) for traffic
through this proxy. The request size limit also covers bodies with no declared
length. Apply connection and rate limits at the gateway. The app's login
limiter can see many clients as one proxy address.

Console and review identifiers can appear in URLs. The example disables
access logging here. If you need access records, log sanitized events at the
gateway and protect error logs too. Keep cookies, request bodies, raw paths,
frames and terminal data out of logs. Use the
[Nginx WebSocket](https://nginx.org/en/docs/http/websocket.html) and
[proxy header](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_set_header)
references when adapting the example.

## 3. Verify before entering controller credentials

1. Check the configuration with `nginx -t` and reload through your usual
   deployment process. Confirm only the intended private clients can reach the
   proxy and remote clients cannot reach the published HTTP port.
2. Open the HTTPS URL directly. Resolve any certificate error before signing in.
   In browser developer tools verify that all requests use HTTPS and that the
   session cookie has **Secure**, **HttpOnly** and **SameSite=Strict**.
3. On an authorized test device, verify the KVM and SOL connections use
   **wss://** on the same host. Keep input off. A working login alone does
   not test WebSocket forwarding. Close the consoles, disconnect and sign out.

For background see [OWASP TLS guidance](https://cheatsheetseries.owasp.org/cheatsheets/Transport_Layer_Security_Cheat_Sheet.html)
and [WebSocket security guidance](https://cheatsheetseries.owasp.org/cheatsheets/WebSocket_Security_Cheat_Sheet.html).
