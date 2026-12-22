#!/usr/bin/env bash
# usage: run_released_journey.sh <service-cmd...>
#   Runs the governed Core journey against a Charter service started with the given command
#   (the released native binary, `java -jar <released jar>`, or a local build for a dry run).
# Env: CORE_WHEEL (the spec-kitty-cli wheel to install with [charter] from the published index).
set -uo pipefail
S="${SCRATCH:?set SCRATCH to a work directory holding live/charter/packs and released/journey.py}"
R=$S/released/run-$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p "$R"
PORT=18081
ROOT=$R/charter-root
mkdir -p "$ROOT/packs"
PACKS_DIR="${PACKS_DIR:-$S/live/charter/packs}"   # extracted open-packs release tarballs (built-in + its 6 deps), sha256-verified
cp -r "$PACKS_DIR/." "$ROOT/packs/"
echo "== packs: $PACKS_DIR" | tee -a "$R/journey.log"
export STANDALONE_DEFINITION="${STANDALONE_DEFINITION:-}"   # a Mission Type directory the ungoverned project supplies (Core >= #8393)
[ -n "$STANDALONE_DEFINITION" ] && echo "== standalone definition: $STANDALONE_DEFINITION" | tee -a "$R/journey.log"
head -c 32 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' > "$R/token"
TOKEN=$(cat "$R/token")
API=http://127.0.0.1:$PORT/api/v1
AUTH="Authorization: Bearer $TOKEN"
INDEX=https://open-kitty.github.io/spec-kitty/simple/

log() { echo "== $*" | tee -a "$R/journey.log"; }

log "service: $*"
(cd "$R" && CHARTER_TOKEN="$TOKEN" nohup "$@" --server.port=$PORT --configRootLocation="$ROOT" > "$R/service.log" 2>&1 &)
for _ in $(seq 1 60); do curl -fsS -H "$AUTH" "$API/info" >/dev/null 2>&1 && break; sleep 1; done
log "service info: $(curl -sS -H "$AUTH" "$API/info")"

log "establish activation sg3-rel over built-in, then preset minimal"
curl -sS -D "$R/act.h" -o "$R/act.json" -X PUT -H "$AUTH" -H 'Content-Type: application/json' -H 'If-None-Match: *' \
  -d '{"schemaVersion": 2, "packs": [{"packId": "built-in"}]}' "$API/activations/sg3-rel"
REV=$(grep -i '^etag:' "$R/act.h" | sed 's/^[^:]*: *//' | tr -d '\r')
log "activation: $(head -1 "$R/act.h" | tr -d '\r') etag $REV"
curl -sS -D "$R/preset.h" -o "$R/preset.json" -X PUT -H "$AUTH" -H 'Content-Type: application/json' -H "If-Match: $REV" \
  -d '{}' "$API/activations/sg3-rel/presets/minimal"
log "preset: $(head -1 "$R/preset.h" | tr -d '\r') $(head -c 300 "$R/preset.json")"

log "install Core wheel with [charter] from the published index (pip --extra-index-url)"
python3.11 -m venv "$R/venv" && "$R/venv/bin/pip" install -q --pre --extra-index-url $INDEX "$CORE_WHEEL[charter]" > "$R/pip.log" 2>&1
log "installed: $("$R/venv/bin/python" -c 'import openkitty_charter_client as c, importlib.metadata as m; print("client", c.__version__, "cli", m.version("spec-kitty-cli"), "events", m.version("spec-kitty-events"))')"

log "governed journey"
"$R/venv/bin/python" -I "$S/released/journey.py" "$R" sg3-rel "$R/token" "http://127.0.0.1:$PORT" 2>&1 | tee -a "$R/journey.log"

log "stop service"
pkill -f -- "--server.port=$PORT"
sleep 2
"$R/venv/bin/python" -I "$S/released/journey.py" "$R" sg3-rel "$R/token" "http://127.0.0.1:$PORT" stopped 2>&1 | tee -a "$R/journey.log"
echo "run dir: $R"
