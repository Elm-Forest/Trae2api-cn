#!/usr/bin/env bash
# One-container deployment. Reads the existing host key, never commits it.
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KEY_FILE="${TRAE_KEY_FILE:-$HOME/.config/trae_key}"
IMAGE="${TRAE_IMAGE:-elmforest/trae-research-clean:latest}"
NAME="${TRAE_CONTAINER_NAME:-trae2api}"
VOLUME="${TRAE_DATA_VOLUME:-trae2api-data}"
PORT="${TRAE_PORT:-8000}"
[[ -s "$KEY_FILE" ]] || { echo "Missing key file: $KEY_FILE" >&2; exit 2; }
cd "$ROOT"
REVISION="$(git rev-parse HEAD)"
docker build --build-arg "RELAY_BUILD_REVISION=$REVISION" -t "$IMAGE" .
docker volume create "$VOLUME" >/dev/null
BACKUP="${NAME}-previous"
if docker inspect "$BACKUP" >/dev/null 2>&1; then
  echo "Backup container exists: $BACKUP. Resolve manually before deployment." >&2
  exit 2
fi
# Environment data is only temporarily materialized; key stays unchanged.
TEMP_ENV="$(mktemp)"
chmod 600 "$TEMP_ENV"
trap 'rm -f "$TEMP_ENV"' EXIT
sed 's/^/RELAY_API_KEYS=/' "$KEY_FILE" > "$TEMP_ENV"
had_old=0
if docker inspect "$NAME" >/dev/null 2>&1; then
  had_old=1
  docker stop "$NAME" >/dev/null
  docker rename "$NAME" "$BACKUP"
fi
run_ok=0
if docker run -d --name "$NAME" --restart unless-stopped \
  -p "127.0.0.1:${PORT}:8000" \
  --env-file "$TEMP_ENV" \
  -e TRAE_AUTH_SOURCE=web-login \
  -e TRAE_RESEARCH_CLEAN=1 \
  -e TRAE_AUTO_ROUTE=0 \
  -e TRAE_MODEL_REQUEST_PARALLEL_LIMIT=4 \
  -e STREAM_TIMEOUT=480 \
  -e UPSTREAM_MODE=ide \
  -e WEB_LOGIN_LISTENER_PORT=8766 \
  -v "$VOLUME:/app/data" \
  "$IMAGE" >/dev/null; then
  for attempt in {1..20}; do
    state="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$NAME")"
    if [[ "$state" == healthy ]]; then run_ok=1; break; fi
    if [[ "$state" == unhealthy || "$state" == exited ]]; then break; fi
    sleep 2
  done
fi
# A healthy web server may still be unable to contact models; smoke-test all 3.
if (( run_ok )) && TRAE_BASE_URL="http://127.0.0.1:${PORT}/v1" python3 "$ROOT/scripts/check_research_clean.py"; then
  echo "Verified production endpoint: http://127.0.0.1:${PORT}/v1"
  if (( had_old )); then
    if [[ "${TRAE_KEEP_PREVIOUS:-0}" == 1 ]]; then
      echo "Rollback container retained: $BACKUP"
    else
      docker rm "$BACKUP" >/dev/null
    fi
  fi
  exit 0
fi
echo 'New service failed readiness; rolling back previous container' >&2
docker rm -f "$NAME" >/dev/null 2>&1 || true
if (( had_old )); then
  docker rename "$BACKUP" "$NAME"
  docker start "$NAME" >/dev/null
fi
exit 1
