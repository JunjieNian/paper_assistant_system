"""
ArXiv论文获取和解析模块
"""
import arxiv
from datetime import datetime, timedelta
import asyncio
from typing import List, Dict, Any
import re
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class ArxivPaperFetcher:
    """ArXiv论文获取器"""

    def __init__(self, max_results: int = 100):
        self.max_results = max_results
        self.client = arxiv.Client()

    def get_today_papers(self, categories: List[str] = None, days_back: int = 1) -> List[Dict[str, Any]]:
        """
        获取最近几天的论文（改进版：迭代分页确保跨天覆盖）

        Args:
            categories: 论文分类列表，如 ['cs.AI', 'cs.CL', 'cs.LG']
            days_back: 获取过去几天的论文，默认1天
        """
        from datetime import datetime, timedelta, timezone

        # 构建查询
        if categories:
            category_query = ' OR '.join([f'cat:{cat}' for cat in categories])
            query = f'{category_query}'
        else:
            # 默认获取所有CS相关论文
            query = 'cat:cs.*'

        logger.info(f"查询ArXiv: {query}, 时间窗口: {days_back}天")

        # 创建搜索 - 使��lastUpdatedDate获取最新更新的论文
        search = arxiv.Search(
            query=query,
            max_results=self.max_results * 2,  # 获取足够多的论文以确保包含最新内容
            sort_by=arxiv.SortCriterion.LastUpdatedDate,
            sort_order=arxiv.SortOrder.Descending
        )

        # 时间窗口
        window_start = datetime.now(timezone.utc) - timedelta(days=days_back)
        target_papers = self.max_results

        # 目标：至少覆盖 max(3, days_back//5) 天
        min_dates_target = max(3, days_back // 5) if days_back > 1 else 1

        papers = []
        dates_seen = set()
        papers_per_date = {}
        checked_count = 0  # 检查过的论文总数（用于调试）

        try:
            for paper in self.client.results(search):
                checked_count += 1

                # 时区处理
                pub_dt = paper.published.replace(tzinfo=timezone.utc) if not paper.published.tzinfo else paper.published

                # 🔑 关键改进：越过窗底线就立即停止
                if pub_dt < window_start:
                    logger.info(f"✋ 到达时间窗底线: {pub_dt.date()} < {window_start.date()}，停止获取")
                    break

                # 在窗口内的论文
                pub_date = pub_dt.date()
                dates_seen.add(pub_date)

                # 统计每天的论文数
                if pub_date not in papers_per_date:
                    papers_per_date[pub_date] = 0
                papers_per_date[pub_date] += 1

                papers.append(self._parse_paper(paper))

                # 🎯 达到目标数量 + 覆盖足够天数，可以提前停止
                if len(papers) >= target_papers and len(dates_seen) >= min_dates_target:
                    logger.info(f"✅ 达到目标: {len(papers)}篇论文，覆盖{len(dates_seen)}天（目标≥{min_dates_target}天）")
                    break

                # 安全阀：避免无限循环（比如ArXiv返回了巨量的旧论文）
                if len(papers) >= target_papers * 3:
                    logger.warning(f"⚠️ 已获取{len(papers)}篇论文（目标的3倍），但只覆盖{len(dates_seen)}天，强制停止")
                    break

        except Exception as e:
            logger.error(f"❌ ArXiv API错误: {e}")

        # 详细日志
        logger.info(f"📊 获取完成: 检查了{checked_count}篇论文，收录{len(papers)}篇")
        logger.info(f"📅 日期覆盖: {len(dates_seen)}天 - {sorted(dates_seen, reverse=True)[:7]}")
        if papers_per_date:
            logger.info(f"📈 日期分布（前5天）: {dict(sorted(papers_per_date.items(), reverse=True)[:5])}")

        return papers

    def get_daily_papers(self, categories: List[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        """
        获取当天最新论文（使用LastUpdatedDate排序）

        Args:
            categories: 论文分类列表
            limit: 获取论文数量限制
        """
        from datetime import datetime, timezone

        # 构建查询
        if categories:
            category_query = ' OR '.join([f'cat:{cat}' for cat in categories])
            query = f'{category_query}'
        else:
            query = 'cat:cs.*'

        logger.info(f"获取当天最新论文: {query}, 限制: {limit}")

        # 使用LastUpdatedDate排序获取最新论文
        search = arxiv.Search(
            query=query,
            max_results=limit,
            sort_by=arxiv.SortCriterion.LastUpdatedDate,
            sort_order=arxiv.SortOrder.Descending
        )

        papers = []
        current_date = datetime.now(timezone.utc).date()

        try:
            for paper in self.client.results(search):
                # 检查是否是最近2天内的论文（避免获取太旧的论文）
                if paper.updated.tzinfo is None:
                    paper_updated = paper.updated.replace(tzinfo=timezone.utc)
                else:
                    paper_updated = paper.updated

                # 如果论文更新时间超过2天，停止获取
                if (datetime.now(timezone.utc) - paper_updated).days > 2:
                    break

                papers.append(self._parse_paper(paper))

                if len(papers) >= limit:
                    break

        except Exception as e:
            logger.error(f"获取当天论文失败: {e}")

        logger.info(f"获取当天论文完成: {len(papers)}篇")
        return papers

    def search_papers(self, query: str, max_results: int = 50) -> List[Dict[str, Any]]:
        """
        搜索论文

        Args:
            query: 搜索查询
            max_results: 最大结果数
        """
        search = arxiv.Search(
            query=query,
            max_results=max_results,
            sort_by=arxiv.SortCriterion.Relevance
        )

        papers = []
        for paper in self.client.results(search):
            papers.append(self._parse_paper(paper))

        return papers

    def _parse_paper(self, paper: arxiv.Result) -> Dict[str, Any]:
        """解析论文信息"""
        # 提取代码链接
        code_links = self._extract_code_links(paper.summary)

        # 检测关键特征
        features = self._extract_features(paper.summary)

        return {
            'arxiv_id': paper.entry_id.split('/')[-1],
            'title': paper.title,
            'abstract': paper.summary,
            'authors': [author.name for author in paper.authors],
            'categories': paper.categories,
            'primary_category': paper.primary_category,
            'published': paper.published.isoformat(),
            'updated': paper.updated.isoformat() if paper.updated else None,
            'pdf_url': paper.pdf_url,
            'html_url': paper.entry_id,
            'entry_id': paper.entry_id,  # 添加entry_id字段，与数据库字段保持一致
            'version': self._extract_version(paper.entry_id),
            'features': {
                'has_code': len(code_links) > 0,
                'code_links': code_links,
                'has_ablation': features['has_ablation'],
                'has_statistics': features['has_statistics'],
                'has_ethics': features['has_ethics'],
                'application_keywords': features['application_keywords'],
                'is_cross_category': len(paper.categories) > 1,
                'title_length': len(paper.title),
                'abstract_length': len(paper.summary.split())
            }
        }

    def _extract_code_links(self, text: str) -> List[str]:
        """提取代码链接"""
        patterns = [
            r'https?://github\.com/[\w\-/]+',
            r'https?://gitlab\.com/[\w\-/]+',
            r'https?://huggingface\.co/[\w\-/]+',
            r'https?://paperswithcode\.com/[\w\-/]+'
        ]

        links = []
        for pattern in patterns:
            links.extend(re.findall(pattern, text, re.IGNORECASE))

        return list(set(links))

    def _extract_features(self, text: str) -> Dict[str, Any]:
        """提取论文特征"""
        text_lower = text.lower()

        # 检测消融实验
        ablation_keywords = ['ablation', 'ablative', 'ablations']
        has_ablation = any(kw in text_lower for kw in ablation_keywords)

        # 检测统计信息
        stat_patterns = [
            r'p\s*[<>=]\s*0\.\d+',
            r'confidence interval',
            r'standard deviation',
            r'statistical significance'
        ]
        has_statistics = any(re.search(pattern, text_lower) for pattern in stat_patterns)

        # 检测伦理相关
        ethics_keywords = ['ethic', 'safety', 'limitation', 'broader impact', 'privacy', 'bias', 'fairness']
        has_ethics = any(kw in text_lower for kw in ethics_keywords)

        # 应用关键词
        app_keywords = [
            'clinical', 'medical', 'industrial', 'production',
            'real-world', 'deployment', 'case study', 'application'
        ]
        app_count = sum(1 for kw in app_keywords if kw in text_lower)

        return {
            'has_ablation': has_ablation,
            'has_statistics': has_statistics,
            'has_ethics': has_ethics,
            'application_keywords': app_count
        }

    def _extract_version(self, entry_id: str) -> str:
        """提取论文版本号"""
        match = re.search(r'v(\d+)$', entry_id)
        return f"v{match.group(1)}" if match else "v1"