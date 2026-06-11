# Log Intelligence SaaS

A real-time log monitoring and anomaly detection platform built with FastAPI, Redis, ClickHouse, and Machine Learning.

![Python](https://img.shields.io/badge/Python-3.11-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.109-green)
![Docker](https://img.shields.io/badge/Docker-ready-blue)

## Features

- **Real-Time Log Ingestion** — Single & bulk log ingestion via REST API
- **Redis Streams** — High-throughput async processing pipeline
- **ML Anomaly Detection** — Isolation Forest model per service
- **LLM Summaries** — GPT-4o powered alert analysis
- **Slack Alerts** — Instant notifications on anomaly detection
- **ClickHouse Storage** — Blazing fast log queries at scale
- **Live Dashboard** — Built with NiceGUI, real-time log feed & stats

## Tech Stack

| Layer | Technology |
|-------|-----------|
| API | FastAPI |
| Dashboard | NiceGUI |
| Queue | Redis Streams |
| Storage | ClickHouse |
| Database | PostgreSQL |
| ML | Scikit-learn (Isolation Forest) |
| LLM | OpenAI GPT-4o |
| Alerts | Slack API |
| Container | Docker + Docker Compose |

## Quick Start

### 1. Clone the repo
```bash
git clone https://github.com/your-username/log-intelligence.git
cd log-intelligence
```

### 2. Setup environment
```bash
cp .env.example .env
# Edit .env and add your API keys
```

### 3. Run with Docker
```bash
docker-compose up --build
```

### 4. Open Dashboard
- Dashboard: http://localhost:8000/dashboard
- API Docs: http://localhost:8000/docs
- Health: http://localhost:8000/health

## Project Structure

```
log-intelligence/
├── app/
│   ├── api/           # FastAPI routes (ingest, health)
│   ├── core/          # Config, Redis, ClickHouse clients
│   ├── ml/            # Anomaly detector, log parser, LLM summarizer
│   ├── alerts/        # Slack alert sender
│   ├── schemas/       # Pydantic models
│   ├── workers/       # Redis stream processor
│   ├── dashboard.py   # NiceGUI frontend
│   └── main.py        # App entry point
├── scripts/
│   └── clickhouse_init.sql
├── .env.example
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```

## API Usage

### Send a single log
```bash
curl -X POST "http://localhost:8000/api/v1/logs?api_key=your-api-key" \
  -H "Content-Type: application/json" \
  -d '{"source": "payment-service", "level": "ERROR", "message": "Timeout after 30s"}'
```

### Query logs
```bash
curl "http://localhost:8000/api/v1/logs?source=payment-service&level=ERROR&limit=50"
```

## Environment Variables

See `.env.example` for all available options.

| Variable | Description | Required |
|----------|-------------|----------|
| `OPENAI_API_KEY` | GPT-4o for alert summaries | No |
| `SLACK_BOT_TOKEN` | Slack notifications | No |
| `REDIS_HOST` | Redis hostname | Yes |
| `CLICKHOUSE_HOST` | ClickHouse hostname | Yes |

## License

MIT
