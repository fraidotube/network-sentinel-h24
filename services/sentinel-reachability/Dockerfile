FROM python:3.12-alpine
RUN apk add --no-cache iputils
WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY reachability.py /app/reachability.py
CMD ["python", "-u", "/app/reachability.py"]
