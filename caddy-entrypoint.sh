#!/bin/sh
set -e

DOMAIN=$(yq '.ssl.domain' /app/config.yml)

if [ -z "$DOMAIN" ] || [ "$DOMAIN" = "null" ]; then
    echo "ERROR: ssl.domain не задан в config.yml"
    exit 1
fi

echo "Caddy: домен=${DOMAIN}, HTTPS на :5555"

cat > /etc/caddy/Caddyfile <<EOF
${DOMAIN}:5555 {
    reverse_proxy app:8000
}
EOF

exec caddy run --config /etc/caddy/Caddyfile --adapter caddyfile
