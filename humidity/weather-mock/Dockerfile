FROM python:3.12-slim

WORKDIR /app

COPY fetch_iem.py mock.py /app/
COPY fixtures /app/fixtures

RUN mkdir -p /out

ENV FIXTURES=/app/fixtures \
    OUT=/out \
    SCENARIO=recorded \
    START=2026-12-05T00:00:00Z \
    HOURS=24 \
    SPEED=0

VOLUME ["/out"]

CMD ["sh", "-c", "exec python3 /app/mock.py --fixtures \"$FIXTURES\" --out \"$OUT\" --scenario \"$SCENARIO\" --start \"$START\" --hours \"$HOURS\" --speed \"$SPEED\""]
