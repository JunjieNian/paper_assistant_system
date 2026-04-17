#!/bin/bash

echo "=========================================="
echo "   重启 Paper Writing Assistant"
echo "=========================================="
echo ""

# 停止现有服务
if [ -f service.pid ]; then
    OLD_PID=$(cat service.pid)
    if ps -p $OLD_PID > /dev/null 2>&1; then
        echo "🛑 停止旧服务 (PID: $OLD_PID)..."
        kill $OLD_PID
        sleep 2

        # 如果进程仍在运行，强制杀死
        if ps -p $OLD_PID > /dev/null 2>&1; then
            echo "   强制停止..."
            kill -9 $OLD_PID
        fi
        echo "✅ 旧服务已停止"
    else
        echo "⚠️  PID 文件存在但进程不在运行"
    fi
    rm -f service.pid
else
    echo "⚠️  未找到 PID 文件，尝试手动查找进程..."

    # 查找可能的后端进程
    BACKEND_PID=$(ps aux | grep "python.*main.py" | grep "paper-writing-assistant/backend" | grep -v grep | awk '{print $2}' | head -1)

    if [ -n "$BACKEND_PID" ]; then
        echo "🛑 找到运行中的进程 (PID: $BACKEND_PID)，停止中..."
        kill $BACKEND_PID
        sleep 2

        if ps -p $BACKEND_PID > /dev/null 2>&1; then
            kill -9 $BACKEND_PID
        fi
        echo "✅ 进程已停止"
    else
        echo "✅ 没有运行中的服务"
    fi
fi

echo ""
echo "🚀 启动新服务..."
echo ""

# 启动新服务
cd backend

# 激活虚拟环境（如果存在）
if [ -d "venv" ]; then
    source venv/bin/activate
fi

# 启动服务（后台运行）
nohup python -m uvicorn main:app --host 0.0.0.0 --port 8001 --reload > ../service.log 2>&1 &
NEW_PID=$!
echo $NEW_PID > ../service.pid

echo ""
echo "=========================================="
echo "✅ Paper Writing Assistant 已重启!"
echo ""
echo "🆔 新 PID: $NEW_PID"
echo "📊 API 文档: http://localhost:8001/docs"
echo "📝 日志文件: service.log"
echo ""
echo "查看实时日志: tail -f service.log"
echo "停止服务: kill $NEW_PID"
echo "=========================================="
echo ""

# 等待服务启动
echo "等待服务启动..."
sleep 5

# 健康检查
echo "进行健康检查..."
if curl -s http://localhost:8001/health > /dev/null 2>&1; then
    echo "✅ 服务运行正常！"

    # 显示编译器状态
    echo ""
    echo "编译器状态:"
    curl -s http://localhost:8001/compile/status 2>/dev/null | python3 -c "
import sys, json
try:
    data = json.load(sys.stdin)
    print(f\"  推荐编译器: {data.get('recommended', 'unknown')}\")
    compilers = data.get('compilers', {})
    for name, info in compilers.items():
        status = '✅' if info.get('available') else '❌'
        print(f\"  {status} {name}\")
except:
    pass
" || echo "  (无法获取编译器状态)"

    echo ""
    echo "⚠️  注意: 已启用本地编译优先策略（禁用在线编译降级）"
    echo "   这确保所有 PDF 都生成 SyncTeX 文件，提高同步准确性"
else
    echo "⚠️  健康检查失败，请查看日志: tail -f service.log"
fi

echo ""
