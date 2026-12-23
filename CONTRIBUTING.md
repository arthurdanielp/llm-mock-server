# Contributing

Fork the repository and create a branch from `main`. Use Python 3.12 in a virtual environment.

```sh
python -m pip install -e ".[test]"
python -m pytest -q
docker compose up --build --wait
curl -fsS http://127.0.0.1:8000/health
docker compose down
```

The SDK tests start Uvicorn on a temporary loopback port. No provider account is needed.

Keep fixtures deterministic and independent across requests. Add a regression test for each fix, update both READMEs for public behavior changes and use synthetic prompts only. Open a pull request with Conventional Commits and describe what you tested. See [SECURITY.md](SECURITY.md) for private reports.
