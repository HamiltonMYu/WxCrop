#!/bin/sh
# WxCrop on your own computer, one step: sets everything up on the first run, starts the local page and opens it
# in the browser. macOS: double-click start-wxcrop.command. Linux: run ./start-wxcrop.sh. Windows: start-wxcrop.bat.
# Python 3.11 or newer is used if it is installed. Otherwise a private copy is fetched into the folder .uv (nothing
# outside this folder is touched). The chat needs the Codex CLI signed in with ChatGPT: this script offers to
# install it and to sign in.

cd "$(dirname "$0")" || exit 1
PATH="$PATH:$HOME/.local/bin:/usr/local/bin:/opt/homebrew/bin"
export PATH

say() { printf '%s\n' "$*"; }
stop() {
  say ""
  say "$*"
  if [ -t 0 ]; then printf 'Press Enter to close this window. '; read -r _; fi
  exit 1
}

PY=""
for candidate in python3.13 python3.12 python3.11 python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 &&
     "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
    PY="$candidate"
    break
  fi
done

# A private Python from uv, kept inside this folder. Used when no suitable Python is installed.
make_private_venv() {
  export UV_UNMANAGED_INSTALL="$PWD/.uv" UV_PYTHON_INSTALL_DIR="$PWD/.uv/python"
  if [ ! -x .uv/uv ]; then
    say "Setting up a private copy of Python inside this folder (about 50 MB, once) ..."
    command -v curl >/dev/null 2>&1 || stop "curl was not found. Install Python 3.11 or newer from https://www.python.org/downloads/ and start WxCrop again."
    curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1 ||
      stop "Python could not be set up. Check the internet connection, or install Python 3.11 or newer from https://www.python.org/downloads/ and start WxCrop again."
  fi
  rm -rf .venv
  .uv/uv venv --seed --python 3.12 .venv ||
    stop "Python could not be set up. Check the internet connection, or install Python 3.11 or newer from https://www.python.org/downloads/ and start WxCrop again."
}

if [ -x .venv/bin/python ] && ! .venv/bin/python -c 'import sys' >/dev/null 2>&1; then
  rm -rf .venv   # made by a Python that is no longer there
fi
if [ ! -x .venv/bin/python ]; then
  say "First run: creating the Python environment in .venv ..."
  if [ -n "$PY" ]; then
    "$PY" -m venv .venv >/dev/null 2>&1 || make_private_venv   # e.g. Debian without python3-venv
  else
    make_private_venv
  fi
fi

if ! cmp -s requirements-local.txt .venv/wxcrop-requirements.txt; then
  say "Installing the Python packages. This takes several minutes the first time ..."
  .venv/bin/python -m pip install --upgrade pip >/dev/null 2>&1
  .venv/bin/python -m pip install -r requirements-local.txt ||
    stop "The Python packages could not be installed. Check the internet connection and start WxCrop again."
  cp requirements-local.txt .venv/wxcrop-requirements.txt
fi

# The chat: Codex CLI, signed in with a ChatGPT account.
if ! command -v codex >/dev/null 2>&1 && [ -t 0 ]; then
  say ""
  say "The chat answers with your own ChatGPT subscription through the Codex CLI, which is not installed yet."
  printf 'Install it now? [Y/n] '
  read -r answer
  case "$answer" in
    n|N|no|No|NO) ;;
    *) curl -fsSL https://chatgpt.com/codex/install.sh | CODEX_NON_INTERACTIVE=1 sh || say "The Codex CLI could not be installed." ;;
  esac
fi
if command -v codex >/dev/null 2>&1; then
  if ! codex login status >/dev/null 2>&1; then
    say ""
    say "Sign in with your ChatGPT account in the browser window that opens ..."
    if codex login; then say "Signed in. If the page does not open or the chat stays off, close this window and start WxCrop again."
    else say "The sign-in was not completed. The chat stays off and the maps work. Start WxCrop again to retry."; fi
  fi
else
  say "Note: the Codex CLI was not found, so the chat is switched off. The maps work without it."
  say "      The Connections button on the page shows how to add it."
  say "      If you just installed it, close this window and start WxCrop again."
fi

say "Starting WxCrop. Keep this window open while you use it. Close it, or press Ctrl+C, to stop."
.venv/bin/python local_app.py --open "$@"
code=$?
if [ "$code" -ne 0 ] && [ "$code" -ne 130 ]; then
  stop "WxCrop stopped with an error (code $code). The messages above say why."
fi
