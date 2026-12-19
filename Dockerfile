# Hangar Scan web service (Hugging Face Spaces "Docker" SDK, Render, Fly.io, any VM).
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libegl1 libgomp1 libx11-6 libusb-1.0-0 libidn2-0 libtbb12 \
    && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 app
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=app . .
RUN mkdir -p /app/runs_web && chown app /app/runs_web
USER app
ENV HANGARSCAN_RUNS=/app/runs_web PYTHONUNBUFFERED=1
# one-time fixed-scanner commissioning is stored in config/commissioning_<hangar>.json;
# it is regenerated here only if missing (empty hangar, no object involved)
RUN python -c "import sys; from hangarscan.config import commissioning_path as c; sys.exit(0 if c().exists() else 1)" || python -m hangarscan.commission
EXPOSE 7860
CMD ["uvicorn", "server.app:app", "--host", "0.0.0.0", "--port", "7860"]
