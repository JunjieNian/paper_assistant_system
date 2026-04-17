"""
改进的 GLM-4 论文评分客户端
使用新的维度体系、成对比较和BTL聚合，提高评分准确性和区分度
"""
import os
import requests
import logging
import json
import numpy as np
from typing import Dict, Any, Optional, List, Tuple
import time

logger = logging.getLogger(__name__)

# 从环境变量读取配置
ZHIPU_API_KEY = os.getenv("ZHIPU_API_KEY")
BIGMODEL_URL = os.getenv("ZHIPU_API_URL", "https://open.bigmodel.cn/api/paas/v4/chat/completions")


class ImprovedGLMScorer:
    """改进的GLM-4论文智能评分器（支持成对比较和BTL聚合）"""

    # 新的6维度评分体系（针对GT优化）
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
            'description': '是否在多模态推理上提供可操作的策略化新路'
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
        """初始化改进的GLM评分器"""
        if not (api_key or ZHIPU_API_KEY):
            logger.warning("⚠️ ZHIPU_API_KEY not found")
            self.api_key = None
        else:
            self.api_key = api_key or ZHIPU_API_KEY

        self.default_model = default_model or os.getenv("MODEL_NAME", "glm-4")
        self.api_url = BIGMODEL_URL
        logger.info(f"ImprovedGLMScorer initialized with model: {self.default_model}")

    def score_single_paper(
        self,
        title: str,
        abstract: str,
        hooks: Optional[str] = None,
        peer_context: Optional[List[Dict]] = None,
        model: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        单篇评分（使用新维度体系和强制分散机制）

        Args:
            title: 论文标题
            abstract: 论文摘要
            hooks: 快读抓手（关键信息摘录）
            peer_context: 同批论文的已评分摘要（用于强制分散）
            model: 模型名称

        Returns:
            包含各维度评分、WPS总分和说明的字典
        """
        mdl = model or self.default_model

        if not self.api_key:
            raise RuntimeError("ZHIPU_API_KEY is not set")

        prompt = self._build_single_score_prompt(title, abstract, hooks, peer_context)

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
                            'content': '''你是资深多模态研究评审员。你的任务是在同一批论文中输出"可分辨"的分数，避免挤分。
评分采用 6 个维度（0~5，步长 0.5）与加权总分 WPS=Σ Wi*Si。严禁给出相同总分；若总分接近，
必须按优先级（体系结构/原语 > 对齐/后训练 > 推理范式 > 工程可用性 > 证据力度 > 责任/公平）
进行 tie-break。若缺证据，保守打分并说明依据。'''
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
                    result = self._parse_single_score(content)
                    if result:
                        logger.info(f"单篇评分成功: {title[:50]}... WPS={result.get('WPS', 0):.2f}")
                        return result
                    else:
                        logger.warning(f"无法解析评分结果: {content[:200]}")
            else:
                logger.error(f"GLM-4 API错误: {response.status_code}")

        except Exception as e:
            logger.error(f"单篇评分失败: {e}")

        return None

    def pairwise_compare(
        self,
        paper_a: Dict[str, Any],
        paper_b: Dict[str, Any],
        model: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        成对比较（A vs B）

        Args:
            paper_a: 论文A的信息字典（title, abstract, hooks）
            paper_b: 论文B的信息字典
            model: 模型名称

        Returns:
            包含winner、margin和reasons的字典
        """
        mdl = model or self.default_model

        if not self.api_key:
            raise RuntimeError("ZHIPU_API_KEY is not set")

        prompt = self._build_pairwise_prompt(paper_a, paper_b)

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
                            'content': '你是严格的论文评审员，专注于成对比较。基于维度优先级进行判断。'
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
                        logger.info(f"成对比较成功: {result['winner']} 胜出 (差距: {result['margin']})")
                        return result
            else:
                logger.error(f"GLM-4 API错误: {response.status_code}")

        except Exception as e:
            logger.error(f"成对比较失败: {e}")

        return None

    def batch_pairwise_rank(
        self,
        papers: List[Dict[str, Any]],
        max_pairs: int = None,
        delay: float = 1.5
    ) -> Dict[str, Any]:
        """
        批量成对比较并使用BTL聚合排序

        Args:
            papers: 论文列表（每个包含arxiv_id, title, abstract, hooks等）
            max_pairs: 最多比较的对数（None表示全部O(n²)）
            delay: API调用间隔（秒）

        Returns:
            包含BTL得分、单点得分和最终排名的字典
        """
        n = len(papers)

        # 1. 先对每篇论文单独评分
        logger.info(f"第1阶段：单篇评分 {n} 篇论文...")
        single_scores = {}
        peer_context = []

        for paper in papers:
            score_result = self.score_single_paper(
                title=paper.get('title', ''),
                abstract=paper.get('abstract', ''),
                hooks=paper.get('hooks', ''),
                peer_context=peer_context
            )

            if score_result:
                paper_id = paper.get('arxiv_id', paper.get('id', ''))
                single_scores[paper_id] = score_result

                # 更新peer_context
                peer_context.append({
                    'title': paper.get('title', '')[:50],
                    'WPS': score_result.get('WPS', 0),
                    'takeaway': score_result.get('one_sentence_takeaway', '')
                })

            time.sleep(delay)

        # 2. 成对比较
        logger.info(f"第2阶段：成对比较...")
        pairs = []

        # 生成所有配对或采样
        if max_pairs:
            # 采样策略：每篇论文至少与2-3篇比较
            import random
            all_pairs = [(i, j) for i in range(n) for j in range(i+1, n)]
            sampled = random.sample(all_pairs, min(max_pairs, len(all_pairs)))
            pair_indices = sampled
        else:
            # 完整配对
            pair_indices = [(i, j) for i in range(n) for j in range(i+1, n)]

        logger.info(f"将进行 {len(pair_indices)} 次成对比较...")

        for idx_a, idx_b in pair_indices:
            paper_a = papers[idx_a]
            paper_b = papers[idx_b]

            result = self.pairwise_compare(paper_a, paper_b)

            if result:
                winner = result['winner']
                margin = result['margin']

                # 转换margin为权重
                margin_weight = {'slight': 1.0, 'clear': 2.0, 'strong': 3.0}.get(margin, 1.0)

                pairs.append({
                    'i': idx_a,
                    'j': idx_b,
                    'winner_is_i': (winner == 'A'),
                    'weight': margin_weight
                })

            time.sleep(delay)

        # 3. BTL聚合
        logger.info(f"第3阶段：BTL聚合...")
        btl_scores = self._fit_bradley_terry_luce(pairs, n)

        # 4. 融合单点分数和BTL分数
        alpha = 0.4  # 40%单点分数，60% BTL分数
        final_scores = {}

        for i, paper in enumerate(papers):
            paper_id = paper.get('arxiv_id', paper.get('id', ''))

            single_wps = single_scores.get(paper_id, {}).get('WPS', 2.5)  # 默认中等分数
            btl_score = btl_scores[i]

            final_score = alpha * single_wps + (1 - alpha) * btl_score

            final_scores[paper_id] = {
                'single_WPS': single_wps,
                'btl_score': btl_score,
                'final_score': final_score,
                'single_scores': single_scores.get(paper_id, {}).get('scores', {}),
                'takeaway': single_scores.get(paper_id, {}).get('one_sentence_takeaway', '')
            }

        # 5. 防并列排序
        final_scores = self._enforce_min_gap(final_scores, min_gap=0.7)

        # 6. 生成排名
        ranked_ids = sorted(final_scores.keys(),
                           key=lambda k: final_scores[k]['final_score'],
                           reverse=True)

        for rank, paper_id in enumerate(ranked_ids, 1):
            final_scores[paper_id]['rank'] = rank

        logger.info("批量评分和排序完成！")

        return final_scores

    def _fit_bradley_terry_luce(
        self,
        pairs: List[Dict],
        n_items: int,
        l2_reg: float = 1e-3,
        max_iter: int = 200
    ) -> np.ndarray:
        """
        拟合Bradley-Terry-Luce模型

        Args:
            pairs: 成对比较结果列表
            n_items: 论文总数
            l2_reg: L2正则化系数
            max_iter: 最大迭代次数

        Returns:
            归一化到0-5的得分数组
        """
        theta = np.zeros(n_items)

        for iteration in range(max_iter):
            g = np.zeros_like(theta)
            H = np.zeros((n_items, n_items))

            for pair in pairs:
                i, j = pair['i'], pair['j']
                w = pair['weight']
                yi = 1.0 if pair['winner_is_i'] else 0.0

                # 计算概率
                pi = 1.0 / (1.0 + np.exp(theta[j] - theta[i]))

                # 梯度
                g[i] += w * (yi - pi)
                g[j] += w * ((1 - yi) - (1 - pi))

                # 海塞矩阵（近似）
                s = w * pi * (1 - pi)
                H[i, i] += s
                H[j, j] += s
                H[i, j] -= s
                H[j, i] -= s

            # L2正则化
            g -= l2_reg * theta
            H += l2_reg * np.eye(n_items)

            # 牛顿步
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
        """
        强制最小分数间隔（防并列）

        Args:
            scores_dict: 论文ID到分数字典的映射
            min_gap: 最小间隔

        Returns:
            调整后的分数字典
        """
        # 按final_score排序
        sorted_items = sorted(scores_dict.items(),
                             key=lambda x: x[1]['final_score'],
                             reverse=True)

        adjusted_scores = {}

        for i, (paper_id, data) in enumerate(sorted_items):
            if i == 0:
                # 第一名保持不变
                adjusted_scores[paper_id] = data.copy()
            else:
                prev_score = adjusted_scores[sorted_items[i-1][0]]['final_score']
                current_score = data['final_score']

                if prev_score - current_score < min_gap:
                    # 强制拉开间距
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
        hooks: Optional[str],
        peer_context: Optional[List[Dict]]
    ) -> str:
        """构建单篇评分提示词"""

        hooks_text = f"\n关键信息摘录：{hooks}" if hooks else ""

        peer_text = ""
        if peer_context:
            peer_lines = []
            for p in peer_context[-3:]:  # 最多显示最近3篇
                peer_lines.append(f"- {p['title']}... | WPS={p['WPS']:.2f}")
            peer_text = f"\n\n同批已评分论文（参考）：\n" + "\n".join(peer_lines)

        prompt = f"""
【论文元信息】
标题：{title}
摘要：{abstract}{hooks_text}{peer_text}

【评分维度与锚点】（0~5，步长0.5）

1) **体系结构/原语创新** (权重0.28)
   - 0=无；2.5=改进现有；5=提出通用"原生/统一"原语或训练组织，可迁移

2) **对齐/后训练范式** (权重0.22)
   - 0=无；2.5=常规对齐；5=提出可扩展新范式，缓解奖励黑客/偏置扩散

3) **推理范式与方法学** (权重0.18)
   - 0=无；2.5=改进推理；5=策略化推理系统化落地，配清晰数据与显著提升

4) **工程可用性/无训练落地** (权重0.14)
   - 0=无；2.5=需要训练；5=训练免/低侵入即可带来显著收益

5) **证据力度与可复现性** (权重0.10)
   - 0=无；2.5=部分证据；5=公开代码/数据/多基准并显著领先

6) **责任/公平与风险缓解** (权重0.08)
   - 0=无；2.5=提及风险；5=识别关键产品风险并提出高效缓解方案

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
  "rank_tie_break_notes": "如分数接近，如何按优先级打破平手",
  "one_sentence_takeaway": "<=30字，总结独到价值点",
  "risk_flags": []
}}

【强制分散】
- 若本批已有论文的WPS接近，请至少拉开0.7；不允许完全相同的WPS
- WPS = Σ Wi*Si（加权总分）
"""
        return prompt

    def _build_pairwise_prompt(
        self,
        paper_a: Dict[str, Any],
        paper_b: Dict[str, Any]
    ) -> str:
        """构建成对比较提示词"""

        a_title = paper_a.get('title', '')
        a_abs = paper_a.get('abstract', '')
        a_hooks = paper_a.get('hooks', '')

        b_title = paper_b.get('title', '')
        b_abs = paper_b.get('abstract', '')
        b_hooks = paper_b.get('hooks', '')

        prompt = f"""
请只比较两篇论文在"优先级：体系结构/原语 > 对齐/后训练 > 推理范式 > 工程可用性 > 证据力度 > 责任/公平"上的优劣。
给出赢家（A或B）、差距档位、以及3条基于证据的理由。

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
    {{"dimension":"architecture_primitive","evidence":"..."}},
    {{"dimension":"alignment_posttrain","evidence":"..."}},
    {{"dimension":"reasoning_method","evidence":"..."}}
  ],
  "caveats": "不确定性与缺证据之处"
}}
"""
        return prompt

    def _parse_single_score(self, content: str) -> Optional[Dict[str, Any]]:
        """解析单篇评分结果"""
        try:
            import re
            json_match = re.search(r'\{.*\}', content, re.DOTALL)

            if json_match:
                result = json.loads(json_match.group())

                # 验证必需字段
                if 'scores' in result and 'WPS' in result:
                    scores = result['scores']

                    # 验证所有维度
                    required = list(self.DIMENSIONS.keys())
                    if all(dim in scores for dim in required):
                        # 计算加权总分
                        wps = sum(
                            float(scores[dim]) * self.DIMENSIONS[dim]['weight']
                            for dim in required
                        )

                        result['WPS'] = wps
                        return result

        except Exception as e:
            logger.error(f"解析单篇评分失败: {e}")

        return None

    def _parse_pairwise_result(self, content: str) -> Optional[Dict[str, Any]]:
        """解析成对比较结果"""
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
