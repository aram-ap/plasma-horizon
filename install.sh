#!/usr/bin/env bash
# ./install.sh            build and install (or update) the wallpaper
# ./install.sh --set      also make it the wallpaper on every screen
# ./install.sh --preview  build and show it in a window, without installing
# ./install.sh --restart  install, then restart the Plasma shell to load changed code
# ./install.sh --remove   uninstall; pick another wallpaper first
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
id=dev.apra.horizon
dest=${XDG_DATA_HOME:-$HOME/.local/share}/plasma/wallpapers/$id
command=$HOME/.local/bin/horizon-config
mode=${1:-}

case $mode in
    '' | --set | --preview | --restart) ;;
    --remove)
        rm -rf -- "$dest"
        [[ $(readlink "$command") != "$here/configure.py" ]] || rm -- "$command"
        echo "Removed $dest"; exit ;;
    *) sed -n '2,6s/^# //p' "$0"; exit 1 ;;
esac

[[ -e $here/horizon.conf ]] || cp "$here/horizon.default.conf" "$here/horizon.conf"

# A compiled shader ships with the project. With Qt's shader compiler it is built again, to pick up edits.
qsb=$(command -v qsb || true)
for q in /usr/lib/qt6/bin/qsb /usr/lib64/qt6/bin/qsb; do [[ -z $qsb && -x $q ]] && qsb=$q; done
shader=package/contents/shaders/horizon.frag
build() { [[ -z $qsb ]] || "$qsb" --glsl "100 es,300 es,120,150" -O -o "$1" "$here/$shader" >/dev/null; }

if [[ $mode == --preview ]]; then
    build "$here/$shader.qsb"
    exec "$(command -v qml6 || echo /usr/lib/qt6/bin/qml)" "$here/preview.qml"
fi

[[ -d $dest ]] && update=1 || update=
rm -rf -- "$dest"
mkdir -p "$dest"
cp -r "$here/package/." "$dest/"
build "$dest/${shader#package/}.qsb"
ln -s "$here/horizon.conf" "$dest/contents/horizon.conf"
ln -s "$here/configure.py" "$dest/contents/configure.py" # the settings page runs it
echo "Installed to $dest"
echo "Settings: $here/horizon.conf"
if [[ ! -e $command || $(readlink "$command") == "$here/configure.py" ]]; then
    mkdir -p "${command%/*}"
    ln -sfn "$here/configure.py" "$command"
    echo "Live editor: horizon-config"
else
    echo "Live editor: $here/configure.py ($command already exists, so it was left alone)"
fi

if [[ $mode == --set ]]; then
    qdbus6 org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript \
        "desktops().forEach(d => { d.wallpaperPlugin = '$id'; })"
    echo "Wallpaper set."
elif [[ $mode == --restart ]]; then
    systemctl --user restart plasma-plasmashell
    echo "Plasma shell restarted."
elif [[ -n $update ]]; then
    echo "Updated. Plasma keeps the old code until its shell restarts: ./install.sh --restart"
else
    echo "Choose \"Horizon\" in Desktop and Wallpaper settings, or run ./install.sh --set"
fi
