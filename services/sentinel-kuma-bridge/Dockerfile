FROM python:3.12-alpine
WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY kuma_bridge.py /app/kuma_bridge.py
CMD ["python", "-u", "/app/kuma_bridge.py"]
