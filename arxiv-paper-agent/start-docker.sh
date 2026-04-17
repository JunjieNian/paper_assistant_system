#!/bin/bash

echo "=========================================="
echo "   ArXiv Paper Agent - Docker部署"
echo "=========================================="
echo ""

# 检查Docker和Docker Compose
check_docker() {
    echo "检查Docker环境..."

    if ! command -v docker &> /dev/null; then
        echo "❌ Docker 未安装"
        echo "请访问 https://docs.docker.com/get-docker/ 安装Docker"
        exit 1
    fi
    echo "✅ Docker 已安装"

    if ! command -v docker-compose &> /dev/null; then
        # 检查是否有docker compose子命令
        if docker compose version &> /dev/null; then
            echo "✅ Docker Compose (子命令) 已安装"
            DOCKER_COMPOSE="docker compose"
        else
            echo "❌ Docker Compose 未安装"
            echo "请访问 https://docs.docker.com/compose/install/ 安装Docker Compose"
            exit 1
        fi
    else
        echo "✅ Docker Compose 已安装"
        DOCKER_COMPOSE="docker-compose"
    fi

    # 检查Docker服务是否运行
    if ! docker ps &> /dev/null; then
        echo "❌ Docker 服务未运行"
        echo "请启动Docker服务"
        exit 1
    fi
    echo "✅ Docker 服务运行中"
    echo ""
}

# 构建并启动服务
start_services() {
    echo "构建并启动服务..."
    echo ""

    # 创建数据目录
    mkdir -p data
    mkdir -p logs

    # 使用Docker Compose构建和启动
    $DOCKER_COMPOSE up --build -d

    echo ""
    echo "等待服务启动..."
    sleep 10

    # 检查服务状态
    echo ""
    echo "检查服务状态..."
    $DOCKER_COMPOSE ps

    echo ""
}

# 显示访问信息
show_info() {
    echo "=========================================="
    echo "✅ ArXiv Paper Agent 已成功启动!"
    echo ""
    echo "📊 前端界面: http://localhost:3001"
    echo "🔧 API文档: http://localhost:8000/docs"
    echo "🗄️ Redis: localhost:6379"
    echo ""
    echo "常用命令:"
    echo "  查看日志: $DOCKER_COMPOSE logs -f"
    echo "  停止服务: $DOCKER_COMPOSE down"
    echo "  重启服务: $DOCKER_COMPOSE restart"
    echo "  查看状态: $DOCKER_COMPOSE ps"
    echo "=========================================="
}

# 主流程
main() {
    check_docker
    start_services
    show_info
}

# 执行主流程
main