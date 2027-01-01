FROM python:3.12-slim

WORKDIR /app
COPY schemas /app/schemas
COPY mock_server /app/mock_server

RUN pip install --no-cache-dir jsonschema

ENV MOCK_HOST=0.0.0.0
ENV MOCK_PORT=8089
ENV DATA360_ACCESS_TOKEN=local-mock-token
ENV DATA360_SCHEMA_DIR=/app/schemas
ENV PYTHONPATH=/app
ENV MOCK_QUIET=1

EXPOSE 8089
CMD ["python", "-m", "mock_server"]
