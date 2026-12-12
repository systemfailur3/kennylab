FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY webapp ./webapp
COPY bot ./bot

RUN useradd --create-home --uid 10001 shop && mkdir -p /data && chown shop /data
USER shop

ENV SHOP_DB=/data/shop.db
EXPOSE 8000
CMD ["uvicorn", "server:app", "--app-dir", "webapp", "--host", "0.0.0.0", "--port", "8000"]
