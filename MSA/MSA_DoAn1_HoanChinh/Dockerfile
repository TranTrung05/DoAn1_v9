FROM python:3.12-slim
WORKDIR /app
COPY requirements-deploy.txt .
RUN pip install --no-cache-dir -r requirements-deploy.txt
COPY . .
ENV MSA_LLM_MOCK=1 MSA_QA_BACKEND=chroma MSA_SHARED_DATA=/app/runtime/shared_data \
    NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost PYTHONUTF8=1
EXPOSE 8501
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health')"
CMD ["streamlit", "run", "app_streamlit.py", "--server.port", "8501", "--server.address", "0.0.0.0"]
