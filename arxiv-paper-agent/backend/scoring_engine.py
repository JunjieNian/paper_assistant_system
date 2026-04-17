"""
多维度论文评分引擎
支持GLM-4智能评分（文本+视觉）和传统TF-IDF评分
"""
import numpy as np
from typing import List, Dict, Any, Optional, Tuple
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import MinMaxScaler
from sklearn.metrics.pairwise import cosine_similarity
import textstat
import re
import logging
import os
from glm_scorer import GLMScorer
from fulltext_extractor import get_fulltext

logger = logging.getLogger(__name__)

# 动态导入视觉评分模块
try:
    from vision_scorer import score_pdf_with_glm_vision
    VISION_SCORING_AVAILABLE = True
except ImportError:
    VISION_SCORING_AVAILABLE = False
    logger.warning("⚠️ vision_scorer模块未找到，视觉评分功能不可用")

# 动态导入GLMClient用于视觉评分
try:
    import sys
    # 尝试从paper-writing-assistant导入GLMClient
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../paper-writing-assistant/backend'))
    from glm_client import GLMClient
    GLM_CLIENT_AVAILABLE = True
except ImportError:
    GLM_CLIENT_AVAILABLE = False
    logger.warning("⚠️ GLMClient未找到，视觉评分功能不可用")


class PaperScoringEngine:
    """论文评分引擎"""

    def __init__(
        self,
        use_glm: bool = True,
        glm_api_key: str = None,
        use_vision: bool = False,
        vision_model_name: str = None
    ):
        """
        初始化评分引擎

        Args:
            use_glm: 是否使用GLM-4进行智能评分（默认True）
            glm_api_key: GLM-4 API密钥（可选）
            use_vision: 是否启用视觉评分（默认False）
            vision_model_name: 视觉模型名称（默认从环境变量VISION_MODEL_NAME读取或使用glm-4v）
        """
        # 使用TF-IDF替代sentence-transformers
        self.vectorizer = TfidfVectorizer(
            max_features=1000,
            stop_words='english',
            ngram_range=(1, 2),
            min_df=1
        )
        self.scaler = MinMaxScaler()

        # 默认权重配置（使用新的6维度）
        self.default_weights = {
            'architecture_primitive': 0.28,
            'alignment_posttrain': 0.22,
            'reasoning_method': 0.18,
            'engineering_practicality': 0.14,
            'evidence_repro': 0.10,
            'responsibility_fairness': 0.08
        }

        # 缓存最近论文嵌入（用于新颖度计算）
        self.recent_embeddings = []
        self.max_cache_size = 500
        self.fitted = False
        self.all_texts = []  # 存储所有文本用于TF-IDF训练

        # GLM-4智能评分器（用于文本评分）
        self.use_glm = use_glm
        self.glm_scorer = None
        if use_glm:
            try:
                self.glm_scorer = GLMScorer(api_key=glm_api_key)
                logger.info("✅ GLM-4智能评分已启用")
            except Exception as e:
                logger.warning(f"⚠️ GLM-4初始化失败，将使用传统评分: {e}")
                self.use_glm = False

        # 视觉评分支持
        self.use_vision = use_vision and VISION_SCORING_AVAILABLE and GLM_CLIENT_AVAILABLE
        self.vision_model = vision_model_name or os.getenv("VISION_MODEL_NAME", "glm-4v")
        self.glm_vision_client = None

        if self.use_vision:
            try:
                self.glm_vision_client = GLMClient(api_key=glm_api_key, default_model=self.vision_model)
                logger.info(f"✅ 视觉评分已启用: {self.vision_model}")
            except Exception as e:
                logger.warning(f"⚠️ 视觉评分初始化失败，将仅使用文本评分: {e}")
                self.use_vision = False
        elif use_vision and not (VISION_SCORING_AVAILABLE and GLM_CLIENT_AVAILABLE):
            logger.warning("⚠️ 视觉评分依赖未满足，将仅使用文本评分")

    def _score_single_paper_with_vision_fallback(
        self,
        paper: Dict[str, Any],
        pdf_path: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        使用视觉模型对单篇论文评分，失败时回退到文本评分

        Args:
            paper: 论文元信息（包含title, abstract, authors, categories, arxiv_id等）
            pdf_path: PDF文件路径（如果不提供，将尝试从arxiv_id推断）

        Returns:
            评分结果字典，包含scores, final_score, explanation, scoring_method等
            如果失败返回None（让上层使用传统评分）
        """
        if not self.use_vision or not self.glm_vision_client:
            return None

        arxiv_id = paper.get('arxiv_id', '')

        # 如果没有提供PDF路径，尝试从cache或下载位置推断
        if not pdf_path:
            # 尝试常见的PDF缓存位置
            possible_paths = [
                f"./cache/pdfs/{arxiv_id}.pdf",
                f"../cache/pdfs/{arxiv_id}.pdf",
                f"./pdfs/{arxiv_id}.pdf",
            ]
            for path in possible_paths:
                if os.path.exists(path):
                    pdf_path = path
                    break

        if not pdf_path or not os.path.exists(pdf_path):
            logger.debug(f"PDF文件未找到: {arxiv_id}，跳过视觉评分")
            return None

        # 准备论文元信息
        meta = {
            'title': paper.get('title', ''),
            'abstract': paper.get('abstract', ''),
            'authors': paper.get('authors', []),
            'categories': paper.get('categories', [])
        }

        try:
            # 1) 尝试视觉评分
            logger.info(f"🎯 尝试视觉评分: {arxiv_id}")
            vision_result = score_pdf_with_glm_vision(
                glm_client=self.glm_vision_client,
                pdf_path=pdf_path,
                meta=meta,
                model=self.vision_model,
                max_pages=int(os.getenv("MAX_VISION_PAGES", 30))
            )

            if vision_result:
                logger.info(f"✅ 视觉评分成功: {arxiv_id}, score={vision_result.get('final_score', 0):.3f}")
                return vision_result

            # 2) 视觉评分返回None，回退到文本评分
            logger.info(f"⚠️ 视觉评分失败，回退到文本评分: {arxiv_id}")
            return self._fallback_to_text_scoring(paper, pdf_path)

        except Exception as e:
            logger.error(f"❌ 视觉评分异常: {e}，回退到文本评分")
            return self._fallback_to_text_scoring(paper, pdf_path)

    def _fallback_to_text_scoring(
        self,
        paper: Dict[str, Any],
        pdf_path: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        回退到文本评分（提取PDF文本 → 使用文本模型评分）

        Args:
            paper: 论文元信息
            pdf_path: PDF文件路径

        Returns:
            评分结果字典，如果失败返回None
        """
        if not self.glm_scorer:
            return None

        arxiv_id = paper.get('arxiv_id', '')

        try:
            # 提取PDF全文
            fulltext = None
            if pdf_path and os.path.exists(pdf_path):
                logger.info(f"📄 提取PDF文本: {arxiv_id}")
                fulltext = get_fulltext(pdf_path)

            if not fulltext or len(fulltext.strip()) < 100:
                # 如果全文提取失败，使用摘要
                logger.warning(f"⚠️ 全文提取失败，使用摘要: {arxiv_id}")
                fulltext = paper.get('abstract', '')

            # 使用文本模型评分
            scores = self.glm_scorer.score_paper_full(
                title=paper.get('title', ''),
                fulltext=fulltext,
                authors=paper.get('authors', []),
                categories=paper.get('categories', []),
                arxiv_id=arxiv_id
            )

            if scores:
                # 计算加权最终得分（使用新的6维度）
                weights = {
                    'architecture_primitive': 0.28,
                    'alignment_posttrain': 0.22,
                    'reasoning_method': 0.18,
                    'engineering_practicality': 0.14,
                    'evidence_repro': 0.10,
                    'responsibility_fairness': 0.08
                }
                final_score = sum(scores.get(dim, 0.5) * weight for dim, weight in weights.items())

                return {
                    'scores': scores,
                    'final_score': final_score,
                    'explanation': '基于全文文本评分',
                    'scoring_method': 'text:glm-4',
                    'model': 'glm-4'
                }

        except Exception as e:
            logger.error(f"❌ 文本评分失败: {e}")

        return None

    def score_papers(
        self,
        papers: List[Dict[str, Any]],
        user_interests: Optional[List[str]] = None,
        weights: Optional[Dict[str, float]] = None,
        use_glm_for_scoring: bool = None
    ) -> List[Dict[str, Any]]:
        """
        对论文列表进行评分（支持GLM-4智能评分）

        Args:
            papers: 论文列表
            user_interests: 用户兴趣关键词
            weights: 自定义权重
            use_glm_for_scoring: 是否使用GLM-4评分（None表示使用初始化设置）

        Returns:
            包含评分的论文列表
        """
        if not papers:
            return []

        # 动态调整权重：当用户有兴趣主题时，使用默认权重+relevance调整
        if weights is None:
            if user_interests and len(user_interests) > 0:
                # 用户选择了兴趣主题：使用新的6维度
                weights = {
                    'architecture_primitive': 0.28,
                    'alignment_posttrain': 0.22,
                    'reasoning_method': 0.18,
                    'engineering_practicality': 0.14,
                    'evidence_repro': 0.10,
                    'responsibility_fairness': 0.08
                }
                logger.info(f"🎯 使用默认权重 + relevance调整，用户兴趣: {user_interests}")
            else:
                # 无用户兴趣：使用默认平衡权重
                weights = self.default_weights
                logger.info("使用默认权重")

        use_glm = use_glm_for_scoring if use_glm_for_scoring is not None else self.use_glm

        # 智能评分（视觉优先，回退到文本）
        glm_scores_map = {}

        # 🎯 阶段1: 视觉评分（如果启用）
        vision_scored_count = 0
        if self.use_vision and self.glm_vision_client:
            try:
                # 对前10篇论文尝试视觉评分
                num_vision_score = min(10, len(papers))
                logger.info(f"🎨 阶段1: 尝试视觉评分前{num_vision_score}篇论文...")

                for i, paper in enumerate(papers[:num_vision_score]):
                    arxiv_id = paper.get('arxiv_id', '')
                    vision_result = self._score_single_paper_with_vision_fallback(paper)

                    if vision_result and 'scores' in vision_result:
                        glm_scores_map[arxiv_id] = vision_result['scores']
                        vision_scored_count += 1
                        logger.info(f"   [{i+1}/{num_vision_score}] ✅ {arxiv_id}: {vision_result.get('final_score', 0):.3f} ({vision_result.get('scoring_method', 'unknown')})")
                    else:
                        logger.debug(f"   [{i+1}/{num_vision_score}] ⏭️  {arxiv_id}: 跳过（PDF未找到或评分失败）")

                if vision_scored_count > 0:
                    logger.info(f"✅ 视觉评分完成: {vision_scored_count}篇成功")
                else:
                    logger.info("⚠️ 视觉评分未产生有效结果")

            except Exception as e:
                logger.error(f"❌ 视觉评分阶段失败: {e}")

        # 🎯 阶段2: GLM-4文本评分（listwise ranking，跳过已有视觉评分的论文）
        if use_glm and self.glm_scorer:
            try:
                # 过滤出尚未评分的论文
                papers_to_score = [p for p in papers if p.get('arxiv_id', '') not in glm_scores_map]
                num_to_score = min(30, len(papers_to_score))

                if num_to_score > 0:
                    logger.info(f"📝 阶段2: 使用GLM-4文本listwise评分剩余{num_to_score}篇论文...")

                    # 使用listwise ranking进行对比评分（分批处理）
                    batch_size = 10
                    for i in range(0, num_to_score, batch_size):
                        batch_end = min(i + batch_size, num_to_score)
                        batch_papers = papers_to_score[i:batch_end]
                        batch_num = i // batch_size + 1
                        total_batches = (num_to_score + batch_size - 1) // batch_size

                        logger.info(f"   批次 {batch_num}/{total_batches}: 评分第{i+1}-{batch_end}篇...")
                        results = self.glm_scorer.listwise_rank_and_score(batch_papers, max_papers=len(batch_papers))

                        if results:
                            for paper_id, result in results.items():
                                glm_scores_map[paper_id] = result['scores']

                            # 打印本批次统计
                            batch_avg_scores = [sum(r['scores'].values())/len(r['scores']) for r in results.values()]
                            logger.info(f"   ✓ 批次完成: {len(results)}篇, 范围{min(batch_avg_scores):.3f}-{max(batch_avg_scores):.3f}")
                        else:
                            logger.warning(f"   ✗ 批次{batch_num}失败，跳过")

                        # 批次间延迟避免API限流
                        if batch_end < num_to_score:
                            import time
                            time.sleep(1.0)

                # 打印总体统计
                text_scored_count = len(glm_scores_map) - vision_scored_count
                if glm_scores_map:
                    logger.info(f"✅ 智能评分总计: {len(glm_scores_map)}篇 (视觉:{vision_scored_count}, 文本:{text_scored_count})")
                    all_avg_scores = [sum(glm_scores_map[pid].values())/len(glm_scores_map[pid]) for pid in glm_scores_map]
                    logger.info(f"   总体分数范围: {min(all_avg_scores):.3f} - {max(all_avg_scores):.3f}")
                else:
                    logger.warning("❌ 所有GLM评分失败，回退到传统评分")

            except Exception as e:
                logger.error(f"❌ GLM-4文本评分失败: {e}")

        # 生成论文嵌入（用于传统评分和相似度计算）
        paper_embeddings = self._generate_embeddings(papers)

        # 生成用户兴趣嵌入
        user_embedding = None
        if user_interests:
            user_embedding = self._generate_user_embedding(user_interests)

        # 计算各维度得分
        scored_papers = []
        for i, paper in enumerate(papers):
            paper_id = paper.get('arxiv_id', '')

            # 如果有GLM-4评分，优先使用
            if paper_id in glm_scores_map:
                scores = glm_scores_map[paper_id]
                logger.debug(f"使用GLM-4评分: {paper.get('title', '')[:50]}...")
            else:
                # 使用传统TF-IDF评分
                scores = self._calculate_dimensions(
                    paper,
                    paper_embeddings[i],
                    user_embedding
                )

            # 计算最终得分
            final_score, confidence = self._calculate_final_score(scores, weights)

            # 生成解释
            explanations = self._generate_explanations(paper, scores)

            scored_papers.append({
                **paper,
                'scores': scores,
                'final_score': final_score,
                'confidence': confidence,
                'explanations': explanations,
                'scoring_method': 'glm-4' if paper_id in glm_scores_map else 'traditional',
                'rank': 0  # 稍后填充
            })

        # 🎯 当用户选择兴趣主题时，基于relevance对论文进行额外调整
        # 注意：ranking_score用于排序，final_score保持原始分数用于显示
        if user_interests and len(user_interests) > 0:
            relevance_threshold = 0.5  # 相关性阈值
            user_embedding = self._generate_user_embedding(user_interests)

            for i, paper in enumerate(scored_papers):
                # 如果是GLM模式，手动计算relevance用于调整
                if use_glm and 'relevance' not in paper['scores']:
                    paper_embedding = paper_embeddings[i] if i < len(paper_embeddings) else None
                    if paper_embedding is not None:
                        relevance = self._calculate_relevance(paper, paper_embedding, user_embedding)
                    else:
                        relevance = 0.5  # 默认值
                else:
                    # 传统模式下，从scores中获取
                    relevance = paper['scores'].get('relevance', 0.5)

                # 初始化ranking_score为原始final_score
                paper['ranking_score'] = paper['final_score']

                # 根据relevance调整ranking_score（仅用于排序）
                if relevance < relevance_threshold:
                    # 对低相关性论文进行惩罚性降权
                    penalty = (relevance_threshold - relevance) * 0.5  # 最多降0.25分
                    paper['ranking_score'] = max(0.0, paper['ranking_score'] - penalty)
                    logger.debug(f"低相关性论文降权: {paper.get('title', '')[:50]}... "
                               f"相关性={relevance:.2f}, 降权={penalty:.2f}, "
                               f"显示分={paper['final_score']:.3f}, 排序分={paper['ranking_score']:.3f}")
                elif relevance > 0.7:
                    # 对高相关性论文进行奖励性加权（降低加分幅度）
                    bonus = (relevance - 0.7) * 0.08  # 最多加0.024分（进一步降低）
                    paper['ranking_score'] = min(1.0, paper['ranking_score'] + bonus)
                    logger.debug(f"高相关性论文加权: {paper.get('title', '')[:50]}... "
                               f"相关性={relevance:.2f}, 加权={bonus:.2f}, "
                               f"显示分={paper['final_score']:.3f}, 排序分={paper['ranking_score']:.3f}")
        else:
            # 没有用户兴趣时，ranking_score = final_score
            for paper in scored_papers:
                paper['ranking_score'] = paper['final_score']

        # 排序和分配排名（使用ranking_score排序，但显示final_score）
        scored_papers.sort(key=lambda x: x['ranking_score'], reverse=True)
        for i, paper in enumerate(scored_papers):
            paper['rank'] = i + 1

        # 更新嵌入缓存
        self._update_embedding_cache(paper_embeddings)

        return scored_papers

    def _generate_embeddings(self, papers: List[Dict[str, Any]]) -> np.ndarray:
        """生成论文嵌入向量"""
        texts = []
        for paper in papers:
            # 拼接标题和摘要
            text = f"{paper['title']} {paper['abstract']}"
            texts.append(text)

        # 如果还没有训练过，需要先训练
        if not self.fitted:
            self.all_texts.extend(texts)
            # 如果有足够的文本，训练vectorizer
            if len(self.all_texts) >= 1:
                self.vectorizer.fit(self.all_texts)
                self.fitted = True

        # 如果已经训练过，直接转换
        if self.fitted:
            embeddings = self.vectorizer.transform(texts).toarray()
        else:
            # 如果还没训练，返回随机向量
            embeddings = np.random.rand(len(texts), 100)

        return embeddings

    def _generate_user_embedding(self, interests: List[str]) -> np.ndarray:
        """生成用户兴趣嵌入向量"""
        interest_text = ' '.join(interests)

        if self.fitted:
            return self.vectorizer.transform([interest_text]).toarray()[0]
        else:
            return np.random.rand(100)

    def _calculate_dimensions(
        self,
        paper: Dict[str, Any],
        paper_embedding: np.ndarray,
        user_embedding: Optional[np.ndarray]
    ) -> Dict[str, float]:
        """计算各维度得分"""
        scores = {}

        # 1. 相关性得分
        scores['relevance'] = self._calculate_relevance(
            paper, paper_embedding, user_embedding
        )

        # 2. 新颖度得分
        scores['novelty'] = self._calculate_novelty(paper_embedding)

        # 3. 方法严谨度得分
        scores['rigor'] = self._calculate_rigor(paper)

        # 4. 潜在影响力得分
        scores['impact'] = self._calculate_impact(paper)

        # 5. 可读性得分
        scores['readability'] = self._calculate_readability(paper)

        # 6. 社会信号得分（简化版）
        scores['social'] = self._calculate_social(paper)

        return scores

    def _calculate_relevance(
        self,
        paper: Dict[str, Any],
        paper_embedding: np.ndarray,
        user_embedding: Optional[np.ndarray]
    ) -> float:
        """计算相关性得分"""
        if user_embedding is None:
            # 如果没有用户兴趣，返回中等的基础分（保持公平性）
            return 0.7

        # 计算余弦相似度
        similarity = cosine_similarity(
            paper_embedding.reshape(1, -1),
            user_embedding.reshape(1, -1)
        )[0][0]

        # 🎯 当用户选择兴趣主题时，必须严格筛选相关性
        # 归一化到 [0.0, 1.0] 范围，让不相关的论文得分更低
        # similarity 范围是 [-1, 1]，转换为 [0, 1]
        relevance_score = (similarity + 1) / 2

        # 应用非线性变换，拉大相关性差异
        # 相关性 > 0.6 的论文得到更高的分数
        # 相关性 < 0.4 的论文得到极低的分数
        if relevance_score >= 0.6:
            # 高相关性：映射到 [0.7, 1.0]
            relevance_score = 0.7 + (relevance_score - 0.6) / 0.4 * 0.3
        elif relevance_score >= 0.4:
            # 中等相关性：映射到 [0.4, 0.7]
            relevance_score = 0.4 + (relevance_score - 0.4) / 0.2 * 0.3
        else:
            # 低相关性：映射到 [0.0, 0.4]，大幅降权
            relevance_score = relevance_score / 0.4 * 0.4

        return relevance_score

    def _calculate_novelty(self, paper_embedding: np.ndarray) -> float:
        """计算新颖度得分"""
        if not self.recent_embeddings:
            # 如果没有历史数据，返回较高新颖度
            return 0.85

        # 计算与最近论文的相似度
        similarities = cosine_similarity(
            paper_embedding.reshape(1, -1),
            np.array(self.recent_embeddings)
        )[0]

        # 取前20个最相似的平均值
        top_k = min(20, len(similarities))
        avg_similarity = np.mean(np.sort(similarities)[-top_k:])

        # 新颖度 = 1 - 相似度，调整到 [0.5, 0.95] 范围
        novelty = 0.5 + (1 - avg_similarity) * 0.45
        return max(0.5, min(0.95, novelty))

    def _calculate_rigor(self, paper: Dict[str, Any]) -> float:
        """计算方法严谨度得分"""
        features = paper.get('features', {})
        # 基础分提高到0.5
        score = 0.5

        # 有代码（加0.2分）
        if features.get('has_code'):
            score += 0.2

        # 有消融实验（加0.15分）
        if features.get('has_ablation'):
            score += 0.15

        # 有统计信息（加0.1分）
        if features.get('has_statistics'):
            score += 0.1

        # 跨类别（加0.05分）
        if features.get('is_cross_category'):
            score += 0.05

        # 摘要长度适中（最多加0.05分）
        abstract_length = features.get('abstract_length', 0)
        if 150 <= abstract_length <= 350:
            score += 0.05
        elif 100 <= abstract_length <= 500:
            score += 0.03

        return min(1.0, score)

    def _calculate_impact(self, paper: Dict[str, Any]) -> float:
        """计算潜在影响力得分"""
        features = paper.get('features', {})
        # 基础分提高到0.55
        score = 0.55

        # 应用关键词数量
        app_keywords = features.get('application_keywords', 0)
        score += min(0.15, app_keywords * 0.05)

        # 跨类别
        if features.get('is_cross_category'):
            score += 0.1

        # 有代码（实用性）
        if features.get('has_code'):
            score += 0.1

        # 检查是否提到框架/工具包
        abstract_lower = paper.get('abstract', '').lower()
        toolkit_keywords = ['toolkit', 'library', 'framework', 'package', 'api', 'benchmark', 'dataset']
        if any(kw in abstract_lower for kw in toolkit_keywords):
            score += 0.1

        return min(1.0, score)

    def _calculate_readability(self, paper: Dict[str, Any]) -> float:
        """计算可读性得分"""
        abstract = paper.get('abstract', '')
        title = paper.get('title', '')

        # 计算Flesch Reading Ease得分
        try:
            flesch_score = textstat.flesch_reading_ease(abstract)
            # 归一化到 [0.6, 0.95]，30-70分为最佳范围
            if flesch_score < 30:
                readability_score = 0.6 + flesch_score / 30 * 0.2
            elif flesch_score > 70:
                readability_score = 0.8 + (100 - flesch_score) / 30 * 0.15
            else:
                readability_score = 0.8 + (flesch_score - 30) / 40 * 0.15
        except:
            readability_score = 0.75

        # 标题长度惩罚（调整为更宽松）
        title_length = len(title)
        if title_length < 60:
            title_score = 0.95
        elif title_length < 100:
            title_score = 0.85
        elif title_length < 150:
            title_score = 0.75
        else:
            title_score = 0.65

        # 综合得分
        return readability_score * 0.6 + title_score * 0.4

    def _calculate_social(self, paper: Dict[str, Any]) -> float:
        """计算社会信号得分（简化版）"""
        # 基础分提高
        score = 0.6

        # 如果是v1版本，加分（新鲜度）
        if paper.get('version') == 'v1':
            score += 0.15

        # 作者数量（合作程度）
        num_authors = len(paper.get('authors', []))
        if 2 <= num_authors <= 5:
            score += 0.15
        elif num_authors > 5:
            score += 0.1
        elif num_authors == 1:
            score += 0.05  # 独立研究也有价值

        # 有伦理考虑
        if paper.get('features', {}).get('has_ethics'):
            score += 0.1

        return min(0.95, score)

    def _calculate_final_score(
        self,
        scores: Dict[str, float],
        weights: Dict[str, float]
    ) -> Tuple[float, float]:
        """
        计算最终得分和置信度

        Returns:
            (final_score, confidence)
        """
        # 计算加权得分
        final_score = 0
        total_weight = 0
        available_dimensions = 0

        for dimension, score in scores.items():
            if dimension in weights and score is not None:
                weight = weights[dimension]
                final_score += score * weight
                total_weight += weight
                available_dimensions += 1

        # 归一化
        if total_weight > 0:
            final_score = final_score / total_weight

        # 计算置信度
        confidence = available_dimensions / len(weights)

        return final_score, confidence

    def _generate_explanations(
        self,
        paper: Dict[str, Any],
        scores: Dict[str, float]
    ) -> List[str]:
        """生成评分解释"""
        explanations = []

        # 高分维度解释
        for dimension, score in scores.items():
            if score > 0.7:
                if dimension == 'relevance':
                    explanations.append(f"高相关性得分 ({score:.2f})")
                elif dimension == 'novelty':
                    explanations.append(f"新颖度较高 ({score:.2f})")
                elif dimension == 'rigor':
                    explanations.append(f"方法严谨 ({score:.2f})")
                elif dimension == 'impact':
                    explanations.append(f"潜在影响力大 ({score:.2f})")

        # 特征解释
        features = paper.get('features', {})
        if features.get('has_code'):
            explanations.append("提供代码实现")
        if features.get('has_ablation'):
            explanations.append("包含消融实验")
        if features.get('has_statistics'):
            explanations.append("有统计检验")
        if features.get('is_cross_category'):
            explanations.append("跨领域研究")

        return explanations[:5]  # 限制解释数量

    def _update_embedding_cache(self, new_embeddings: np.ndarray):
        """更新嵌入缓存"""
        self.recent_embeddings.extend(new_embeddings.tolist())
        # 保持缓存大小
        if len(self.recent_embeddings) > self.max_cache_size:
            self.recent_embeddings = self.recent_embeddings[-self.max_cache_size:]

    def adjust_weights(self, new_weights: Dict[str, float]) -> Dict[str, float]:
        """
        调整评分权重

        Args:
            new_weights: 新的权重配置

        Returns:
            归一化后的权重
        """
        # 确保权重和为1
        total = sum(new_weights.values())
        if total > 0:
            normalized = {k: v/total for k, v in new_weights.items()}
            self.default_weights = normalized
            return normalized
        return self.default_weights

    def interleave_by_date(
        self,
        scored_papers: List[Dict[str, Any]],
        k: int,
        strategy: str = "balanced"
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        跨日期混排论文，确保时间跨度内的多样性

        Args:
            scored_papers: 已评分的论文列表（按分数降序）
            k: 需要返回的论文数量
            strategy: 混排策略
                - "balanced": 均衡策略，每天配额相等
                - "weighted": 加权策略，热门天多给一点配额（基于√论文数）

        Returns:
            (混排后的论文列表, 统计信息字典)
        """
        from datetime import datetime, timezone
        from collections import defaultdict
        from math import ceil, sqrt

        if not scored_papers:
            return [], {}

        # 按日期分组
        date_buckets = defaultdict(list)
        for paper in scored_papers:
            try:
                pub_str = paper.get('published', '')
                if pub_str:
                    pub_dt = datetime.fromisoformat(pub_str.replace('Z', '+00:00'))
                    date_key = pub_dt.date()
                    date_buckets[date_key].append(paper)
            except Exception as e:
                logger.warning(f"解析论文日期失败: {e}")
                continue

        if not date_buckets:
            return scored_papers[:k], {}

        # 按日期降序排序（最新的在前）
        sorted_dates = sorted(date_buckets.keys(), reverse=True)
        num_dates = len(sorted_dates)

        logger.info(f"日期分布: {[(d, len(date_buckets[d])) for d in sorted_dates[:5]]}")

        # 计算每天的配额
        if strategy == "balanced":
            # 均衡策略：每天配额相等
            quota_per_date = max(1, ceil(k / num_dates))
            quotas = {d: quota_per_date for d in sorted_dates}
        else:
            # 加权策略：基于√论文数分配配额
            total_weight = sum(sqrt(len(date_buckets[d])) for d in sorted_dates)
            quotas = {}
            for d in sorted_dates:
                weight = sqrt(len(date_buckets[d]))
                quotas[d] = max(1, round(k * weight / total_weight))

        logger.info(f"每日配额: {dict(list(quotas.items())[:5])}")

        # 每天取top论文（按原始分数）
        date_queues = []
        for date in sorted_dates:
            papers_this_date = date_buckets[date]
            # 已经按final_score排序，直接取前quota个
            top_papers = papers_this_date[:quotas[date]]
            if top_papers:
                date_queues.append(top_papers)

        # 轮询混排：第1轮取各天第1名，第2轮取各天第2名...
        result = []
        round_idx = 0
        while len(result) < k:
            added_this_round = False
            for queue in date_queues:
                if round_idx < len(queue) and len(result) < k:
                    result.append(queue[round_idx])
                    added_this_round = True
            if not added_this_round:
                break
            round_idx += 1

        # 统计信息
        stats = {
            "total_dates": num_dates,
            "dates_covered": sorted_dates,
            "papers_per_date": {str(d): len(date_buckets[d]) for d in sorted_dates},
            "selected_per_date": {},
            "strategy": strategy
        }

        # 统计最终选中的论文分布
        for paper in result:
            try:
                pub_str = paper.get('published', '')
                if pub_str:
                    pub_dt = datetime.fromisoformat(pub_str.replace('Z', '+00:00'))
                    date_key = str(pub_dt.date())
                    stats["selected_per_date"][date_key] = stats["selected_per_date"].get(date_key, 0) + 1
            except:
                pass

        logger.info(f"混排完成: 返回{len(result)}篇论文，覆盖{len(stats['selected_per_date'])}个日期")
        logger.info(f"选中分布: {stats['selected_per_date']}")

        return result, stats