@echo off
rem Restart Discord so it keeps rendering video while covered by the fullscreen deck.
rem Run BEFORE joining the call (restart drops the call).
taskkill /IM Discord.exe /F >nul 2>&1
timeout /t 3 /nobreak >nul
for /d %%D in ("%LOCALAPPDATA%\Discord\app-*") do set "DISCORD=%%D\Discord.exe"
start "" "%DISCORD%" --disable-features=CalculateNativeWinOcclusion --disable-backgrounding-occluded-windows --disable-renderer-backgrounding
