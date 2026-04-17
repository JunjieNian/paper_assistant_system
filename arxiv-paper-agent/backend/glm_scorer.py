"""
GLM-4 论文评分客户端
使用GLM-4 API对ArXiv论文进行智能评分
"""
import os
import requests
import logging
import json
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

# 从环境变量读取配置
ZHIPU_API_KEY = os.getenv("ZHIPU_API_KEY")
BIGMODEL_URL = os.getenv("ZHIPU_API_URL", "https://open.bigmodel.cn/api/paas/v4/chat/completions")


class GLMScorer:
    """GLM-4论文智能评分器"""

    # 6维度评分体系（0-1范围，带权重）
    DIMENSIONS = {
        'architecture_primitive': {
            'weight': 0.28,
            'name': '体系结构/原语创新',
            'description': '是否提出可迁移的"原生/统一"原语或训练组织，可替代或重塑主流范式'
        },
        'alignment_posttrain': {
            'weight': 0.22,
            'name': '对齐/后训练范式',
            'description': '是否提供对齐新范式并能缓解reward hacking/偏置累积'
        },
        'reasoning_method': {
            'weight': 0.18,
            'name': '推理范式与方法学',
            'description': '是否在推理上提供可操作的策略化新路'
        },
        'engineering_practicality': {
            'weight': 0.14,
            'name': '工程可用性/无训练落地',
            'description': '是否能训练免/低侵入地提升实际可用性'
        },
        'evidence_repro': {
            'weight': 0.10,
            'name': '证据力度与可复现性',
            'description': '公开代码/数据/指标完备性，跨基准泛化证据'
        },
        'responsibility_fairness': {
            'weight': 0.08,
            'name': '责任/公平与风险缓解',
            'description': '是否显著揭示并缓解真实产品风险'
        }
    }

    def __init__(self, api_key: str = None, default_model: str = None):
        """
        初始化 GLM 评分器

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
        logger.info(f"GLMScorer initialized with model: {self.default_model}")

    def score_paper(
        self,
        title: str,
        abstract: str,
        authors: list,
        categories: list,
        model: Optional[str] = None
    ) -> Optional[Dict[str, float]]:
        """
        使用GLM-4对论文进行多维度评分

        Args:
            title: 论文标题
            abstract: 论文摘要
            authors: 作者列表
            categories: 分类列表
            model: 模型名称，如果不提供则使用默认模型

        Returns:
            包含各维度评分的字典，如果失败返回None
        """
        mdl = model or self.default_model

        if not self.api_key:
            raise RuntimeError("ZHIPU_API_KEY is not set")

        prompt = self._build_scoring_prompt(title, abstract, authors, categories)

        try:
            response = requests.post(
                self.api_url,
                headers={
                    'Authorization': f'Bearer {self.api_key}',
                    'Content-Type': 'application/json'
                },
                json={
                    'model': mdl,
                    'messages': [
                        {
                            'role': 'system',
                            'content': '你是一位专业的学术论文评审员。你会公正地评估论文质量，给予合理的分数。ArXiv上的论文整体质量较高，优秀的论文应该获得0.80-0.95的分数，中等质量论文获得0.65-0.80的分数，较差的论文获得0.45-0.65的分数。请客观评分，充分利用评分空间。'
                        },
                        {
                            'role': 'user',
                            'content': prompt
                        }
                    ],
                    'temperature': 0.1,  # 降低temperature以提高评分一致性，减少随机波动
                    'max_tokens': 800
                },
                timeout=15  # 15秒超时
            )

            if response.status_code == 200:
                data = response.json()
                if 'choices' in data and len(data['choices']) > 0:
                    content = data['choices'][0]['message']['content']
                    scores = self._parse_scores(content)
                    if scores:
                        logger.info(f"GLM-4评分成功: {title[:50]}...")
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

    def _build_scoring_prompt(
        self,
        title: str,
        abstract: str,
        authors: list,
        categories: list
    ) -> str:
        """构建评分提示词（使用v2的6维度体系）"""

        authors_str = ", ".join(authors[:5])  # 最多显示5个作者
        categories_str = ", ".join(categories)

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
请对以下ArXiv论文进行客观评分。使用改进的6维度评分体系，每个维度给出0-1之间的分数（保留2位小数）。

**论文信息：**
标题: {title}
作者: {authors_str}
分类: {categories_str}

**摘要：**
{abstract}

**评分维度与权重：**

{dimensions_text}

**评分原则（极其重要）：**
1. **使用锚定点作为参考标准**，充分利用评分范围（0.0-1.0）
2. **公正评分**：根据论文实际质量给分，ArXiv上的论文整体质量较高，大部分论文应该获得较高分数
3. **权重意识**：注意各维度的权重不同，architecture_primitive和alignment_posttrain权重最高
4. **客观评价**：既要看到亮点也要注意不足，给出合理的分数
5. **分数分布参考**（ArXiv高质量论文的期望分布）：
   - 0.30-0.50: 质量较差（约5%）
   - 0.50-0.70: 中等水平（约20%）
   - 0.70-0.85: 优秀论文（约50%）
   - 0.85-0.95: 非常优秀（约20%）
   - 0.95-1.00: 顶级突破性论文（约5%）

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

    def _parse_scores(self, content: str) -> Optional[Dict[str, float]]:
        """解析GLM-4返回的评分结果（使用v2的6维度）"""
        try:
            # 尝试提取JSON部分
            import re

            # 查找JSON对象
            json_match = re.search(r'\{[^{}]*\}', content, re.DOTALL)
            if json_match:
                scores_dict = json.loads(json_match.group())

                # 验证所有必需的字段（新的6个维度）
                required_fields = list(self.DIMENSIONS.keys())
                if all(field in scores_dict for field in required_fields):
                    # 确保所有分数在0-1范围内，并应用分数映射
                    validated_scores = {}
                    for field in required_fields:
                        score = float(scores_dict[field])
                        score = max(0.0, min(1.0, score))
                        # 应用分数映射：将[0.50, 0.85]映射到[0.70, 0.95]
                        # 这使得高分论文能达到90+分
                        score = self._apply_score_mapping(score)
                        validated_scores[field] = score
                    return validated_scores

        except json.JSONDecodeError as e:
            logger.error(f"JSON解析失败: {e}, content: {content[:200]}")
        except Exception as e:
            logger.error(f"评分解析错误: {e}")

        return None

    def _apply_score_mapping(self, score: float) -> float:
        """
        应用分数映射，将GLM的保守评分映射到更合理的范围

        映射规则：
        - [0.00, 0.50] -> [0.00, 0.70] (线性映射)
        - [0.50, 0.85] -> [0.70, 0.95] (线性映射)
        - [0.85, 1.00] -> [0.95, 1.00] (线性映射)

        这使得：
        - 0.70分 -> 0.84分
        - 0.75分 -> 0.88分
        - 0.80分 -> 0.91分
        """
        if score <= 0.50:
            # 低分区间：0.00-0.50 -> 0.00-0.70
            return score * 1.4
        elif score <= 0.85:
            # 中高分区间：0.50-0.85 -> 0.70-0.95
            return 0.70 + (score - 0.50) * (0.95 - 0.70) / (0.85 - 0.50)
        else:
            # 超高分区间：0.85-1.00 -> 0.95-1.00
            return 0.95 + (score - 0.85) * (1.00 - 0.95) / (1.00 - 0.85)


    def batch_score_papers(
        self,
        papers: list,
        max_papers: int = 10,
        delay: float = 1.0
    ) -> Dict[str, Dict[str, float]]:
        """
        批量评分论文（带延迟以避免API限流）

        Args:
            papers: 论文列表
            max_papers: 最多评分的论文数量
            delay: 每次API调用之间的延迟（秒）

        Returns:
            论文ID到评分的映射
        """
        import time

        results = {}
        count = 0

        for paper in papers[:max_papers]:
            if count >= max_papers:
                break

            paper_id = paper.get('arxiv_id', '')
            title = paper.get('title', '')
            abstract = paper.get('abstract', '')
            authors = paper.get('authors', [])
            categories = paper.get('categories', [])

            if not title or not abstract:
                continue

            scores = self.score_paper(title, abstract, authors, categories)
            if scores:
                results[paper_id] = scores
                count += 1

            # 添加延迟避免API限流
            if count < max_papers:
                time.sleep(delay)

        logger.info(f"批量评分完成: {count}/{len(papers)} 篇论文")
        return results

    def score_paper_full(
        self,
        title: str,
        fulltext: str,
        authors: list,
        categories: list,
        arxiv_id: str = "",
        model: Optional[str] = None
    ) -> Optional[Dict[str, float]]:
        """
        使用GLM-4对论文全文进行多维度评分（改进版，使用锚定评分）

        Args:
            title: 论文标题
            fulltext: 论文全文（包含摘要、引言、方法、实验、结论等章节）
            authors: 作者列表
            categories: 分类列表
            arxiv_id: ArXiv ID（用于日志）
            model: 模型名称，如果不提供则使用默认模型

        Returns:
            包含各维度评分的字典，如果失败返回None
        """
        mdl = model or self.default_model

        if not self.api_key:
            raise RuntimeError("ZHIPU_API_KEY is not set")

        prompt = self._build_fulltext_scoring_prompt(title, fulltext, authors, categories)

        try:
            response = requests.post(
                self.api_url,
                headers={
                    'Authorization': f'Bearer {self.api_key}',
                    'Content-Type': 'application/json'
                },
                json={
                    'model': mdl,
                    'messages': [
                        {
                            'role': 'system',
                            'content': '你是一位严格的学术论文评审专家，以批判性思维和高标准著称。你倾向于给出较低的分数，只有真正优秀的论文才能获得高分（>0.80）。大多数论文应该获得0.50-0.70的分数。你的评分基于论文全文内容，严格遵循正态分布和锚定点标准，避免评分通胀。'
                        },
                        {
                            'role': 'user',
                            'content': prompt
                        }
                    ],
                    'temperature': 0.35,  # 适度temperature获得更好的评分区分度
                    'max_tokens': 1000
                },
                timeout=30  # 全文评分需要更长时间
            )

            if response.status_code == 200:
                data = response.json()
                if 'choices' in data and len(data['choices']) > 0:
                    content = data['choices'][0]['message']['content']
                    scores = self._parse_scores(content)
                    if scores:
                        logger.info(f"GLM-4全文评分成功: {arxiv_id or title[:50]}...")
                        return scores
                    else:
                        logger.warning(f"无法解析GLM-4全文评分结果: {content[:200]}")
            else:
                logger.error(f"GLM-4 API错误: {response.status_code}")

        except requests.exceptions.Timeout:
            logger.warning(f"GLM-4全文评分超时: {arxiv_id or title[:50]}...")
        except Exception as e:
            logger.error(f"GLM-4全文评分失败: {e}")

        return None

    def _build_fulltext_scoring_prompt(
        self,
        title: str,
        fulltext: str,
        authors: list,
        categories: list
    ) -> str:
        """构建全文评分提示词（使用v2的6维度体系）"""

        authors_str = ", ".join(authors[:5])
        categories_str = ", ".join(categories)

        # 截断全文到合理长度（避免超过token限制）
        max_fulltext_len = 8000  # 约2000 tokens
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
请对以下ArXiv论文进行客观评分。你将看到论文的**完整内容**，请基于全文内容使用改进的6维度评分体系进行深入评估。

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

    def listwise_rank_and_score(
        self,
        papers: list,
        max_papers: int = 10,
        model: Optional[str] = None
    ) -> Optional[Dict[str, Dict[str, Any]]]:
        """
        使用GLM-4对一批论文进行列表式排序和评分（对比评分）

        Args:
            papers: 论文列表，每个论文应包含 title, abstract, authors, categories
            max_papers: 最多评分的论文数量
            model: 模型名称，如果不提供则使用默认模型

        Returns:
            论文ID到评分和排名的映射，如果失败返回None
        """
        if not papers or len(papers) == 0:
            return None

        mdl = model or self.default_model

        if not self.api_key:
            raise RuntimeError("ZHIPU_API_KEY is not set")

        # 限制论文数量
        papers = papers[:max_papers]

        prompt = self._build_listwise_prompt(papers)

        try:
            response = requests.post(
                self.api_url,
                headers={
                    'Authorization': f'Bearer {self.api_key}',
                    'Content-Type': 'application/json'
                },
                json={
                    'model': mdl,
                    'messages': [
                        {
                            'role': 'system',
                            'content': '你是一位资深的学术论文评审专家。你将同时评估多篇论文，通过对比评估给出相对排名和评分，确保评分的可比性。'
                        },
                        {
                            'role': 'user',
                            'content': prompt
                        }
                    ],
                    'temperature': 0.2,
                    'max_tokens': 2000
                },
                timeout=45  # 列表式评分需要更长时间
            )

            if response.status_code == 200:
                data = response.json()
                if 'choices' in data and len(data['choices']) > 0:
                    content = data['choices'][0]['message']['content']
                    results = self._parse_listwise_results(content, papers)
                    if results:
                        logger.info(f"GLM-4列表式评分成功: {len(results)} 篇论文")
                        return results
                    else:
                        logger.warning(f"无法解析GLM-4列表式评分结果: {content[:200]}")
            else:
                logger.error(f"GLM-4 API错误: {response.status_code}")

        except requests.exceptions.Timeout:
            logger.warning(f"GLM-4列表式评分超时")
        except Exception as e:
            logger.error(f"GLM-4列表式评分失败: {e}")

        return None

    def _build_listwise_prompt(self, papers: list) -> str:
        """构建列表式评分提示词"""

        papers_info = []
        for i, paper in enumerate(papers, 1):
            title = paper.get('title', '')
            abstract = paper.get('abstract', '')
            authors = paper.get('authors', [])
            categories = paper.get('categories', [])

            authors_str = ", ".join(authors[:3]) if authors else "未知"
            categories_str = ", ".join(categories) if categories else "未知"

            # 截断过长的摘要
            if len(abstract) > 500:
                abstract = abstract[:500] + "..."

            papers_info.append(f"""
**论文 {i}:**
标题: {title}
作者: {authors_str}
分类: {categories_str}
摘要: {abstract}
""")

        papers_text = "\n".join(papers_info)

        # 生成维度列表
        dimensions_list = ", ".join([data['name'] for data in self.DIMENSIONS.values()])

        prompt = f"""
请同时评估以下 {len(papers)} 篇论文，通过对比给出相对排名和评分。

{papers_text}

**任务：**
1. 仔细阅读并对比所有论文
2. 从6个维度评估每篇论文：{dimensions_list}
3. 给出每篇论文的综合排名（1表示最好）
4. 确保评分能够反映论文之间的相对质量差异

**评分维度：**
{chr(10).join([f"- {dim}: {data['name']} (权重{data['weight']:.2f})" for dim, data in self.DIMENSIONS.items()])}

**评分标准（使用锚定点）：**
- 0.00: 无此特征
- 0.50: 中等水平
- 0.80: 很强
- 1.00: 杰出

**输出格式（JSON数组）：**
[
  {{
    "paper_index": 1,
    "rank": 1,
    "scores": {{
      "architecture_primitive": 0.XX,
      "alignment_posttrain": 0.XX,
      "reasoning_method": 0.XX,
      "engineering_practicality": 0.XX,
      "evidence_repro": 0.XX,
      "responsibility_fairness": 0.XX
    }}
  }},
  ...
]

请仅输出JSON数组，不要包含其他解释文字。
"""
        return prompt

    def _parse_listwise_results(
        self,
        content: str,
        papers: list
    ) -> Optional[Dict[str, Dict[str, Any]]]:
        """解析列表式评分结果"""
        try:
            import re

            # 查找JSON数组
            json_match = re.search(r'\[.*\]', content, re.DOTALL)
            if json_match:
                results_list = json.loads(json_match.group())

                # 转换为以论文ID为键的字典
                results_dict = {}
                for result in results_list:
                    paper_index = result.get('paper_index', 0) - 1  # 转换为0-based索引
                    if 0 <= paper_index < len(papers):
                        paper = papers[paper_index]
                        paper_id = paper.get('arxiv_id', '') or paper.get('id', f"paper_{paper_index}")

                        scores = result.get('scores', {})
                        rank = result.get('rank', 0)

                        # 验证评分（使用新的6个维度）
                        required_fields = list(self.DIMENSIONS.keys())
                        if all(field in scores for field in required_fields):
                            validated_scores = {}
                            for field in required_fields:
                                score = float(scores[field])
                                score = max(0.0, min(1.0, score))
                                # 应用分数映射
                                score = self._apply_score_mapping(score)
                                validated_scores[field] = score

                            results_dict[paper_id] = {
                                'scores': validated_scores,
                                'rank': rank
                            }

                return results_dict if results_dict else None

        except json.JSONDecodeError as e:
            logger.error(f"JSON解析失败: {e}, content: {content[:200]}")
        except Exception as e:
            logger.error(f"列表式评分解析错误: {e}")

        return None
