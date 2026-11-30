FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 floriveya
COPY . .
RUN python manage.py collectstatic --noinput && mkdir /app/media && chown 10001:10001 /app/media
USER 10001
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py load_cities && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2 --access-logfile -"]
