#!/bin/bash
# activate.sh <config root>: place the pack and put everything it holds in force in activation "gallery".
# Needs CHARTER_API (http://127.0.0.1:<port>/api/v1) and CHARTER_TOKEN_FILE.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
api() { curl -sS -H "Authorization: Bearer $(cat "$CHARTER_TOKEN_FILE")" -H 'Content-Type: application/json' "$@"; }
rev() { api "$CHARTER_API/activations/gallery" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("revision",""))'; }
rm -rf "$1/packs/kiln-and-gallery"; mkdir -p "$1/packs"; cp -r "$here/packs/kiln-and-gallery" "$1/packs/"
[ -n "$(rev)" ] || api -X PUT "$CHARTER_API/activations/gallery" -H 'If-None-Match: *' -d '{"schemaVersion": 2, "packs": [{"packId": "kiln-and-gallery"}]}' > /dev/null
for item in tactic/look-twice $(ls "$here/packs/kiln-and-gallery/missions" | sed 's,^,mission_type/,'); do
  api -X PUT "$CHARTER_API/activations/gallery/selections/$item" -H "If-Match: \"$(rev)\"" -d '{}' | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("applied", d))'
done
