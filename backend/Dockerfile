FROM python:3.11-slim

WORKDIR /app
# A Unicode font for PDF exports (Romanian and Russian letters), and Tesseract with
# the Romanian/Russian/English models for document scanning (app/ocr). Tesseract was
# the pick of experiments/ocr_benchmark: lowest CER on the smoke set, cheapest on CPU.
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-dejavu-core \
       tesseract-ocr tesseract-ocr-ron tesseract-ocr-rus tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend /app

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
