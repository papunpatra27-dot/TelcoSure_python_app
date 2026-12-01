FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends gcc default-libmysqlclient-dev pkg-config libpq-dev && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m -u 1001 django && chown -R django:django /app
USER django
EXPOSE 8001
CMD ["gunicorn", "config.wsgi:application", "-w", "6", "-b", "0.0.0.0:8001", "--access-logfile", "-"]
