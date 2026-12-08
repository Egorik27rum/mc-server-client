#!/usr/bin/env bash
set -euo pipefail

source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
app_dir="$HOME/.local/share/MinecraftServerClient"
desktop_dir="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p -- "$app_dir" "$desktop_dir"
release_dir=$(mktemp -d "$app_dir/client.XXXXXXXX")
trap 'rm -rf -- "$release_dir"' EXIT
cp -a -- "$source_dir/client/." "$release_dir/"
chmod +x -- "$release_dir/MinecraftServerClientQt"
previous=$(readlink "$app_dir/current" || true)
pending="$release_dir.link"
ln -s -- "$release_dir" "$pending"
mv -Tf -- "$pending" "$app_dir/current"
trap - EXIT
case "$previous" in
  "$app_dir"/client.????????)
    if [[ -d "$previous" && ! -L "$previous" ]]; then
      rm -rf -- "$previous"
    fi
    ;;
esac
executable="$app_dir/current/MinecraftServerClientQt"
desktop_exec=$(printf '%s' "$executable" | sed 's/[%]/%%/g; s/[\\`"$]/\\&/g')
cat > "$desktop_dir/minecraft-server-client.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Minecraft Server Client
Exec="$desktop_exec"
Icon=$app_dir/current/_internal/mc_client/assets/app.ico
Terminal=false
Categories=Game;
Actions=Setup;

[Desktop Action Setup]
Name=Configure server
Exec="$desktop_exec" --setup
DESKTOP
printf 'Installed Minecraft Server Client at %s\n' "$executable"
