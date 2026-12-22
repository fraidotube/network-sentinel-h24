#!/bin/sh
set -eu

DATA_ROOT="${SENTINEL_HOST_ROOT:-/share/Container}"
CONFIG_ROOT="${CONFIG_ROOT:-${SENTINEL_CONFIG_ROOT:-$DATA_ROOT/network-sentinel-config}}"
BACKUP_ROOT="${BACKUP_ROOT:-${SENTINEL_BACKUP_ROOT:-$DATA_ROOT/network-sentinel-backups}}"
ENV_FILE="${SENTINEL_ENV_FILE:-$CONFIG_ROOT/config/sentinel.env}"
COMPOSE_FILE="${SENTINEL_COMPOSE_FILE:-$CONFIG_ROOT/docker-compose.env.yml}"
MANUAL_INFLUX_DIR="${MANUAL_INFLUX_DIR:-$CONFIG_ROOT/manual-influx-export}"

fail() { echo "ERRORE: $*" >&2; exit 1; }
ok() { echo "OK: $*"; }

[ "$(id -u)" -eq 0 ] || fail "eseguire con sudo"
command -v docker >/dev/null 2>&1 || fail "docker non trovato"
docker compose version >/dev/null 2>&1 || fail "Docker Compose v2 non disponibile"
command -v tar >/dev/null 2>&1 || fail "tar non trovato"
command -v sha256sum >/dev/null 2>&1 || fail "sha256sum non trovato"

[ -f "$ENV_FILE" ] || fail "manca $ENV_FILE"
[ -f "$COMPOSE_FILE" ] || fail "manca $COMPOSE_FILE"
[ -r "$ENV_FILE" ] || fail "ENV non leggibile"

docker compose -p sentinel-metrics --env-file "$ENV_FILE" -f "$COMPOSE_FILE" config >/dev/null
ok "Compose e file ENV validi"

required_containers="sentinel-influxdb sentinel-grafana sentinel-uptime-kuma sentinel-telegraf sentinel-fritz-influx sentinel-telegram-bot sentinel-heartbeat sentinel-reachability sentinel-api sentinel-event-monitor sentinel-kuma-bridge"
for c in $required_containers; do
  docker inspect "$c" >/dev/null 2>&1 || fail "container assente: $c"
done
ok "tutti i container previsti sono presenti"

[ -d "$DATA_ROOT/sentinel-fritz-influx/data" ] || fail "directory dati condivisi assente"
[ -d "$DATA_ROOT/uptime-kuma" ] || fail "directory Uptime Kuma assente"
[ -f "$DATA_ROOT/sentinel-telegraf/telegraf.conf" ] || fail "telegraf.conf assente"
[ -f "$DATA_ROOT/sentinel-fritz-influx/firebase-service-account.json" ] || fail "service account Firebase assente"
[ -d "$DATA_ROOT/sentinel-metrics/influxdb-data" ] || fail "directory persistente InfluxDB assente"
[ -d "$DATA_ROOT/sentinel-metrics/influxdb-config" ] || fail "directory configurazione InfluxDB assente"
ok "percorsi applicativi essenziali presenti"

GRAFANA_VOLUME=$(docker inspect sentinel-grafana --format '{{range .Mounts}}{{if eq .Destination "/var/lib/grafana"}}{{.Name}}{{end}}{{end}}')
[ -n "$GRAFANA_VOLUME" ] || fail "volume Grafana non rilevato"
docker volume inspect "$GRAFANA_VOLUME" >/dev/null 2>&1 || fail "volume Grafana non accessibile: $GRAFANA_VOLUME"
ok "volume Grafana rilevato: $GRAFANA_VOLUME"

mkdir -p "$BACKUP_ROOT"
FREE_KB=$(df -kP "$BACKUP_ROOT" | awk 'NR>1 {print $(NF-2); exit}')
[ -n "$FREE_KB" ] || fail "spazio libero non rilevabile"
echo "Spazio libero destinazione: $((FREE_KB / 1024)) MiB"

MODE_ENV=$(stat -c '%a' "$ENV_FILE" 2>/dev/null || true)
[ "$MODE_ENV" = "600" ] || echo "AVVISO: permessi sentinel.env rilevati: ${MODE_ENV:-non disponibili}; consigliato 600"

if [ -d "$MANUAL_INFLUX_DIR" ] && find "$MANUAL_INFLUX_DIR" -type f -maxdepth 1 2>/dev/null | grep -q .; then
  ok "esportazione manuale InfluxDB presente e verrà inclusa"
else
  echo "AVVISO: nessuna esportazione manuale InfluxDB trovata in $MANUAL_INFLUX_DIR"
  echo "        Il backup sarà valido per configurazioni, app, Kuma, Grafana e dati Sentinel, ma non conterrà un export logico InfluxDB."
fi

echo "PRECHECK COMPLETATO. Nessun container è stato modificato."
