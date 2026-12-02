FROM python:3.12-slim

WORKDIR /app

# Install system forensic utilities (ExifTool, SleuthKit, libmagic, ClamAV CLI)
RUN apt-get update && apt-get install -y --no-install-recommends \
    exiftool \
    libmagic1 \
    sleuthkit \
    yara \
    gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /app/storage/cases /app/storage/archives /app/storage/reports /app/storage/certificates /app/storage/quarantine /app/storage/keys

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
