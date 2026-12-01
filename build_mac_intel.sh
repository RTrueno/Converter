            --clean \
            --target-architecture x86_64 \
            --name Converter \
            --osx-bundle-identifier com.converter.app \
            app.py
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

  build-macos-arm64:
    runs-on: macos-14
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Ensure tkinter & install dependencies
        run: |
          python3 -c "import tkinter" 2>/dev/null || brew install python-tk@3.12
          python3 -m pip install --upgrade pip pyinstaller python-docx pypdf reportlab pillow openpyxl xlrd
      - name: Build Converter.app (arm64)
        run: |
          python3 -m PyInstaller \
            --windowed \
            --clean \
            --target-architecture arm64 \
            --name Converter \
            --osx-bundle-identifier com.converter.app \
            app.py
      - name: Package DMG
        run: |
          mkdir -p dist/dmg
          cp -R dist/Converter.app dist/dmg/
          ln -s /Applications dist/dmg/Applications
          hdiutil create -volname "Converter" -srcfolder dist/dmg -ov -format UDZO dist/Converter-macOS-AppleSilicon.dmg
      - uses: actions/upload-artifact@v4
        with:
          name: Converter-macOS-AppleSilicon-DMG
          path: dist/Converter-macOS-AppleSilicon.dmg
