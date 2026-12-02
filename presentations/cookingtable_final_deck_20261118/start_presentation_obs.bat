@echo off
rem Seoul deck (merged) + OBS projector as the demo source. Open OBS first: scene "시연_Discord" -> right-click -> windowed projector.
chcp 65001 >nul
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --user-data-dir="%TEMP%\cookingtable_deck_profile" --no-first-run --no-default-browser-check --auto-select-desktop-capture-source="시연_Discord" "file:///%~dp0index_merged_v2.html?mirror=obs"
