@echo off
setlocal
if not exist ".venv" (
    python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install --upgrade pip -q
pip install -r requirements.txt -q
python -m src.main
