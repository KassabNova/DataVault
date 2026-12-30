FROM python:3.11-slim

WORKDIR /app

# Install system deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY requirements-recognition.txt .
RUN pip install --no-cache-dir -r requirements-recognition.txt \
 && pip uninstall -y opencv-python \
 && pip install --no-cache-dir --force-reinstall --no-deps opencv-python-headless==5.1.0.95 \
 && python -c "import cv2, rapidocr_onnxruntime"

# Copy app code
COPY . .

# Create data directories
RUN mkdir -p data/scans/incoming data/scans/processed

# Commit this image was built from (deploy/update.sh passes it); shown by /health.
ARG GIT_COMMIT=dev
ENV GIT_COMMIT=$GIT_COMMIT

# Expose port
EXPOSE 8000

# Run migrations + seed + start server
CMD ["sh", "-c", "alembic upgrade head && python -m seed && uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1"]
# One worker only: the scheduler, login rate limiter and scan-intake state live in this process.
