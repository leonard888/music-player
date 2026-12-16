@echo off
setlocal
if not exist ".venv" (
    python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install --upgrade pip
pip install -r requirements.txt

if not exist "libmpv-2.dll" (
    powershell -NoProfile -ExecutionPolicy Bypass -Command ^
      "$release = Invoke-RestMethod 'https://api.github.com/repos/shinchiro/mpv-winbuild-cmake/releases/latest';" ^
      "$asset = $release.assets | Where-Object { $_.name -match 'mpv-dev-x86_64-[0-9]+-git-.*\.7z$' } | Select-Object -First 1;" ^
      "if ($asset) { Invoke-WebRequest -Uri $asset.browser_download_url -OutFile 'mpv-dev.7z'; }"
    if exist "mpv-dev.7z" (
        where 7z >nul 2>&1 && (
            7z e mpv-dev.7z libmpv-2.dll -y
        ) || (
            echo Please extract libmpv-2.dll from mpv-dev.7z into this folder and re-run build_exe.bat.
            pause
            exit /b 1
        )
    )
)

if not exist "qjs.exe" (
    powershell -NoProfile -ExecutionPolicy Bypass -Command ^
      "Invoke-WebRequest -Uri 'https://github.com/quickjs-ng/quickjs/releases/latest/download/qjs-windows-x86_64.exe' -OutFile 'qjs.exe'"
)

pyinstaller --noconfirm --clean auraplayer.spec
echo Done! Executable created at dist\AuraPlayer.exe
pause
