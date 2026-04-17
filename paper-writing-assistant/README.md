# Paper Writing Assistant

A LaTeX paper editing and intelligent scoring system with AI-powered writing assistance.

论文辅助写作系统，集成 LaTeX 编辑、智能评分和 AI 写作建议。

## Features

- LaTeX / ZIP / PDF upload with real-time compilation (Tectonic / XeLaTeX)
- Monaco editor with SyncTeX bidirectional sync
- Multi-dimensional paper scoring (Novelty, Rigor, Clarity, Completeness, Impact)
- GLM-4 enhanced analysis and writing suggestions
- AI writing assistant for paragraph improvement and structural analysis
- User accounts (JWT), favorites, and paper history

## Quick Start

### Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m uvicorn main:app --host 0.0.0.0 --port 8627 --reload
```

### Frontend

```bash
cd frontend
npm install
npm start   # Runs on port 3718
```

## Access

| Service | URL |
|---------|-----|
| Frontend | http://localhost:3718 |
| API docs | http://localhost:8627/docs |

## API Endpoints

```
POST /upload/latex          Upload LaTeX file
POST /upload/project        Upload ZIP project
GET  /paper/{id}/preview    PDF preview
POST /analyze/{id}          Score and analyze paper
POST /compile/{id}          Recompile paper
GET  /synctex/forward       Source-to-PDF sync
POST /synctex/backward      PDF-to-source sync
POST /auth/register         Register
POST /auth/login            Login
GET  /favorites             User favorites
```

## Scoring Dimensions

| Dimension | Weight | Description |
|-----------|--------|-------------|
| Novelty | 25% | Research innovation and originality |
| Rigor | 30% | Methodology and experimental rigor |
| Clarity | 20% | Writing clarity and readability |
| Completeness | 15% | Content completeness |
| Impact | 10% | Potential academic impact |

## Configuration

See the root [`.env.example`](../.env.example) for environment variable configuration.

## License

[MIT](../LICENSE)
