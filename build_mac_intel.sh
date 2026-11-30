#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

PY="${PY:-python3}"

echo "=== Installing dependencies ==="
"$PY" -m pip install --upgrade pyinstaller python-docx pypdf reportlab pillow openpyxl xlrd

echo "=== Building Converter.app (macOS Intel x86_64) ==="
"$PY" -m PyInstaller \
  --windowed \
  --clean \
  --target-architecture x86_64 \
  --name Converter \
  --osx-bundle-identifier com.converter.app \
  app.py

echo ""
echo "Done: dist/Converter.app (x86_64)"
