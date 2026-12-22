#!/bin/sh
set -eu

DATA_ROOT="${SENTINEL_HOST_ROOT:-/share/Container}"
CONFIG_ROOT="${CONFIG_ROOT:-${SENTINEL_CONFIG_ROOT:-$DATA_ROOT/network-sentinel-config}}"
BACKUP_ROOT="${BACKUP_ROOT:-${SENTINEL_BACKUP_ROOT:-$DATA_ROOT/network-sentinel-backups}}"
ENV_FILE="${SENTINEL_ENV_FILE:-$CONFIG_ROOT/config/sentinel.env}"
COMPOSE_FILE="${SENTINEL_COMPOSE_FILE:-$CONFIG_ROOT/docker-compose.env.yml}"
MANUAL_INFLUX_DIR="${MANUAL_INFLUX_DIR:-$CONFIG_ROOT/manual-influx-export}"
TIMESTAMP=$(date '+%Y%m%d-%H%M%S')
WORK="$BACKUP_ROOT/.work-$TIMESTAMP"
FINAL="$BACKUP_ROOT/network-sentinel-$TIMESTAMP.tar.gz"
LOG="$BACKUP_ROOT/network-sentinel-$TIMESTAMP.log"
STARTED_BY_SCRIPT=""

usage() {
  echo "Uso: sudo $0 --execute"
  echo "Senza --execute non viene eseguito alcun backup."
}

[ "${1:-}" = "--execute" ] || { usage; exit 2; }
[ "$(id -u)" -eq 0 ] || { echo "ERRORE: eseguire con sudo" >&2; exit 1; }

log() {
  echo "$(date '+%Y-%m-%d %H:%M:%S') $*" | tee -a "$LOG"
}

chmod_safe() {
  chmod "$@" 2>/dev/null || true
}

was_running() {
  [ "$(docker inspect -f '{{.State.Running}}' "$1" 2>/dev/null || echo false)" = "true" ]
}

stop_if_running() {
  c="$1"
  if was_running "$c"; then
    log "Arresto temporaneo: $c"
    docker stop -t 30 "$c" >/dev/null
    STARTED_BY_SCRIPT="$STARTED_BY_SCRIPT $c"
  fi
}

start_if_stopped_by_script() {
  c="$1"
  case " $STARTED_BY_SCRIPT " in
    *" $c "*)
      if ! was_running "$c"; then
        log "Riavvio: $c"
        docker start "$c" >/dev/null
      fi
      ;;
  esac
}

recover() {
  for c in sentinel-uptime-kuma sentinel-grafana sentinel-fritz-influx sentinel-reachability sentinel-api sentinel-kuma-bridge sentinel-telegram-bot sentinel-event-monitor; do
    start_if_stopped_by_script "$c" || true
  done
}

trap 'rc=$?; recover; [ -d "$WORK" ] && rm -rf "$WORK"; exit $rc' INT TERM HUP EXIT

mkdir -p "$BACKUP_ROOT" "$WORK/config" "$WORK/data" "$WORK/metadata" "$WORK/influxdb-manual"
chmod_safe 700 "$BACKUP_ROOT" "$WORK"
: > "$LOG"
chmod_safe 600 "$LOG"

log "Avvio backup Network Sentinel v2.1"
"$(dirname "$0")/backup-preflight.sh" >>"$LOG" 2>&1

cp -a "$CONFIG_ROOT/config" "$WORK/config/network-sentinel-config"
cp -a "$COMPOSE_FILE" "$WORK/config/docker-compose.env.yml"
cp -a "$DATA_ROOT/sentinel-telegraf/telegraf.conf" "$WORK/config/telegraf.conf"
cp -a "$DATA_ROOT/sentinel-fritz-influx/firebase-service-account.json" "$WORK/config/firebase-service-account.json"
chmod_safe -R go-rwx "$WORK/config"

docker ps -a --no-trunc > "$WORK/metadata/docker-ps.txt"
docker images --digests --no-trunc > "$WORK/metadata/docker-images.txt"
docker version > "$WORK/metadata/docker-version.txt"
docker compose version > "$WORK/metadata/docker-compose-version.txt"
docker compose -p sentinel-metrics --env-file "$ENV_FILE" -f "$COMPOSE_FILE" config > "$WORK/config/compose-rendered-with-secrets.yml"
chmod_safe 600 "$WORK/config/compose-rendered-with-secrets.yml"

docker inspect sentinel-influxdb > "$WORK/metadata/influxdb-container-inspect.json"
printf '%s\n' \
  'Il backup logico InfluxDB non viene eseguito automaticamente.' \
  'Motivo: influx backup richiede un Operator token non disponibile nella configurazione applicativa.' \
  'Una eventuale esportazione manuale collocata nella directory configurata viene inclusa senza modificarla.' \
  > "$WORK/influxdb-manual/README.txt"

if [ -d "$MANUAL_INFLUX_DIR" ] && find "$MANUAL_INFLUX_DIR" -maxdepth 1 -type f 2>/dev/null | grep -q .; then
  log "Inclusione esportazione manuale InfluxDB"
  cp -a "$MANUAL_INFLUX_DIR"/. "$WORK/influxdb-manual/"
else
  log "InfluxDB: export logico manuale non presente; registrato come non incluso"
fi

for c in sentinel-event-monitor sentinel-telegram-bot sentinel-api sentinel-kuma-bridge sentinel-reachability sentinel-fritz-influx; do
  stop_if_running "$c"
done

log "Copia consistente dati applicativi condivisi"
tar -C "$DATA_ROOT/sentinel-fritz-influx" -czf "$WORK/data/sentinel-shared-data.tar.gz" data

for c in sentinel-fritz-influx sentinel-reachability sentinel-api sentinel-kuma-bridge sentinel-telegram-bot sentinel-event-monitor; do
  start_if_stopped_by_script "$c"
done

stop_if_running sentinel-kuma-bridge
stop_if_running sentinel-uptime-kuma
log "Copia consistente Uptime Kuma"
tar -C "$DATA_ROOT" -czf "$WORK/data/uptime-kuma.tar.gz" uptime-kuma
start_if_stopped_by_script sentinel-uptime-kuma
start_if_stopped_by_script sentinel-kuma-bridge

GRAFANA_VOLUME=$(docker inspect sentinel-grafana --format '{{range .Mounts}}{{if eq .Destination "/var/lib/grafana"}}{{.Name}}{{end}}{{end}}')
[ -n "$GRAFANA_VOLUME" ] || { log "ERRORE: volume Grafana non rilevato"; exit 1; }

stop_if_running sentinel-grafana
log "Copia consistente volume Grafana: $GRAFANA_VOLUME"
docker run --rm -v "$GRAFANA_VOLUME":/source:ro -v "$WORK/data":/backup alpine:3.22 \
  sh -c 'cd /source && tar -czf /backup/grafana-data.tar.gz .'
start_if_stopped_by_script sentinel-grafana

log "Copia configurazione persistente InfluxDB"
tar -C "$DATA_ROOT/sentinel-metrics" -czf "$WORK/data/influxdb-config.tar.gz" influxdb-config

(
  cd "$WORK"
  find . -type f ! -name SHA256SUMS -exec sha256sum {} \; | sort > SHA256SUMS
)

cat > "$WORK/metadata/README-RIPRISTINO.txt" <<EOT
Backup Network Sentinel creato: $TIMESTAMP
Contiene segreti reali. Conservare con permessi stretti e non pubblicare.
Il ripristino non è automatico.
InfluxDB: questo archivio include la configurazione persistente e l'eventuale export manuale presente, ma NON dichiara un backup completo del database se l'export manuale non è stato fornito.
EOT

log "Creazione archivio finale"
tar -C "$WORK" -czf "$FINAL" .
chmod_safe 600 "$FINAL"
sha256sum "$FINAL" > "$FINAL.sha256"
chmod_safe 600 "$FINAL.sha256"
tar -tzf "$FINAL" >/dev/null

log "Backup completato: $FINAL"
log "Checksum: $FINAL.sha256"

rm -rf "$WORK"
trap - INT TERM HUP EXIT
recover
exit 0
