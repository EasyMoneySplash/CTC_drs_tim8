FROM python:3.13-slim@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN groupadd --gid 10001 ctc \
    && useradd \
        --uid 10001 \
        --gid 10001 \
        --no-create-home \
        --no-log-init \
        --shell /usr/sbin/nologin \
        ctc

COPY engine/requirements-runtime.linux-py313.txt ./requirements-runtime.txt

RUN python -m pip install \
        --only-binary=:all: \
        --no-deps \
        -r requirements-runtime.txt \
    && python -m pip check

COPY engine/ctc_engine/ ./ctc_engine/

USER 10001:10001

EXPOSE 5000

CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--worker-class", "sync", "--timeout", "30", "--worker-tmp-dir", "/tmp", "--error-logfile", "-", "ctc_engine:create_app()"]
