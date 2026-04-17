# ArXiv Paper Agent

An intelligent paper recommendation system that automatically fetches and scores the latest ArXiv papers.

智能论文推荐系统，自动从 ArXiv 获取最新论文并进行多维度智能评分推荐。

## Features

- Daily automated ArXiv paper fetching
- Six-dimensional scoring: Relevance, Novelty, Rigor, Impact, Readability, Social
- GLM-4 deep content analysis
- Personalized weight adjustment
- Radar chart visualization
- Paper search and category filtering

## Quick Start

### Local Development

```bash
# First run (installs dependencies)
./start.sh --setup

# Subsequent runs
./start.sh

# Stop
./stop.sh
```

### Docker

```bash
./start-docker.sh

# Or directly with Docker Compose
docker-compose up -d
docker-compose logs -f
docker-compose down
```

## Access

| Service | URL |
|---------|-----|
| Frontend | http://localhost:3003 |
| API docs | http://localhost:8753/docs |

## API Endpoints

```
GET  /papers/daily          Daily ranked papers
POST /papers/search         Search papers
POST /recommendations       Personalized recommendations
PUT  /weights               Adjust scoring weights
GET  /statistics            Statistics
POST /refresh               Manual refresh
```

## Configuration

Scoring weights can be adjusted via the frontend or API. Default categories: cs.AI, cs.LG, cs.CL, cs.CV.

See the root [`.env.example`](../.env.example) for environment variable configuration.

## License

[MIT](../LICENSE)
