FROM python:3.11-slim

WORKDIR /app

# Install minimal system dependencies for PyMuPDF
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /app/data/pdfs /app/data/outputs

EXPOSE 8000

CMD ["python", "main.py"]