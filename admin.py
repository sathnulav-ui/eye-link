name: Build Eye Link EXE

"on":
  push:
    branches: [ "main" ]
  workflow_dispatch:

permissions:
  contents: write

jobs:
  build-windows:
    runs-on: windows-latest

    steps:
      - name: Checkout code
        uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt

      - name: Build Eye Link Client EXE
        run: pyinstaller --onefile --noconsole --name EyeLink-Client client.py

      - name: Build Eye Link Admin EXE
        run: pyinstaller --onefile --noconsole --name EyeLink-Admin admin.py

      - name: Upload EyeLink-Client Artifact
        uses: actions/upload-artifact@v4
        with:
          name: EyeLink-Client
          path: dist/EyeLink-Client.exe

      - name: Upload EyeLink-Admin Artifact
        uses: actions/upload-artifact@v4
        with:
          name: EyeLink-Admin
          path: dist/EyeLink-Admin.exe

      - name: Publish Latest Build to GitHub Release
        uses: softprops/action-gh-release@v2
        with:
          tag_name: latest
          name: Eye Link Latest Build
          files: |
            dist/EyeLink-Client.exe
            dist/EyeLink-Admin.exe
          make_latest: true
