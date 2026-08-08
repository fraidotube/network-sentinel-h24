FROM python:3.12-alpine

ENV PYTHONUNBUFFERED=1
WORKDIR /app

RUN apk add --no-cache \
    docker-cli \
    docker-cli-compose \
    tar \
    gzip \
    coreutils \
    findutils

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .
COPY backup-preflight.sh /opt/network-sentinel/backup-preflight.sh
COPY sentinel-backup.sh /opt/network-sentinel/sentinel-backup.sh
RUN chmod 700 /opt/network-sentinel/*.sh

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8092"]
