#!/bin/bash

echo "=========================================="
echo "   Paper Writing Assistant"
echo "   论文辅助写作系统"
echo "=========================================="
echo ""

# 检查Python
if ! command -v python3 &> /dev/null; then
    echo "❌ Python3 未安装"
    exit 1
fi
echo "✅ Python3 已安装"

cd backend

# 创建虚拟环境
if [ ! -d "venv" ]; then
    echo "创建Python虚拟环境..."
    python3 -m venv venv
fi

# 激活虚拟环境并安装依赖
source venv/bin/activate
echo "安装依赖..."
pip install -q -r requirements.txt

# 创建必要目录
mkdir -p ../uploads ../rendered

# 启动服务
echo ""
echo "启动Paper Writing Assistant..."
python -m uvicorn main:app --host 0.0.0.0 --port 8001 --reload &
PID=$!
echo $PID > ../service.pid

echo ""
echo "=========================================="
echo "✅ Paper Writing Assistant 已启动!"
echo ""
echo "📊 API文档: http://localhost:8001/docs"
echo "🔗 健康检查: http://localhost:8001/health"
echo ""
echo "确保ArXiv Agent正在运行:"
echo "   http://localhost:8000"
echo ""
echo "停止服务: kill $PID"
echo "=========================================="
echo ""

# 等待服务启动
sleep 3

# 健康检查
echo "进行健康检查..."
curl -s http://localhost:8001/health | python3 -m json.tool

echo ""
echo "服务已就绪，可以开始使用！"

# 保持脚本运行
wait $PID