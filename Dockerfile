FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install --no-cache-dir . \
    && playwright install --with-deps chromium

VOLUME ["/data"]

CMD ["chd-grade-notifier", "daemon", "--interval-hours", "4"]

