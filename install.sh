#!/bin/sh
# Installs or updates Infinite radio on Linux and macOS, with everything it needs (about 18 GB):
#   curl -LsSf https://github.com/Dirvann/infinite-radio/releases/latest/download/install.sh | sh
# RADIO_FOLDER chooses the folder (normally ~/infinite-radio), RADIO_VERSION a version such as v1.0.0 (normally the newest).
set -eu
main() {
    repo="${RADIO_REPO:-https://github.com/Dirvann/infinite-radio.git}" folder="${RADIO_FOLDER:-$HOME/infinite-radio}"
    PATH="$PATH:$HOME/.local/bin:/opt/homebrew/bin"
    missing=""
    for name in git ffmpeg curl; do command -v "$name" >/dev/null || missing="$missing $name"; done
    if [ -n "$missing" ]; then
        root=""; [ "$(id -u)" = 0 ] || root="sudo"
        echo "Installing$missing"
        if command -v brew >/dev/null; then brew install $missing
        elif command -v apt-get >/dev/null; then $root apt-get update -qq; $root apt-get install -y $missing
        elif command -v dnf >/dev/null; then $root dnf install -y $missing
        elif command -v pacman >/dev/null; then $root pacman -S --needed --noconfirm $missing
        else echo "Install$missing first, then run this again. On a Mac, get Homebrew from https://brew.sh and it does this for you." >&2; exit 1; fi
    fi
    command -v uv >/dev/null || { echo "Installing uv"; curl -LsSf https://astral.sh/uv/install.sh | sh; }
    version="${RADIO_VERSION:-$(git ls-remote --tags --refs --sort=-v:refname "$repo" 'v*' | head -n 1 | sed 's|.*/||')}"
    [ -n "$version" ] || { echo "I couldn't find a version to install. Is there an internet connection?" >&2; exit 1; }
    echo "Infinite radio $version, in $folder"
    if [ -d "$folder/.git" ]; then git -C "$folder" fetch -q --tags origin
    else git clone -q "$repo" "$folder"; fi
    git -C "$folder" -c advice.detachedHead=false checkout -q "$version"
    cd "$folder"
    ./setup ${RADIO_SETUP:-} </dev/null
    echo "The radio is in $folder"
}
main
