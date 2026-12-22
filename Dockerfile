# 单词小情书 · 零第三方依赖，仅需 Python 标准库
FROM python:3.11-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8000 \
    DATA_DIR=/app/data

COPY server.py words.py migrate.py ./
COPY web ./web
RUN mkdir -p /app/data

EXPOSE 8000
CMD ["python", "server.py"]
