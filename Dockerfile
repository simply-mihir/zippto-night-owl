FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends nodejs && rm -rf /var/lib/apt/lists/* && useradd -m dashboard
WORKDIR /srv
COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY report report
USER dashboard
ENV STREAMLIT_BROWSER_GATHER_USAGE_STATS=false STREAMLIT_SERVER_HEADLESS=true PYTHONDONTWRITEBYTECODE=1
HEALTHCHECK --interval=15s --timeout=4s --start-period=20s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health',timeout=3)"
EXPOSE 8501
CMD ["streamlit","run","app/streamlit_app.py","--server.address=0.0.0.0","--server.port=8501","--server.fileWatcherType=none"]
