FROM python:3.11-slim

WORKDIR /app
COPY mobile_app/requirements-mobile.txt /app/requirements-mobile.txt
RUN pip install --no-cache-dir -r /app/requirements-mobile.txt

COPY modules /app/modules
COPY mobile_app /app/mobile_app

ENV PORT=8502
EXPOSE 8502

CMD ["python", "mobile_app/server.py"]
