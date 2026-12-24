#!/bin/sh
# vps-quota-watch 一键安装：建独立 venv，装到 ~/.local/bin，不需要 sudo。
# 可用环境变量覆盖来源（例如本地路径做离线测试）：VQW_SOURCE=/path/to/vps-quota-watch
set -eu

SOURCE="${VQW_SOURCE:-git+https://github.com/Mengjiuya1/vps-quota-watch.git}"
INSTALL_DIR="${VQW_INSTALL_DIR:-$HOME/.local/share/vps-quota-watch}"
VENV_DIR="$INSTALL_DIR/venv"
BIN_DIR="${VQW_BIN_DIR:-$HOME/.local/bin}"

PYTHON=""
for candidate in python3 python; do
  if command -v "$candidate" >/dev/null 2>&1; then
    PYTHON="$candidate"
    break
  fi
done
if [ -z "$PYTHON" ]; then
  echo "错误：没找到 python3。请先安装 Python 3.10 或更高版本（Debian/Ubuntu: sudo apt install python3 python3-venv）。" >&2
  exit 1
fi

if ! "$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "错误：需要 Python >= 3.10，当前是 $("$PYTHON" --version 2>&1)。请升级 Python 后重试。" >&2
  exit 1
fi

if ! "$PYTHON" -c 'import venv, ensurepip' >/dev/null 2>&1; then
  echo "错误：当前 Python 缺少 venv/ensurepip。Debian/Ubuntu 请先执行：sudo apt install python3-venv" >&2
  exit 1
fi

mkdir -p "$INSTALL_DIR" "$BIN_DIR"
if [ ! -x "$VENV_DIR/bin/python" ]; then
  "$PYTHON" -m venv "$VENV_DIR"
fi

"$VENV_DIR/bin/python" -m pip install --upgrade pip >/dev/null
"$VENV_DIR/bin/python" -m pip install --upgrade "$SOURCE"

ln -sf "$VENV_DIR/bin/vps-quota-watch" "$BIN_DIR/vps-quota-watch"

echo "安装完成：$BIN_DIR/vps-quota-watch"
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) echo "提示：$BIN_DIR 不在 PATH 里，请把 export PATH=\"$BIN_DIR:\$PATH\" 加到 ~/.bashrc 后重新登录，或直接用上面的完整路径。" ;;
esac
echo "确认安装（依次执行，应能看到流量与系统状态）："
echo "  vps-quota-watch init --name my-vps --quota-gb 1000 --reset-day 1 --billing-mode total"
echo "  vps-quota-watch collect"
echo "  vps-quota-watch status"
