#!/usr/bin/env bash
# Build the service from this checkout and install it for the current user:
#   ~/.local/share/custody-service/<version>-<commit>/undertaking-custody-api-<version>.jar
#   ~/.local/bin/custody
# Run it again to install a newer build; older builds stay until you remove them.
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
cd "$here"
java_major=$(java -XshowSettings:properties -version 2>&1 | sed -n 's/.*java.specification.version = //p')
[ "${java_major:-0}" -ge 25 ] || { echo "install-local: Java 25 or later is needed on PATH (found ${java_major:-none})" >&2; exit 1; }
LC_ALL=C.UTF-8 ./gradlew --quiet -Pcustody.javaVersion="$java_major" :custody-api:bootJar
jar=$(ls custody-api/build/libs/undertaking-custody-api-*.jar | head -1)
line=$(java -jar "$jar" --version)            # undertaking-custody-api version <v> build <sha>
version=$(echo "$line" | awk '{print $3}'); sha=$(echo "$line" | awk '{print $5}')
dest="$HOME/.local/share/custody-service/$version-${sha:0:12}"
mkdir -p "$dest" "$HOME/.local/bin"
install -m 0644 "$jar" "$dest/"
install -m 0755 tools/custody "$HOME/.local/bin/custody"
( cd "$dest" && sha256sum "$(basename "$jar")" > SHA256SUMS )
echo "$line"
echo "installed: $dest/$(basename "$jar")"
echo "launcher:  $HOME/.local/bin/custody"
