"""
ArXiv论文推荐系统后端API
"""
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta, timezone
import asyncio
import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
import json
import os
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

from paper_fetcher import ArxivPaperFetcher
from scoring_engine import PaperScoringEngine
from glm_client import GLMClient
import urllib.request
import urllib.error

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# PDF缓存目录
PDF_CACHE_DIR = "cache/pdfs"
os.makedirs(PDF_CACHE_DIR, exist_ok=True)


def download_paper_pdf(arxiv_id: str, pdf_url: str = None) -> bool:
    """
    下载论文PDF到本地缓存

    Args:
        arxiv_id: ArXiv论文ID
        pdf_url: PDF URL（可选，如果不提供则从arxiv_id构建）

    Returns:
        是否下载成功
    """
    pdf_path = os.path.join(PDF_CACHE_DIR, f"{arxiv_id}.pdf")

    # 如果文件已存在，跳过下载
    if os.path.exists(pdf_path):
        return True

    # 构建PDF URL
    if not pdf_url:
        pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"

    try:
        logger.info(f"下载PDF: {arxiv_id}")
        urllib.request.urlretrieve(pdf_url, pdf_path)
        logger.info(f"✅ PDF下载成功: {arxiv_id}")
        return True
    except urllib.error.URLError as e:
        logger.warning(f"⚠️ PDF下载失败: {arxiv_id}, 错误: {e}")
        return False
    except Exception as e:
        logger.error(f"❌ PDF下载异常: {arxiv_id}, 错误: {e}")
        return False


def _generate_paper_analysis(paper: Dict[str, Any]) -> Optional[str]:
    """为论文生成详细分析文本"""
    if not glm_detail_client or not getattr(glm_detail_client, "api_key", None):
        return None

    arxiv_id = paper.get('arxiv_id') or paper.get('id')
    if not arxiv_id:
        return None

    if arxiv_id in analysis_cache:
        return analysis_cache[arxiv_id]

    try:
        authors = paper.get('authors')
        if isinstance(authors, str):
            try:
                authors = json.loads(authors)
            except Exception:
                authors = [authors]

        result = glm_detail_client.analyze_arxiv_paper(
            title=paper.get('title', ''),
            abstract=paper.get('abstract', ''),
            authors=authors
        )

        if result.get('success') and result.get('analysis'):
            analysis_cache[arxiv_id] = result['analysis']
            return result['analysis']

        logger.warning(f"未能生成论文分析: {arxiv_id} - {result.get('analysis')}")
    except Exception as e:
        logger.error(f"生成论文分析失败: {arxiv_id} - {e}")

    analysis_cache[arxiv_id] = None
    return None


def _attach_analysis_to_papers(papers: List[Dict[str, Any]]) -> None:
    """为论文列表附加详细分析"""
    for paper in papers:
        # 如果论文已经有analysis，跳过（保留已有的）
        if paper.get('analysis'):
            continue

        # 如果没有analysis，尝试从缓存中获取或生成新的
        arxiv_id = paper.get('arxiv_id') or paper.get('id')
        if arxiv_id and arxiv_id in analysis_cache:
            # 从内存缓存中获取
            paper['analysis'] = analysis_cache[arxiv_id]
            continue

        # 如果没有GLM client，跳过生成
        if not glm_detail_client or not getattr(glm_detail_client, "api_key", None):
            continue

        # 生成新的分析
        analysis_text = _generate_paper_analysis(paper)
        if analysis_text:
            paper['analysis'] = analysis_text
            paper['analysis_generated_at'] = datetime.now(timezone.utc).isoformat()

# 创建FastAPI应用
app = FastAPI(
    title="ArXiv Paper Agent API",
    description="智能论文推荐系统API",
    version="1.0.0"
)

# 配置CORS
frontend_url = os.getenv("FRONTEND_URL", "http://localhost:3003")
cors_origins = [
    frontend_url,
    "http://localhost:3718",
    "http://localhost:3000",
    "http://localhost:3001",
    "http://localhost:3003",
    "http://127.0.0.1:3718",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:3001",
    "http://127.0.0.1:3003",
]

# 从环境变量添加额外的CORS源（逗号分隔）
extra_origins = os.getenv("EXTRA_CORS_ORIGINS", "")
if extra_origins:
    cors_origins.extend([o.strip() for o in extra_origins.split(",") if o.strip()])

# 开发环境允许所有源
if os.getenv("ENV") == "development":
    cors_origins = ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins if cors_origins != ["*"] else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],  # 添加这行以暴露所有响应头
)

# 初始化组件
paper_fetcher = ArxivPaperFetcher(max_results=100)
scoring_engine = PaperScoringEngine()
glm_detail_client = GLMClient()
analysis_cache: Dict[str, Optional[str]] = {}

# 缓存存储
CACHE_FILE = "data/papers_cache.json"
papers_cache = {
    "daily_papers": [],
    "last_update": None,
    "scored_papers": [],
    "days_back": 14  # 默认14天，确保足够的日期覆盖
}


class UserInterests(BaseModel):
    """用户兴趣模型"""
    keywords: List[str] = Field(default=[], description="兴趣关键词")
    categories: List[str] = Field(default=[], description="关注的分类")


class WeightAdjustment(BaseModel):
    """权重调整模型"""
    relevance: float = Field(default=0.35, ge=0, le=1)
    novelty: float = Field(default=0.15, ge=0, le=1)
    rigor: float = Field(default=0.20, ge=0, le=1)
    impact: float = Field(default=0.15, ge=0, le=1)
    readability: float = Field(default=0.10, ge=0, le=1)
    social: float = Field(default=0.05, ge=0, le=1)


class PaperScoreRequest(BaseModel):
    """论文评分请求"""
    papers: Optional[List[Dict[str, Any]]] = None
    user_interests: Optional[List[str]] = None
    weights: Optional[Dict[str, float]] = None


def load_cache():
    """加载缓存"""
    global papers_cache, analysis_cache
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                papers_cache = json.load(f)
                # 转换日期字符串
                if papers_cache.get('last_update'):
                    papers_cache['last_update'] = datetime.fromisoformat(
                        papers_cache['last_update']
                    )

                # 恢复分析缓存
                for paper in papers_cache.get('daily_papers', []):
                    arxiv_id = paper.get('arxiv_id') or paper.get('id')
                    if arxiv_id and paper.get('analysis'):
                        analysis_cache[arxiv_id] = paper['analysis']

                # 为没有详情的论文补充详情分析
                logger.info("检查缓存论文的详细分析...")
                papers_without_analysis = [p for p in papers_cache.get('daily_papers', []) if not p.get('analysis')]
                if papers_without_analysis:
                    logger.info(f"发现 {len(papers_without_analysis)} 篇论文缺少详细分析，开始补充...")
                    _attach_analysis_to_papers(papers_without_analysis)
                    save_cache()
                    logger.info(f"已为缓存论文补充详细分析")
        except Exception as e:
            logger.error(f"加载缓存失败: {e}")


def save_cache():
    """保存缓存"""
    try:
        os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
        cache_data = {
            **papers_cache,
            'last_update': papers_cache['last_update'].isoformat() if papers_cache['last_update'] else None
        }
        with open(CACHE_FILE, 'w', encoding='utf-8') as f:
            json.dump(cache_data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"保存缓存失败: {e}")


async def fetch_daily_papers(days_back: int = 14):
    """获取每日论文（定时任务）

    Args:
        days_back: 获取过去几天的论文，默认14天以确保足够的日期覆盖和多样性
    """
    global papers_cache
    try:
        logger.info(f"开始获取最近{days_back}天的论文...")

        # 默认获取AI/ML相关论文
        categories = ['cs.AI', 'cs.LG', 'cs.CL', 'cs.CV', 'cs.NE']

        # 首先获取当天最新论文
        daily_papers = paper_fetcher.get_daily_papers(categories, limit=50)

        # 然后获取历史论文（如果需要）
        if days_back > 1:
            historical_papers = paper_fetcher.get_today_papers(categories, days_back=days_back)
            # 合并并去重
            daily_ids = {p.get('arxiv_id') for p in daily_papers}
            new_papers = daily_papers + [p for p in historical_papers if p.get('arxiv_id') not in daily_ids]
        else:
            new_papers = daily_papers

        if new_papers:
            # 🔑 改进：合并新旧论文而不是覆盖
            # 获取现有论文
            existing_papers = papers_cache.get('daily_papers', [])

            # 去重：基于arxiv_id
            existing_ids = {p.get('arxiv_id') for p in existing_papers}
            papers_to_add = [p for p in new_papers if p.get('arxiv_id') not in existing_ids]

            # 合并论文
            all_papers = new_papers + [p for p in existing_papers if p.get('arxiv_id') not in {np.get('arxiv_id') for np in new_papers}]

            # 时间窗口过滤：只保留days_back天内的论文
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_back)
            filtered_papers = []
            for p in all_papers:
                try:
                    pub_date = datetime.fromisoformat(p.get('published', '').replace('Z', '+00:00'))
                    if pub_date >= cutoff_date:
                        filtered_papers.append(p)
                except:
                    # 无法解析日期的论文也保留
                    filtered_papers.append(p)

            papers_cache['daily_papers'] = filtered_papers
            papers_cache['last_update'] = datetime.now()
            papers_cache['days_back'] = days_back

            logger.info(f"📊 论文更新: 新增{len(papers_to_add)}篇, 保留{len(existing_papers)-len(papers_to_add)}篇旧论文, 总计{len(filtered_papers)}篇")

            # 为论文补充详细分析
            _attach_analysis_to_papers(filtered_papers)

            # 默认评分（对所有论文重新评分）
            scored_papers = scoring_engine.score_papers(filtered_papers)
            papers_cache['scored_papers'] = scored_papers

            save_cache()
            logger.info(f"✅ 成功获取并评分 {len(filtered_papers)} 篇论文")
        else:
            logger.warning("未获取到新论文，保持现有缓存")

    except Exception as e:
        logger.error(f"获取论文失败: {e}")


@app.on_event("startup")
async def startup_event():
    """应用启动事件"""
    # 加载缓存
    load_cache()

    # 检查是否需要刷新（考虑日期变化）
    need_refresh = False
    if not papers_cache['daily_papers'] or not papers_cache['last_update']:
        need_refresh = True
    else:
        # 检查是否已经是新的一天（使用UTC时间避免时区问题）
        now = datetime.now(timezone.utc)
        last_update = papers_cache['last_update']
        if now.date() > last_update.date():
            need_refresh = True
            logger.info(f"检测到日期变化：{last_update.date()} -> {now.date()}，刷新论文数据")

    if need_refresh:
        await fetch_daily_papers(days_back=14)  # 启动时获取14天的论文，确保有足够的日期覆盖

    # 设置定时任务（每天凌晨3点和下午3点更新）
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        fetch_daily_papers,
        'cron',
        hour='3,15',  # 凌晨3点和下午3点
        minute=0,
        id='daily_paper_fetch'
    )
    scheduler.start()
    logger.info("定时任务已启动：每天3:00和15:00更新论文")


@app.get("/")
async def root():
    """根路径"""
    return {
        "message": "ArXiv Paper Agent API",
        "version": "1.0.0",
        "endpoints": [
            "/papers/daily",
            "/papers/search",
            "/papers/score",
            "/recommendations"
        ]
    }


@app.get("/papers/daily")
async def get_daily_papers(
    limit: int = Query(10, ge=1, le=100, description="返回论文数量"),
    skip: int = Query(0, ge=0, description="跳过论文数量"),
    days: int = Query(1, ge=1, le=30, description="获取最近几天的论文（1-30天）"),
    interleave: bool = Query(True, description="是否启用跨天混排（确保多天都有论文）"),
    strategy: str = Query("balanced", description="混排策略: balanced(均衡) 或 weighted(加权)"),
    use_vision: bool = Query(False, description="是否使用视觉评分"),
    vision_model: str = Query("glm-4.5v", description="视觉模型名称"),
    text_model: str = Query("glm-4", description="文本模型名称")
):
    """
    获取最新论文（已评分排序）

    Args:
        limit: 返回论文数量
        skip: 跳过论文数量
        days: 时间跨度（天），默认1天
        interleave: 是否启用跨天混排，默认True
        strategy: 混排策略，默认balanced
        use_vision: 是否使用视觉评分
        vision_model: 视觉模型名称
        text_model: 文本模型名称
    """
    # 检查是否需要重新获取论文
    need_refresh = False
    cache_days = papers_cache.get('days_back', 2)

    if not papers_cache['scored_papers']:
        # 缓存为空，需要获取
        need_refresh = True
    elif days > cache_days:
        # 用户请求的时间跨度大于缓存，需要重新获取更多天的论文
        need_refresh = True
        logger.info(f"时间跨度增加：缓存={cache_days}天，请求={days}天，重新获取论文")

    if need_refresh:
        await fetch_daily_papers(days_back=days)

    # 从缓存中筛选符合时间范围的论文
    papers = papers_cache['scored_papers']

    # 确保缓存中的论文包含详细分析
    _attach_analysis_to_papers(papers)

    # 🎯 动态评分：检查用户请求的评分参数是否与缓存不同
    need_rescore = False
    cache_scoring_params = papers_cache.get('scoring_params', {})
    current_params = {
        'use_vision': use_vision,
        'vision_model': vision_model if use_vision else None,
        'text_model': text_model
    }

    # 如果评分参数改变，需要重新评分
    if cache_scoring_params != current_params:
        need_rescore = True
        logger.info(f"评分参数变化，触发重新评分：{cache_scoring_params} -> {current_params}")

    if need_rescore and papers_cache['daily_papers']:
        try:
            # 如果使用视觉评分，先下载前5篇论文的PDF（减少到5篇以避免超时）
            if use_vision:
                logger.info("🎯 视觉评分已启用，开始下载PDF（前5篇）...")
                download_count = 0
                for i, paper in enumerate(papers_cache['daily_papers'][:5]):  # 只下载前5篇
                    arxiv_id = paper.get('arxiv_id', '')
                    if arxiv_id and download_paper_pdf(arxiv_id):
                        download_count += 1
                    # 限流：每篇论文下载后等待0.2秒（避免被封禁）
                    if i < 4:  # 不在最后一篇后等待
                        await asyncio.sleep(0.2)
                logger.info(f"📥 PDF下载完成：成功{download_count}/5篇")

            # 使用新参数重新初始化评分引擎
            from scoring_engine import PaperScoringEngine
            glm_api_key = os.getenv("ZHIPU_API_KEY") or os.getenv("GLM_API_KEY")

            dynamic_scoring_engine = PaperScoringEngine(
                use_glm=True,
                glm_api_key=glm_api_key,
                use_vision=use_vision,
                vision_model_name=vision_model if use_vision else None
            )

            # 重新评分
            logger.info(f"开始动态评分：使用{'视觉模型' if use_vision else '文本模型'} {vision_model if use_vision else text_model}")
            papers = dynamic_scoring_engine.score_papers(papers_cache['daily_papers'])

            # 更新缓存的评分结果和参数
            papers_cache['scored_papers'] = papers
            papers_cache['scoring_params'] = current_params
            save_cache()

            logger.info(f"✅ 动态评分完成：{len(papers)}篇论文")
        except Exception as e:
            logger.error(f"❌ 动态评分失败，使用缓存评分: {e}")
            papers = papers_cache['scored_papers']

    # 新逻辑：获取最近的有论文发布的日期的论文
    if papers:
        # 提取所有论文的发布日期并去重
        paper_dates = set()
        for p in papers:
            if p.get('published'):
                try:
                    pub_date = datetime.fromisoformat(p['published'].replace('Z', '+00:00')).date()
                    paper_dates.add(pub_date)
                except:
                    pass

        if paper_dates:
            # 按日期降序排序
            sorted_dates = sorted(paper_dates, reverse=True)

            if days <= 3:
                # 最新论文（days <= 3）：只取最新的发布日期
                # 这样可以确保"最新论文"选项只显示最新一天的论文
                latest_date = sorted_dates[0]
                papers = [
                    p for p in papers
                    if p.get('published') and
                    datetime.fromisoformat(p['published'].replace('Z', '+00:00')).date() == latest_date
                ]
                logger.info(f"返回最新发布日期({latest_date})的论文: {len(papers)}篇")
            else:
                # 多天模式（days > 3）：取最近N个有论文的日期
                selected_dates = sorted_dates[:min(days, len(sorted_dates))]
                papers = [
                    p for p in papers
                    if p.get('published') and
                    datetime.fromisoformat(p['published'].replace('Z', '+00:00')).date() in selected_dates
                ]
                logger.info(f"返回最近{len(selected_dates)}个发布日期的论文: {len(papers)}篇，日期范围: {selected_dates[-1]} ~ {selected_dates[0]}")
        else:
            logger.warning("无法解析论文发布日期")

    total = len(papers)

    # 跨天混排（只在days > 3时启用，确保"最新论文"不混排）
    interleave_stats = None
    if interleave and days > 3 and papers:
        # 先分页，然后混排（避免混排所有论文）
        # 为了让分页后依然有足够的混排素材，我们先取更多的论文
        papers_to_interleave = papers[:skip + limit * 3]  # 取3倍的论文用于混排

        interleaved, interleave_stats = scoring_engine.interleave_by_date(
            papers_to_interleave,
            k=skip + limit,
            strategy=strategy
        )
        # 然后再分页
        papers = interleaved[skip:skip + limit]
        logger.info(f"启用跨天混排（{strategy}策略）")
    else:
        # 不混排，直接分页
        papers = papers[skip:skip + limit]
        if days <= 1:
            logger.info("时间跨度<=1天，跳过混排")

    # 添加日期信息以帮助调试
    if papers:
        logger.info(f"返回{len(papers)}篇论文（最近{days}天），最新发布日期: {papers[0].get('published', 'N/A')}")

    response = {
        "total": total,
        "papers": papers,
        "days": days,
        "last_update": papers_cache['last_update'].isoformat() if papers_cache['last_update'] else None,
        "current_date": datetime.now().isoformat(),
        "latest_paper_date": papers[0].get('published') if papers else None,
        "interleaved": interleave and days > 1,
        "scoring_params": current_params  # 添加当前评分参数信息
    }

    # 如果有混排统计，添加到响应中
    if interleave_stats:
        response["interleave_stats"] = interleave_stats

    return response


@app.post("/papers/search")
async def search_papers(
    query: str,
    max_results: int = Query(50, ge=1, le=200)
):
    """
    搜索论文
    """
    try:
        papers = paper_fetcher.search_papers(query, max_results)
        return {
            "query": query,
            "results": len(papers),
            "papers": papers
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"搜索失败: {str(e)}")


@app.post("/papers/score")
async def score_papers(request: PaperScoreRequest):
    """
    对论文进行评分
    """
    try:
        # 如果没有提供论文，使用缓存的每日论文
        papers = request.papers or papers_cache['daily_papers']

        if not papers:
            raise HTTPException(status_code=400, detail="没有可评分的论文")

        # 进行评分
        scored_papers = scoring_engine.score_papers(
            papers,
            user_interests=request.user_interests,
            weights=request.weights
        )

        return {
            "total": len(scored_papers),
            "papers": scored_papers
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"评分失败: {str(e)}")


@app.post("/recommendations")
async def get_recommendations(
    interests: UserInterests,
    limit: int = Query(10, ge=1, le=50),
    days: int = Query(1, ge=1, le=30, description="获取最近几天的论文（1-30天）")
):
    """
    获取个性化推荐

    Args:
        interests: 用户兴趣
        limit: 返回推荐数量
        days: 时间跨度（天），默认1天
    """
    try:
        # 检查是否需要重新获取论文
        cache_days = papers_cache.get('days_back', 2)
        if not papers_cache['daily_papers'] or days != cache_days:
            await fetch_daily_papers(days_back=days)

        papers = papers_cache['daily_papers']

        # 个性化评分
        scored_papers = scoring_engine.score_papers(
            papers,
            user_interests=interests.keywords
        )

        # 返回Top N
        recommendations = scored_papers[:limit]

        return {
            "interests": interests.dict(),
            "recommendations": recommendations,
            "total": len(recommendations),
            "days": days
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"推荐失败: {str(e)}")


@app.put("/weights")
async def adjust_weights(weights: WeightAdjustment):
    """
    调整评分权重
    """
    try:
        new_weights = weights.dict()
        normalized_weights = scoring_engine.adjust_weights(new_weights)

        # 使用新权重重新评分
        if papers_cache['daily_papers']:
            papers_cache['scored_papers'] = scoring_engine.score_papers(
                papers_cache['daily_papers']
            )
            save_cache()

        return {
            "message": "权重已更新",
            "weights": normalized_weights
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"权重调整失败: {str(e)}")


@app.get("/statistics")
async def get_statistics():
    """
    获取统计信息
    """
    if not papers_cache['daily_papers']:
        return {
            "total_papers": 0,
            "last_update": None
        }

    papers = papers_cache['daily_papers']

    # 统计各类别论文数
    category_stats = {}
    for paper in papers:
        for category in paper.get('categories', []):
            category_stats[category] = category_stats.get(category, 0) + 1

    # 统计特征
    feature_stats = {
        'with_code': sum(1 for p in papers if p.get('features', {}).get('has_code')),
        'with_ablation': sum(1 for p in papers if p.get('features', {}).get('has_ablation')),
        'with_statistics': sum(1 for p in papers if p.get('features', {}).get('has_statistics')),
        'cross_category': sum(1 for p in papers if p.get('features', {}).get('is_cross_category'))
    }

    return {
        "total_papers": len(papers),
        "last_update": papers_cache['last_update'].isoformat() if papers_cache['last_update'] else None,
        "category_distribution": category_stats,
        "feature_statistics": feature_stats
    }


@app.post("/refresh")
async def refresh_papers():
    """
    手动刷新论文数据
    """
    try:
        await fetch_daily_papers()
        return {
            "message": "论文数据已刷新",
            "papers_count": len(papers_cache['daily_papers']),
            "last_update": papers_cache['last_update'].isoformat() if papers_cache['last_update'] else None
        }
    except Exception as e:
        logger.error(f"刷新论文失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"刷新失败: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8753)
