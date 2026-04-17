"""
论文缓存服务
每日自动抓取ArXiv论文并缓存，支持按天数范围查询
"""
import logging
import requests
import json
from datetime import date, datetime, timedelta
from typing import Any, Dict, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session
from database import DailyPaperCache
from glm_client import GLMClient

logger = logging.getLogger(__name__)


class PaperCacheService:
    """论文缓存服务"""

    def __init__(self, arxiv_agent_url: str, score_threshold: float = 0.70):
        """
        Args:
            arxiv_agent_url: ArXiv Agent服务的URL
            score_threshold: 缓存论文的最低分数阈值，只缓存高分论文
        """
        self.arxiv_agent_url = arxiv_agent_url
        self.score_threshold = score_threshold
        self.glm_client = GLMClient()
        self.analysis_cache = {}
        logger.info(f"论文缓存服务初始化完成，分数阈值: {score_threshold}")

    def _generate_analysis(self, paper: Dict[str, Any]) -> Optional[str]:
        """生成论文详细分析，失败返回None"""
        if not self.glm_client or not getattr(self.glm_client, "api_key", None):
            logger.debug("GLM API密钥未配置，跳过详细分析生成")
            return None

        arxiv_id = paper.get('id') or paper.get('arxiv_id')
        if not arxiv_id:
            logger.debug("论文缺少arxiv_id，跳过详细分析生成")
            return None
        if arxiv_id in self.analysis_cache:
            return self.analysis_cache[arxiv_id]

        existing_analysis = paper.get('analysis')
        if existing_analysis:
            self.analysis_cache[arxiv_id] = existing_analysis
            return existing_analysis

        try:
            authors = paper.get('authors')
            if isinstance(authors, str):
                try:
                    authors = json.loads(authors)
                except Exception:
                    authors = [authors]

            result = self.glm_client.analyze_arxiv_paper(
                title=paper.get('title', ''),
                abstract=paper.get('abstract', ''),
                authors=authors
            )

            if result.get('success') and result.get('analysis'):
                analysis_text = result['analysis']
                self.analysis_cache[arxiv_id] = analysis_text
                return analysis_text

            logger.warning(f"未能生成论文分析: {arxiv_id} - {result.get('analysis')}")
        except Exception as e:
            logger.error(f"生成论文分析失败: {arxiv_id} - {e}")

        self.analysis_cache[arxiv_id] = None
        return None

    def generate_analysis_for_paper(self, paper: Dict[str, Any]) -> Optional[str]:
        """对外暴露的生成分析接口"""
        return self._generate_analysis(paper)

    def update_daily_cache(self, db: Session, target_date: date = None) -> dict:
        """
        更新指定日期的论文缓存

        Args:
            db: 数据库会话
            target_date: 目标日期，默认为今天

        Returns:
            dict: 包含成功/失败信息和统计数据
        """
        if target_date is None:
            target_date = date.today()

        logger.info(f"开始更新 {target_date} 的论文缓存...")

        try:
            # 从ArXiv Agent获取当天论文
            # 超时设置为180秒（3分钟），因为ArXiv Agent需要时间进行GLM评分
            response = requests.get(
                f"{self.arxiv_agent_url}/papers/daily",
                params={"limit": 100, "days": 1},  # 只获取最近1天
                timeout=180
            )

            if response.status_code != 200:
                return {
                    "success": False,
                    "error": f"ArXiv Agent返回状态码: {response.status_code}",
                    "date": str(target_date)
                }

            data = response.json()
            papers = data.get('papers', [])

            if not papers:
                return {
                    "success": True,
                    "message": "没有新论文",
                    "date": str(target_date),
                    "cached_count": 0
                }

            # 检查是否已缓存该日期的论文
            existing_count = db.query(DailyPaperCache).filter(
                DailyPaperCache.cache_date == target_date
            ).count()

            if existing_count > 0:
                logger.info(f"{target_date} 已有 {existing_count} 篇缓存论文，将进行更新")
                # 删除旧缓存
                db.query(DailyPaperCache).filter(
                    DailyPaperCache.cache_date == target_date
                ).delete()
                db.commit()

            # 缓存新论文（只缓存高分论文）
            cached_count = 0
            skipped_count = 0
            for paper in papers:
                try:
                    final_score = paper.get('final_score', 0.0)

                    # 只缓存分数达到阈值的论文
                    if final_score < self.score_threshold:
                        skipped_count += 1
                        continue

                    analysis_text = self._generate_analysis(paper)
                    analysis_time = None
                    if analysis_text:
                        analysis_time_str = paper.get('analysis_generated_at') or paper.get('analysis_time')
                        if analysis_time_str:
                            try:
                                analysis_time = datetime.fromisoformat(analysis_time_str.replace('Z', '+00:00'))
                            except Exception:
                                analysis_time = None
                        if analysis_time is None:
                            analysis_time = datetime.utcnow()

                    cache_entry = DailyPaperCache(
                        arxiv_id=paper.get('id') or paper.get('arxiv_id', f"paper_{cached_count}"),
                        title=paper.get('title', ''),
                        authors=json.dumps(paper.get('authors', [])),
                        abstract=paper.get('abstract', ''),
                        categories=paper.get('categories', [''])[0] if isinstance(paper.get('categories'), list) else paper.get('categories', ''),
                        published=paper.get('published', ''),
                        updated=paper.get('updated', ''),
                        pdf_url=paper.get('pdf_url', ''),
                        entry_id=paper.get('entry_id') or paper.get('html_url', ''),  # 兼容html_url字段
                        scores=json.dumps(paper.get('scores', {})),
                        final_score=final_score,
                        analysis=analysis_text,
                        analysis_generated_at=analysis_time,
                        cache_date=target_date
                    )
                    db.add(cache_entry)
                    cached_count += 1
                except Exception as e:
                    logger.error(f"缓存论文失败: {e}")
                    continue

            db.commit()

            logger.info(f"成功缓存 {target_date} 的 {cached_count} 篇高分论文（跳过 {skipped_count} 篇低分论文）")

            return {
                "success": True,
                "message": f"成功缓存 {cached_count} 篇高分论文（跳过 {skipped_count} 篇低分论文）",
                "date": str(target_date),
                "cached_count": cached_count,
                "skipped_count": skipped_count,
                "score_threshold": self.score_threshold
            }

        except requests.exceptions.Timeout:
            return {
                "success": False,
                "error": "ArXiv Agent请求超时",
                "date": str(target_date)
            }
        except Exception as e:
            logger.error(f"更新缓存失败: {e}")
            return {
                "success": False,
                "error": str(e),
                "date": str(target_date)
            }

    def initialize_cache(self, db: Session, days: int = 30) -> dict:
        """
        初始化缓存，从ArXiv Agent一次性获取过去N天的论文

        Args:
            db: 数据库会话
            days: 要初始化的天数

        Returns:
            dict: 包含成功/失败信息和统计数据
        """
        logger.info(f"开始初始化缓存，获取过去 {days} 天的论文...")

        try:
            # 从ArXiv Agent获取过去N天的论文（限制100以避免422错误）
            # 超时设置为180秒（3分钟），因为ArXiv Agent需要时间进行GLM评分
            response = requests.get(
                f"{self.arxiv_agent_url}/papers/daily",
                params={"limit": 100, "days": days},
                timeout=180
            )

            if response.status_code != 200:
                return {
                    "success": False,
                    "error": f"ArXiv Agent返回状态码: {response.status_code}"
                }

            data = response.json()
            papers = data.get('papers', [])

            if not papers:
                return {
                    "success": True,
                    "message": "没有论文数据",
                    "cached_count": 0
                }

            # 按日期分组论文（根据published日期）
            from collections import defaultdict
            papers_by_date = defaultdict(list)

            for paper in papers:
                # 尝试从published或updated字段提取日期
                date_str = paper.get('published') or paper.get('updated', '')
                if date_str:
                    try:
                        # 解析日期（假设格式为 YYYY-MM-DD 或 YYYY-MM-DDTHH:MM:SS）
                        paper_date = date.fromisoformat(date_str.split('T')[0])
                    except:
                        # 如果解析失败，使用今天的日期
                        paper_date = date.today()
                else:
                    paper_date = date.today()

                papers_by_date[paper_date].append(paper)

            # 按日期缓存论文（只缓存高分论文）
            total_cached = 0
            total_skipped = 0
            dates_updated = []

            for cache_date, date_papers in papers_by_date.items():
                # 删除该日期的旧缓存
                db.query(DailyPaperCache).filter(
                    DailyPaperCache.cache_date == cache_date
                ).delete()

                # 缓存新论文
                cached_count = 0
                skipped_count = 0
                for paper in date_papers:
                    try:
                        final_score = paper.get('final_score', 0.0)

                        # 只缓存分数达到阈值的论文
                        if final_score < self.score_threshold:
                            skipped_count += 1
                            continue

                        analysis_text = self._generate_analysis(paper)
                        analysis_time = None
                        if analysis_text:
                            analysis_time_str = paper.get('analysis_generated_at') or paper.get('analysis_time')
                            if analysis_time_str:
                                try:
                                    analysis_time = datetime.fromisoformat(analysis_time_str.replace('Z', '+00:00'))
                                except Exception:
                                    analysis_time = None
                            if analysis_time is None:
                                analysis_time = datetime.utcnow()

                        cache_entry = DailyPaperCache(
                            arxiv_id=paper.get('id') or paper.get('arxiv_id', f"paper_{cached_count}"),
                            title=paper.get('title', ''),
                            authors=json.dumps(paper.get('authors', [])),
                            abstract=paper.get('abstract', ''),
                            categories=paper.get('categories', [''])[0] if isinstance(paper.get('categories'), list) else paper.get('categories', ''),
                            published=paper.get('published', ''),
                            updated=paper.get('updated', ''),
                            pdf_url=paper.get('pdf_url', ''),
                            entry_id=paper.get('entry_id') or paper.get('html_url', ''),  # 兼容html_url字段
                            scores=json.dumps(paper.get('scores', {})),
                            final_score=final_score,
                            analysis=analysis_text,
                            analysis_generated_at=analysis_time,
                            cache_date=cache_date
                        )
                        db.add(cache_entry)
                        cached_count += 1
                    except Exception as e:
                        logger.error(f"缓存论文失败: {e}")
                        continue

                total_cached += cached_count
                total_skipped += skipped_count
                dates_updated.append(str(cache_date))
                logger.info(f"缓存 {cache_date} 的 {cached_count} 篇高分论文（跳过 {skipped_count} 篇低分论文）")

            db.commit()

            logger.info(f"初始化完成，共缓存 {total_cached} 篇高分论文（跳过 {total_skipped} 篇低分论文），涵盖 {len(dates_updated)} 个日期")

            return {
                "success": True,
                "message": f"成功初始化缓存，共 {total_cached} 篇高分论文（跳过 {total_skipped} 篇低分论文）",
                "cached_count": total_cached,
                "skipped_count": total_skipped,
                "score_threshold": self.score_threshold,
                "dates_count": len(dates_updated),
                "dates": dates_updated
            }

        except requests.exceptions.Timeout:
            return {
                "success": False,
                "error": "ArXiv Agent请求超时"
            }
        except Exception as e:
            logger.error(f"初始化缓存失败: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def get_cached_papers(
        self,
        db: Session,
        days: int = 3,
        limit: int = 20,
        user_interests: list = None
    ) -> list:
        """
        从缓存中获取指定天数范围内的高分论文

        Args:
            db: 数据库会话
            days: 天数范围
            limit: 返回论文数量
            user_interests: 用户兴趣关键词列表

        Returns:
            list: 论文列表
        """
        # 计算日期范围
        end_date = date.today()
        start_date = end_date - timedelta(days=days)

        logger.info(f"[PaperCacheService] 从缓存获取论文: {start_date} 到 {end_date}")

        # 查询指定日期范围内的所有论文
        logger.info(f"[PaperCacheService] 执行数据库查询...")
        cached_papers = db.query(DailyPaperCache).filter(
            DailyPaperCache.cache_date >= start_date,
            DailyPaperCache.cache_date <= end_date
        ).all()

        logger.info(f"[PaperCacheService] 数据库返回 {len(cached_papers)} 条记录")

        if not cached_papers:
            logger.warning(f"[PaperCacheService] 缓存中没有 {start_date} 到 {end_date} 的论文")
            return []

        logger.info(f"[PaperCacheService] 从缓存中找到 {len(cached_papers)} 篇论文")

        # 转换为字典列表，并按arxiv_id去重（保留最新的cache_date）
        papers_dict = {}  # 使用字典按arxiv_id去重
        updated_entries = False
        for cache_entry in cached_papers:
            arxiv_id = cache_entry.arxiv_id

            # 如果已存在该论文，比较cache_date，保留更新的
            if arxiv_id in papers_dict:
                existing_date = papers_dict[arxiv_id]['cache_date']
                current_date = str(cache_entry.cache_date)
                if current_date <= existing_date:
                    continue  # 跳过较旧的记录

            # 安全解析categories字段
            try:
                categories = json.loads(cache_entry.categories) if cache_entry.categories else []
            except (json.JSONDecodeError, TypeError):
                # 如果解析失败，可能是字符串，尝试作为单个category处理
                categories = [cache_entry.categories] if cache_entry.categories else []

            paper = {
                'id': cache_entry.arxiv_id,
                'arxiv_id': cache_entry.arxiv_id,
                'title': cache_entry.title,
                'authors': json.loads(cache_entry.authors) if cache_entry.authors else [],
                'abstract': cache_entry.abstract,
                'categories': categories,
                'published': cache_entry.published,
                'updated': cache_entry.updated,
                'pdf_url': cache_entry.pdf_url,
                'entry_id': cache_entry.entry_id,
                'scores': json.loads(cache_entry.scores) if cache_entry.scores else {},
                'final_score': cache_entry.final_score or 0.0,
                'cache_date': str(cache_entry.cache_date)
            }

            analysis_text = cache_entry.analysis
            analysis_time = cache_entry.analysis_generated_at

            if not analysis_text:
                generated_analysis = self._generate_analysis(paper)
                if generated_analysis:
                    cache_entry.analysis = generated_analysis
                    cache_entry.analysis_generated_at = datetime.utcnow()
                    analysis_text = generated_analysis
                    analysis_time = cache_entry.analysis_generated_at
                    updated_entries = True

            paper['analysis'] = analysis_text
            paper['analysis_generated_at'] = analysis_time.isoformat() if analysis_time else None
            papers_dict[arxiv_id] = paper

        if updated_entries:
            db.commit()

        # 转换为列表
        papers = list(papers_dict.values())
        logger.info(f"[PaperCacheService] 去重后剩余 {len(papers)} 篇论文")

        # 过滤低分论文（final_score < 0.80）
        min_score = 0.80
        papers = [p for p in papers if p.get('final_score', 0) >= min_score]
        logger.info(f"[PaperCacheService] 过滤低于{min_score*100:.0f}分的论文后剩余 {len(papers)} 篇")

        # 如果有用户兴趣，过滤并排序相关论文
        if user_interests and papers:
            logger.info(f"根据用户兴趣过滤论文: {user_interests}")

            # 第一步：过滤出相关论文
            relevant_papers = []
            for paper in papers:
                title_abstract = (paper.get('title', '') + ' ' + paper.get('abstract', '')).lower()

                # 检查是否包含任意一个兴趣关键词
                is_relevant = False
                match_count = 0
                relevance_boost = 0.0

                for interest in user_interests:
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
                    # 初始化ranking_score为final_score
                    paper['ranking_score'] = paper.get('final_score', 0)

                    # 使用ranking_score用于排序，保持final_score为原始分数（显示用）
                    if relevance_boost > 0 and paper.get('final_score') is not None:
                        old_score = paper['final_score']
                        # 降低加分幅度，避免过度加分
                        adjusted_boost = relevance_boost * 0.4  # 将加分幅度降低到原来的40%
                        new_ranking_score = min(1.0, paper['ranking_score'] + adjusted_boost)
                        paper['ranking_score'] = new_ranking_score
                        paper['relevance_boost'] = adjusted_boost  # 记录实际加成值
                        paper['matched_interests'] = match_count  # 记录匹配的兴趣数量
                        logger.info(f"论文 '{paper.get('title', '')[:50]}...' 匹配{match_count}个兴趣，"
                                  f"显示分={old_score:.3f}, 排序分={new_ranking_score:.3f} (+{adjusted_boost:.3f})")

                    relevant_papers.append(paper)

            # 替换为过滤后的论文列表
            papers = relevant_papers
            logger.info(f"过滤后剩余 {len(papers)} 篇相关论文")
        else:
            # 没有用户兴趣时，ranking_score = final_score
            for paper in papers:
                paper['ranking_score'] = paper.get('final_score', 0)

        # 使用ranking_score排序（如果有），否则使用final_score
        papers.sort(key=lambda x: x.get('ranking_score', x.get('final_score', 0)), reverse=True)

        # 添加排名
        for i, paper in enumerate(papers[:limit]):
            paper['rank'] = i + 1

        return papers[:limit]

    def backfill_analysis(self, db: Session, batch_size: int = 20) -> dict:
        """为缺少详细分析的缓存论文补全分析内容"""
        if not self.glm_client or not getattr(self.glm_client, "api_key", None):
            return {
                "success": False,
                "message": "GLM API密钥未配置，无法生成分析"
            }

        missing_entries = db.query(DailyPaperCache).filter(
            or_(DailyPaperCache.analysis.is_(None), DailyPaperCache.analysis == '')
        ).order_by(DailyPaperCache.cache_date.desc()).all()

        if not missing_entries:
            return {
                "success": True,
                "message": "所有论文均已有详细分析",
                "processed": 0,
                "updated": 0
            }

        updated = 0
        processed = 0

        for entry in missing_entries:
            processed += 1

            paper_payload = {
                'arxiv_id': entry.arxiv_id,
                'title': entry.title,
                'abstract': entry.abstract,
                'authors': json.loads(entry.authors) if entry.authors else []
            }

            analysis_text = self._generate_analysis(paper_payload)
            if analysis_text:
                entry.analysis = analysis_text
                entry.analysis_generated_at = datetime.utcnow()
                updated += 1

            if processed % batch_size == 0:
                db.commit()

        db.commit()

        return {
            "success": True,
            "message": "详细分析补全完成",
            "processed": processed,
            "updated": updated
        }

    def get_cache_stats(self, db: Session, days: int = 30) -> dict:
        """
        获取缓存统计信息

        Args:
            db: 数据库会话
            days: 统计天数范围

        Returns:
            dict: 统计信息
        """
        end_date = date.today()
        start_date = end_date - timedelta(days=days)

        # 查询每天的论文数量
        daily_counts = {}
        for i in range(days + 1):
            check_date = start_date + timedelta(days=i)
            count = db.query(DailyPaperCache).filter(
                DailyPaperCache.cache_date == check_date
            ).count()
            daily_counts[str(check_date)] = count

        total_papers = sum(daily_counts.values())

        return {
            "total_papers": total_papers,
            "days_range": days,
            "start_date": str(start_date),
            "end_date": str(end_date),
            "daily_counts": daily_counts
        }
