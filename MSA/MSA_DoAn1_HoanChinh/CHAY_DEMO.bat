@echo off
rem MSA demo MOT LENH: mot tien trinh Streamlit duy nhat, mo http://127.0.0.1:8501
rem Lan dau: tao .venv va cai requirements-deploy.txt (xem DEPLOY.md). Sau do chi nhay dup file nay.
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo [LOI] Chua co .venv. Chay 2 lenh sau mot lan duy nhat:
  echo     py -3.12 -m venv .venv
  echo     .venv\Scripts\python.exe -m pip install -r requirements-deploy.txt
  pause
  exit /b 1
)
set "PYTHONUTF8=1"
set "MSA_SHARED_DATA=%~dp0runtime\shared_data"
set "MSA_DINOV2_PATH=%~dp0runtime\dinov2-small"
set "MSA_LLM_MOCK=1"
set "MSA_QA_BACKEND=chroma"
set "NO_PROXY=127.0.0.1,localhost"
set "no_proxy=127.0.0.1,localhost"
start "" "http://127.0.0.1:8501"
"%PY%" -m streamlit run app_streamlit.py --server.port 8501 --server.address 127.0.0.1
