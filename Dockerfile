# LAWYER AGENT — Docker Image
# ใช้สำหรับ deploy บน Cloud Run (Firebase) หรือ container service อื่นๆ

FROM python:3.11-slim

WORKDIR /app

# ติดตั้ง system deps สำหรับ PyThaiNLP + lxml
RUN apt-get update && apt-get install -y --no-install-recommends \
    libxml2-dev libxslt1-dev gcc g++ && \
    rm -rf /var/lib/apt/lists/*

# ติดตั้ง Python packages
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ดาวน์โหลด PyThaiNLP corpus (ต้องการสำหรับ tokenizer)
RUN python -c "from pythainlp.corpus.common import thai_words; thai_words()"

# คัดลอก source code
COPY *.py ./
COPY thai_law.db ./

# environment
ENV PYTHONUNBUFFERED=1
ENV PORT=8080
ENV FLASK_ENV=production

EXPOSE 8080

# รัน Flask ผ่าน gunicorn (production WSGI server)
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "2", "--timeout", "120", "app:app"]
