@echo off
cd /d %~dp0
findstr /C:"REPLACE_WITH_YOUR_PUBLIC_KEY" core\license.py >nul && (echo Set PUBLIC_KEY_B64 in core\license.py first: run python tools\keygen.py & exit /b 1)
py -3 -m venv .buildvenv || exit /b 1
call .buildvenv\Scripts\activate.bat
pip install -r requirements.txt pyinstaller || exit /b 1
if not exist core\static\js\htmx.min.js python tools\fetch_htmx.py || exit /b 1
set LOBBY_DATA=%~dp0.builddata
python manage.py makemigrations core || exit /b 1
pyinstaller --noconfirm --clean --name Lobby --onedir --console --collect-all django --collect-submodules core --collect-submodules config --hidden-import waitress --hidden-import openpyxl --hidden-import cryptography ^
 --add-data "core\templates;core\templates" --add-data "core\static;core\static" --add-data "core\migrations;core\migrations" run_lobby.py || exit /b 1
echo Done. Copy the dist\Lobby folder to the gaming PC and run Lobby.exe
