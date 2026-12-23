# The shop as a container: gunicorn serving Django, static files by WhiteNoise.
# Build and run everything (web + PostgreSQL) with:  docker compose up --build

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# collectstatic needs settings that load, not real ones. These values exist only
# for this line: the running container must be given its own.
RUN SECRET_KEY=used-only-while-building-this-image DEBUG=False ALLOW_TEST_PAYMENTS=True \
    EMAIL_URL=consolemail:// python manage.py collectstatic --noinput

RUN useradd --create-home shop && mkdir -p /app/media && chown -R shop /app/media
USER shop

EXPOSE 8000

# Migrate on start, then serve. Three workers suits a small server.
CMD ["sh", "-c", "python manage.py migrate --noinput && gunicorn django_online_shop.wsgi:application --bind 0.0.0.0:8000 --workers 3 --access-logfile -"]
