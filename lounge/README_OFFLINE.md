# Lobby for Windows (offline, one licensed PC)

## One-time vendor setup (your build PC, Windows, Python 3.12+, internet needed once)
1. `pip install cryptography` then `python tools\keygen.py`. Paste the printed key into `PUBLIC_KEY_B64` in `core\license.py`. Keep `vendor_private.pem` secret.
2. Double-click `build.bat`. It downloads htmx, creates migrations, and builds `dist\Lobby\`.

## Installing at a cafe
1. Copy `dist\Lobby\` to the cafe PC. Run `Lobby.exe` (allow the Windows Firewall prompt on private networks so tablets and the TV can connect).
2. The first screen shows the PC's Machine ID. Send it to the vendor, who runs
   `python tools\make_license.py <MACHINE-ID> --name "Cafe name" [--months 12]` and sends back the key. Paste it to activate.
3. Create the owner account and PIN. Add counter logins in Settings.

Data lives in `%APPDATA%\Lobby` (database, daily backups, monthly Excel exports). Copying the exe folder to another PC will not run it.
Tablets/phones: open the address printed in the Lobby window. TV: open `/tv-board/` there.

## Shipping one file (LobbySetup.exe)
After build.bat, install Inno Setup 6 and compile `lobby.iss`. Give the cafe only `installer\LobbySetup.exe`.
It installs to Program Files, adds a desktop shortcut, opens the firewall for private networks, and keeps all data in %APPDATA%\Lobby.
