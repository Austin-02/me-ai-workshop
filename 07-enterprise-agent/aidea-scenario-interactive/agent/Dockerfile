# AIDEA scenario agent (A2A + A2UI) for Cloud Run. Build context: this agent/ directory.
# PPT rendering runs in the separate private ppt_service Cloud Run service (PPT_SERVICE_URL), so no Node here.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8080 PPT_RENDER_MODE=http
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY aidea_agent ./aidea_agent
COPY main.py .
RUN useradd -m app && chown -R app /app
USER app
EXPOSE 8080
CMD ["python", "main.py"]
