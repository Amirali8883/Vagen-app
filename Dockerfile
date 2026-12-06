FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml .
RUN pip install --no-cache-dir \
    "flask>=3.1" \
    "flask-socketio>=5.3" \
    "gunicorn>=23" \
    "numpy>=2.3" \
    "pillow>=12" \
    "psycopg[binary]>=3.2"

COPY . .

EXPOSE 5000

CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--worker-class", "gthread", "--workers", "1", "--threads", "16", "app:app"]
