FROM python:3.12-slim AS builder
WORKDIR /build
COPY pyproject.toml LICENSE ./
COPY llm_mock_server/ llm_mock_server/
RUN pip install --no-cache-dir --prefix=/install .

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY --from=builder /install/ /usr/local/
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).close()"]
CMD ["uvicorn", "llm_mock_server.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

FROM builder AS test
RUN pip install --no-cache-dir ".[test]"
COPY tests/ tests/
COPY examples/ examples/
CMD ["python", "-m", "pytest", "-q"]

FROM runtime AS release
