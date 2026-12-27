#!/bin/sh
# Usage: sh deploy/hetzner/make_env.sh <domain> <free-redis-db-number>
# Writes /root/jolshiri/.env with secrets generated here on the server. Never overwrites an existing .env.
set -eu
cd "$(dirname "$0")/../.."
DOMAIN="${1:?give the domain, e.g. jolshiri.example.com}"
RDB="${2:?give a free Redis DB number (5 or higher)}"
[ "$RDB" -ge 5 ] || { echo "Redis DB must be 5 or higher"; exit 1; }
[ "$(redis-cli -n "$RDB" DBSIZE)" = "0" ] || { echo "Redis db$RDB is not empty: pick another number"; exit 1; }
[ ! -e .env ] || { echo ".env already exists: not touching it"; exit 1; }
SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(50))')"
DBPASS="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
sed -e "s|__SECRET__|$SECRET|" -e "s|__DBPASS__|$DBPASS|" -e "s|__REDISDB__|$RDB|" -e "s|DOMAIN|$DOMAIN|g" \
    deploy/hetzner/env.template > .env
chmod 600 .env
echo ".env written for $DOMAIN (Redis db$RDB). Secrets stay on this server."
