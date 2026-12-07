#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "$0")" && pwd)
server=$(cd -- "${1:?Pass the Minecraft server directory}" && pwd)
version=${2:?Pass the installed NeoForge version (21.1.x)}
neo="$server/libraries/net/neoforged/neoforge/$version/neoforge-$version"
out=$(mktemp -d)
trap 'rm -rf -- "$out"' EXIT
[[ -f $neo-server.jar && -f $neo-universal.jar ]]
classpath="$neo-server.jar:$neo-universal.jar"
while IFS= read -r -d '' library; do
    classpath="$classpath:$library"
done < <(find "$server/libraries" -name '*.jar' -print0)
javac -proc:none --release 21 -cp "$classpath" -d "$out" "$root/ConsoleCompletion.java"
jar --create --file "$root/mcclient-completion.jar" -C "$out" . -C "$root" META-INF
