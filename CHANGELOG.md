# Changelog

All notable changes to this project will be documented in this file.

Format based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
versioning follows [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2024-10

### Added

#### Paper Writing Assistant
- LaTeX file upload and online editing (Monaco Editor)
- ZIP project package support
- Real-time PDF preview with PDF.js
- SyncTeX bidirectional sync (source <-> PDF)
- Multi-dimensional paper scoring system
- GLM-4 intelligent scoring and suggestions
- AI writing assistant
- User registration and login (JWT)
- Paper favorites management
- Local LaTeX compilation (Tectonic / XeLaTeX)

#### ArXiv Paper Agent
- Automated daily ArXiv paper fetching (APScheduler)
- Multi-dimensional scoring engine (TF-IDF, Sentence-Transformers, GLM-4)
- Six scoring dimensions: Relevance, Novelty, Rigor, Impact, Readability, Social
- Cross-day paper mixing and recommendation
- PDF caching
- Customizable scoring weights
- Paper search

### Tech Stack
- Frontend: React 18, Axios, Monaco Editor, PDF.js, Chart.js
- Backend: FastAPI, SQLAlchemy, SQLite
- AI: GLM-4 (Zhipu AI)
- LaTeX: Tectonic, XeLaTeX, SyncTeX
- Deployment: Docker Compose support

## License

[MIT](LICENSE)
