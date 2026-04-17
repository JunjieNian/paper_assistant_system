# -*- coding: utf-8 -*-
"""
视觉评分器 - 使用 GLM-4V/GLM-4.5V 对 PDF 进行视觉评分
包含 PDF 渲染和视觉模型调用功能
"""
import os
import io
import base64
import logging
import json
import re
from typing import Dict, Any, List, Optional, Tuple
from pathlib import Path

logger = logging.getLogger(__name__)


def render_pdf_to_images(pdf_path: str, max_pages: int = 30, zoom: float = 2.0) -> List[str]:
    """
    将PDF每页渲染为PNG并返回base64字符串列表

    Args:
        pdf_path: PDF文件路径
        max_pages: 最多渲染的页数（默认30页，可通过环境变量MAX_VISION_PAGES配置）
        zoom: 缩放系数（2.0 相当于 ~144 DPI）

    Returns:
        base64编码的PNG图片列表

    Raises:
        ImportError: 如果PyMuPDF未安装
        Exception: 如果渲染失败
    """
    # 从环境变量读取配置
    max_pages = int(os.getenv("MAX_VISION_PAGES", max_pages))

    images_b64: List[str] = []

    try:
        import fitz  # PyMuPDF
    except ImportError:
        logger.warning("⚠️ PyMuPDF未安装，无法进行页面渲染。请运行: pip install pymupdf")
        raise ImportError("PyMuPDF is required for PDF rendering")

    try:
        doc = fitz.open(pdf_path)
        n = min(len(doc), max_pages)

        logger.info(f"🖼️  开始渲染PDF: {Path(pdf_path).name} (共{len(doc)}页，渲染前{n}页)")

        for i in range(n):
            page = doc[i]
            mat = fitz.Matrix(zoom, zoom)
            pix = page.get_pixmap(matrix=mat, alpha=False)
            img_bytes = pix.tobytes("png")
            b64_str = base64.b64encode(img_bytes).decode("utf-8")
            images_b64.append(b64_str)

            if (i + 1) % 5 == 0:
                logger.info(f"  已渲染 {i + 1}/{n} 页")

        doc.close()
        logger.info(f"✅ 渲染完成: {len(images_b64)} 页")

    except Exception as e:
        logger.error(f"❌ PDF渲染失败: {e}")
        raise

    return images_b64


def score_pdf_with_glm_vision(
    glm_client,
    pdf_path: str,
    meta: Dict[str, Any],
    model: str = "glm-4v",
    max_pages: int = 30
) -> Optional[Dict[str, Any]]:
    """
    使用视觉模型对PDF进行打分

    Args:
        glm_client: GLMClient 实例
        pdf_path: PDF文件路径
        meta: 论文元信息 {title, abstract, authors, categories}
        model: 视觉模型名称（glm-4v, glm-4v-plus-0111, glm-4.5v）
        max_pages: 最多渲染的页数

    Returns:
        评分结果字典，包含 scores, explanation, model
        如果失败返回 None（让上层回退到文本流程）
    """
    logger.info(f"🎯 开始视觉评分: {meta.get('title', 'Unknown')[:50]}...")

    # 1) 渲染每页为图片
    try:
        images_b64 = render_pdf_to_images(pdf_path, max_pages=max_pages)
        if not images_b64:
            logger.warning("⚠️ 未能渲染任何图片，回退到文本评分")
            return None
    except Exception as e:
        logger.error(f"❌ 图片渲染失败: {e}，回退到文本评分")
        return None

    # 2) 构建视觉评分 Prompt
    rubric_prompt = build_vision_scoring_prompt(meta)

    # 3) 调用视觉模型
    try:
        logger.info(f"📡 调用视觉模型 {model}...")
        raw_response = glm_client.chat_vision(
            prompt_text=rubric_prompt,
            images_base64=images_b64,
            model=model,
            temperature=0.35
        )
        logger.info(f"✅ 视觉模型响应成功")

    except Exception as e:
        logger.error(f"❌ 视觉模型调用失败: {e}，回退到文本评分")
        return None

    # 4) 解析和聚合评分结果
    try:
        result = parse_and_aggregate_vision_scores(raw_response, model)
        if result:
            logger.info(f"✅ 视觉评分完成: final_score={result.get('final_score', 0):.3f}")
            return result
        else:
            logger.warning("⚠️ 未能解析视觉评分结果，回退到文本评分")
            return None

    except Exception as e:
        logger.error(f"❌ 评分解析失败: {e}，回退到文本评分")
        return None


def build_vision_scoring_prompt(meta: Dict[str, Any]) -> str:
    """
    构建视觉评分的提示词

    Args:
        meta: 论文元信息

    Returns:
        提示词字符串
    """
    title = meta.get('title', '')
    abstract = meta.get('abstract', '')
    authors = meta.get('authors', [])
    categories = meta.get('categories', [])

    authors_str = ', '.join(authors[:6]) if authors else 'N/A'
    if authors and len(authors) > 6:
        authors_str += ' et al.'
    categories_str = ', '.join(categories) if categories else 'N/A'

    prompt = f"""**CRITICAL TASK: You are an ACADEMIC PAPER EVALUATOR, not a content transcriber.**

**Your task is to SCORE the paper, NOT to extract or describe its content.**

You MUST respond with a JSON object containing numerical scores. Do NOT extract text from the images.

**Paper Metadata:**
Title: {title}
Abstract: {abstract[:500] if abstract else 'N/A'}
Authors: {authors_str}
Categories: {categories_str}

**Evaluation Criteria (Visual Assessment):**
1. **relevance** (0-1): Topic importance and relevance
   - 0.20: Weak topic, marginal importance
   - 0.50: Moderate relevance
   - 0.80: Strong, important topic
   - 0.95: Groundbreaking significance

2. **novelty** (0-1): Innovation and originality
   - 0.20: Incremental application of known methods
   - 0.50: Moderate improvements on existing work
   - 0.80: Novel methods or perspectives
   - 0.95: Pioneering breakthrough

3. **rigor** (0-1): Visual assessment of methodological rigor
   - 0.20: Weak methods, insufficient experiments
   - 0.50: Adequate rigor
   - 0.80: Strong methodology, comprehensive experiments
   - 0.95: Perfect theory, elegant experiments

4. **impact** (0-1): Potential influence
   - 0.20: Limited scope
   - 0.50: Moderate impact
   - 0.80: Significant potential impact
   - 0.95: Transformative implications

5. **readability** (0-1): Clarity of presentation
   - 0.20: Confusing, hard to understand
   - 0.50: Adequately clear
   - 0.80: Clear, well-structured
   - 0.95: Exceptionally clear and elegant

**IMPORTANT:** Use anchored scoring. Most papers should score 0.50-0.70. Avoid score inflation.

**REQUIRED OUTPUT FORMAT - YOU MUST RETURN EXACTLY THIS STRUCTURE:**
```json
{{
  "scores": {{
    "relevance": 0.65,
    "novelty": 0.55,
    "rigor": 0.70,
    "impact": 0.60,
    "readability": 0.75
  }},
  "explanation": "Brief justification for scores (max 150 chars)"
}}
```

**FINAL REMINDER: Return ONLY the JSON object shown above. Replace the example scores with your actual evaluation. Do NOT include any text before or after the JSON. Do NOT wrap it in markdown code blocks. Just pure JSON.**"""
    return prompt


def parse_and_aggregate_vision_scores(
    raw_response: str,
    model: str
) -> Optional[Dict[str, Any]]:
    """
    解析和聚合视觉模型的评分结果

    支持多种解析模式：
    1. Markdown代码块中的JSON（```json ... ```）
    2. 特殊标记包装的JSON（<|begin_of_box|> ... <|end_of_box|>）
    3. 纯JSON格式
    4. 自然语言文本解析（最后回退）

    Args:
        raw_response: 模型的原始响应
        model: 模型名称

    Returns:
        聚合后的评分结果，包含 scores, explanation, model, final_score
    """
    # 预处理：提取特殊格式包装的JSON
    cleaned_response = raw_response

    # 处理Markdown代码块格式：```json ... ``` 或 ``` ... ```
    markdown_json_pattern = r'```(?:json)?\s*([\s\S]*?)\s*```'
    markdown_matches = re.findall(markdown_json_pattern, cleaned_response)
    if markdown_matches:
        logger.info("✅ 检测到Markdown代码块格式")
        # 提取第一个匹配的内容块
        cleaned_response = markdown_matches[0].strip()

    # 处理特殊box标记格式：<|begin_of_box|> ... <|end_of_box|>
    box_pattern = r'<\|begin_of_box\|>([\s\S]*?)<\|end_of_box\|>'
    box_matches = re.findall(box_pattern, raw_response)  # 在原始响应中搜索
    if box_matches:
        logger.info("✅ 检测到特殊box标记格式")
        # 提取box中的内容，可能还包含markdown
        box_content = box_matches[0].strip()
        # 如果box内还有markdown代码块，再次提取
        inner_markdown = re.findall(markdown_json_pattern, box_content)
        if inner_markdown:
            cleaned_response = inner_markdown[0].strip()
        else:
            cleaned_response = box_content

    # 尝试直接解析整个cleaned_response作为JSON
    if cleaned_response != raw_response:
        try:
            obj = json.loads(cleaned_response)
            if isinstance(obj, dict) and 'scores' in obj:
                logger.info("✅ 成功直接解析JSON对象")
                scores = obj.get('scores', {})
                for dim in ['relevance', 'novelty', 'rigor', 'impact', 'readability']:
                    val = scores.get(dim)
                    if isinstance(val, (int, float)):
                        # 直接使用这个单一的完整JSON对象
                        return _aggregate_scores(
                            {dim: [float(scores[dim])] for dim in ['relevance', 'novelty', 'rigor', 'impact', 'readability'] if dim in scores},
                            [obj.get('explanation', '')],
                            model,
                            "vision:json"
                        )
        except json.JSONDecodeError as e:
            logger.info(f"直接JSON解析失败: {e}，继续尝试提取JSON块")

    # 模式1: 尝试提取JSON块（使用贪婪匹配完整JSON对象）
    # 使用更智能的方式：找到第一个{，然后匹配到对应的}
    json_blocks = []

    # 简单的JSON对象提取（支持嵌套）
    depth = 0
    start_idx = -1
    for i, char in enumerate(cleaned_response):
        if char == '{':
            if depth == 0:
                start_idx = i
            depth += 1
        elif char == '}':
            depth -= 1
            if depth == 0 and start_idx != -1:
                json_blocks.append(cleaned_response[start_idx:i+1])
                start_idx = -1

    agg = {
        "relevance": [],
        "novelty": [],
        "rigor": [],
        "impact": [],
        "readability": []
    }
    explanation_pieces = []

    # 尝试解析JSON块
    for block in json_blocks:
        try:
            obj = json.loads(block)
            scores = obj.get("scores", {})

            # 收集各维度分数
            for dim in agg.keys():
                val = scores.get(dim)
                if isinstance(val, (int, float)):
                    agg[dim].append(float(val))

            # 收集解释
            exp = obj.get("explanation")
            if exp and isinstance(exp, str):
                explanation_pieces.append(exp.strip())

        except json.JSONDecodeError:
            continue
        except Exception:
            continue

    # 如果JSON解析成功，返回结果
    if any(agg.values()):
        logger.info("✅ 成功从JSON格式解析评分")
        return _aggregate_scores(agg, explanation_pieces, model, "vision:json")

    # 模式2: 从自然语言文本中提取评分
    logger.info("⚠️ JSON解析失败，尝试从自然语言文本提取评分")

    # 使用正则表达式提取各维度分数
    # 匹配模式: "relevance: 0.75" 或 "relevance = 0.75" 或 "relevance score: 0.75"
    for dim in agg.keys():
        patterns = [
            rf'{dim}[:\s=]+([0-9]\.[0-9]+)',  # relevance: 0.75
            rf'{dim}\s+score[:\s=]+([0-9]\.[0-9]+)',  # relevance score: 0.75
            rf'{dim}[:\s]+([0-9]+(?:\.[0-9]+)?)',  # relevance: 0.75 or relevance: 75
        ]

        for pattern in patterns:
            matches = re.findall(pattern, raw_response, re.IGNORECASE)
            for match in matches:
                try:
                    score = float(match)
                    # 如果分数>1，假设是百分制，转换为0-1
                    if score > 1:
                        score = score / 100.0
                    # 确保分数在合理范围
                    if 0 <= score <= 1:
                        agg[dim].append(score)
                except ValueError:
                    continue

    # 检查是否提取到有效分数
    if not any(agg.values()):
        logger.warning("未在响应中找到JSON或有效的评分文本")
        logger.warning(f"响应内容: {raw_response[:300]}")
        return None

    logger.info(f"✅ 从自然语言文本提取到评分: {sum(len(v) for v in agg.values())} 个分数")
    return _aggregate_scores(agg, explanation_pieces, model, "vision:text")


def _aggregate_scores(
    agg: Dict[str, List[float]],
    explanation_pieces: List[str],
    model: str,
    scoring_method: str
) -> Dict[str, Any]:
    """
    聚合评分结果的辅助函数

    Args:
        agg: 各维度分数列表的字典
        explanation_pieces: 解释文本列表
        model: 模型名称
        scoring_method: 评分方法标识

    Returns:
        聚合后的评分结果
    """
    import statistics as st

    avg_scores = {}
    for dim, values in agg.items():
        if values:
            avg_scores[dim] = round(st.mean(values), 3)
        else:
            # 如果某个维度没有分数，给一个保守的默认值
            avg_scores[dim] = 0.50
            logger.warning(f"维度 {dim} 未找到分数，使用默认值 0.50")

    # 计算加权最终得分（与文本评分保持一致）
    weights = {
        'relevance': 0.35,
        'novelty': 0.15,
        'rigor': 0.20,
        'impact': 0.15,
        'readability': 0.10
    }

    final_score = sum(avg_scores.get(dim, 0.5) * weight for dim, weight in weights.items())

    return {
        "scores": avg_scores,
        "final_score": round(final_score, 3),
        "explanation": " / ".join(explanation_pieces[:3]) if explanation_pieces else "视觉评分",
        "model": model,
        "scoring_method": scoring_method
    }
