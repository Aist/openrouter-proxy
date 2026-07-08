# OpenRouter Proxy

A lightweight proxy server for the OpenRouter API. Rotates multiple API keys to bypass rate limits and provides HTTPS termination via Caddy with automatic Let's Encrypt certificates.

## How it works

```
Client (MacAI, etc.)
        │
        ▼ HTTPS :5555
     Caddy  ──── auto-renews Let's Encrypt cert
        │
        ▼ HTTP :8000 (internal)
   FastAPI app
        │
        ▼ HTTPS
   openrouter.ai
```

Caddy handles TLS termination and certificate management. The FastAPI app handles authentication, key rotation, and request proxying.

## Features

- Proxies all OpenRouter API v1 endpoints
- Rotates multiple API keys (round-robin, random, or first-available)
- Temporarily disables keys that hit rate limits
- Streams responses chunk by chunk
- Bearer token authentication on the proxy itself
- HTTPS with automatic Let's Encrypt certificates (via Caddy)
- Auto-renews certificates before expiry — no manual action needed

## Prerequisites

- A VPS with a public IP address outside of restricted regions
- A domain name with an A record pointing to the VPS IP
- Docker and Docker Compose installed on the VPS

## Quick start

### 1. Clone and configure

```bash
git clone https://github.com/Aculeasis/openrouter-proxy
cd openrouter-proxy
cp config.yml.example config.yml
```

Edit `config.yml` — at minimum fill in these three fields:

```yaml
server:
  access_key: "your-secret-proxy-key"   # clients use this to authenticate

ssl:
  domain: "proxy.yourdomain.com"        # must already point to this server

openrouter:
  keys:
    - "sk-or-v1-your-openrouter-key"
```

### 2. Open firewall ports

```bash
ufw allow 22    # SSH — do this first or you'll lose access
ufw allow 80    # Required for Let's Encrypt ACME challenge
ufw allow 5555  # HTTPS endpoint for clients
ufw enable
```

### 3. Start

```bash
docker compose up -d --build
```

On first start Caddy will automatically obtain a Let's Encrypt certificate for your domain. Check progress with:

```bash
docker logs openrouter-caddy -f
```

### 4. Verify

```bash
curl https://proxy.yourdomain.com:5555/health \
  -H "Authorization: Bearer your-secret-proxy-key"
# → {"status": "ok"}
```

## Configuration

Full `config.yml` reference:

```yaml
# Server settings
server:
  host: "0.0.0.0"
  port: 8000                          # Internal port — Caddy handles external :5555
  access_key: "your-secret-proxy-key" # Clients must send this as Bearer token
  log_level: "INFO"                   # DEBUG / INFO / WARNING / ERROR / CRITICAL
  http_log_level: "INFO"

# SSL — handled by Caddy, not the app itself
ssl:
  domain: "proxy.yourdomain.com"      # Domain for Let's Encrypt certificate

# OpenRouter API keys
openrouter:
  keys:
    - "sk-or-v1-your-first-key"
    - "sk-or-v1-your-second-key"      # Add as many as needed

  key_selection_strategy: "round-robin"  # round-robin | first | random
  key_selection_opts: []                 # ["same"] to reuse last working key

  base_url: "https://openrouter.ai/api/v1"
  public_endpoints:
    - "/api/v1/models"                # Endpoints that don't require auth

  rate_limit_cooldown: 14400          # Seconds to disable a key after 429 (4 hours)
  free_only: false                    # Show only free models in /models response
  global_rate_delay: 0               # Seconds to wait before retrying after 429

# Outgoing proxy (if your VPS needs one)
requestProxy:
  enabled: false
  url: "socks5://username:password@host:1080"
```

## SSL and certificates

Certificates are managed entirely by Caddy:

- **First start:** Caddy requests a certificate from Let's Encrypt via HTTP-01 challenge (port 80)
- **Auto-renewal:** ~30 days before expiry Caddy renews in the background with no downtime
- **Persistence:** Certificates are stored in the `caddy_data` Docker volume and survive restarts and rebuilds

Port 80 must remain open at all times — Let's Encrypt uses it for renewal challenges too.

Check certificate status:

```bash
docker exec openrouter-caddy caddy list-certificates
```

## Docker commands

```bash
# First start or after code changes
docker compose up -d --build

# After editing config.yml
docker compose restart

# Check running containers and health status
docker compose ps

# Stop everything
docker compose down

# Stop and delete volumes (WARNING: deletes certificates)
docker compose down -v
```

## Logs

```bash
# App logs (auth, proxying, key rotation)
docker logs openrouter-app -f

# Caddy logs (TLS, certificate renewal)
docker logs openrouter-caddy -f

# Both at once
docker compose logs -f

# Last 50 lines without following
docker logs openrouter-app --tail 50
```

## Connecting clients

The proxy is OpenAI API-compatible. Use these settings in your client:

| Setting  | Value                                                      |
|----------|------------------------------------------------------------|
| Base URL | `https://proxy.yourdomain.com:5555/api/v1/chat/completions`|
| API Key  | Your `access_key` from `config.yml`                        |

> **Note:** Some clients (like MacAI) expect the full endpoint URL and do not append `/chat/completions` automatically. If you see `POST /api/v1` in the logs instead of `POST /api/v1/chat/completions`, use the full URL above.

For clients that do append the path themselves (curl, standard OpenAI SDKs):

```
Base URL: https://proxy.yourdomain.com:5555/api/v1
```

### Example with curl

```bash
curl https://proxy.yourdomain.com:5555/api/v1/chat/completions \
  -H "Authorization: Bearer your-secret-proxy-key" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "openai/gpt-4o",
    "messages": [{"role": "user", "content": "Hello"}]
  }'
```

## API endpoints

| Endpoint            | Auth required | Description                        |
|---------------------|---------------|------------------------------------|
| `GET /health`       | No            | Health check, returns `{"status": "ok"}` |
| `GET /api/v1/models`| No            | List available models              |
| `POST /api/v1/chat/completions` | Yes | Chat completions (streaming supported) |
| `POST /api/v1/*`    | Yes           | All other OpenRouter v1 endpoints  |

## Troubleshooting

**401 Unauthorized**
The `Authorization: Bearer` header is missing or doesn't match `access_key` in `config.yml`. The client must send the proxy's own key, not the OpenRouter key.

**JSON parse error / empty response**
The request is hitting the wrong endpoint. Check logs for `POST /api/v1` — it should be `POST /api/v1/chat/completions`. Set the full endpoint URL in your client.

**Certificate not issued**
- Domain A record must point to the server IP before starting
- Port 80 must be open and reachable from the internet
- Check `docker logs openrouter-caddy` for ACME errors

**Key temporarily disabled**
A key hit the rate limit and is cooling down for `rate_limit_cooldown` seconds (default 4 hours). Add more keys to `config.yml` or reduce the cooldown value, then `docker compose restart`.

## Manual setup (without Docker)

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp config.yml.example config.yml
# edit config.yml
python main.py
```

The server will be available at `http://localhost:8000/api/v1` (no HTTPS in manual mode).
