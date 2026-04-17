"""
用户论文评分系统 - 使用arxiv-agent的6维度评分体系
基于GLM-4的智能评分，与arxiv-agent保持一致
"""
import os
import requests
import logging
import json
import numpy as np
from typing import Dict, Any, List, Tuple, Optional
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import textstat
import re

logger = logging.getLogger(__name__)

# 从环境变量读取配置
ZHIPU_API_KEY = os.getenv("ZHIPU_API_KEY")
BIGMODEL_URL = os.getenv("ZHIPU_API_URL", "https://open.bigmodel.cn/api/paas/v4/chat/completions")


class GLMUserPaperScorer:
    """基于GLM-4的用户论文6维度评分器"""

    # 6维度评分体��（与arxiv-agent保持一致）
    DIMENSIONS = {
        'architecture_primitive': {
            'weight': 0.28,
            'name': '体系结构/原语创新',
            'description': '是否提出可迁移的"原生/统一"原语或训练组织，可替代或重塑主流范式',
            'cn_name': '架构基础'
        },
        'alignment_posttrain': {
            'weight': 0.22,
            'name': '对齐/后训练范式',
            'description': '是否提供对齐新范式并能缓解reward hacking/偏置累积',
            'cn_name': '对齐训练'
        },
        'reasoning_method': {
            'weight': 0.18,
            'name': '推理范式与方法学',
            'description': '是否在推理上提供可操作的策略化新路',
            'cn_name': '推理方法'
        },
        'engineering_practicality': {
            'weight': 0.14,
            'name': '工程可用性/无训练落地',
            'description': '是否能训练免/低侵入地提升实际可用性',
            'cn_name': '工程实用'
        },
        'evidence_repro': {
            'weight': 0.10,
            'name': '证据力度与可复现性',
            'description': '公开代码/数据/指标完备性，跨基准泛化证据',
            'cn_name': '可重现性'
        },
        'responsibility_fairness': {
            'weight': 0.08,
            'name': '责任/公平与风险缓解',
            'description': '是否显著揭示并缓解真实产品风险',
            'cn_name': '责任公平'
        }
    }

    def __init__(self, api_key: str = None, default_model: str = None):
        """
        初始化 GLM 用户论文评分器

        Args:
            api_key: API密钥，如果不提供则从环境变量ZHIPU_API_KEY读取
            default_model: 默认模型名称，如果不提供则从环境变量MODEL_NAME读取或使用glm-4
        """
        if not (api_key or ZHIPU_API_KEY):
            logger.warning("⚠️ ZHIPU_API_KEY not found in environment variables")
            self.api_key = None
        else:
            self.api_key = api_key or ZHIPU_API_KEY

        self.default_model = default_model or os.getenv("MODEL_NAME", "glm-4")
        self.api_url = BIGMODEL_URL
        self.vectorizer = TfidfVectorizer(
            max_features=1000,
            stop_words='english',
            ngram_range=(1, 2)
        )
        logger.info(f"GLMUserPaperScorer initialized with model: {self.default_model}")

    def score_user_paper(
        self,
        title: str,
        abstract: str,
        fulltext: str = "",
        authors: list = None,
        categories: list = None,
        reference_papers: List[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        使用GLM-4对用户论文进行6维度评分

        Args:
            title: 论文标题
            abstract: 论文摘要
            fulltext: 论文全文（可选）
            authors: 作者列表
            categories: 分类列表
            reference_papers: 参考高分论文列表

        Returns:
            包含各维度得分、总分和建议的字典
        """
        if not self.api_key:
            logger.warning("GLM API key not available, falling back to rule-based scoring")
            return self._rule_based_scoring(title, abstract, fulltext, authors, categories, reference_papers)

        # 准备评分参数
        authors = authors or []
        categories = categories or []

        # 尝试使用GLM-4进行评分
        try:
            if fulltext and len(fulltext) > 1000:
                # 如果有全文，使用全文评分
                scores = self._score_paper_full_glm(title, fulltext, authors, categories)
            else:
                # 否则使用摘要评分
                scores = self._score_paper_abstract_glm(title, abstract, authors, categories)

            if scores:
                # 计算总分
                final_score = sum(scores[k] * self.DIMENSIONS[k]['weight'] for k in scores.keys())

                # 生成改进建议
                suggestions = self._generate_suggestions_glm(scores, reference_papers)

                # 生成优势和劣势分析
                strengths, weaknesses = self._analyze_strengths_weaknesses(scores)

                return {
                    'scores': scores,
                    'final_score': final_score,
                    'grade': self._get_grade(final_score),
                    'suggestions': suggestions,
                    'strengths': strengths,
                    'weaknesses': weaknesses,
                    'detailed_analysis': self._detailed_analysis_glm(title, abstract, scores),
                    'scoring_method': 'glm4'
                }
            else:
                logger.warning("GLM-4评分失败，回退到规则评分")
                return self._rule_based_scoring(title, abstract, fulltext, authors, categories, reference_papers)

        except Exception as e:
            logger.error(f"GLM-4评分出错: {e}，回退到规则评分")
            return self._rule_based_scoring(title, abstract, fulltext, authors, categories, reference_papers)

    def _score_paper_abstract_glm(
        self,
        title: str,
        abstract: str,
        authors: list,
        categories: list
    ) -> Optional[Dict[str, float]]:
        """使用GLM-4对论文摘要进行6维度评分"""
        prompt = self._build_abstract_scoring_prompt(title, abstract, authors, categories)

        try:
            response = requests.post(
                self.api_url,
                headers={
                    'Authorization': f'Bearer {self.api_key}',
                    'Content-Type': 'application/json'
                },
                json={
                    'model': self.default_model,
                    'messages': [
                        {
                            'role': 'system',
                            'content': '你是一位专业的学术论文评审员。你会公正地评估论文质量，给予合理的分数。用户提交的论文质量参差不齐，请严格根据论文实际质量评分。优秀论文获得0.80-0.95分，中等质量论文获得0.60-0.80分，质量较差的论文获得0.40-0.60分。'
                        },
                        {
                            'role': 'user',
                            'content': prompt
                        }
                    ],
                    'temperature': 0.4,
                    'max_tokens': 800
                },
                timeout=15
            )

            if response.status_code == 200:
                data = response.json()
                if 'choices' in data and len(data['choices']) > 0:
                    content = data['choices'][0]['message']['content']
                    scores = self._parse_scores_glm(content)
                    if scores:
                        logger.info(f"GLM-4用户论文摘要评分成功: {title[:50]}...")
                        return scores
                    else:
                        logger.warning(f"无法解析GLM-4评分结果: {content[:200]}")
            else:
                logger.error(f"GLM-4 API错误: {response.status_code}")

        except requests.exceptions.Timeout:
            logger.warning(f"GLM-4评分超时: {title[:50]}...")
        except Exception as e:
            logger.error(f"GLM-4评分失败: {e}")

        return None

    def _score_paper_full_glm(
        self,
        title: str,
        fulltext: str,
        authors: list,
        categories: list
    ) -> Optional[Dict[str, float]]:
        """使用GLM-4对论文全文进行6维度评分"""
        prompt = self._build_fulltext_scoring_prompt(title, fulltext, authors, categories)

        try:
            response = requests.post(
                self.api_url,
                headers={
                    'Authorization': f'Bearer {self.api_key}',
                    'Content-Type': 'application/json'
                },
                json={
                    'model': self.default_model,
                    'messages': [
                        {
                            'role': 'system',
                            'content': '你是一位严格的学术论文评审专家。你将基于论文全文内容进行深入评估，只有真正优秀的论文才能获得高分（>0.80）。大多数论文应该获得0.50-0.70的分数。请严格根据论文质量评分。'
                        },
                        {
                            'role': 'user',
                            'content': prompt
                        }
                    ],
                    'temperature': 0.35,
                    'max_tokens': 1000
                },
                timeout=30
            )

            if response.status_code == 200:
                data = response.json()
                if 'choices' in data and len(data['choices']) > 0:
                    content = data['choices'][0]['message']['content']
                    scores = self._parse_scores_glm(content)
                    if scores:
                        logger.info(f"GLM-4用户论文全文评分成功: {title[:50]}...")
                        return scores
                    else:
                        logger.warning(f"无法解析GLM-4全文评分结果: {content[:200]}")
            else:
                logger.error(f"GLM-4 API错误: {response.status_code}")

        except requests.exceptions.Timeout:
            logger.warning(f"GLM-4全文评分超时: {title[:50]}...")
        except Exception as e:
            logger.error(f"GLM-4全文评分失败: {e}")

        return None

    def _build_abstract_scoring_prompt(
        self,
        title: str,
        abstract: str,
        authors: list,
        categories: list
    ) -> str:
        """构建摘要评分提示词"""
        authors_str = ", ".join(authors[:5]) if authors else "未知"
        categories_str = ", ".join(categories) if categories else "未知"

        # 生成维度描述文本
        dimensions_text = "\n".join([
            f"{i+1}. **{dim}（{data['name']}）** (权重{data['weight']:.2f})\n"
            f"   - {data['description']}\n"
            f"   - **0.00-0.40**: 无此特征或非常弱\n"
            f"   - **0.50-0.70**: 中等水平 - 有一定体现但不突出\n"
            f"   - **0.75-0.85**: 优秀 - 显著体现该特征，有明显优势\n"
            f"   - **0.90-1.00**: 卓越 - 该维度极其出色，达到领域顶尖水平"
            for i, (dim, data) in enumerate(self.DIMENSIONS.items())
        ])

        prompt = f"""
请对以下用户提交的论文进行客观评分。使用6维度评分体系，每个维度给出0-1之间的分数（保留2位小数）。

**论文信息：**
标题: {title}
作者: {authors_str}
分类: {categories_str}

**摘要：**
{abstract}

**评分维度与权重：**

{dimensions_text}

**评分原则（极其重要）：**
1. **严格评分**：根据论文实际质量给分，用户提交的论文质量差异较大
2. **权重意识**：注意各维度的权重不同，architecture_primitive和alignment_posttrain权重最高
3. **客观评价**：既要看到亮点也要注意不足，给出合理的分数
4. **分数分布参考**：
   - 0.40-0.60: 质量较差（约30%）
   - 0.60-0.80: 中等水平（约40%）
   - 0.80-0.90: 优秀论文（约25%）
   - 0.90-1.00: 顶级突破性论文（约5%）

**输出格式（必须严格按照JSON格式）：**
{{
  "architecture_primitive": 0.XX,
  "alignment_posttrain": 0.XX,
  "reasoning_method": 0.XX,
  "engineering_practicality": 0.XX,
  "evidence_repro": 0.XX,
  "responsibility_fairness": 0.XX
}}

请仅输出JSON格式的评分结果，不要包含其他解释文字。
"""
        return prompt

    def _build_fulltext_scoring_prompt(
        self,
        title: str,
        fulltext: str,
        authors: list,
        categories: list
    ) -> str:
        """构建全文评分提示词"""
        authors_str = ", ".join(authors[:5]) if authors else "未知"
        categories_str = ", ".join(categories) if categories else "未知"

        # 截断全文到合理长度
        max_fulltext_len = 8000
        if len(fulltext) > max_fulltext_len:
            fulltext = fulltext[:max_fulltext_len] + "\n\n...[论文内容已截断]..."

        # 生成维度描述文本
        dimensions_text = "\n".join([
            f"{i+1}. **{dim}（{data['name']}）** (权重{data['weight']:.2f})\n"
            f"   - {data['description']}\n"
            f"   - **0.00**: 无此特征\n"
            f"   - **0.50**: 中等水平\n"
            f"   - **0.80**: 很强\n"
            f"   - **1.00**: 杰出"
            for i, (dim, data) in enumerate(self.DIMENSIONS.items())
        ])

        prompt = f"""
请对以下用户提交的论文进行客观评分。你将看到论文的**完整内容**，请基于全文内容使用6维度评分体系进行深入评估。

**论文信息：**
标题: {title}
作者: {authors_str}
分类: {categories_str}

**论文全文：**
{fulltext}

**评分维度与权重：**

{dimensions_text}

**评分原则（极其重要）：**
1. 请基于论文**全文内容**（而非仅摘要）进行评分
2. **严格使用锚定点作为参考标准**，务必使用全部评分范围（0.0-1.0）
3. **避免评分通胀**：大多数论文应该在0.40-0.70范围内
4. **权重意识**：注意各维度权重不同
5. **批判性思维**：主动寻找论文的缺陷和局限性

**输出格式（必须严格按照JSON格式）：**
{{
  "architecture_primitive": 0.XX,
  "alignment_posttrain": 0.XX,
  "reasoning_method": 0.XX,
  "engineering_practicality": 0.XX,
  "evidence_repro": 0.XX,
  "responsibility_fairness": 0.XX
}}

请仅输出JSON格式的评分结果，不要包含其他解释文字。
"""
        return prompt

    def _parse_scores_glm(self, content: str) -> Optional[Dict[str, float]]:
        """解析GLM-4返回的评分结果"""
        try:
            # 尝试提取JSON部分
            import re

            # 查找JSON对象
            json_match = re.search(r'\{[^{}]*\}', content, re.DOTALL)
            if json_match:
                scores_dict = json.loads(json_match.group())

                # 验证所有必需的字段（6个维度）
                required_fields = list(self.DIMENSIONS.keys())
                if all(field in scores_dict for field in required_fields):
                    # 确保所有分数在0-1范围内
                    validated_scores = {}
                    for field in required_fields:
                        score = float(scores_dict[field])
                        score = max(0.0, min(1.0, score))
                        validated_scores[field] = score
                    return validated_scores

        except json.JSONDecodeError as e:
            logger.error(f"JSON解析失败: {e}, content: {content[:200]}")
        except Exception as e:
            logger.error(f"评分解析错误: {e}")

        return None

    def _rule_based_scoring(
        self,
        title: str,
        abstract: str,
        fulltext: str,
        authors: list,
        categories: list,
        reference_papers: List[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """基于规则的评分系统（GLM-4不可用时的回退方案）"""
        scores = {}
        content = fulltext or f"{title} {abstract}"
        content_lower = content.lower()

        # 1. architecture_primitive - 评估架构创新性
        arch_score = 0.6  # 基础分
        arch_keywords = [
            'architecture', 'model', 'framework', 'novel', 'new', 'propose',
            'design', 'structure', 'paradigm', 'approach', 'methodology'
        ]
        arch_count = sum(1 for kw in arch_keywords if kw in content_lower)
        arch_score += min(0.3, arch_count * 0.05)

        # 检查是否有具体的架构描述
        if any(kw in content_lower for kw in ['transformer', 'attention', 'neural network', 'deep learning']):
            arch_score += 0.1
        scores['architecture_primitive'] = min(1.0, arch_score)

        # 2. alignment_posttrain - 评估对齐和训练方法
        align_score = 0.5  # 基础分
        align_keywords = [
            'alignment', 'training', 'fine-tuning', 'optimization', 'learning',
            'reinforcement', 'supervised', 'unsupervised', 'pre-train'
        ]
        align_count = sum(1 for kw in align_keywords if kw in content_lower)
        align_score += min(0.3, align_count * 0.05)

        if any(kw in content_lower for kw in ['reward', 'bias', 'safety', 'ethical']):
            align_score += 0.2
        scores['alignment_posttrain'] = min(1.0, align_score)

        # 3. reasoning_method - 评估推理方法
        reason_score = 0.5  # 基础分
        reason_keywords = [
            'reasoning', 'inference', 'logic', 'deduction', 'planning',
            'problem-solving', 'decision', 'strategy', 'algorithm'
        ]
        reason_count = sum(1 for kw in reason_keywords if kw in content_lower)
        reason_score += min(0.3, reason_count * 0.05)

        if any(kw in content_lower for kw in ['chain-of-thought', 'cot', 'step-by-step']):
            reason_score += 0.2
        scores['reasoning_method'] = min(1.0, reason_score)

        # 4. engineering_practicality - 评估工程实用性
        eng_score = 0.6  # 基础分
        eng_keywords = [
            'implementation', 'system', 'practical', 'application', 'deployment',
            'efficient', 'scalable', 'real-time', 'performance'
        ]
        eng_count = sum(1 for kw in eng_keywords if kw in content_lower)
        eng_score += min(0.3, eng_count * 0.05)

        if any(kw in content_lower for kw in ['code', 'github', 'open-source', 'available']):
            eng_score += 0.1
        scores['engineering_practicality'] = min(1.0, eng_score)

        # 5. evidence_repro - 评估证据和可重现性
        evidence_score = 0.5  # 基础分
        evidence_keywords = [
            'experiment', 'evaluation', 'benchmark', 'dataset', 'metric',
            'result', 'performance', 'comparison', 'baseline'
        ]
        evidence_count = sum(1 for kw in evidence_keywords if kw in content_lower)
        evidence_score += min(0.3, evidence_count * 0.05)

        if any(kw in content_lower for kw in ['reproducible', 'code available', 'data available']):
            evidence_score += 0.2
        scores['evidence_repro'] = min(1.0, evidence_score)

        # 6. responsibility_fairness - 评估责任和公平性
        resp_score = 0.4  # 基础分（这个维度比较难达到）
        resp_keywords = [
            'fairness', 'bias', 'ethical', 'responsibility', 'social',
            'privacy', 'security', 'transparency', 'accountability'
        ]
        resp_count = sum(1 for kw in resp_keywords if kw in content_lower)
        resp_score += min(0.4, resp_count * 0.08)

        if any(kw in content_lower for kw in ['risk mitigation', 'harm reduction', 'ethical consideration']):
            resp_score += 0.2
        scores['responsibility_fairness'] = min(1.0, resp_score)

        # 计算总分
        final_score = sum(scores[k] * self.DIMENSIONS[k]['weight'] for k in scores.keys())

        # 生成改进建议
        suggestions = self._generate_suggestions_rule_based(scores, reference_papers)

        # 生成优势和劣势分析
        strengths, weaknesses = self._analyze_strengths_weaknesses(scores)

        return {
            'scores': scores,
            'final_score': final_score,
            'grade': self._get_grade(final_score),
            'suggestions': suggestions,
            'strengths': strengths,
            'weaknesses': weaknesses,
            'detailed_analysis': self._detailed_analysis_rule_based(title, abstract, scores),
            'scoring_method': 'rule_based'
        }

    def _generate_suggestions_glm(
        self,
        scores: Dict[str, float],
        reference_papers: List[Dict[str, Any]] = None
    ) -> List[Dict[str, str]]:
        """基于GLM-4评分结果生成改进建议"""
        suggestions = []

        # 根据各维度分数生成建议
        for dim, score in scores.items():
            dim_info = self.DIMENSIONS[dim]
            if score < 0.7:
                priority = 'high' if score < 0.5 else 'medium'
                suggestions.append({
                    'category': dim_info['cn_name'],
                    'priority': priority,
                    'suggestion': f"提升{dim_info['cn_name']}维度",
                    'details': f"当前{dim_info['cn_name']}得分为{score:.2f}，建议{dim_info['description']}"
                })

        # 参考高分论文建议
        if reference_papers:
            suggestions.append({
                'category': '对标优秀论文',
                'priority': 'low',
                'suggestion': '参考高分论文的写作结构和表达方式',
                'details': f'当前推荐的{len(reference_papers)}篇高分论文可作为写作参考'
            })

        return suggestions

    def _generate_suggestions_rule_based(
        self,
        scores: Dict[str, float],
        reference_papers: List[Dict[str, Any]] = None
    ) -> List[Dict[str, str]]:
        """基于规则评分结果生成改进建议"""
        suggestions = []

        for dim, score in scores.items():
            dim_info = self.DIMENSIONS[dim]
            if score < 0.7:
                priority = 'high' if score < 0.5 else 'medium'
                suggestions.append({
                    'category': dim_info['cn_name'],
                    'priority': priority,
                    'suggestion': f"提升{dim_info['cn_name']}维度",
                    'details': f"当前{dim_info['cn_name']}得分为{score:.2f}，建议{dim_info['description']}"
                })

        return suggestions

    def _analyze_strengths_weaknesses(
        self,
        scores: Dict[str, float]
    ) -> Tuple[List[str], List[str]]:
        """分析优势和劣势"""
        strengths = []
        weaknesses = []

        for dim, score in scores.items():
            dim_info = self.DIMENSIONS[dim]
            name = dim_info['cn_name']
            if score >= 0.8:
                strengths.append(f"{name}表现优秀 ({score*100:.0f}分)")
            elif score < 0.6:
                weaknesses.append(f"{name}需要改进 ({score*100:.0f}分)")

        return strengths, weaknesses

    def _detailed_analysis_glm(
        self,
        title: str,
        abstract: str,
        scores: Dict[str, float]
    ) -> Dict[str, Any]:
        """GLM-4评分的详细分析"""
        return {
            'paper_info': {
                'title': title,
                'abstract_length': len(abstract),
                'word_count': len(abstract.split())
            },
            'scores_breakdown': {
                dim: {
                    'score': score,
                    'weight': self.DIMENSIONS[dim]['weight'],
                    'weighted_score': score * self.DIMENSIONS[dim]['weight'],
                    'name_cn': self.DIMENSIONS[dim]['cn_name'],
                    'name_en': self.DIMENSIONS[dim]['name']
                }
                for dim, score in scores.items()
            },
            'scoring_system': 'glm4_6_dimension'
        }

    def _detailed_analysis_rule_based(
        self,
        title: str,
        abstract: str,
        scores: Dict[str, float]
    ) -> Dict[str, Any]:
        """规则评分的详细分析"""
        return {
            'paper_info': {
                'title': title,
                'abstract_length': len(abstract),
                'word_count': len(abstract.split())
            },
            'scores_breakdown': {
                dim: {
                    'score': score,
                    'weight': self.DIMENSIONS[dim]['weight'],
                    'weighted_score': score * self.DIMENSIONS[dim]['weight'],
                    'name_cn': self.DIMENSIONS[dim]['cn_name'],
                    'name_en': self.DIMENSIONS[dim]['name']
                }
                for dim, score in scores.items()
            },
            'scoring_system': 'rule_based_6_dimension'
        }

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