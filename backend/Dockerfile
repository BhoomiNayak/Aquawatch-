FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ARG INSTALL_REVIEW_MODEL=false
RUN if [ "$INSTALL_REVIEW_MODEL" = true ]; then pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.5.1 torchvision==0.20.1; fi
COPY backend/datasets/target_lakes.geojson datasets/target_lakes.geojson
COPY backend/app app
COPY dashboard /srv/dashboard
USER 65532:65532
EXPOSE 8002
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8002", "--limit-concurrency", "24"]
