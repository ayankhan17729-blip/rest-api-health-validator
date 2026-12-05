# REST API Deployment & JSON Response Validator

A deploy-ready Python REST API and built-in Front-End API Tester UI built with Python's standard library (`http.server.ThreadingHTTPServer`). Designed to validate JSON payloads, manage annotation records, inspect HTTP response/security headers, and demonstrate clean REST API deployment with Docker and Render.

## Endpoints

| Method | Path | Description | Status Codes |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Serves the built-in Front-End API Tester UI | `200` |
| `GET` | `/api/health` | Returns service health, uptime (seconds), and version | `200` |
| `POST` | `/api/validate-json` | Validates a JSON object against `required_keys` | `200`, `400` |
| `GET` | `/api/annotations` | Lists stored annotation records | `200` |
| `POST` | `/api/annotations` | Creates a validated annotation record | `201`, `400` |
| `POST` | `/api/audit-headers` | Checks HTTP headers for Content-Type, caching, and security headers | `200`, `400` |

## Run Locally
```bash
python app.py
```
Then open `http://localhost:8000` in your browser. You can also set a custom `PORT`:
```bash
PORT=9000 python app.py
```

## Run Automated Tests
```bash
python -m unittest discover -s tests -v
```

## Deployment
- **Docker:**
  ```bash
  docker build -t rest-api-health-validator .
  docker run -p 8000:8000 rest-api-health-validator
  ```
- **Render:** Included `render.yaml` uses `PORT` automatically via `python app.py`.
