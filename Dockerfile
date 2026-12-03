FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home ridelink && mkdir /data && chown ridelink /data
COPY --chown=ridelink . .
USER ridelink
ENV APP_ENV=production SECURE_COOKIE=1 DB_PATH=/data/ridelink.db
EXPOSE 8000
CMD ["gunicorn","--bind","0.0.0.0:8000","--workers","1","--threads","8","--timeout","30","wsgi:application"]
