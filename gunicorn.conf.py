"""Configuration gunicorn de production : gunicorn -c gunicorn.conf.py spi_pme.wsgi:application"""
import multiprocessing
import os

bind = os.environ.get("GUNICORN_BIND", "0.0.0.0:8000")
workers = int(os.environ.get("GUNICORN_WORKERS", max(2, multiprocessing.cpu_count() * 2 + 1)))
timeout = 30                 # une requête de plus de 30 s est coupée (protège contre les connexions qui traînent)
graceful_timeout = 30
keepalive = 5
max_requests = 1000          # recycle les processus (limite les fuites mémoire)
max_requests_jitter = 100
accesslog = "-"
errorlog = "-"
