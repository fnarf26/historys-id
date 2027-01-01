#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-${PROJECT_ROOT}/.venv/bin/python}"
APP_NAME="HISTORYS.ID"
ARCH="$(uname -m)"
DIST_DIR="${PROJECT_ROOT}/dist"
WORK_DIR="${PROJECT_ROOT}/build/linux/output"
SPEC_FILE="${PROJECT_ROOT}/build/linux/historys_id.spec"

if [[ ! -x "${PYTHON_BIN}" ]]; then
  echo "Error: Python interpreter tidak ditemukan atau tidak executable: ${PYTHON_BIN}" >&2
  exit 1
fi

if ! "${PYTHON_BIN}" -m PyInstaller --version >/dev/null 2>&1; then
  echo "Error: PyInstaller belum terpasang di ${PYTHON_BIN}" >&2
  exit 1
fi

if [[ -z "${APP_VERSION:-}" ]]; then
  APP_VERSION="$("${PYTHON_BIN}" - "${PROJECT_ROOT}/wedpick/config/constants.py" <<'PY'
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text(encoding="utf-8")
match = re.search(r'^APP_VERSION\s*=\s*"([^"]+)"', text, re.MULTILINE)
print(match.group(1) if match else "0.2.2")
PY
)"
fi

BIN_PATH="${DIST_DIR}/${APP_NAME}"
ARCHIVE_PATH="${DIST_DIR}/${APP_NAME}-${APP_VERSION}-linux-${ARCH}.tar.gz"

echo "==> 1. Membersihkan output build Linux sebelumnya (tanpa menyentuh HISTORYS.ID.exe)..."
rm -rf "${WORK_DIR}"
rm -f "${BIN_PATH}"
shopt -s nullglob
for old_archive in "${DIST_DIR}/${APP_NAME}-"*"-linux-"*".tar.gz"; do
  rm -f "${old_archive}"
done
shopt -u nullglob

echo "==> 2. Membangun ${APP_NAME} (one-file Linux) dengan PyInstaller..."
mkdir -p "${DIST_DIR}" "${WORK_DIR}/pyi_cache"
PYINSTALLER_CONFIG_DIR="${WORK_DIR}/pyi_cache" "${PYTHON_BIN}" -m PyInstaller \
  --noconfirm \
  --clean \
  --distpath "${DIST_DIR}" \
  --workpath "${WORK_DIR}" \
  "${SPEC_FILE}"

chmod +x "${BIN_PATH}"

echo "==> 3. Membuat arsip portable Linux (${ARCHIVE_PATH})..."
tar --owner=0 --group=0 --mode='0755' -C "${DIST_DIR}" -czf "${ARCHIVE_PATH}" "${APP_NAME}"

echo ""
echo "==> Build Linux selesai!"
ls -lh "${BIN_PATH}" "${ARCHIVE_PATH}"
sha256sum "${BIN_PATH}" "${ARCHIVE_PATH}"
