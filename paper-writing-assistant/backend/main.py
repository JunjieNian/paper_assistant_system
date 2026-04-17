"""
论文辅助写作系统主API
整合ArXiv高分论文获取和用户论文评分功能
"""
from fastapi import FastAPI, File, UploadFile, HTTPException, Form, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
import os
import logging
import aiofiles
import uuid
import requests
import json
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

from latex_parser import LatexParser
from paper_scorer import UserPaperScorer
from glm_user_paper_scorer import GLMUserPaperScorer
from zip_handler import ZipHandler
from glm_client import GLMClient
from latex_compiler import LatexCompiler
from latex_renderer import LatexRenderer
from docker_latex_service import DockerLatexManager
from online_latex_service import TexRendererService, SourcePreviewSync
from compile_manager import CompileManager
from synctex_service import get_synctex_service

# 导入新的同步映射和AI助手模块
from syncmap import router as syncmap_router
from ai_assistant import router as ai_assistant_router

# 导入数据库和认证模块
from database import init_db, get_db, User, FavoritePaper, SessionLocal
from auth import create_access_token, get_current_user

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 创建FastAPI应用
app = FastAPI(
    title="Paper Writing Assistant API",
    description="论文辅助写作系统，集成ArXiv论文推荐和论文评分功能",
    version="1.0.0"
)

# 配置CORS
frontend_url = os.getenv("FRONTEND_URL", "http://localhost:3718")
cors_origins = [
    frontend_url,
    "http://localhost:3718",
    "http://localhost:3000",
    "http://127.0.0.1:3718",
    "http://127.0.0.1:3000",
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
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 初始化组件
latex_parser = LatexParser()
paper_scorer = UserPaperScorer()  # 保留旧的评分器作为备用
glm_paper_scorer = GLMUserPaperScorer()  # 新的GLM-4评分器
zip_handler = ZipHandler()
glm_client = GLMClient()
latex_compiler = LatexCompiler()
latex_renderer = LatexRenderer()
docker_latex_manager = DockerLatexManager()
tex_renderer_service = TexRendererService()
source_preview_sync = SourcePreviewSync()

# 初始化统一编译管理器（禁用在线编译降级，确保生成 SyncTeX）
compile_manager = CompileManager(allow_online_fallback=False)

# 初始化 SyncTeX 服务
synctex_service = get_synctex_service()

# 配置ArXiv Agent的API地址
ARXIV_AGENT_URL = os.getenv("ARXIV_AGENT_URL", "http://localhost:8753")

# 存储目录
UPLOAD_DIR = "uploads"
RENDERED_DIR = "rendered"
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(RENDERED_DIR, exist_ok=True)

# 静态文件服务
app.mount("/rendered", StaticFiles(directory=RENDERED_DIR), name="rendered")

# 注册新的路由器
app.include_router(syncmap_router)
app.include_router(ai_assistant_router)


# 导入定时任务调度器
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

# 创建定时任务调度器
scheduler = AsyncIOScheduler()

async def scheduled_cache_update():
    """定时更新论文缓存（每天凌晨4点和下午4点）"""
    logger.info("开始定时更新论文缓存...")
    try:
        db = SessionLocal()
        result = paper_cache_service.update_daily_cache(db)
        db.close()
        logger.info(f"定时缓存更新完成: {result}")
    except Exception as e:
        logger.error(f"定时缓存更新失败: {e}")

# 数据库初始化事件
@app.on_event("startup")
async def startup_event():
    """应用启动时初始化数据库"""
    init_db()
    logger.info("数据库初始化完成")

    # 启动定时任务：每天凌晨4点和下午4点更新缓存
    scheduler.add_job(
        scheduled_cache_update,
        CronTrigger(hour='4,16', minute='0'),
        id='daily_cache_update',
        name='每日论文缓存更新',
        replace_existing=True
    )
    scheduler.start()
    logger.info("定时任务已启动：每天4:00和16:00自动更新论文缓存")


# ============================================
# 认证和用户相关的 Pydantic 模型
# ============================================
class UserRegister(BaseModel):
    """用户注册请求"""
    username: str
    email: str
    password: str


class UserLogin(BaseModel):
    """用户登录请求"""
    username: str
    password: str


class AddFavoriteRequest(BaseModel):
    """添加收藏请求"""
    arxiv_id: str
    title: str
    authors: Optional[List[str]] = None
    abstract: Optional[str] = None
    categories: Optional[str] = None
    published: Optional[str] = None
    updated: Optional[str] = None
    pdf_url: Optional[str] = None
    entry_id: Optional[str] = None
    scores: Optional[Dict[str, float]] = None
    final_score: Optional[float] = None
    analysis: Optional[str] = None


class PaperAnalysisRequest(BaseModel):
    """论文分析请求"""
    use_reference_papers: bool = True
    reference_count: int = 10
    text_model: Optional[str] = "glm-4"
    use_vision: Optional[bool] = False
    vision_model: Optional[str] = "glm-4.5v"


class ParagraphImprovementRequest(BaseModel):
    """段落改进请求"""
    paragraph: str
    issue_type: str = "clarity"
    context: str = ""


@app.get("/")
async def root():
    """根路径"""
    return {
        "message": "Paper Writing Assistant API",
        "version": "1.0.0",
        "features": [
            "LaTeX论文上传和解析",
            "论文多维度评分",
            "ArXiv高分论文推荐",
            "论文对比分析",
            "改进建议生成",
            "用户认证和收藏"
        ]
    }


# ============================================
# 认证相关接口
# ============================================
@app.post("/auth/register")
async def register(user_data: UserRegister, db: Session = Depends(get_db)):
    """用户注册"""
    try:
        # 检查密码长度（bcrypt限制为72字节）
        if len(user_data.password.encode('utf-8')) > 72:
            raise HTTPException(
                status_code=400,
                detail="密码过长，请使用不超过72字节的密码（通常为72个英文字符或24个中文字符）"
            )

        # 检查用户名是否已存在
        existing_user = db.query(User).filter(User.username == user_data.username).first()
        if existing_user:
            raise HTTPException(status_code=400, detail="用户名已存在")

        # 检查邮箱是否已存在
        existing_email = db.query(User).filter(User.email == user_data.email).first()
        if existing_email:
            raise HTTPException(status_code=400, detail="邮箱已被注册")

        # 创建新用户
        new_user = User(
            username=user_data.username,
            email=user_data.email,
            hashed_password=User.hash_password(user_data.password)
        )

        db.add(new_user)
        db.commit()
        db.refresh(new_user)

        # 创建访问令牌
        access_token = create_access_token(data={"sub": new_user.username})

        logger.info(f"新用户注册: {new_user.username}")

        return {
            "success": True,
            "message": "注册成功",
            "token": access_token,
            "user": {
                "id": new_user.id,
                "username": new_user.username,
                "email": new_user.email
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"注册失败: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=f"注册失败: {str(e)}")


@app.post("/auth/login")
async def login(credentials: UserLogin, db: Session = Depends(get_db)):
    """用户登录"""
    try:
        # 查找用户
        user = db.query(User).filter(User.username == credentials.username).first()

        if not user:
            raise HTTPException(status_code=401, detail="用户名或密码错误")

        # 验证密码
        if not user.verify_password(credentials.password):
            raise HTTPException(status_code=401, detail="用户名或密码错误")

        # 创建访问令牌
        access_token = create_access_token(data={"sub": user.username})

        logger.info(f"用户登录: {user.username}")

        return {
            "success": True,
            "message": "登录成功",
            "token": access_token,
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"登录失败: {e}")
        raise HTTPException(status_code=500, detail=f"登录失败: {str(e)}")


@app.get("/auth/me")
async def get_current_user_info(current_user: User = Depends(get_current_user)):
    """获取当前用户信息"""
    return {
        "id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "created_at": current_user.created_at.isoformat() if current_user.created_at else None
    }


# ============================================
# 收藏相关接口
# ============================================
@app.get("/favorites")
async def get_favorites(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """获取用户收藏的论文列表"""
    try:
        favorites = db.query(FavoritePaper).filter(
            FavoritePaper.user_id == current_user.id
        ).order_by(FavoritePaper.favorited_at.desc()).all()

        result = []
        for fav in favorites:
            result.append({
                "id": fav.id,
                "arxiv_id": fav.arxiv_id,
                "title": fav.title,
                "authors": json.loads(fav.authors) if fav.authors else [],
                "abstract": fav.abstract,
                "categories": fav.categories,
                "published": fav.published,
                "updated": fav.updated,
                "pdf_url": fav.pdf_url,
                "entry_id": fav.entry_id,
                "scores": json.loads(fav.scores) if fav.scores else {},
                "final_score": fav.final_score,
                "analysis": fav.analysis,
                "favorited_at": fav.favorited_at.isoformat() if fav.favorited_at else None
            })

        return {
            "success": True,
            "total": len(result),
            "favorites": result
        }

    except Exception as e:
        logger.error(f"获取收藏失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取收藏失败: {str(e)}")


@app.post("/favorites")
async def add_favorite(
    paper: AddFavoriteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """添加论文到收藏"""
    try:
        # 检查是否已收藏
        existing = db.query(FavoritePaper).filter(
            FavoritePaper.user_id == current_user.id,
            FavoritePaper.arxiv_id == paper.arxiv_id
        ).first()

        if existing:
            return {
                "success": False,
                "message": "论文已在收藏夹中",
                "favorite_id": existing.id
            }

        # 创建收藏记录
        favorite = FavoritePaper(
            user_id=current_user.id,
            arxiv_id=paper.arxiv_id,
            title=paper.title,
            authors=json.dumps(paper.authors) if paper.authors else None,
            abstract=paper.abstract,
            categories=paper.categories,
            published=paper.published,
            updated=paper.updated,
            pdf_url=paper.pdf_url,
            entry_id=paper.entry_id,
            scores=json.dumps(paper.scores) if paper.scores else None,
            final_score=paper.final_score,
            analysis=paper.analysis
        )

        db.add(favorite)
        db.commit()
        db.refresh(favorite)

        logger.info(f"用户 {current_user.username} 收藏论文: {paper.title}")

        return {
            "success": True,
            "message": "收藏成功",
            "favorite_id": favorite.id
        }

    except Exception as e:
        logger.error(f"添加收藏失败: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=f"添加收藏失败: {str(e)}")


@app.delete("/favorites/{favorite_id}")
async def remove_favorite(
    favorite_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """取消收藏论文"""
    try:
        # 查找收藏记录
        favorite = db.query(FavoritePaper).filter(
            FavoritePaper.id == favorite_id,
            FavoritePaper.user_id == current_user.id
        ).first()

        if not favorite:
            raise HTTPException(status_code=404, detail="收藏记录不存在")

        db.delete(favorite)
        db.commit()

        logger.info(f"用户 {current_user.username} 取消收藏: {favorite.title}")

        return {
            "success": True,
            "message": "取消收藏成功"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"取消收藏失败: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=f"取消收藏失败: {str(e)}")


@app.post("/upload/latex")
async def upload_latex(file: UploadFile = File(...)):
    """
    上传LaTeX论文
    """
    if not file.filename.endswith('.tex'):
        raise HTTPException(status_code=400, detail="只支持.tex文件")

    try:
        # 生成唯一文件名
        file_id = str(uuid.uuid4())
        filename = f"{file_id}.tex"
        filepath = os.path.join(UPLOAD_DIR, filename)

        # 保存文件
        async with aiofiles.open(filepath, 'wb') as f:
            content = await file.read()
            await f.write(content)

        # 解析LaTeX
        latex_content = content.decode('utf-8', errors='ignore')
        parsed_paper = latex_parser.parse_latex(latex_content)
        parsed_paper['file_id'] = file_id
        parsed_paper['filename'] = file.filename

        logger.info(f"LaTeX文件上传成功: {file.filename}")

        return {
            "message": "文件上传成功",
            "file_id": file_id,
            "filename": file.filename,
            "parsed_data": parsed_paper
        }

    except Exception as e:
        logger.error(f"文件上传失败: {e}")
        raise HTTPException(status_code=500, detail=f"文件上传失败: {str(e)}")


@app.post("/upload/project")
async def upload_project(file: UploadFile = File(...)):
    """
    上传论文项目压缩包（ZIP格式，包含.tex、PDF、图片等）
    """
    if not file.filename.endswith('.zip'):
        raise HTTPException(status_code=400, detail="只支持.zip文件")

    try:
        # 生成唯一ID
        file_id = str(uuid.uuid4())
        zip_filename = f"{file_id}.zip"
        zip_path = os.path.join(UPLOAD_DIR, zip_filename)

        # 保存ZIP文件
        async with aiofiles.open(zip_path, 'wb') as f:
            content = await file.read()
            await f.write(content)

        # 解压ZIP文件
        extract_dir = os.path.join(UPLOAD_DIR, file_id)
        extract_result = zip_handler.extract_zip(zip_path, extract_dir)

        if not extract_result['success']:
            raise HTTPException(status_code=500, detail=extract_result.get('error', '解压失败'))

        # 查找主.tex文件
        main_tex_file = zip_handler.find_main_tex(extract_result['tex_files'], extract_dir)
        if not main_tex_file:
            raise HTTPException(status_code=400, detail="未找到LaTeX主文件")

        # 读取并解析主.tex文件
        main_tex_path = os.path.join(extract_dir, main_tex_file)
        with open(main_tex_path, 'r', encoding='utf-8', errors='ignore') as f:
            latex_content = f.read()

        parsed_paper = latex_parser.parse_latex(latex_content)
        parsed_paper['file_id'] = file_id
        parsed_paper['filename'] = file.filename

        # 尝试编译或使用现有PDF
        pdf_path = None
        pdf_info = None

        # 首先尝试使用统一编译管理器
        logger.info(f"尝试使用统一编译管理器编译LaTeX项目...")
        try:
            compile_result = compile_manager.compile(
                source=zip_path,
                output_dir=RENDERED_DIR,
                file_id=file_id,
                source_type='zip'
            )

            if compile_result['success']:
                if compile_result.get('type') == 'pdf':
                    pdf_path = compile_result.get('pdf_path')
                    pdf_info = {
                        'filename': f"{file_id}.pdf",
                        'path': f"rendered/{file_id}.pdf",
                        'page_count': zip_handler.get_pdf_page_count(pdf_path) if pdf_path else 0,
                        'source': 'compiled',
                        'compiler': compile_result.get('compiler', 'unknown')
                    }
                    logger.info(f"LaTeX编译成功，使用编译器: {compile_result.get('compiler')}")
                elif compile_result.get('type') == 'html':
                    # HTML渲染
                    html_path = compile_result.get('html_path')
                    pdf_info = {
                        'filename': f"{file_id}.html",
                        'path': f"rendered/{file_id}.html",
                        'source': 'html_render',
                        'compiler': 'html'
                    }
                    logger.info(f"使用HTML渲染")
        except Exception as e:
            logger.warning(f"统一编译管理器编译失败: {e}")

        # 如果编译失败，检查是否有现有PDF
        if not pdf_path and extract_result['pdf_files']:
            # 使用项目中的PDF
            pdf_file = extract_result['pdf_files'][0]
            source_pdf_path = os.path.join(extract_dir, pdf_file)
            # 复制到rendered目录
            import shutil
            dest_pdf_path = os.path.join(RENDERED_DIR, f"{file_id}.pdf")
            shutil.copy2(source_pdf_path, dest_pdf_path)
            pdf_path = dest_pdf_path
            pdf_info = {
                'filename': f"{file_id}.pdf",
                'path': f"rendered/{file_id}.pdf",
                'page_count': zip_handler.get_pdf_page_count(pdf_path),
                'source': 'existing'
            }
            logger.info(f"使用项目中的PDF: {pdf_file}")

        logger.info(f"项目上传成功: {file.filename}, 包含{extract_result['total_files']}个文件")

        return {
            "message": "项目上传成功",
            "file_id": file_id,
            "filename": file.filename,
            "project_info": {
                "total_files": extract_result['total_files'],
                "tex_files": extract_result['tex_files'],
                "pdf_files": extract_result['pdf_files'],
                "image_files": extract_result['image_files'],
                "main_tex": main_tex_file,
                "pdf_info": pdf_info
            },
            "parsed_data": parsed_paper
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"项目上传失败: {e}")
        raise HTTPException(status_code=500, detail=f"项目上传失败: {str(e)}")


@app.post("/upload/pdf")
async def upload_pdf(file: UploadFile = File(...)):
    """
    上传单独的PDF文件并进行打分
    使用ArXiv Agent的GLM打分系统（去除相关性维度）
    """
    if not file.filename.endswith('.pdf'):
        raise HTTPException(status_code=400, detail="只支持.pdf文件")

    try:
        # 生成唯一ID
        file_id = str(uuid.uuid4())
        pdf_filename = f"{file_id}.pdf"
        pdf_path = os.path.join(RENDERED_DIR, pdf_filename)

        # 保存PDF文件
        async with aiofiles.open(pdf_path, 'wb') as f:
            content = await file.read()
            await f.write(content)

        # 提取PDF文本用于打分
        try:
            import PyPDF2
            with open(pdf_path, 'rb') as pdf_file:
                pdf_reader = PyPDF2.PdfReader(pdf_file)
                text_content = []
                for page in pdf_reader.pages:
                    text_content.append(page.extract_text())

                full_text = '\n'.join(text_content)

                # 简单提取标题（第一页前100个字符）
                title = full_text[:100].strip().split('\n')[0] if full_text else file.filename

                # 尝试提取摘要（查找常见的摘要标记）
                abstract = ""
                for marker in ['Abstract', 'ABSTRACT', '摘要']:
                    if marker in full_text:
                        start_idx = full_text.index(marker) + len(marker)
                        # 取接下来的500个字符作为摘要
                        abstract = full_text[start_idx:start_idx+500].strip()
                        break

                if not abstract:
                    # 如果没有找到摘要标记，使用前500个字符
                    abstract = full_text[:500].strip()

        except Exception as e:
            logger.warning(f"PDF文本提取失败: {e}，将使用空文本")
            title = file.filename
            abstract = ""
            full_text = ""

        # 使用GLM-4进行智能打分
        scores = None
        final_score = None
        try:
            # 导入ArXiv Agent的GLMScorer
            import sys
            sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../arxiv-paper-agent/backend'))
            from glm_scorer import GLMScorer

            glm_scorer = GLMScorer()

            # 使用GLM-4全文评分
            glm_scores = glm_scorer.score_paper_full(
                title=title,
                fulltext=full_text[:8000] if full_text else abstract,
                authors=[],
                categories=[],
                arxiv_id=file_id
            )

            if glm_scores:
                scores = glm_scores

                # 去除相关性维度
                if 'relevance' in scores:
                    del scores['relevance']

                # 映射维度名称以匹配前端期望
                # 将readability映射为clarity，将social和impact的平均值作为completeness
                if 'readability' in scores:
                    scores['clarity'] = scores.pop('readability')

                # 计算completeness（使用social和impact的平均值）
                if 'social' in scores:
                    social_score = scores.pop('social')
                    scores['completeness'] = (social_score + scores.get('impact', 0.7)) / 2

                # 重新计算最终分数（不包含relevance，使用新的维度）
                score_weights = {
                    'novelty': 0.25,
                    'rigor': 0.30,
                    'clarity': 0.20,
                    'completeness': 0.15,
                    'impact': 0.10
                }
                final_score = sum(
                    scores.get(dim, 0) * score_weights.get(dim, 0)
                    for dim in score_weights.keys()
                )
                logger.info(f"GLM-4打分成功，最终分数: {final_score:.3f}")
            else:
                logger.warning("GLM-4打分返回空结果")
        except Exception as e:
            logger.warning(f"GLM-4打分失败: {e}")

        # 如果打分失败，使用默认分数
        if not scores:
            scores = {
                'novelty': 0.70,
                'rigor': 0.70,
                'clarity': 0.75,
                'completeness': 0.68,
                'impact': 0.70
            }
            final_score = 0.70

        # 获取PDF页数
        page_count = 0
        try:
            import PyPDF2
            with open(pdf_path, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                page_count = len(reader.pages)
        except:
            pass

        logger.info(f"PDF文件上传成功: {file.filename}, 页数: {page_count}")

        # 计算grade（等级）
        def get_grade(score: float) -> str:
            if score >= 0.9:
                return "A+"
            elif score >= 0.85:
                return "A"
            elif score >= 0.8:
                return "A-"
            elif score >= 0.75:
                return "B+"
            elif score >= 0.7:
                return "B"
            elif score >= 0.65:
                return "B-"
            elif score >= 0.6:
                return "C+"
            elif score >= 0.55:
                return "C"
            else:
                return "C-"

        grade = get_grade(final_score)

        # 生成strengths和weaknesses
        strengths = []
        weaknesses = []
        score_names = {
            'novelty': '研究新颖度',
            'rigor': '方法严谨度',
            'clarity': '表达清晰度',
            'completeness': '内容完整性',
            'impact': '潜在影响力'
        }

        for key, score in scores.items():
            name = score_names.get(key, key)
            if score >= 0.8:
                strengths.append(f"{name}表现优秀 ({score*100:.0f}分)")
            elif score < 0.6:
                weaknesses.append(f"{name}需要改进 ({score*100:.0f}分)")

        # 生成suggestions
        suggestions = []
        if scores.get('novelty', 0) < 0.7:
            suggestions.append({
                'category': '新颖度',
                'priority': 'high',
                'suggestion': '建议在论文中更清晰地阐述研究的创新点和与现有工作的区别。',
                'details': '可以使用"首次"、"新颖"等词汇强调创新性，并明确列出主要贡献。'
            })

        if scores.get('rigor', 0) < 0.7:
            suggestions.append({
                'category': '严谨度',
                'priority': 'high',
                'suggestion': '建议补充更详细的实验设置和消融研究，增强方法的可信度。',
                'details': '添加统计显著性检验、多次实验的平均结果和标准差。'
            })

        if scores.get('clarity', 0) < 0.7:
            suggestions.append({
                'category': '清晰度',
                'priority': 'medium',
                'suggestion': '建议优化论文结构和语言表达，提高可读性。',
                'details': '确保每个章节有清晰的主题句，使用图表辅助说明复杂概念。'
            })

        if scores.get('completeness', 0) < 0.7:
            suggestions.append({
                'category': '完整性',
                'priority': 'high',
                'suggestion': '建议补充缺失的章节内容和必要的图表。',
                'details': '确保包含完整的Introduction、Method、Experiment、Result和Conclusion章节。'
            })

        if scores.get('impact', 0) < 0.7:
            suggestions.append({
                'category': '影响力',
                'priority': 'medium',
                'suggestion': '建议强调研究的实际应用价值和潜在影响。',
                'details': '讨论研究成果如何应用于实际场景，以及对领域的潜在贡献。'
            })

        # 生成detailed_analysis
        avg_rigor_clarity = (scores.get('rigor', 0) + scores.get('clarity', 0)) / 2
        if avg_rigor_clarity >= 0.85:
            overall_quality = "优秀"
        elif avg_rigor_clarity >= 0.75:
            overall_quality = "良好"
        elif avg_rigor_clarity >= 0.65:
            overall_quality = "中等"
        else:
            overall_quality = "需改进"

        detailed_analysis = {
            'structure': {
                'sections_count': 0,  # PDF无法准确提取章节
                'word_count': len(full_text.split()) if full_text else 0,
                'has_abstract': bool(abstract),
                'figures': 0,  # PDF无法准确提取图表数量
                'tables': 0,
                'equations': 0,
                'references': 0
            },
            'scores_breakdown': scores,
            'overall_quality': overall_quality
        }

        # 生成paper_info（从parsed_data映射）
        paper_info = {
            'title': title,
            'authors': [],  # PDF无法准确提取作者
            'word_count': len(full_text.split()) if full_text else 0,
            'sections_count': 0,
            'figures': 0,
            'tables': 0,
            'references': 0
        }

        return {
            "message": "PDF上传成功",
            "file_id": file_id,
            "filename": file.filename,
            "pdf_info": {
                'filename': pdf_filename,
                'path': f"rendered/{pdf_filename}",
                'page_count': page_count,
                'source': 'uploaded'
            },
            "scores": scores,
            "final_score": final_score,
            "grade": grade,
            "strengths": strengths,
            "weaknesses": weaknesses,
            "suggestions": suggestions,
            "detailed_analysis": detailed_analysis,
            "paper_info": paper_info,
            "parsed_data": {
                "title": title,
                "abstract": abstract[:200],  # 只返回前200个字符的摘要
                "file_id": file_id,
                "filename": file.filename,
                "file_type": "pdf"
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"PDF上传失败: {e}")
        raise HTTPException(status_code=500, detail=f"PDF上传失败: {str(e)}")


@app.post("/analyze/{file_id}")
async def analyze_paper(file_id: str, request: PaperAnalysisRequest):
    """
    分析论文并给出评分和建议
    """
    try:
        latex_content = None

        # 首先检查是否为项目目录
        project_dir = os.path.join(UPLOAD_DIR, file_id)
        if os.path.exists(project_dir):
            # 查找主.tex文件
            for root, dirs, files in os.walk(project_dir):
                tex_files = [f for f in files if f.endswith('.tex')]
                for tex_file in tex_files:
                    tex_path = os.path.join(root, tex_file)
                    with open(tex_path, 'r', encoding='utf-8', errors='ignore') as f:
                        content = f.read()
                        if '\\documentclass' in content:
                            latex_content = content
                            break
                if latex_content:
                    break

            if not latex_content and tex_files:
                # 如果没找到documentclass，使用第一个.tex文件
                tex_path = os.path.join(root, tex_files[0])
                with open(tex_path, 'r', encoding='utf-8', errors='ignore') as f:
                    latex_content = f.read()

        # 如果不是项目目录，尝试单个.tex文件
        if not latex_content:
            filepath = os.path.join(UPLOAD_DIR, f"{file_id}.tex")
            if not os.path.exists(filepath):
                raise HTTPException(status_code=404, detail="文件不存在")

            with open(filepath, 'r', encoding='utf-8') as f:
                latex_content = f.read()

        # 解析论文
        parsed_paper = latex_parser.parse_latex(latex_content)

        # 获取参考论文（从ArXiv Agent）
        reference_papers = []
        if request.use_reference_papers:
            try:
                response = requests.get(
                    f"{ARXIV_AGENT_URL}/papers/daily",
                    params={"limit": request.reference_count},
                    timeout=10  # 降低超时时间到10秒
                )
                if response.status_code == 200:
                    data = response.json()
                    reference_papers = data.get('papers', [])
                    logger.info(f"获取到 {len(reference_papers)} 篇参考论文")
                else:
                    logger.warning(f"ArXiv Agent返回异常状态码: {response.status_code}")
            except requests.exceptions.Timeout:
                logger.warning(f"ArXiv Agent请求超时，将不使用参考论文进行评分")
            except requests.exceptions.ConnectionError:
                logger.warning(f"无法连接到ArXiv Agent，将不使用参考论文进行评分")
            except Exception as e:
                logger.warning(f"获取参考论文失败: {e}")

            # 即使获取参考论文失败，也继续进行分析
            if not reference_papers:
                logger.info("未获取到参考论文，将仅使用论文自身特征进行评分")

        # 评分 - 使用新的6维度GLM评分系统
        try:
            # 准备新评分器所需的参数
            title = parsed_paper.get('title', '')
            abstract = parsed_paper.get('abstract', '')
            authors = parsed_paper.get('authors', [])

            # 构建全文内容
            fulltext_content = abstract
            sections = parsed_paper.get('sections', [])
            for section in sections:
                if section.get('content'):
                    fulltext_content += "\n\n" + section.get('title', '') + "\n"
                    fulltext_content += section.get('content', '')

            # 使用新的GLM评分器
            score_result = glm_paper_scorer.score_user_paper(
                title=title,
                abstract=abstract,
                fulltext=fulltext_content,
                authors=authors,
                categories=[],  # 用户论文通常没有分类
                reference_papers=reference_papers
            )
            logger.info("使用新的GLM-4评分器成功评分")
        except Exception as e:
            logger.error(f"GLM-4评分器失败: {e}，回退到旧评分器")
            # 如果新评分器失败，回退到旧的评分器
            score_result = paper_scorer.score_user_paper(parsed_paper, reference_papers)

        # 尝试渲染PDF
        pdf_path = latex_parser.render_latex_to_pdf(
            latex_content,
            RENDERED_DIR,
            file_id
        )

        return {
            "file_id": file_id,
            "paper_info": {
                "title": parsed_paper.get('title'),
                "authors": parsed_paper.get('authors'),
                "word_count": parsed_paper.get('word_count'),
                "sections_count": len(parsed_paper.get('sections', [])),
                "figures": parsed_paper.get('figures'),
                "tables": parsed_paper.get('tables'),
                "references": parsed_paper.get('references')
            },
            "scores": score_result['scores'],
            "final_score": score_result['final_score'],
            "grade": score_result['grade'],
            "strengths": score_result['strengths'],
            "weaknesses": score_result['weaknesses'],
            "suggestions": score_result['suggestions'],
            "detailed_analysis": score_result['detailed_analysis'],
            "pdf_available": pdf_path is not None,
            "pdf_url": f"/rendered/{file_id}.pdf" if pdf_path else None,
            "reference_papers_count": len(reference_papers)
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"论文分析失败: {e}")
        raise HTTPException(status_code=500, detail=f"分析失败: {str(e)}")


@app.get("/paper/{file_id}/source")
async def get_paper_source(file_id: str):
    """获取论文LaTeX源码"""
    # 首先尝试从项目目录读取
    project_dir = os.path.join(UPLOAD_DIR, file_id)
    if os.path.exists(project_dir):
        # 递归搜索所有.tex文件
        tex_files = []
        for root, dirs, files in os.walk(project_dir):
            for f in files:
                if f.endswith('.tex'):
                    rel_path = os.path.relpath(os.path.join(root, f), project_dir)
                    tex_files.append(rel_path)

        if tex_files:
            main_tex = zip_handler.find_main_tex(tex_files, project_dir)
            if not main_tex:
                main_tex = tex_files[0]  # 如果没找到主文件，使用第一个

            filepath = os.path.join(project_dir, main_tex)
            with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                return {"source": f.read(), "is_project": True, "main_file": main_tex}

    # 否则尝试单个tex文件
    filepath = os.path.join(UPLOAD_DIR, f"{file_id}.tex")
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="文件不存在")

    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    return {"source": content, "is_project": False}


@app.get("/paper/{file_id}/pdf")
@app.head("/paper/{file_id}/pdf")
async def get_paper_pdf(file_id: str):
    """获取PDF文件（优先渲染的PDF，然后项目中的PDF）"""

    # 首先检查渲染的PDF（编译生成的）
    rendered_pdf = os.path.join(RENDERED_DIR, f"{file_id}.pdf")
    if os.path.exists(rendered_pdf):
        return FileResponse(
            rendered_pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f"inline; filename={file_id}.pdf"}
        )

    # 然后检查项目目录中的PDF (递归查找)
    project_dir = os.path.join(UPLOAD_DIR, file_id)
    if os.path.exists(project_dir):
        for root, dirs, files in os.walk(project_dir):
            pdf_files = [f for f in files if f.endswith('.pdf')]
            if pdf_files:
                pdf_path = os.path.join(root, pdf_files[0])
                # 使用inline让PDF在浏览器中显示而不是下载
                return FileResponse(
                    pdf_path,
                    media_type="application/pdf",
                    headers={"Content-Disposition": f"inline; filename={pdf_files[0]}"}
                )

    raise HTTPException(status_code=404, detail="PDF不存在")


@app.get("/paper/{file_id}/preview")
async def get_paper_preview(file_id: str, format: str = "pdf"):
    """
    获取论文的预览（优先使用在线PDF编译）

    Args:
        file_id: 文件ID
        format: 预览格式 (pdf/html)
    """
    # 获取LaTeX源码
    project_dir = os.path.join(UPLOAD_DIR, file_id)
    latex_content = None
    tex_files = []

    if os.path.exists(project_dir):
        # 递归查找.tex文件
        for root, dirs, files in os.walk(project_dir):
            for f in files:
                if f.endswith('.tex'):
                    rel_path = os.path.relpath(os.path.join(root, f), project_dir)
                    tex_files.append(rel_path)

        if tex_files:
            main_tex = zip_handler.find_main_tex(tex_files, project_dir)
            if main_tex:
                filepath = os.path.join(project_dir, main_tex)
                with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                    latex_content = f.read()
    else:
        # 检查单个.tex文件
        tex_file = os.path.join(UPLOAD_DIR, f"{file_id}.tex")
        if os.path.exists(tex_file):
            with open(tex_file, 'r', encoding='utf-8', errors='ignore') as f:
                latex_content = f.read()

    if not latex_content:
        raise HTTPException(status_code=404, detail="LaTeX源码未找到")

    # 默认尝试生成PDF
    if format == "pdf" or format == "auto":
        # 检查是否已有PDF（从ZIP中提取的或之前编译的）
        pdf_path = os.path.join(RENDERED_DIR, f"{file_id}.pdf")

        # 如果已有PDF，直接返回
        if os.path.exists(pdf_path):
            logger.info(f"Using existing PDF for {file_id}")
            return FileResponse(
                pdf_path,
                media_type="application/pdf",
                headers={"Content-Disposition": f"inline; filename={file_id}.pdf"}
            )

        # 如果没有现成的PDF，可以选择性地尝试在线编译
        # 但由于网络限制，暂时跳过在线编译，直接回退到HTML
        logger.info(f"No PDF available for {file_id}, falling back to HTML")

        # 尝试本地编译（如果可用）
        if latex_compiler.available_compiler:
            result = None
            if os.path.exists(project_dir):
                main_tex = zip_handler.find_main_tex(tex_files, project_dir) if tex_files else None
                if main_tex:
                    result = latex_compiler.compile_project(project_dir, main_tex, RENDERED_DIR, file_id)
            else:
                result = latex_compiler.compile_single_file(latex_content, RENDERED_DIR, file_id)

            if result:
                return FileResponse(
                    result,
                    media_type="application/pdf",
                    headers={"Content-Disposition": f"inline; filename={file_id}.pdf"}
                )

        # 如果PDF生成失败，回退到HTML
        logger.info(f"Falling back to HTML preview for {file_id}")
        format = "html"

    if format == "html":
        # 生成HTML预览（作为最后的备用方案）
        html_result = latex_renderer.render_to_html(latex_content, project_dir)

        # 保存HTML文件
        html_path = os.path.join(RENDERED_DIR, f"{file_id}.html")
        with open(html_path, 'w', encoding='utf-8') as f:
            f.write(html_result['html'])

        return {
            "type": "html",
            "url": f"/rendered/{file_id}.html",
            "content": html_result['content'],
            "renderer": html_result['renderer']
        }

    raise HTTPException(status_code=400, detail="不支持的格式")


@app.get("/paper/{file_id}/mapping")
async def get_source_pdf_mapping(file_id: str):
    """获取源码与PDF的段落映射信息"""
    try:
        # 获取LaTeX源码
        project_dir = os.path.join(UPLOAD_DIR, file_id)
        latex_content = None

        if os.path.exists(project_dir):
            # 递归查找.tex文件
            tex_files = []
            for root, dirs, files in os.walk(project_dir):
                for f in files:
                    if f.endswith('.tex'):
                        rel_path = os.path.relpath(os.path.join(root, f), project_dir)
                        tex_files.append(rel_path)

            if tex_files:
                main_tex = zip_handler.find_main_tex(tex_files, project_dir)
                if main_tex:
                    filepath = os.path.join(project_dir, main_tex)
                    with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                        latex_content = f.read()
        else:
            # 单个文件
            filepath = os.path.join(UPLOAD_DIR, f"{file_id}.tex")
            if os.path.exists(filepath):
                with open(filepath, 'r', encoding='utf-8') as f:
                    latex_content = f.read()

        if not latex_content:
            raise HTTPException(status_code=404, detail="源文件不存在")

        # 提取章节和位置信息
        mapping = latex_compiler.extract_sections_with_positions(latex_content)

        return {
            "file_id": file_id,
            "mapping": mapping,
            "has_pdf": os.path.exists(os.path.join(RENDERED_DIR, f"{file_id}.pdf")) or
                      os.path.exists(os.path.join(UPLOAD_DIR, file_id))
        }

    except Exception as e:
        logger.error(f"获取映射失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取映射失败: {str(e)}")


@app.get("/arxiv/papers")
async def get_arxiv_papers(
    limit: int = 10,
    days: int = 1,
    user_interests: Optional[str] = None
):
    """
    从ArXiv Agent获取高分论文
    支持用户兴趣主题，提高相关论文的评分

    Args:
        limit: 返回论文数量
        days: 时间跨度（天数）
        user_interests: 用户兴趣关键词（逗号分隔）
    """
    try:
        # 首先从ArXiv Agent获取每日论文（使用缓存，快速）
        # 根据天数动态调整超时时间：3天=15s, 7天=20s, 14天=30s, 30天=60s
        timeout_map = {3: 15, 7: 20, 14: 30, 30: 60}
        timeout = timeout_map.get(days, 20)  # 默认20秒

        try:
            response = requests.get(
                f"{ARXIV_AGENT_URL}/papers/daily",
                params={"limit": 100, "days": days},
                timeout=timeout
            )

            if response.status_code != 200:
                logger.warning(f"ArXiv Agent返回状态码: {response.status_code}")
                raise HTTPException(
                    status_code=503,
                    detail=f"ArXiv Agent服务异常（状态码{response.status_code}），请稍后再试或联系管理员"
                )
        except requests.exceptions.Timeout:
            logger.error("ArXiv Agent请求超时")
            raise HTTPException(
                status_code=504,
                detail="ArXiv Agent响应超时。可能原因：1) 服务正在初始化缓存 2) 服务负载过高。请稍后重试"
            )
        except requests.exceptions.ConnectionError:
            logger.error("无法连接到ArXiv Agent")
            raise HTTPException(
                status_code=503,
                detail="无法连接到ArXiv Agent服务。请检查服务是否正常运行，或联系管理员"
            )

        data = response.json()
        papers = data.get('papers', [])

        # 过滤低分论文（final_score < 0.80）
        min_score = 0.80
        if papers:
            original_count = len(papers)
            papers = [p for p in papers if p.get('final_score', 0) >= min_score]
            logger.info(f"过滤低于{min_score*100:.0f}分的论文: {original_count} -> {len(papers)} 篇")

        if papers:
            for paper in papers:
                # 添加 entry_id 字段（从 arxiv_id 生成）
                if not paper.get('entry_id') and paper.get('arxiv_id'):
                    # 去掉版本号（如果有）
                    arxiv_id = paper['arxiv_id'].split('v')[0]
                    paper['entry_id'] = f"https://arxiv.org/abs/{arxiv_id}"

                if not paper.get('analysis'):
                    analysis_text = paper_cache_service.generate_analysis_for_paper(paper)
                    if analysis_text:
                        paper['analysis'] = analysis_text
                        paper['analysis_generated_at'] = datetime.utcnow().isoformat()

        # 如果有用户兴趣，过滤并排序相关论文
        if user_interests and papers:
            interests_list = [kw.strip() for kw in user_interests.split(',') if kw.strip()]
            logger.info(f"根据用户兴趣过滤论文: {interests_list}")

            # 第一步：过滤出相关论文
            relevant_papers = []
            for paper in papers:
                title_abstract = (paper.get('title', '') + ' ' + paper.get('abstract', '')).lower()

                # 检查是否包含任意一个兴趣关键词
                is_relevant = False
                match_count = 0
                relevance_boost = 0.0

                for interest in interests_list:
                    if interest.lower() in title_abstract:
                        is_relevant = True
                        match_count += 1
                        # 标题中出现给予更高权重
                        if interest.lower() in paper.get('title', '').lower():
                            relevance_boost += 0.10  # 标题匹配给10分
                        else:
                            relevance_boost += 0.05  # 摘要匹配给5分

                # 只保留相关论文
                if is_relevant:
                    # 使用ranking_score用于排序，保持final_score为原始分数（显示用）
                    if paper.get('final_score') is not None:
                        # 初始化ranking_score
                        paper['ranking_score'] = paper['final_score']

                        # 如果有相关性加成，只调整ranking_score
                        if relevance_boost > 0:
                            old_score = paper['final_score']
                            # 降低加分幅度，避免过度加分
                            adjusted_boost = relevance_boost * 0.4  # 将加分幅度降低到原来的40%
                            new_ranking_score = min(1.0, paper['ranking_score'] + adjusted_boost)
                            paper['ranking_score'] = new_ranking_score
                            paper['relevance_boost'] = adjusted_boost  # 记录实际加成值
                            paper['matched_interests'] = match_count  # 记录匹配的兴趣数量
                            logger.info(f"论文 '{paper.get('title', '')[:50]}...' 匹配{match_count}个兴趣，"
                                      f"显示分={old_score:.3f}, 排序分={new_ranking_score:.3f} (+{adjusted_boost:.3f})")
                    else:
                        # 如果没有final_score，设置ranking_score为None
                        paper['ranking_score'] = None

                    relevant_papers.append(paper)

            # 替换为过滤后的论文列表
            papers = relevant_papers
            logger.info(f"过滤后剩余 {len(papers)} 篇相关论文")

            # 使用ranking_score排序（如果有），否则使用final_score
            papers.sort(key=lambda x: x.get('ranking_score', x.get('final_score', 0)), reverse=True)

            # 更新排名
            for i, paper in enumerate(papers):
                paper['rank'] = i + 1

            return {
                "total": len(papers),
                "papers": papers[:limit],
                "personalized": True,
                "interests": interests_list
            }
        else:
            # 没有用户兴趣，直接返回
            return {
                "total": data.get('total', len(papers)),
                "papers": papers[:limit],
                "personalized": False
            }

    except HTTPException:
        # 重新抛出 HTTPException
        raise
    except Exception as e:
        logger.error(f"ArXiv论文获取失败: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"获取论文失败: {str(e)}"
        )


@app.post("/arxiv/search")
async def search_arxiv_papers(query: str, max_results: int = 20):
    """
    在ArXiv中搜索论文
    """
    try:
        response = requests.post(
            f"{ARXIV_AGENT_URL}/papers/search",
            params={"query": query, "max_results": max_results},
            timeout=15  # 搜索可能需要更长时间，设置15秒
        )

        if response.status_code == 200:
            return response.json()
        else:
            logger.warning(f"ArXiv搜索失败，状态码: {response.status_code}")
            raise HTTPException(
                status_code=response.status_code,
                detail=f"ArXiv搜索服务异常（状态码{response.status_code}）"
            )
    except requests.exceptions.Timeout:
        logger.error("ArXiv搜索请求超时")
        raise HTTPException(
            status_code=504,
            detail="搜索请求超时。ArXiv搜索可能需要较长时间，请尝试缩小搜索范围或稍后重试"
        )
    except requests.exceptions.ConnectionError:
        logger.error("无法连接到ArXiv搜索服务")
        raise HTTPException(
            status_code=503,
            detail="无法连接到ArXiv搜索服务，请稍后重试或联系管理员"
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"ArXiv搜索异常: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"搜索服务异常: {str(e)}"
        )


class PaperAnalysisRequest(BaseModel):
    """论文详细分析请求"""
    title: str
    abstract: str
    authors: Optional[List[str]] = None


@app.post("/arxiv/paper/analyze")
async def analyze_arxiv_paper_details(request: PaperAnalysisRequest):
    """
    使用GLM-4分析ArXiv论文的详细信息

    Returns:
        - 中文摘要（带数学公式渲染）
        - 核心创新点
        - 学术意义
        - 潜在局限
    """
    try:
        result = glm_client.analyze_arxiv_paper(
            title=request.title,
            abstract=request.abstract,
            authors=request.authors
        )

        if result.get('success'):
            return {
                "success": True,
                "analysis": result.get('analysis'),
                "message": "分析完成"
            }
        else:
            return {
                "success": False,
                "analysis": result.get('analysis'),
                "message": "分析失败"
            }

    except Exception as e:
        logger.error(f"论文详细分析失败: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"分析失败: {str(e)}"
        )


@app.post("/compile/docker/{file_id}")
async def compile_with_docker(
    file_id: str,
    compiler_type: str = "texlive-chinese"
):
    """
    使用Docker编译LaTeX为PDF

    Args:
        file_id: 文件ID
        compiler_type: 编译器类型 (texlive-chinese, texlive-full, tectonic)
    """
    try:
        project_dir = os.path.join(UPLOAD_DIR, file_id)

        # 判断是项目还是单文件
        if os.path.exists(project_dir) and os.path.isdir(project_dir):
            # 项目模式
            # 递归查找.tex文件
            tex_files = []
            for root, dirs, files in os.walk(project_dir):
                for f in files:
                    if f.endswith('.tex'):
                        rel_path = os.path.relpath(os.path.join(root, f), project_dir)
                        tex_files.append(rel_path)

            if not tex_files:
                raise HTTPException(status_code=404, detail="No .tex files found")

            # 找到主文件
            main_tex = zip_handler.find_main_tex(tex_files, project_dir)
            if not main_tex:
                main_tex = tex_files[0]

            # 使用Docker编译
            compiler = docker_latex_manager.get_compiler(compiler_type)
            if not compiler:
                raise HTTPException(status_code=503, detail="Docker compiler not available")

            pdf_path = compiler.compile_project(
                project_dir, main_tex, RENDERED_DIR, file_id
            )

            if pdf_path:
                return {
                    "status": "success",
                    "pdf_path": f"/rendered/{file_id}.pdf",
                    "compiler": compiler_type,
                    "message": "PDF compiled successfully with Docker"
                }
            else:
                raise HTTPException(status_code=500, detail="Docker compilation failed")

        else:
            # 单文件模式
            tex_file = os.path.join(UPLOAD_DIR, f"{file_id}.tex")
            if not os.path.exists(tex_file):
                raise HTTPException(status_code=404, detail="TeX file not found")

            with open(tex_file, 'r', encoding='utf-8', errors='ignore') as f:
                tex_content = f.read()

            # 使用Docker编译
            compiler = docker_latex_manager.get_compiler(compiler_type)
            if not compiler:
                raise HTTPException(status_code=503, detail="Docker compiler not available")

            pdf_path = compiler.compile_single_file(
                tex_content, RENDERED_DIR, file_id
            )

            if pdf_path:
                return {
                    "status": "success",
                    "pdf_path": f"/rendered/{file_id}.pdf",
                    "compiler": compiler_type,
                    "message": "PDF compiled successfully with Docker"
                }
            else:
                raise HTTPException(status_code=500, detail="Docker compilation failed")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Docker compilation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/compile/online/{file_id}")
async def compile_with_online_service(
    file_id: str,
    service: str = "auto"
):
    """
    使用在线服务编译LaTeX为PDF

    Args:
        file_id: 文件ID
        service: 编译服务 (auto/latex_online/latex_cgi)
    """
    try:
        # 获取LaTeX内容
        project_dir = os.path.join(UPLOAD_DIR, file_id)
        tex_content = None

        if os.path.exists(project_dir) and os.path.isdir(project_dir):
            # 项目模式
            tex_files = []
            for root, dirs, files in os.walk(project_dir):
                for f in files:
                    if f.endswith('.tex'):
                        rel_path = os.path.relpath(os.path.join(root, f), project_dir)
                        tex_files.append(rel_path)

            if tex_files:
                main_tex = zip_handler.find_main_tex(tex_files, project_dir)
                if main_tex:
                    filepath = os.path.join(project_dir, main_tex)
                    with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                        tex_content = f.read()
        else:
            # 单文件模式
            tex_file = os.path.join(UPLOAD_DIR, f"{file_id}.tex")
            if os.path.exists(tex_file):
                with open(tex_file, 'r', encoding='utf-8', errors='ignore') as f:
                    tex_content = f.read()

        if not tex_content:
            raise HTTPException(status_code=404, detail="LaTeX content not found")

        # 使用在线服务编译
        result = tex_renderer_service.render_document(
            tex_content, RENDERED_DIR, file_id, service
        )

        if result['success']:
            # 注册同步信息
            source_preview_sync.register_document(
                file_id, tex_content, result['sync_data']
            )

            return {
                "status": "success",
                "pdf_path": f"/rendered/{file_id}.pdf",
                "service": result['service'],
                "sync_enabled": True,
                "message": f"PDF compiled successfully with {result['service']}"
            }
        else:
            raise HTTPException(status_code=500, detail="Online compilation failed")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Online compilation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/sync/source-to-preview/{file_id}")
async def sync_source_to_preview(
    file_id: str,
    line: int,
    column: int = 0,
    tex_file: str = "main.tex"
):
    """
    从源码位置同步到PDF预览位置（使用 SyncTeX）

    Args:
        file_id: 文件ID
        line: 源码行号（1-based）
        column: 源码列号（0-based，可选）
        tex_file: TeX 源文件名（相对路径）
    """
    try:
        # 查找 PDF 文件
        pdf_path = os.path.join(RENDERED_DIR, f"{file_id}.pdf")
        if not os.path.exists(pdf_path):
            raise HTTPException(status_code=404, detail="PDF file not found")

        # 如果前端没有指定 tex_file，或指定的是 main.tex，则自动检测
        if tex_file == "main.tex":
            detected_file = synctex_service.get_main_tex_file(pdf_path)
            if detected_file:
                tex_file = detected_file
                logger.info(f"Auto-detected main TeX file: {tex_file}")

        # 调用 SyncTeX 正向搜索
        result = synctex_service.forward_search(
            pdf_path=pdf_path,
            tex_file=tex_file,
            line=line,
            column=column
        )

        if result:
            return result
        else:
            raise HTTPException(status_code=404, detail="SyncTeX mapping not found")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"SyncTeX forward search error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/sync/preview-to-source/{file_id}")
async def sync_preview_to_source(
    file_id: str,
    page: int,
    x: float,
    y: float
):
    """
    从PDF预览位置同步到源码位置（使用 SyncTeX）

    Args:
        file_id: 文件ID
        page: PDF页码（1-based）
        x: PDF X坐标（pt）
        y: PDF Y坐标（pt）
    """
    try:
        # 查找 PDF 文件
        pdf_path = os.path.join(RENDERED_DIR, f"{file_id}.pdf")
        if not os.path.exists(pdf_path):
            raise HTTPException(status_code=404, detail="PDF file not found")

        # 调用 SyncTeX 反向搜索
        result = synctex_service.reverse_search(
            pdf_path=pdf_path,
            page=page,
            x=x,
            y=y
        )

        if result:
            return result
        else:
            raise HTTPException(status_code=404, detail="SyncTeX mapping not found")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"SyncTeX reverse search error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/compile/services")
async def get_available_compile_services():
    """
    获取可用的在线编译服务列表
    """
    try:
        from improved_latex_service import ImprovedTexRenderer
        service = ImprovedTexRenderer()
        return service.get_available_services()
    except Exception as e:
        return {
            'services': [],
            'error': str(e)
        }


@app.post("/compile/with-service/{file_id}")
async def compile_with_specific_service(
    file_id: str,
    service_name: str = "latexbase"
):
    """
    使用指定的在线服务编译LaTeX
    """
    # 获取LaTeX源码
    project_dir = os.path.join(UPLOAD_DIR, file_id)
    latex_content = None

    if os.path.exists(project_dir):
        tex_files = []
        for root, dirs, files in os.walk(project_dir):
            for f in files:
                if f.endswith('.tex'):
                    rel_path = os.path.relpath(os.path.join(root, f), project_dir)
                    tex_files.append(rel_path)

        if tex_files:
            main_tex = zip_handler.find_main_tex(tex_files, project_dir)
            if main_tex:
                filepath = os.path.join(project_dir, main_tex)
                with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                    latex_content = f.read()
    else:
        tex_file = os.path.join(UPLOAD_DIR, f"{file_id}.tex")
        if os.path.exists(tex_file):
            with open(tex_file, 'r', encoding='utf-8', errors='ignore') as f:
                latex_content = f.read()

    if not latex_content:
        raise HTTPException(status_code=404, detail="LaTeX源码未找到")

    try:
        from improved_latex_service import ImprovedTexRenderer
        service = ImprovedTexRenderer()

        result = service.compile_document(
            tex_content=latex_content,
            output_dir=RENDERED_DIR,
            file_id=file_id,
            preferred_service=service_name
        )

        if result['success']:
            return FileResponse(
                result['pdf_path'],
                media_type="application/pdf",
                headers={"Content-Disposition": f"inline; filename={file_id}.pdf"}
            )
        else:
            return {
                'success': False,
                'message': result.get('message', 'Compilation failed'),
                'errors': result.get('errors', [])
            }

    except Exception as e:
        logger.error(f"Service compilation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/overleaf/create-link/{file_id}")
async def create_overleaf_link(file_id: str):
    """
    创建Overleaf编辑链接
    用户可以点击链接在Overleaf中编辑文档
    """
    # 获取LaTeX源码
    latex_content = None
    project_name = f"Document_{file_id[:8]}"

    project_dir = os.path.join(UPLOAD_DIR, file_id)
    if os.path.exists(project_dir):
        tex_files = []
        for root, dirs, files in os.walk(project_dir):
            for f in files:
                if f.endswith('.tex'):
                    rel_path = os.path.relpath(os.path.join(root, f), project_dir)
                    tex_files.append(rel_path)

        if tex_files:
            main_tex = zip_handler.find_main_tex(tex_files, project_dir)
            if main_tex:
                filepath = os.path.join(project_dir, main_tex)
                with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                    latex_content = f.read()
    else:
        tex_file = os.path.join(UPLOAD_DIR, f"{file_id}.tex")
        if os.path.exists(tex_file):
            with open(tex_file, 'r', encoding='utf-8', errors='ignore') as f:
                latex_content = f.read()

    if not latex_content:
        raise HTTPException(status_code=404, detail="LaTeX源码未找到")

    try:
        from improved_latex_service import OverleafIntegration
        overleaf = OverleafIntegration()

        # 创建Overleaf链接
        overleaf_url = overleaf.create_project_link(latex_content, project_name)

        return {
            'success': True,
            'overleaf_url': overleaf_url,
            'message': '点击链接可在Overleaf中打开编辑',
            'note': '需要Overleaf账号才能使用'
        }

    except Exception as e:
        logger.error(f"Failed to create Overleaf link: {e}")
        return {
            'success': False,
            'message': str(e)
        }


@app.get("/document/outline/{file_id}")
async def get_document_outline(file_id: str):
    """获取文档大纲"""
    try:
        outline = source_preview_sync.get_outline(file_id)
        return {"outline": outline}
    except Exception as e:
        logger.error(f"Outline error: {e}")
        return {"outline": []}


@app.get("/compile/status")
async def get_compiler_status():
    """获取编译器状态信息（增强版）"""
    # 使用新的 CompileManager 获取状态
    manager_status = compile_manager.get_status()

    # 保留旧的接口兼容性
    local_status = {
        "available": latex_compiler.available_compiler is not None,
        "compiler": latex_compiler.available_compiler
    }

    docker_status = docker_latex_manager.get_status()

    return {
        "local": local_status,
        "docker": docker_status,
        "manager": manager_status,  # 新增：统一编译管理器状态
        "recommended": manager_status.get("recommended", "html")
    }


@app.post("/compile/unified/{file_id}")
async def compile_with_unified_manager(
    file_id: str,
    preferred_compiler: Optional[str] = None
):
    """
    使用统一编译管理器编译 LaTeX

    这是新的推荐编译接口，会自动选择最佳编译方案

    Args:
        file_id: 文件 ID
        preferred_compiler: 首选编译器（tectonic/texlive/online/html）
    """
    try:
        # 查找文件
        project_dir = os.path.join(UPLOAD_DIR, file_id)
        zip_path = os.path.join(UPLOAD_DIR, f"{file_id}.zip")

        source = None
        source_type = "file"

        if os.path.exists(project_dir) and os.path.isdir(project_dir):
            # 项目目录 - 需要打包成 ZIP
            import tempfile
            import zipfile
            with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as tmp:
                tmp_zip = tmp.name

            with zipfile.ZipFile(tmp_zip, 'w', zipfile.ZIP_DEFLATED) as zf:
                for root, dirs, files in os.walk(project_dir):
                    for file in files:
                        file_path = os.path.join(root, file)
                        arcname = os.path.relpath(file_path, project_dir)
                        zf.write(file_path, arcname)

            source = tmp_zip
        elif os.path.exists(zip_path):
            source = zip_path
        else:
            # 尝试单个 .tex 文件
            tex_path = os.path.join(UPLOAD_DIR, f"{file_id}.tex")
            if os.path.exists(tex_path):
                source = tex_path
            else:
                raise HTTPException(status_code=404, detail="文件不存在")

        # 使用统一编译管理器编译
        result = compile_manager.compile(
            source=source,
            output_dir=RENDERED_DIR,
            file_id=file_id,
            source_type=source_type,
            preferred_compiler=preferred_compiler
        )

        # 清理临时文件
        if source and source.endswith('.zip') and source.startswith('/tmp'):
            try:
                os.unlink(source)
            except:
                pass

        if result['success']:
            return {
                "status": "success",
                "compiler": result.get('compiler'),
                "pdf_path": result.get('pdf_path'),
                "html_path": result.get('html_path'),
                "type": result.get('type', 'pdf'),
                "message": result.get('message'),
                "tried_compilers": result.get('tried_compilers', [])
            }
        else:
            return {
                "status": "failed",
                "message": result.get('message'),
                "errors": result.get('errors', []),
                "tried_compilers": result.get('tried_compilers', [])
            }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unified compilation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/glm/suggestions/{file_id}")
async def generate_glm_suggestions(
    file_id: str,
    weakness_type: str = "general",
    section_index: int = None
):
    """
    使用GLM-4为论文生成智能修改建议

    Args:
        file_id: 论文ID
        weakness_type: 弱点类型（支持新旧维度）
                      新6维度: architecture_primitive, alignment_posttrain, reasoning_method,
                              engineering_practicality, evidence_repro, responsibility_fairness
                      旧5维度: novelty, rigor, clarity, completeness, impact
        section_index: 章节索引（可选，指定需要改进的章节）
    """
    try:
        # 读取论文内容
        project_dir = os.path.join(UPLOAD_DIR, file_id)
        filepath = None

        if os.path.exists(project_dir):
            # 递归查找所有.tex文件
            tex_files = []
            for root, dirs, files in os.walk(project_dir):
                for f in files:
                    if f.endswith('.tex'):
                        rel_path = os.path.relpath(os.path.join(root, f), project_dir)
                        tex_files.append(rel_path)

            if tex_files:
                main_tex = zip_handler.find_main_tex(tex_files, project_dir)
                if main_tex:
                    filepath = os.path.join(project_dir, main_tex)

        # 如果没找到项目文件，尝试单个.tex文件
        if not filepath:
            filepath = os.path.join(UPLOAD_DIR, f"{file_id}.tex")

        if not os.path.exists(filepath):
            raise HTTPException(status_code=404, detail="论文不存在")

        with open(filepath, 'r', encoding='utf-8') as f:
            latex_content = f.read()

        # 解析论文
        parsed_paper = latex_parser.parse_latex(latex_content)

        # 确定要分析的章节
        if section_index is not None and section_index < len(parsed_paper.get('sections', [])):
            section_content = parsed_paper['sections'][section_index].get('content', '')
        else:
            # 使用全部章节内容
            section_content = '\n\n'.join([
                s.get('content', '') for s in parsed_paper.get('sections', [])
            ])[:3000]  # 限制长度

        # 重新评分以获取实际的分数
        try:
            title = parsed_paper.get('title', '')
            abstract = parsed_paper.get('abstract', '')
            authors = parsed_paper.get('authors', [])

            # 构建全文内容
            fulltext_content = abstract
            sections = parsed_paper.get('sections', [])
            for section in sections:
                if section.get('content'):
                    fulltext_content += "\n\n" + section.get('title', '') + "\n"
                    fulltext_content += section.get('content', '')

            # 使用新的GLM评分器获取实际评分
            score_result = glm_paper_scorer.score_user_paper(
                title=title,
                abstract=abstract,
                fulltext=fulltext_content,
                authors=authors,
                categories=[],
                reference_papers=[]
            )
            score_details = score_result['scores']
            logger.info(f"获取实际评分: {score_details}")
        except Exception as e:
            logger.warning(f"无法获取实际评分: {e}，使用默认评分")
            # 回退使用旧的评分器
            try:
                score_result = paper_scorer.score_user_paper(parsed_paper, [])
                score_details = score_result['scores']
            except:
                # 如果都失败，使用默认值
                score_details = {
                    'architecture_primitive': 0.7,
                    'alignment_posttrain': 0.7,
                    'reasoning_method': 0.7,
                    'engineering_practicality': 0.7,
                    'evidence_repro': 0.7,
                    'responsibility_fairness': 0.7
                }

        suggestion = glm_client.generate_suggestions(
            paper_content=parsed_paper.get('abstract', ''),
            section_content=section_content,
            weakness_type=weakness_type,
            score_details=score_details
        )

        return {
            "file_id": file_id,
            "weakness_type": weakness_type,
            "suggestion": suggestion,
            "section_analyzed": section_index,
            "scores_used": score_details  # 返回使用的评分以便调试
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"GLM建议生成失败: {e}")
        raise HTTPException(status_code=500, detail=f"生成建议失败: {str(e)}")


@app.post("/glm/paragraph-improvement")
async def generate_paragraph_improvement(request: ParagraphImprovementRequest):
    """
    为特定段落生成改进建议和高亮位置
    """
    try:
        result = glm_client.generate_paragraph_improvements(
            paragraph=request.paragraph,
            issue_type=request.issue_type,
            context=request.context
        )
        return result
    except Exception as e:
        logger.error(f"段落改进失败: {e}")
        raise HTTPException(status_code=500, detail=f"生成失败: {str(e)}")


@app.post("/compare")
async def compare_papers(
    user_paper_id: str,
    reference_paper_ids: List[str] = None
):
    """
    对比用户论文和参考论文
    """
    # TODO: 实现详细的论文对比功能
    return {
        "message": "论文对比功能开发中",
        "user_paper_id": user_paper_id,
        "reference_count": len(reference_paper_ids) if reference_paper_ids else 0
    }


@app.get("/health")
async def health_check():
    """健康检查"""
    arxiv_status = "unknown"
    try:
        response = requests.get(f"{ARXIV_AGENT_URL}/", timeout=5)
        arxiv_status = "healthy" if response.status_code == 200 else "unhealthy"
    except:
        arxiv_status = "unreachable"

    return {
        "status": "healthy",
        "arxiv_agent": arxiv_status,
        "upload_dir": os.path.exists(UPLOAD_DIR),
        "rendered_dir": os.path.exists(RENDERED_DIR)
    }


# 添加Overleaf集成
try:
    from overleaf_integration import setup_overleaf_integration
    app = setup_overleaf_integration(app)
    logger.info("Overleaf integration enabled")
except Exception as e:
    logger.warning(f"Overleaf integration not available: {e}")

# ============================================
# 论文缓存管理接口
# ============================================
from database import DailyPaperCache
from paper_cache_service import PaperCacheService
from datetime import date, timedelta, datetime

# 初始化论文缓存服务（只缓存高分论文，阈值0.70）
paper_cache_service = PaperCacheService(ARXIV_AGENT_URL, score_threshold=0.70)


@app.post("/admin/cache/update")
async def update_paper_cache(db: Session = Depends(get_db)):
    """手动更新今日论文缓存"""
    result = paper_cache_service.update_daily_cache(db)
    return result


@app.post("/admin/cache/initialize")
async def initialize_paper_cache(days: int = 30, db: Session = Depends(get_db)):
    """初始化论文缓存，从ArXiv Agent一次性获取过去N天的论文"""
    result = paper_cache_service.initialize_cache(db, days)
    return result


@app.get("/admin/cache/stats")
async def get_cache_stats(days: int = 30, db: Session = Depends(get_db)):
    """获取缓存统计信息"""
    stats = paper_cache_service.get_cache_stats(db, days)
    return stats


@app.post("/admin/cache/backfill-analysis")
async def backfill_paper_analysis(batch_size: int = 20, db: Session = Depends(get_db)):
    """为缺少详细分析的缓存论文补全分析"""
    result = paper_cache_service.backfill_analysis(db, batch_size=batch_size)
    return result


@app.get("/arxiv/papers/cached")
async def get_cached_papers(
    limit: int = 20,
    days: int = 3,
    user_interests: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    从缓存获取论文（新接口）
    支持真正的多天聚合和高分筛选
    """
    try:
        logger.info(f"[Cached Papers API] 收到请求: limit={limit}, days={days}, user_interests={user_interests}")

        interests_list = None
        if user_interests:
            interests_list = [kw.strip() for kw in user_interests.split(',') if kw.strip()]

        logger.info(f"[Cached Papers API] 调用 paper_cache_service.get_cached_papers...")
        papers = paper_cache_service.get_cached_papers(
            db=db,
            days=days,
            limit=limit,
            user_interests=interests_list
        )

        logger.info(f"[Cached Papers API] 获取到 {len(papers)} 篇论文")

        # 调试：检查第一篇论文是否有analysis
        if papers:
            first_paper = papers[0]
            has_analysis = bool(first_paper.get('analysis'))
            logger.info(f"[Cached Papers API] 第一篇论文有analysis: {has_analysis}")
            if has_analysis:
                logger.info(f"[Cached Papers API] analysis长度: {len(first_paper['analysis'])} 字符")
                logger.info(f"[Cached Papers API] 返回前再次确认: {list(first_paper.keys())}")

        response_data = {
            "total": len(papers),
            "papers": papers,
            "personalized": interests_list is not None,
            "interests": interests_list,
            "from_cache": True
        }

        # 确保analysis字段在响应中
        return JSONResponse(content=response_data)

    except Exception as e:
        logger.error(f"从缓存获取论文失败: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"获取论文失败: {str(e)}"
        )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8627)
