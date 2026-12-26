#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PYTHON_BIN="${PROJECT_ROOT}/.venv-mac/bin/python"
PYINSTALLER_BIN="${PROJECT_ROOT}/.venv-mac/bin/pyinstaller"
APP_NAME="HISTORYS.ID"
APP_VERSION="0.1.0"
DIST_DIR="${PROJECT_ROOT}/dist"
WORK_DIR="${PROJECT_ROOT}/build/macos/output"
DMG_STAGING="${WORK_DIR}/dmg_staging"
DMG_PATH="${DIST_DIR}/${APP_NAME}-${APP_VERSION}-macOS.dmg"

echo "==> 1. Membuat ikon macOS (.icns)..."
"${PYTHON_BIN}" "${PROJECT_ROOT}/build/macos/make_icns.py"

echo "==> 2. Membangun ${APP_NAME}.app dengan PyInstaller..."
rm -rf "${DIST_DIR}/${APP_NAME}" "${DIST_DIR}/${APP_NAME}.app" "${WORK_DIR}"
mkdir -p "${WORK_DIR}/pyi_cache"
PYINSTALLER_CONFIG_DIR="${WORK_DIR}/pyi_cache" "${PYINSTALLER_BIN}" \
  --noconfirm \
  --clean \
  --distpath "${DIST_DIR}" \
  --workpath "${WORK_DIR}" \
  "${PROJECT_ROOT}/build/macos/historys_id.spec"

echo "==> 3. Membuat installer DMG (${DMG_PATH})..."
rm -rf "${DMG_STAGING}" "${DMG_PATH}"
mkdir -p "${DMG_STAGING}"
cp -R "${DIST_DIR}/${APP_NAME}.app" "${DMG_STAGING}/"
ln -s /Applications "${DMG_STAGING}/Applications"

hdiutil create \
  -volname "${APP_NAME}" \
  -srcfolder "${DMG_STAGING}" \
  -ov \
  -format UDZO \
  "${DMG_PATH}"

rm -rf "${DMG_STAGING}"

echo "==> Selesai!"
echo "    App : ${DIST_DIR}/${APP_NAME}.app"
echo "    DMG : ${DMG_PATH}"
