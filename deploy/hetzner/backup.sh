#!/bin/sh
# Dump only the jolshiri database and private files.
set -eu
mkdir -p /root/backups
sudo -u postgres pg_dump -Fc jolshiri_db > /root/backups/jolshiri_$(date +%F).dump
tar -czf /root/backups/jolshiri_files_$(date +%F).tar.gz -C / var/www/jolshiri/media root/jolshiri/private_media 2>/dev/null || true
find /root/backups -name 'jolshiri_*' -mtime +14 -delete
echo "Backup done: /root/backups"
