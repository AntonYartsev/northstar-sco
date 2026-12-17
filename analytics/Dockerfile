# Northstar hosted adapter. Build from the repository root:
#   docker build -f analytics/Dockerfile -t northstar-adapter .
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY analytics/local_analytics.py analytics/native_report.py analytics/reports.py analytics/operations.py analytics/consumer.py analytics/supplier_reference.py analytics/
COPY ingestion/live.py ingestion/portable.py ingestion/contracts.json ingestion/
COPY northstar/site/ northstar/site/
USER 65532:65532
EXPOSE 8515
CMD ["python3", "analytics/local_analytics.py", "--hosted", "--port", "8515"]
