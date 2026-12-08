#!/usr/bin/env bash
set -euo pipefail

app_id=io.github.Egorik27rum.MinecraftServerClient
runtime_repo=https://dl.flathub.org/repo/flathub.flatpakrepo
mkdir -p AppDir/usr flatpak-app/files/bin flatpak-app/export/share/applications \
  flatpak-app/export/share/icons/hicolor/128x128/apps

cat > "$app_id.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Minecraft Server Client
Exec=MinecraftServerClientQt
Icon=$app_id
Categories=Game;
Terminal=false
DESKTOP
cp "$app_id.desktop" AppDir/
cp "$app_id.png" AppDir/
cp -a package/client AppDir/usr/client
cat > AppDir/AppRun <<'APP'
#!/bin/sh
exec "$(dirname "$0")/usr/client/MinecraftServerClientQt" "$@"
APP
chmod +x AppDir/AppRun
curl -fsSL --retry 3 https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage -o appimagetool
chmod +x appimagetool
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 ./appimagetool AppDir MinecraftServerClient-x86_64.AppImage

cp -a package/client flatpak-app/files/client
ln -s ../client/MinecraftServerClientQt flatpak-app/files/bin/MinecraftServerClientQt
cp "$app_id.desktop" flatpak-app/export/share/applications/
cp "$app_id.png" flatpak-app/export/share/icons/hicolor/128x128/apps/
cat > flatpak-app/metadata <<METADATA
[Application]
name=$app_id
runtime=org.freedesktop.Platform/x86_64/25.08
sdk=org.freedesktop.Sdk/x86_64/25.08
command=MinecraftServerClientQt

[Context]
shared=network;ipc;
sockets=x11;ssh-auth;
devices=dri;
filesystems=host;

[Session Bus Policy]
org.freedesktop.Flatpak=talk
METADATA
flatpak build-export flatpak-repo flatpak-app stable
flatpak build-bundle --runtime-repo="$runtime_repo" flatpak-repo MinecraftServerClient-x86_64.flatpak "$app_id" stable
