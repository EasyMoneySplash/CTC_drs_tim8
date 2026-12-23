"""Gunicorn settings for the CTC Engine."""

import os
from tempfile import gettempdir

bind = f"0.0.0.0:{os.environ['CTC_ENGINE_PORT']}"
workers = 2
worker_class = "gthread"
threads = 8
timeout = 30
graceful_timeout = 30
worker_tmp_dir = gettempdir()
loglevel = os.environ["CTC_LOG_LEVEL"].lower()
errorlog = "-"
