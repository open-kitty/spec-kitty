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
# Packs: REGISTERED through the service (PUT /packs/{packId} with each Open Packs release archive, then poll
# /pack-registrations/{id}), Charter's documented registration journey (compose-packs.md "Register a pack"),
# starting from an EMPTY configuration root. Nothing is placed on disk. PACK_ARCHIVES holds the sha256-verified
# release tarballs <pack>-<version>.tar.gz; PACK_ORDER lists them dependencies first.
PACK_ARCHIVES="${PACK_ARCHIVES:?set PACK_ARCHIVES to the directory of Open Packs release archives}"
PACK_VERSION="${PACK_VERSION:?set PACK_VERSION, e.g. v0.3.0}"
PACK_ORDER="${PACK_ORDER:-foundation writing testing refactoring architecture planning-analysis built-in}"
ROOT_PACK="${ROOT_PACK:-built-in}"   # the pack the activation is established over (Open Packs v0.4.0 renamed built-in to general-purpose)
echo "== packs: registered from $PACK_ARCHIVES ($PACK_VERSION): $PACK_ORDER" | tee -a "$R/journey.log"
export STANDALONE_DEFINITION="${STANDALONE_DEFINITION:-}"   # a Mission Type directory the ungoverned project supplies (Core >= #8393)
[ -n "$STANDALONE_DEFINITION" ] && echo "== standalone definition: $STANDALONE_DEFINITION" | tee -a "$R/journey.log"
head -c 32 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' > "$R/token"
TOKEN=$(cat "$R/token")
API=http://127.0.0.1:$PORT/api/v1
AUTH="Authorization: Bearer $TOKEN"
INDEX=https://open-kitty.github.io/spec-kitty/simple/

log() { echo "== $*" | tee -a "$R/journey.log"; }

log "service: $*"
(cd "$R" && CHARTER_TOKEN="$TOKEN" nohup "$@" --server.port=$PORT --configRootLocation="$ROOT" --charter.registration.enabled=true > "$R/service.log" 2>&1 &)
for _ in $(seq 1 90); do curl -fsS -H "$AUTH" "$API/info" >/dev/null 2>&1 && break; sleep 1; done
log "service info: $(curl -sS -H "$AUTH" "$API/info")"
log "offering before registration: $(curl -sS -H "$AUTH" "$API/offering" | python3 -c 'import json,sys; print([p["packId"] for p in json.load(sys.stdin)["packs"]])')"

for p in $PACK_ORDER; do
  a="$PACK_ARCHIVES/$p-$PACK_VERSION.tar.gz"
  (cd "$PACK_ARCHIVES" && sha256sum -c "$p-$PACK_VERSION.tar.gz.sha256" >/dev/null) || { log "REGISTER $p: archive checksum FAILED"; continue; }
  curl -sS -D "$R/reg-$p.h" -o "$R/reg-$p.json" -X PUT -H "$AUTH" -H 'Content-Type: application/gzip' -H 'If-None-Match: *' \
    --data-binary @"$a" "$API/packs/$p"
  loc=$(grep -i '^location:' "$R/reg-$p.h" | sed 's/^[^:]*: *//' | tr -d '\r')
  state=""; for _ in $(seq 1 120); do
    curl -sS -H "$AUTH" "http://127.0.0.1:$PORT$loc" -o "$R/reg-$p.status.json"
    state=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("state",""))' "$R/reg-$p.status.json")
    [ "$state" = succeeded ] || [ "$state" = refused ] && break; sleep 1; done
  log "REGISTER $p: $(head -1 "$R/reg-$p.h" | tr -d '\r') -> $state $(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); r=d.get("result") or {}; print({"outcome": r.get("outcome"), "registrationState": r.get("registrationState"), "problem": (d.get("problem") or {}).get("code")})' "$R/reg-$p.status.json")"
  log "  pack $p: $(curl -sS -H "$AUTH" "$API/packs/$p" | python3 -c 'import json,sys; d=json.load(sys.stdin); print({k: d.get(k) for k in ("packId","version","registrationState","registeredRevision")})')"
done
log "offering after registration: $(curl -sS -H "$AUTH" "$API/offering" | python3 -c 'import json,sys; print([(p["packId"], p.get("registrationState")) for p in json.load(sys.stdin)["packs"]])')"

log "establish activation sg3-rel over $ROOT_PACK, then preset minimal"
curl -sS -D "$R/act.h" -o "$R/act.json" -X PUT -H "$AUTH" -H 'Content-Type: application/json' -H 'If-None-Match: *' \
  -d "{\"schemaVersion\": 2, \"packs\": [{\"packId\": \"$ROOT_PACK\"}]}" "$API/activations/sg3-rel"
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
