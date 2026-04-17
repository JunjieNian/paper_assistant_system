#!/bin/bash

# ArXiv Paper Agent 启动脚本

echo "=========================================="
echo "   ArXiv Paper Agent - 智能论文推荐系统"
echo "=========================================="
echo ""

# 检查是否安装了必要的工具
check_requirements() {
    echo "检查系统依赖..."

    if ! command -v python3 &> /dev/null; then
        echo "❌ Python3 未安装"
        exit 1
    fi
    echo "✅ Python3 已安装"

    if ! command -v npm &> /dev/null; then
        echo "❌ Node.js/npm 未安装"
        exit 1
    fi
    echo "✅ Node.js/npm 已安装"

    echo ""
}

# 安装后端依赖
setup_backend() {
    echo "设置后端服务..."
    cd backend

    # 创建虚拟环境
    if [ ! -d "venv" ]; then
        echo "创建Python虚拟环境..."
        python3 -m venv venv
    fi

    # 激活虚拟环境并安装依赖
    source venv/bin/activate
    echo "安装后端依赖..."
    pip install -r requirements.txt

    # 下载必要的NLTK数据
    python -c "import nltk; nltk.download('punkt'); nltk.download('stopwords')" 2>/dev/null

    cd ..
    echo "✅ 后端设置完成"
    echo ""
}

# 安装前端依赖
setup_frontend() {
    echo "设置前端服务..."
    cd frontend

    echo "安装前端依赖..."
    npm install

    cd ..
    echo "✅ 前端设置完成"
    echo ""
}

# 启动后端服务
start_backend() {
    echo "启动后端服务..."
    cd backend
    source venv/bin/activate

    # 创建数据目录
    mkdir -p data

    # 后台启动FastAPI服务
    nohup python -m uvicorn main:app --host 0.0.0.0 --port 8753 --reload > ../logs/backend.log 2>&1 &
    BACKEND_PID=$!
    echo $BACKEND_PID > ../backend.pid

    cd ..
    echo "✅ 后端服务已启动 (PID: $BACKEND_PID)"
    echo "   访问: http://localhost:8753"
    echo ""
}

# 启动前端服务
start_frontend() {
    echo "启动前端服务..."
    cd frontend

    # 后台启动React开发服务器
    nohup npm start > ../logs/frontend.log 2>&1 &
    FRONTEND_PID=$!
    echo $FRONTEND_PID > ../frontend.pid

    cd ..
    echo "✅ 前端服务已启动 (PID: $FRONTEND_PID)"
    echo "   访问: http://localhost:3001"
    echo ""
}

# 创建日志目录
mkdir -p logs

# 主流程
main() {
    check_requirements

    # 检查是否需要安装依赖
    if [ "$1" == "--setup" ] || [ ! -d "backend/venv" ] || [ ! -d "frontend/node_modules" ]; then
        echo "首次运行，安装依赖..."
        setup_backend
        setup_frontend
    fi

    # 启动服务
    start_backend
    sleep 3  # 等待后端启动
    start_frontend

    echo "=========================================="
    echo "✅ 所有服务已成功启动!"
    echo ""
    echo "📊 前端界面: http://localhost:3001"
    echo "🔧 API文档: http://localhost:8753/docs"
    echo ""
    echo "停止服务请运行: ./stop.sh"
    echo "查看日志: tail -f logs/backend.log 或 logs/frontend.log"
    echo "=========================================="
}

# 捕获退出信号
trap 'echo "正在停止服务..."; ./stop.sh; exit' INT TERM

# 执行主流程
main $@

# 保持脚本运行
if [ "$1" != "--daemon" ]; then
    echo ""
    echo "按 Ctrl+C 停止所有服务"
    tail -f /dev/null
fi