FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends libpq5 && rm -rf /var/lib/apt/lists/*

COPY requirements/ requirements/
ARG REQUIREMENTS=development
RUN pip install --no-cache-dir -r requirements/${REQUIREMENTS}.txt -r requirements/production.txt

COPY . .
RUN SECRET_KEY=build-only DEBUG=true python manage.py collectstatic --noinput

RUN useradd --create-home musafir && mkdir -p /app/media && chown -R musafir /app/media
USER musafir

EXPOSE 8000
CMD ["gunicorn", "core.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "60"]
