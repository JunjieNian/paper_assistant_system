# Paper Assistant System

<div align="center">

An intelligent academic paper writing and recommendation platform.

智能论文辅助写作与推荐系统

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![Node.js 14+](https://img.shields.io/badge/node-14+-green.svg)](https://nodejs.org/)
[![React 18](https://img.shields.io/badge/react-18-61dafb.svg)](https://reactjs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104-009688.svg)](https://fastapi.tiangolo.com/)

</div>

---

## Overview

Paper Assistant System is a full-stack platform for academic researchers. It consists of two integrated subsystems:

- **Paper Writing Assistant** — Upload, edit, compile, and score LaTeX papers with AI-powered feedback (GLM-4).
- **ArXiv Paper Agent** — Daily automated fetching & multi-dimensional scoring of the latest ArXiv papers.

## Features

### Paper Writing Assistant
- LaTeX / ZIP / PDF upload with real-time compilation (Tectonic / XeLaTeX)
- Monaco editor with SyncTeX bidirectional sync (source <-> PDF)
- Multi-dimensional paper scoring with GLM-4 analysis
- AI writing assistant for suggestions, language polish, and structural analysis
- User accounts (JWT auth), favorites, and paper history

### ArXiv Paper Agent
- Automated daily ArXiv paper fetching via scheduler
- Six-dimensional scoring: Relevance, Novelty, Rigor, Impact, Readability, Social
- Personalized recommendation with adjustable weights
- Radar chart visualization and cross-day paper mixing
- PDF caching and category filtering

## Architecture

```
                    Browser
                      |
         +------------+------------+
         |                         |
  Paper Writing Assistant    ArXiv Paper Agent
   Frontend (React :3718)    Frontend (React :3003)
         |                         |
   Backend (FastAPI :8627)   Backend (FastAPI :8753)
         |                         |
         +------- shared GLM-4 ----+
                      |
               External Services:
               - ArXiv.org API
               - Zhipu AI (GLM-4)
```

## Quick Start

### Prerequisites

- Python 3.8+
- Node.js 14+
- (Optional) Tectonic or TexLive for local LaTeX compilation
- (Optional) Docker & Docker Compose

### 1. Clone and configure

```bash
git clone https://github.com/YOUR_USERNAME/paper-assistant-system.git
cd paper-assistant-system
cp .env.example .env
# Edit .env — set GLM_API_KEY at minimum
```

### 2. Start Paper Writing Assistant

```bash
cd paper-writing-assistant/backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m uvicorn main:app --host 0.0.0.0 --port 8627 --reload &

cd ../frontend
npm install
npm start   # Runs on port 3718
```

### 3. Start ArXiv Paper Agent

```bash
cd arxiv-paper-agent
./start.sh --setup   # First run: installs deps and starts services
```

### 4. Access

| Service | URL |
|---------|-----|
| Paper Writing Assistant | http://localhost:3718 |
| ArXiv Paper Agent | http://localhost:3003 |
| Main API docs | http://localhost:8627/docs |
| ArXiv API docs | http://localhost:8753/docs |

### Docker (ArXiv Agent)

```bash
cd arxiv-paper-agent
docker-compose up -d
```

## Configuration

All configuration is done through environment variables. See [`.env.example`](.env.example) for the full list.

Key variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `GLM_API_KEY` | *(required)* | Zhipu AI API key ([get one here](https://open.bigmodel.cn/)) |
| `FRONTEND_URL` | `http://localhost:3718` | Frontend URL for CORS |
| `BACKEND_PORT` | `8627` | Main backend port |
| `ARXIV_BACKEND_PORT` | `8753` | ArXiv backend port |
| `ENV` | `development` | `development` enables permissive CORS |
| `EXTRA_CORS_ORIGINS` | *(empty)* | Additional CORS origins (comma-separated) |

## Tech Stack

**Frontend:** React 18, Monaco Editor, PDF.js, Chart.js, Axios

**Backend:** FastAPI, SQLAlchemy, SQLite, Uvicorn

**AI/ML:** GLM-4 (Zhipu AI), Sentence-Transformers, scikit-learn, NLTK

**LaTeX:** Tectonic, XeLaTeX, SyncTeX

**DevOps:** Docker, Docker Compose

## Project Structure

```
paper-assistant-system/
├── paper-writing-assistant/
│   ├── backend/            # FastAPI backend (scoring, compilation, AI)
│   └── frontend/           # React frontend (editor, viewer, auth)
├── arxiv-paper-agent/
│   ├── backend/            # FastAPI backend (fetcher, scorer, scheduler)
│   └── frontend/           # React frontend (paper browser)
├── .env.example            # Environment variable template
├── CONTRIBUTING.md
├── CHANGELOG.md
└── LICENSE
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## License

[MIT](LICENSE)

---

---

# 中文文档

## 项目简介

Paper Assistant System 是一个面向学术研究人员的智能论文辅助平台，旨在提升科研写作效率和论文质量。系统由两个核心模块组成：

- **Paper Writing Assistant** — 论文编辑和评分系统，支持 LaTeX 上传、实时编译预览、智能评分和 AI 写作建议。
- **ArXiv Paper Agent** — 智能论文推荐系统，每日自动抓取 ArXiv 最新论文，通过 GLM-4 大模型进行多维度评分。

## 功能特性

### Paper Writing Assistant

- **多格式支持：** LaTeX 源文件、ZIP 项目包、PDF 文档上传
- **实时编译：** 本地 Tectonic/XeLaTeX 编译
- **双向同步：** SyncTeX 实现源码与 PDF 精确定位
- **智能评分：** 创新性、方法学、实验设计、写作清晰度、参考文献五维度评分
- **AI 助手：** 基于 GLM-4 的写作建议、语言优化、结构分析
- **用户系统：** JWT 认证、收藏管理、编辑历史

### ArXiv Paper Agent

- **自动抓取：** 定时任务每日更新 ArXiv 最新论文
- **六维度评分：** 相关性、新颖度、严谨度、影响力、可读性、社会信号
- **个性化推荐：** 可调整权重，支持分类筛选
- **可视化：** 六边形雷达图评分展示

## 快速开始

### 前置要求

- Python 3.8+
- Node.js 14+
- （可选）Tectonic 或 TexLive
- （可选）Docker & Docker Compose

### 安装步骤

```bash
# 1. 克隆仓库
git clone https://github.com/YOUR_USERNAME/paper-assistant-system.git
cd paper-assistant-system

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env 文件，至少填入 GLM_API_KEY

# 3. 启动 Paper Writing Assistant
cd paper-writing-assistant/backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m uvicorn main:app --host 0.0.0.0 --port 8627 --reload &
cd ../frontend
npm install && npm start

# 4. 启动 ArXiv Agent
cd ../../arxiv-paper-agent
./start.sh --setup
```

### 访问应用

| 服务 | 地址 |
|------|------|
| Paper Writing Assistant | http://localhost:3718 |
| ArXiv Agent | http://localhost:3003 |
| 主 API 文档 | http://localhost:8627/docs |
| ArXiv API 文档 | http://localhost:8753/docs |

## API 文档

### Paper Writing Assistant API

```
POST /upload/latex          上传 LaTeX 文件
POST /upload/project        上传 ZIP 项目包
GET  /paper/{id}/preview    获取论文 PDF 预览
POST /analyze/{id}          分析论文并返回评分
POST /compile/{id}          重新编译论文
GET  /synctex/forward       源码到 PDF 正向同步
POST /synctex/backward      PDF 到源码反向同步
POST /auth/register         用户注册
POST /auth/login            用户登录
GET  /favorites             获取用户收藏
```

### ArXiv Agent API

```
GET  /papers/daily          获取每日推荐论文
GET  /papers/history        获取历史论文（多日混排）
POST /papers/search         搜索论文
GET  /papers/{arxiv_id}     获取单篇论文详情
POST /refresh               手动触发论文抓取
POST /scoring/update-weights 更新评分权重
```

## 常见问题

**LaTeX 编译失败** — 检查语法错误，确保所有依赖文件已上传，或使用 ZIP 包上传完整项目。

**GLM-4 API 无响应** — 检查 `.env` 中的 `GLM_API_KEY` 是否正确，确认 API 额度充足。

**前端无法连接后端** — 确认后端正在运行 (`curl http://localhost:8627/health`)，检查 CORS 配置。

**ArXiv 抓取失败** — 检查网络连接，可手动触发 `curl -X POST http://localhost:8753/refresh`。

## 致谢

- [ArXiv](https://arxiv.org/) — 开放学术论文数据
- [Zhipu AI](https://open.bigmodel.cn/) — GLM-4 大语言模型
- [FastAPI](https://fastapi.tiangolo.com/) — 高性能 Web 框架
- [React](https://reactjs.org/) — 前端框架
- [Tectonic](https://tectonic-typesetting.github.io/) — 现代 LaTeX 引擎

## 许可证

[MIT](LICENSE)
