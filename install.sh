#!/usr/bin/env bash
# Installs everything savedddd needs on Mac and Linux. Safe to run again.
# Usage: bash install.sh [--yes] [--no-models]
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
export PATH="$HOME/.local/bin:$PATH"

yes='' models=1
for arg in "$@"; do
  case $arg in
    --yes) yes=1 ;;
    --no-models) models='' ;;
    *) echo "Usage: bash install.sh [--yes] [--no-models]"; exit 2 ;;
  esac
done

have() { command -v "$1" >/dev/null 2>&1; }
stop() { echo "$1" >&2; exit 1; }
agree() {
  [ -n "$yes" ] && return
  [ -t 0 ] || stop "$1 Run bash install.sh in a terminal to answer, or bash install.sh --yes to agree to everything."
  read -rp "$1 [Y/n] " answer
  [[ ! $answer =~ ^[Nn] ]]
}
download() { if have curl; then curl -fsSL "$1"; elif have wget; then wget -qO- "$1"; else stop "Install curl, then run this again."; fi; }

# Lets the AI count and filter with Python, safely. Everything else works without it.
bubblewrap() {
  local install
  if have pacman; then install=(pacman -S --needed --noconfirm bubblewrap)
  elif have apt-get; then install=(sh -c "apt-get update -q && apt-get install -yq bubblewrap")
  elif have dnf; then install=(dnf install -y bubblewrap)
  elif have zypper; then install=(zypper --non-interactive install bubblewrap)
  else return 1
  fi
  if [ "$(id -u)" -ne 0 ]; then
    have sudo || return 1
    [ -t 0 ] || sudo -n true 2>/dev/null || return 1
    install=(sudo "${install[@]}")
  fi
  "${install[@]}"
}

case $(uname -s) in
  Darwin)
    [ "$(sysctl -n hw.optional.arm64 2>/dev/null || true)" = 1 ] || stop "This needs a Mac with Apple silicon. The models have no version for Intel Macs."
    [ "$(sw_vers -productVersion | cut -d. -f1)" -ge 15 ] || stop "This needs macOS 15 or newer."
    case $PWD/ in "$HOME"/Documents/*|"$HOME"/Desktop/*|"$HOME"/Downloads/*)
      stop "macOS stops background jobs from reading this folder. Move the project to $HOME/${PWD##*/}, then run this again." ;;
    esac ;;
  Linux)
    case $(uname -m) in x86_64|aarch64) ;; *) stop "This needs a 64-bit Intel, AMD or ARM computer." ;; esac ;;
  *) stop "On Windows, run: powershell -ExecutionPolicy Bypass -File install.ps1" ;;
esac

echo "1. uv"
if ! have uv; then
  agree "Install uv, which manages Python, from astral.sh?" || stop "Stopped. uv is needed."
  download https://astral.sh/uv/install.sh | sh
fi

echo "2. Claude Code"
if ! have claude; then
  agree "Install Claude Code from claude.ai? The daily update needs it, even if you use Claude Desktop." || stop "Stopped. Claude Code is needed."
  download https://claude.ai/install.sh | bash
fi

echo "3. Python packages (about 2 GB)"
uv sync --locked --managed-python

if [ -n "$models" ]; then
  echo "4. Models (about 7 GB)"
  uv run savedddd models
fi

if [ "$(uname -s)" = Linux ] && ! have bwrap; then
  echo "Optional: bubblewrap"
  if agree "Install bubblewrap? It lets your AI count and filter your posts with Python, in a sandbox."; then
    bubblewrap || echo "Skipped bubblewrap. To add it later, install it with your package manager."
  fi
fi

[ -d /Applications/Firefox.app ] || have firefox || echo "Firefox was not found. Get it from https://www.mozilla.org/firefox"
echo
echo "Installed. Next: follow SETUP.md from step 5, or ask your AI tool to."
