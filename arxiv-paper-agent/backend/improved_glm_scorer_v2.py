"""
改进的 GLM-4 论文评分客户端 V2
支持多子类权重、跨类对齐、校准机制和多模态预留
"""
import os
import requests
import logging
import json
import numpy as np
from typing import Dict, Any, Optional, List, Tuple
from scipy import stats
import time

logger = logging.getLogger(__name__)

# 从环境变量读取配置
ZHIPU_API_KEY = os.getenv("ZHIPU_API_KEY")
BIGMODEL_URL = os.getenv("ZHIPU_API_URL", "https://open.bigmodel.cn/api/paas/v4/chat/completions")


class ImprovedGLMScorerV2:
    """改进的GLM-4论文智能评分器 V2（支持多子类、跨类对齐、校准）"""

    # 默认6维度评分体系
    DEFAULT_DIMENSIONS = {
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

    def __init__(
        self,
        api_key: str = None,
        default_model: str = None,
        category_weights: Optional[Dict[str, Dict[str, float]]] = None
    ):
        """
        初始化改进的GLM评分器V2

        Args:
            api_key: API密钥
            default_model: 默认模型
            category_weights: 子类特定权重字典，格式：{category: {dim: weight, ...}}
        """
        if not (api_key or ZHIPU_API_KEY):
            logger.warning("⚠️ ZHIPU_API_KEY not found")
            self.api_key = None
        else:
            self.api_key = api_key or ZHIPU_API_KEY

        self.default_model = default_model or os.getenv("MODEL_NAME", "glm-4")
        self.api_url = BIGMODEL_URL

        # 子类权重
        self.category_weights = category_weights or {}

        logger.info(f"ImprovedGLMScorerV2 initialized with model: {self.default_model}")
        if self.category_weights:
            logger.info(f"Loaded category-specific weights for: {list(self.category_weights.keys())}")

    def get_dimension_weights(self, category: str) -> Dict[str, float]:
        """获取指定子类的维度权重"""
        if category in self.category_weights:
            return {
                dim: self.category_weights[category][dim]
                for dim in self.DEFAULT_DIMENSIONS.keys()
            }
        else:
            # 使用默认权重
            return {
                dim: data['weight']
                for dim, data in self.DEFAULT_DIMENSIONS.items()
            }

    def score_single_paper(
        self,
        title: str,
        abstract: str,
        category: str,
        hooks: Optional[str] = None,
        peer_context: Optional[List[Dict]] = None,
        model: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        单篇评分（使用子类特定权重）

        Args:
            title: 论文标题
            abstract: 论文摘要
            category: 论文子类 (如 cs.CV, cs.CL等)
            hooks: 快读抓手（关键信息摘录）
            peer_context: 同批论文的已评分摘要（用于强制分散）
            model: 模型名称

        Returns:
            包含各维度评分、WPS总分和说明的字典
        """
        mdl = model or self.default_model

        if not self.api_key:
            raise RuntimeError("ZHIPU_API_KEY is not set")

        # 获取子类特定权重
        weights = self.get_dimension_weights(category)

        prompt = self._build_single_score_prompt(
            title, abstract, category, weights, hooks, peer_context
        )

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
                            'content': f'''你是资深{category}研究评审员。你的任务是在同一批论文中输出"可分辨"的分数，避免挤分。
评分采用 6 个维度（0~5，步长 0.5）与加权总分 WPS=Σ Wi*Si。严禁给出相同总分；若总分接近，
必须按子类{category}的优先级进行 tie-break。若缺证据，保守打分并说明依据。'''
                        },
                        {
                            'role': 'user',
                            'content': prompt
                        }
                    ],
                    'temperature': 0.3,
                    'max_tokens': 1200
                },
                timeout=30
            )

            if response.status_code == 200:
                data = response.json()
                if 'choices' in data and len(data['choices']) > 0:
                    content = data['choices'][0]['message']['content']
                    result = self._parse_single_score(content, weights)
                    if result:
                        result['category'] = category
                        logger.info(f"[{category}] 单篇评分成功: {title[:50]}... WPS={result.get('WPS', 0):.2f}")
                        return result
                    else:
                        logger.warning(f"无法解析评分结果: {content[:200]}")
            else:
                logger.error(f"GLM-4 API错误: {response.status_code}")

        except Exception as e:
            logger.error(f"单篇评分失败: {e}")

        return None

    def batch_rank_by_category(
        self,
        papers_by_category: Dict[str, List[Dict[str, Any]]],
        use_pairwise: bool = True,
        max_pairs_per_category: int = None,
        delay: float = 1.5
    ) -> Dict[str, Dict[str, Any]]:
        """
        按子类批量评分和排序，然后跨类对齐

        Args:
            papers_by_category: 按子类分组的论文字典 {category: [papers]}
            use_pairwise: 是否使用成对比较
            max_pairs_per_category: 每个子类最多比较的对数
            delay: API调用间隔

        Returns:
            包含所有论文评分和全局排名的字典
        """
        logger.info("="*60)
        logger.info("开始多子类评分和排序")
        logger.info(f"子类数量: {len(papers_by_category)}")
        logger.info("="*60)

        # 第1步：对每个子类单独评分和排序
        category_results = {}

        for category, papers in papers_by_category.items():
            logger.info(f"\n{'='*60}")
            logger.info(f"处理子类: {category} ({len(papers)} 篇论文)")
            logger.info(f"{'='*60}")

            if use_pairwise:
                # 使用成对比较+BTL聚合
                scores = self._batch_pairwise_rank_single_category(
                    papers=papers,
                    category=category,
                    max_pairs=max_pairs_per_category,
                    delay=delay
                )
            else:
                # 仅单点评分
                scores = self._batch_single_score_category(
                    papers=papers,
                    category=category,
                    delay=delay
                )

            category_results[category] = scores

        # 第2步：子类内强制分散
        logger.info("\n第2步：子类内强制分散...")
        for category in category_results:
            category_results[category] = self._enforce_min_gap(
                category_results[category],
                min_gap=0.7
            )

        # 第3步：跨类对齐
        logger.info("\n第3步：跨类对齐...")
        aligned_results = self._cross_category_alignment(category_results)

        # 第4步：全局排名
        logger.info("\n第4步：生成全局排名...")
        all_papers = []
        for paper_id, data in aligned_results.items():
            all_papers.append((paper_id, data['aligned_score']))

        all_papers.sort(key=lambda x: x[1], reverse=True)

        for global_rank, (paper_id, _) in enumerate(all_papers, 1):
            aligned_results[paper_id]['global_rank'] = global_rank

        logger.info("\n✅ 多子类评分和排序完成！")

        return aligned_results

    def _batch_single_score_category(
        self,
        papers: List[Dict[str, Any]],
        category: str,
        delay: float = 1.5
    ) -> Dict[str, Any]:
        """对单个子类的所有论文进行单点评分"""
        scores = {}
        peer_context = []

        for paper in papers:
            score_result = self.score_single_paper(
                title=paper.get('title', ''),
                abstract=paper.get('abstract', ''),
                category=category,
                hooks=paper.get('hooks', ''),
                peer_context=peer_context
            )

            if score_result:
                paper_id = paper.get('arxiv_id', paper.get('id', ''))
                scores[paper_id] = {
                    'single_WPS': score_result.get('WPS', 0),
                    'final_score': score_result.get('WPS', 0),
                    'single_scores': score_result.get('scores', {}),
                    'takeaway': score_result.get('one_sentence_takeaway', ''),
                    'category': category
                }

                # 更新peer_context
                peer_context.append({
                    'title': paper.get('title', '')[:50],
                    'WPS': score_result.get('WPS', 0),
                    'takeaway': score_result.get('one_sentence_takeaway', '')
                })

            time.sleep(delay)

        return scores

    def _batch_pairwise_rank_single_category(
        self,
        papers: List[Dict[str, Any]],
        category: str,
        max_pairs: int = None,
        delay: float = 1.5
    ) -> Dict[str, Any]:
        """对单个子类使用成对比较+BTL聚合"""
        n = len(papers)

        # 1. 单篇评分
        logger.info(f"[{category}] 第1阶段：单篇评分 {n} 篇论文...")
        single_scores = {}
        peer_context = []

        for paper in papers:
            score_result = self.score_single_paper(
                title=paper.get('title', ''),
                abstract=paper.get('abstract', ''),
                category=category,
                hooks=paper.get('hooks', ''),
                peer_context=peer_context
            )

            if score_result:
                paper_id = paper.get('arxiv_id', paper.get('id', ''))
                single_scores[paper_id] = score_result

                peer_context.append({
                    'title': paper.get('title', '')[:50],
                    'WPS': score_result.get('WPS', 0),
                    'takeaway': score_result.get('one_sentence_takeaway', '')
                })

            time.sleep(delay)

        # 2. 成对比较
        logger.info(f"[{category}] 第2阶段：成对比较...")
        pairs = []

        # 生成配对
        if max_pairs:
            import random
            all_pairs = [(i, j) for i in range(n) for j in range(i+1, n)]
            sampled = random.sample(all_pairs, min(max_pairs, len(all_pairs)))
            pair_indices = sampled
        else:
            pair_indices = [(i, j) for i in range(n) for j in range(i+1, n)]

        logger.info(f"[{category}] 将进行 {len(pair_indices)} 次成对比较...")

        for idx_a, idx_b in pair_indices:
            paper_a = papers[idx_a]
            paper_b = papers[idx_b]

            result = self.pairwise_compare(paper_a, paper_b, category)

            if result:
                winner = result['winner']
                margin = result['margin']
                margin_weight = {'slight': 1.0, 'clear': 2.0, 'strong': 3.0}.get(margin, 1.0)

                pairs.append({
                    'i': idx_a,
                    'j': idx_b,
                    'winner_is_i': (winner == 'A'),
                    'weight': margin_weight
                })

            time.sleep(delay)

        # 3. BTL聚合
        logger.info(f"[{category}] 第3阶段：BTL聚合...")
        btl_scores = self._fit_bradley_terry_luce(pairs, n)

        # 4. 融合
        alpha = 0.4
        final_scores = {}

        for i, paper in enumerate(papers):
            paper_id = paper.get('arxiv_id', paper.get('id', ''))

            single_wps = single_scores.get(paper_id, {}).get('WPS', 2.5)
            btl_score = btl_scores[i]

            final_score = alpha * single_wps + (1 - alpha) * btl_score

            final_scores[paper_id] = {
                'single_WPS': single_wps,
                'btl_score': btl_score,
                'final_score': final_score,
                'single_scores': single_scores.get(paper_id, {}).get('scores', {}),
                'takeaway': single_scores.get(paper_id, {}).get('one_sentence_takeaway', ''),
                'category': category
            }

        return final_scores

    def pairwise_compare(
        self,
        paper_a: Dict[str, Any],
        paper_b: Dict[str, Any],
        category: str,
        model: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """成对比较（考虑子类特定优先级）"""
        mdl = model or self.default_model

        if not self.api_key:
            raise RuntimeError("ZHIPU_API_KEY is not set")

        weights = self.get_dimension_weights(category)
        prompt = self._build_pairwise_prompt(paper_a, paper_b, category, weights)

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
                            'content': f'你是严格的{category}论文评审员，专注于成对比较。基于该子类的维度优先级进行判断。'
                        },
                        {
                            'role': 'user',
                            'content': prompt
                        }
                    ],
                    'temperature': 0.2,
                    'max_tokens': 800
                },
                timeout=25
            )

            if response.status_code == 200:
                data = response.json()
                if 'choices' in data and len(data['choices']) > 0:
                    content = data['choices'][0]['message']['content']
                    result = self._parse_pairwise_result(content)
                    if result:
                        logger.info(f"[{category}] 成对比较成功: {result['winner']} 胜出 (差距: {result['margin']})")
                        return result
            else:
                logger.error(f"GLM-4 API错误: {response.status_code}")

        except Exception as e:
            logger.error(f"成对比较失败: {e}")

        return None

    def _cross_category_alignment(
        self,
        category_results: Dict[str, Dict[str, Any]],
        scale_factor: float = 0.8
    ) -> Dict[str, Any]:
        """
        跨类对齐：使用z-score标准化 + 温和缩放

        Args:
            category_results: {category: {paper_id: {..., final_score}, ...}}
            scale_factor: 缩放系数（默认0.8）

        Returns:
            对齐后的所有论文评分字典
        """
        aligned_results = {}

        # 对每个子类进行z-score标准化
        for category, scores_dict in category_results.items():
            scores = [data['final_score'] for data in scores_dict.values()]

            if len(scores) < 2:
                # 太少样本，不做标准化
                for paper_id, data in scores_dict.items():
                    aligned_data = data.copy()
                    aligned_data['aligned_score'] = data['final_score']
                    aligned_data['z_score'] = 0.0
                    aligned_results[paper_id] = aligned_data
                continue

            mean = np.mean(scores)
            std = np.std(scores)

            if std < 1e-6:
                std = 1.0  # 避免除零

            for paper_id, data in scores_dict.items():
                z_score = (data['final_score'] - mean) / std

                # 温和缩放：z_score * scale_factor + 均值回归
                aligned_score = z_score * scale_factor + (1 - scale_factor) * 0

                # 转换回0-5范围（z-score通常在-3到3之间）
                # 映射：z=-3 → 0, z=0 → 2.5, z=3 → 5
                aligned_score = 2.5 + aligned_score * (5.0 / 6.0)  # z=3 → 5, z=-3 → 0
                aligned_score = max(0.0, min(5.0, aligned_score))  # 确保在0-5范围内

                aligned_data = data.copy()
                aligned_data['z_score'] = z_score
                aligned_data['aligned_score'] = aligned_score
                aligned_results[paper_id] = aligned_data

        return aligned_results

    def _fit_bradley_terry_luce(
        self,
        pairs: List[Dict],
        n_items: int,
        l2_reg: float = 1e-3,
        max_iter: int = 200
    ) -> np.ndarray:
        """拟合Bradley-Terry-Luce模型（同v1）"""
        theta = np.zeros(n_items)

        for iteration in range(max_iter):
            g = np.zeros_like(theta)
            H = np.zeros((n_items, n_items))

            for pair in pairs:
                i, j = pair['i'], pair['j']
                w = pair['weight']
                yi = 1.0 if pair['winner_is_i'] else 0.0

                pi = 1.0 / (1.0 + np.exp(theta[j] - theta[i]))

                g[i] += w * (yi - pi)
                g[j] += w * ((1 - yi) - (1 - pi))

                s = w * pi * (1 - pi)
                H[i, i] += s
                H[j, j] += s
                H[i, j] -= s
                H[j, i] -= s

            g -= l2_reg * theta
            H += l2_reg * np.eye(n_items)

            try:
                step = np.linalg.solve(H + 1e-6 * np.eye(n_items), g)
                theta += step

                if np.linalg.norm(step) < 1e-5:
                    logger.info(f"BTL收敛于第 {iteration+1} 次迭代")
                    break
            except np.linalg.LinAlgError:
                logger.warning("BTL求解失败，使用当前theta")
                break

        # 归一化到0-5
        theta_min, theta_max = theta.min(), theta.max()
        if theta_max - theta_min > 1e-9:
            theta_norm = (theta - theta_min) / (theta_max - theta_min) * 5.0
        else:
            theta_norm = np.full(n_items, 2.5)

        return theta_norm

    def _enforce_min_gap(
        self,
        scores_dict: Dict[str, Dict],
        min_gap: float = 0.7
    ) -> Dict[str, Dict]:
        """强制最小分数间隔（同v1）"""
        sorted_items = sorted(scores_dict.items(),
                             key=lambda x: x[1]['final_score'],
                             reverse=True)

        adjusted_scores = {}

        for i, (paper_id, data) in enumerate(sorted_items):
            if i == 0:
                adjusted_scores[paper_id] = data.copy()
            else:
                prev_score = adjusted_scores[sorted_items[i-1][0]]['final_score']
                current_score = data['final_score']

                if prev_score - current_score < min_gap:
                    new_score = prev_score - min_gap
                    adjusted_data = data.copy()
                    adjusted_data['final_score'] = new_score
                    adjusted_data['gap_enforced'] = True
                    adjusted_scores[paper_id] = adjusted_data
                else:
                    adjusted_scores[paper_id] = data.copy()

        return adjusted_scores

    def _build_single_score_prompt(
        self,
        title: str,
        abstract: str,
        category: str,
        weights: Dict[str, float],
        hooks: Optional[str],
        peer_context: Optional[List[Dict]]
    ) -> str:
        """构建单篇评分提示词（包含子类特定权重）"""

        hooks_text = f"\n关键信息摘录：{hooks}" if hooks else ""

        peer_text = ""
        if peer_context:
            peer_lines = []
            for p in peer_context[-3:]:
                peer_lines.append(f"- {p['title']}... | WPS={p['WPS']:.2f}")
            peer_text = f"\n\n同批已评分论文（参考）：\n" + "\n".join(peer_lines)

        # 动态生成权重文本
        weights_text = "\n".join([
            f"{i+1}) **{self.DEFAULT_DIMENSIONS[dim]['name']}** (权重{weights[dim]:.2f})\n"
            f"   - {self.DEFAULT_DIMENSIONS[dim]['description']}\n"
            f"   - 0=无；2.5=中等；5=杰出"
            for i, dim in enumerate(self.DEFAULT_DIMENSIONS.keys())
        ])

        prompt = f"""
【子类】{category}
【论文元信息】
标题：{title}
摘要：{abstract}{hooks_text}{peer_text}

【评分维度与权重】（0~5，步长0.5）

{weights_text}

【输出要求（严格JSON）】
{{
  "scores": {{
    "architecture_primitive": x.x,
    "alignment_posttrain": x.x,
    "reasoning_method": x.x,
    "engineering_practicality": x.x,
    "evidence_repro": x.x,
    "responsibility_fairness": x.x
  }},
  "WPS": yy.y,
  "rank_tie_break_notes": "如分数接近，如何按{category}子类优先级打破平手",
  "one_sentence_takeaway": "<=30字，总结独到价值点",
  "risk_flags": []
}}

【强制分散】
- 若本批已有论文的WPS接近，请至少拉开0.7；不允许完全相同的WPS
- WPS = Σ Wi*Si（使用上述权重计算加权总分）
"""
        return prompt

    def _build_pairwise_prompt(
        self,
        paper_a: Dict[str, Any],
        paper_b: Dict[str, Any],
        category: str,
        weights: Dict[str, float]
    ) -> str:
        """构建成对比较提示词"""

        a_title = paper_a.get('title', '')
        a_abs = paper_a.get('abstract', '')
        a_hooks = paper_a.get('hooks', '')

        b_title = paper_b.get('title', '')
        b_abs = paper_b.get('abstract', '')
        b_hooks = paper_b.get('hooks', '')

        # 按权重排序维度
        sorted_dims = sorted(
            self.DEFAULT_DIMENSIONS.keys(),
            key=lambda d: weights[d],
            reverse=True
        )
        priority_text = " > ".join([self.DEFAULT_DIMENSIONS[d]['name'] for d in sorted_dims])

        prompt = f"""
请比较两篇{category}论文，按维度优先级判定谁更优，并给出"差距档位"与3条证据化理由。

【{category}维度优先级】{priority_text}

【论文A】
标题：{a_title}
摘要：{a_abs}
抓手：{a_hooks}

【论文B】
标题：{b_title}
摘要：{b_abs}
抓手：{b_hooks}

【输出（严格JSON）】
{{
  "winner": "A" | "B",
  "margin": "slight" | "clear" | "strong",
  "reasons": [
    {{"dimension":"...","evidence":"..."}},
    {{"dimension":"...","evidence":"..."}},
    {{"dimension":"...","evidence":"..."}}
  ],
  "caveats": "不确定性与缺证据之处"
}}
"""
        return prompt

    def _parse_single_score(self, content: str, weights: Dict[str, float]) -> Optional[Dict[str, Any]]:
        """解析单篇评分结果"""
        try:
            import re
            json_match = re.search(r'\{.*\}', content, re.DOTALL)

            if json_match:
                result = json.loads(json_match.group())

                if 'scores' in result:
                    scores = result['scores']
                    required = list(self.DEFAULT_DIMENSIONS.keys())

                    if all(dim in scores for dim in required):
                        # 使用传入的weights计算加权总分
                        wps = sum(
                            float(scores[dim]) * weights[dim]
                            for dim in required
                        )
                        result['WPS'] = wps
                        return result

        except Exception as e:
            logger.error(f"解析单篇评分失败: {e}")

        return None

    def _parse_pairwise_result(self, content: str) -> Optional[Dict[str, Any]]:
        """解析成对比较结果（同v1）"""
        try:
            import re
            json_match = re.search(r'\{.*\}', content, re.DOTALL)

            if json_match:
                result = json.loads(json_match.group())

                if 'winner' in result and 'margin' in result:
                    return result

        except Exception as e:
            logger.error(f"解析成对比较失败: {e}")

        return None
