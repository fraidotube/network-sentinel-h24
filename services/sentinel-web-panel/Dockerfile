FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY app.py /app/app.py
COPY templates /app/templates
COPY static /app/static
COPY tls_bootstrap.py /app/tls_bootstrap.py
COPY start.sh /app/start.sh

RUN chmod 755 /app/start.sh && mkdir -p /data && chown -R nobody:nogroup /app /data
USER nobody

EXPOSE 8090

CMD ["/app/start.sh"]
