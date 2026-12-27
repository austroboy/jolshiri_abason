#!/bin/sh
# Creates only the jolshiri role and database. Safe to run again.
set -eu
cd "$(dirname "$0")/../.."
val() { grep -E "^$1=" .env | head -1 | cut -d= -f2-; }
DB_NAME="$(val DB_NAME)"; DB_USER="$(val DB_USER)"; DB_PASSWORD="$(val DB_PASSWORD)"
cd /tmp
sudo -u postgres psql -v ON_ERROR_STOP=1 -q <<SQL
DO \$\$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '${DB_USER}') THEN
    ALTER ROLE ${DB_USER} WITH LOGIN NOSUPERUSER NOCREATEROLE NOCREATEDB PASSWORD '${DB_PASSWORD}';
  ELSE
    CREATE ROLE ${DB_USER} LOGIN NOSUPERUSER NOCREATEROLE NOCREATEDB PASSWORD '${DB_PASSWORD}';
  END IF;
END \$\$;
SQL
sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='${DB_NAME}'" | grep -q 1 \
  || sudo -u postgres createdb -O "${DB_USER}" "${DB_NAME}"
sudo -u postgres psql -q -c "REVOKE CONNECT ON DATABASE ${DB_NAME} FROM PUBLIC;" \
  -c "GRANT CONNECT ON DATABASE ${DB_NAME} TO ${DB_USER};"
echo "DB OK: ${DB_NAME}"
