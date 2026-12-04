@echo off
chcp 65001 > nul

set PYTHON_EXE=.venv\Scripts\python.exe
if not exist "%PYTHON_EXE%" set PYTHON_EXE=python

"%PYTHON_EXE%" -m pip show pyinstaller > nul 2>&1 || "%PYTHON_EXE%" -m pip install pyinstaller
"%PYTHON_EXE%" -m PyInstaller --noconfirm --clean --onefile --windowed --name "AI_Tycoon" --icon="AI_tycoon-ICO.ico" --add-data "AI_tycoon-ICO.ico;." --add-data "data;data" --collect-all PyQt6.QtMultimedia main.py