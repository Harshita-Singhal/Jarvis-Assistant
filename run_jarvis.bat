@echo off
:: 1. Force the terminal to the folder where this batch file lives (Required for Admin)
cd /d "%~dp0"

:: 2. Activate your Virtual Environment
:: If your folder is named ".venv" instead of "venv", change the line below to: call .venv\Scripts\activate
call .venv\Scripts\activate

:: 3. Run the application
python main.py
pause