@echo off
chcp 65001 >nul
rem Deck launcher with auto mirror connect: Discord camera -> slide 16, phone (scrcpy CTMIRROR) -> slide 33.
rem Keep this console open during the presentation. See README.md.
set "DECK=%USERPROFILE%\Desktop\발표\index_merged_v2.html"
if not "%~1"=="" set "DECK=%~1"
python -u "%~dp0mirror_keeper.py" --deck "%DECK%"
pause
