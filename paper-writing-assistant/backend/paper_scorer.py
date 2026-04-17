"""
用户论文评分系统（不包含相关性维度）
"""
import numpy as np
from typing import Dict, Any, List, Tuple
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import textstat
import re
import logging

logger = logging.getLogger(__name__)


class UserPaperScorer:
    """用户论文评分器（专用于评估用户提交的论文）"""

    def __init__(self):
        self.vectorizer = TfidfVectorizer(
            max_features=1000,
            stop_words='english',
            ngram_range=(1, 2)
        )

        # 评分权重（不包含relevance）
        self.weights = {
            'novelty': 0.25,        # 新颖度
            'rigor': 0.30,          # 严谨度
            'clarity': 0.20,        # 清晰度
            'completeness': 0.15,   # 完整性
            'impact': 0.10          # 影响力
        }

    def score_user_paper(
        self,
        parsed_paper: Dict[str, Any],
        reference_papers: List[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        评分用户论文

        Args:
            parsed_paper: 解析后的用户论文
            reference_papers: 参考的高分论文列表

        Returns:
            包含各维度得分、总分和建议的字典
        """
        scores = {}

        # 1. 新颖度评分
        scores['novelty'] = self._score_novelty(parsed_paper, reference_papers)

        # 2. 严谨度评分
        scores['rigor'] = self._score_rigor(parsed_paper)

        # 3. 清晰度评分
        scores['clarity'] = self._score_clarity(parsed_paper)

        # 4. 完整性评分
        scores['completeness'] = self._score_completeness(parsed_paper)

        # 5. 影响力评分
        scores['impact'] = self._score_impact(parsed_paper)

        # 计算总分
        final_score = sum(scores[k] * self.weights[k] for k in scores.keys())

        # 生成改进建议
        suggestions = self._generate_suggestions(parsed_paper, scores, reference_papers)

        # 生成优势和劣势分析
        strengths, weaknesses = self._analyze_strengths_weaknesses(scores)

        return {
            'scores': scores,
            'final_score': final_score,
            'grade': self._get_grade(final_score),
            'suggestions': suggestions,
            'strengths': strengths,
            'weaknesses': weaknesses,
            'detailed_analysis': self._detailed_analysis(parsed_paper, scores)
        }

    def _score_novelty(
        self,
        paper: Dict[str, Any],
        reference_papers: List[Dict[str, Any]] = None
    ) -> float:
        """评估新颖度"""
        score = 0.65  # 基础分

        # 检查是否有明确的贡献声明
        abstract = paper.get('abstract', '').lower()
        novelty_keywords = [
            'novel', 'new', 'first', 'propose', 'introduce',
            'innovative', 'unique', 'original'
        ]
        novelty_count = sum(1 for kw in novelty_keywords if kw in abstract)
        score += min(0.15, novelty_count * 0.03)

        # 如果有参考论文，对比相似度
        if reference_papers and len(reference_papers) > 0:
            try:
                # 构建文本用于对比
                user_text = f"{paper.get('title', '')} {paper.get('abstract', '')}"
                ref_texts = [
                    f"{p.get('title', '')} {p.get('abstract', '')}"
                    for p in reference_papers[:10]
                ]

                if user_text.strip() and any(t.strip() for t in ref_texts):
                    all_texts = [user_text] + ref_texts
                    vectors = self.vectorizer.fit_transform(all_texts)
                    similarities = cosine_similarity(vectors[0:1], vectors[1:])
                    avg_similarity = np.mean(similarities)

                    # 相似度越低，新颖度越高
                    novelty_boost = (1 - avg_similarity) * 0.2
                    score += novelty_boost
            except Exception as e:
                logger.warning(f"新颖度对比失败: {e}")

        return min(1.0, score)

    def _score_rigor(self, paper: Dict[str, Any]) -> float:
        """评估严谨度"""
        score = 0.5  # 基础分

        # 检查章节完整性
        sections = paper.get('sections', [])
        required_sections = ['introduction', 'method', 'experiment', 'result', 'conclusion']
        section_titles = [s.get('title', '').lower() for s in sections]

        matched_sections = sum(
            1 for req in required_sections
            if any(req in title for title in section_titles)
        )
        score += (matched_sections / len(required_sections)) * 0.15

        # 检查实验要素
        content_combined = ' '.join([s.get('content', '') for s in sections]).lower()

        # 实验设置
        if any(kw in content_combined for kw in ['experiment', 'evaluation', 'benchmark']):
            score += 0.08

        # 统计分析
        if any(kw in content_combined for kw in ['statistic', 'significance', 'p-value', 'confidence']):
            score += 0.08

        # 消融研究
        if any(kw in content_combined for kw in ['ablation', 'ablative']):
            score += 0.08

        # 参考文献数量
        ref_count = paper.get('references', 0)
        if ref_count >= 20:
            score += 0.08
        elif ref_count >= 10:
            score += 0.05

        # 图表数量
        figures = paper.get('figures', 0)
        tables = paper.get('tables', 0)
        if figures + tables >= 5:
            score += 0.05

        return min(1.0, score)

    def _score_clarity(self, paper: Dict[str, Any]) -> float:
        """评估清晰度"""
        score = 0.6  # 基础分

        abstract = paper.get('abstract', '')
        if abstract:
            # 可读性评分
            try:
                flesch = textstat.flesch_reading_ease(abstract)
                # 30-70分为最佳范围
                if 30 <= flesch <= 70:
                    score += 0.15
                elif 20 <= flesch <= 80:
                    score += 0.10
                else:
                    score += 0.05
            except:
                score += 0.08

        # 检查结构清晰度
        sections = paper.get('sections', [])
        if len(sections) >= 5:  # 有足够的章节划分
            score += 0.10

        # 标题长度合适性
        title = paper.get('title', '')
        title_len = len(title)
        if 40 <= title_len <= 150:
            score += 0.08
        elif 20 <= title_len <= 200:
            score += 0.05

        # 摘要长度合适性
        abstract_words = len(abstract.split())
        if 150 <= abstract_words <= 300:
            score += 0.07
        elif 100 <= abstract_words <= 400:
            score += 0.04

        return min(1.0, score)

    def _score_completeness(self, paper: Dict[str, Any]) -> float:
        """评估完整性"""
        score = 0.5  # 基础分

        # 必需元素检查
        required_elements = {
            'title': 0.05,
            'authors': 0.05,
            'abstract': 0.15,
            'sections': 0.15,
            'references': 0.10
        }

        for element, weight in required_elements.items():
            value = paper.get(element)
            if value:
                if element == 'sections' and len(value) >= 4:
                    score += weight
                elif element == 'references' and value >= 5:
                    score += weight
                elif element in ['title', 'authors', 'abstract'] and value:
                    score += weight

        # 内容丰富度
        word_count = paper.get('word_count', 0)
        if word_count >= 3000:
            score += 0.15
        elif word_count >= 2000:
            score += 0.10
        elif word_count >= 1000:
            score += 0.05

        # 图表充分性
        figures = paper.get('figures', 0)
        tables = paper.get('tables', 0)
        equations = paper.get('equations', 0)

        if figures >= 3:
            score += 0.05
        if tables >= 2:
            score += 0.05
        if equations >= 5:
            score += 0.05

        return min(1.0, score)

    def _score_impact(self, paper: Dict[str, Any]) -> float:
        """评估潜在影响力"""
        score = 0.6  # 基础分

        content = f"{paper.get('abstract', '')} {' '.join([s.get('content', '') for s in paper.get('sections', [])])}"
        content_lower = content.lower()

        # 应用价值关键词
        application_keywords = [
            'application', 'practical', 'real-world', 'deployment',
            'system', 'tool', 'framework', 'platform'
        ]
        app_count = sum(1 for kw in application_keywords if kw in content_lower)
        score += min(0.15, app_count * 0.03)

        # 性能提升声明
        improvement_patterns = [
            r'improve.*\d+%',
            r'outperform',
            r'state-of-the-art',
            r'sota',
            r'better than',
            r'superior'
        ]
        if any(re.search(pattern, content_lower) for pattern in improvement_patterns):
            score += 0.10

        # 开源/可复现性
        if any(kw in content_lower for kw in ['code', 'github', 'open-source', 'reproduce']):
            score += 0.10

        # 数据集贡献
        if any(kw in content_lower for kw in ['dataset', 'benchmark', 'corpus']):
            score += 0.05

        return min(1.0, score)

    def _generate_suggestions(
        self,
        paper: Dict[str, Any],
        scores: Dict[str, float],
        reference_papers: List[Dict[str, Any]] = None
    ) -> List[Dict[str, str]]:
        """生成改进建议"""
        suggestions = []

        # 基于各维度分数给出建议
        if scores['novelty'] < 0.7:
            suggestions.append({
                'category': '新颖度',
                'priority': 'high',
                'suggestion': '建议在摘要和引言中更清晰地阐述研究的创新点和与现有工作的区别。',
                'details': '可以使用"首次"、"新颖"等词汇强调创新性，并明确列出主要贡献。'
            })

        if scores['rigor'] < 0.7:
            suggestions.append({
                'category': '严谨度',
                'priority': 'high',
                'suggestion': '建议补充更详细的实验设置和消融研究，增强方法的可信度。',
                'details': '添加统计显著性检验、多次实验的平均结果和标准差，以及消融实验来验证各组件的有效性。'
            })

        if scores['clarity'] < 0.7:
            suggestions.append({
                'category': '清晰度',
                'priority': 'medium',
                'suggestion': '建议优化论文结构和语言表达，提高可读性。',
                'details': '确保每个章节有清晰的主题句，使用图表辅助说明复杂概念，避免过长的句子。'
            })

        if scores['completeness'] < 0.7:
            suggestions.append({
                'category': '完整性',
                'priority': 'high',
                'suggestion': '建议补充缺失的章节内容和必要的图表。',
                'details': '确保包含完整的Introduction、Method、Experiment、Result和Conclusion章节。'
            })

        if scores['impact'] < 0.7:
            suggestions.append({
                'category': '影响力',
                'priority': 'medium',
                'suggestion': '建议强调研究的实际应用价值和潜在影响。',
                'details': '讨论研究成果如何应用于实际场景，是否开源代码，以及对领域的潜在贡献。'
            })

        # 参考高分论文的特点
        if reference_papers:
            suggestions.append({
                'category': '对标优秀论文',
                'priority': 'low',
                'suggestion': '参考高分论文的写作结构和表达方式。',
                'details': f'当前推荐的{len(reference_papers)}篇高分论文可作为写作参考，特别关注它们的摘要写法、实验设计和结果展示方式。'
            })

        return suggestions

    def _analyze_strengths_weaknesses(
        self,
        scores: Dict[str, float]
    ) -> Tuple[List[str], List[str]]:
        """分析优势和劣势"""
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

        return strengths, weaknesses

    def _detailed_analysis(
        self,
        paper: Dict[str, Any],
        scores: Dict[str, float]
    ) -> Dict[str, Any]:
        """详细分析"""
        return {
            'structure': {
                'sections_count': len(paper.get('sections', [])),
                'word_count': paper.get('word_count', 0),
                'has_abstract': bool(paper.get('abstract')),
                'figures': paper.get('figures', 0),
                'tables': paper.get('tables', 0),
                'equations': paper.get('equations', 0),
                'references': paper.get('references', 0)
            },
            'scores_breakdown': scores,
            'overall_quality': self._get_quality_level(scores['rigor'], scores['clarity'])
        }

    def _get_quality_level(self, rigor: float, clarity: float) -> str:
        """获取整体质量等级"""
        avg = (rigor + clarity) / 2
        if avg >= 0.85:
            return "优秀"
        elif avg >= 0.75:
            return "良好"
        elif avg >= 0.65:
            return "中等"
        else:
            return "需改进"

    def _get_grade(self, score: float) -> str:
        """将分数转换为等级"""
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