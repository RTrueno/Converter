name: Build macOS Intel

on:
  workflow_dispatch:

jobs:
  build-macos-intel:
    runs-on: macos-15-intel
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Build Converter.app (x86_64)
        run: bash build_mac_intel.sh
      - name: Package DMG
        run: |
          mkdir -p dist/dmg
          cp -R dist/Converter.app dist/dmg/
          ln -s /Applications dist/dmg/Applications
          hdiutil create -volname "Converter" -srcfolder dist/dmg -ov -format UDZO dist/Converter-macOS-Intel.dmg
      - uses: actions/upload-artifact@v4
        with:
          name: Converter-macOS-Intel-DMG
          path: dist/Converter-macOS-Intel.dmg
