#!/usr/bin/env bash
# Build the service from this checkout and install it for the current user:
#   ~/.local/share/custody-service/<version>-<commit>[-dirty]/undertaking-custody-api-<version>.jar
#   ~/.local/bin/custody
# Run it again to install a newer build; older builds stay until you remove them.
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
cd "$here"
# Gradle finds an installed Java 25 by itself (the build's toolchain). The same Java runs the service.
LC_ALL=C.UTF-8 ./gradlew --quiet :custody-api:bootJar
jar=$(ls -t custody-api/build/libs/undertaking-custody-api-*.jar | head -1)
java=$(bash tools/custody java)
line=$("$java" -jar "$jar" --version)         # undertaking-custody-api version <v> build <sha>
version=$(echo "$line" | awk '{print $3}'); sha=$(echo "$line" | awk '{print $5}')
dirty=""; case "$sha" in *-dirty) dirty=-dirty ;; esac   # a build of uncommitted work never replaces the commit's own
dest="$HOME/.local/share/custody-service/$version-${sha:0:12}$dirty"
mkdir -p "$dest" "$HOME/.local/bin"
install -m 0644 "$jar" "$dest/"
install -m 0755 tools/custody "$HOME/.local/bin/custody"
( cd "$dest" && sha256sum "$(basename "$jar")" > SHA256SUMS )
echo "$line"
echo "installed: $dest/$(basename "$jar")"
echo "launcher:  $HOME/.local/bin/custody"
