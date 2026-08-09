#!/bin/sh
set -eu
if [ "${WEB_TLS_ENABLED:-true}" = "true" ]; then
  python /app/tls_bootstrap.py
  exec uvicorn app:app --host 0.0.0.0 --port 8090 --workers 1 --ssl-keyfile /data/tls/network-sentinel.key --ssl-certfile /data/tls/network-sentinel.crt
fi
exec uvicorn app:app --host 0.0.0.0 --port 8090 --workers 1
