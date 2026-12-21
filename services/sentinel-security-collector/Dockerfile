FROM python:3.13-alpine
WORKDIR /app
COPY security_sensor.py /app/security_sensor.py
RUN addgroup -S sentinel && adduser -S -G sentinel sentinel
USER sentinel
CMD ["python", "-u", "/app/security_sensor.py"]
