# Deployment — `vlc.wily.in`

The relay is a single stateless FastAPI/uvicorn process behind Nginx providing
TLS termination and WebSocket (WSS) upgrade. Clients connect to
`wss://vlc.wily.in/ws`.

> Only the **backend** is deployed. Clients run on users' own laptops.

## 1. Server setup (Ubuntu on EC2)

```bash
sudo apt update && sudo apt install -y python3-venv nginx
sudo adduser --system --group watch
sudo mkdir -p /opt/watch_together && sudo chown watch:watch /opt/watch_together
# copy the `backend/` and `shared/` folders to /opt/watch_together
cd /opt/watch_together
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
```

The app must be launched from a directory where `import shared` resolves — keep
`backend/` and `shared/` side by side under `/opt/watch_together`.

## 2. systemd service — `/etc/systemd/system/watch-together.service`

```ini
[Unit]
Description=Watch Together relay
After=network.target

[Service]
User=watch
Group=watch
WorkingDirectory=/opt/watch_together
Environment=WATCH_TOGETHER_PORT=8000
ExecStart=/opt/watch_together/.venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now watch-together
```

## 3. Nginx — `/etc/nginx/sites-available/vlc.wily.in`

```nginx
server {
    server_name vlc.wily.in;
    listen 80;

    location /ws {
        proxy_pass http://127.0.0.1:8000/ws;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_read_timeout 3600s;   # keep idle WebSockets alive
    }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/vlc.wily.in /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

## 4. HTTPS / WSS (Let's Encrypt)

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d vlc.wily.in
```

Certbot rewrites the server block to listen on 443 with the certificate and
redirects 80 → 443. `wss://vlc.wily.in/ws` is now live.

## 5. Point clients at the deployment

```powershell
$env:WATCH_TOGETHER_WS_URL = "wss://vlc.wily.in/ws"
python -m client.main
```

## 6. Security group

Open inbound **443** (and 80 for the ACME challenge / redirect). Port 8000 stays
bound to `127.0.0.1` — never expose uvicorn directly.
