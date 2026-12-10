#!/usr/bin/env bash
# Build a zip that users can unpack in the Home Assistant config folder.
set -euo pipefail

cd "$(dirname "$0")/.."

rm -rf dist
mkdir -p dist

find custom_components -name "__pycache__" -type d -prune -exec rm -rf {} +
zip -qr dist/hikvision_live.zip custom_components/hikvision_live -x "*/__pycache__/*"

echo "Built dist/hikvision_live.zip"
echo "Unpack it in the Home Assistant config folder, then restart Home Assistant."
