"""
GLM API客户端 - 支持文本和视觉模型
用于生成智能论文修改建议和视觉评分
"""
import os
import requests
import logging
import base64
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

# 从环境变量读取配置，禁止硬编码
BIGMODEL_URL = os.getenv("ZHIPU_API_URL", "https://open.bigmodel.cn/api/paas/v4/chat/completions")
ZHIPU_API_KEY = os.getenv("ZHIPU_API_KEY")


def is_vision_model(model: str) -> bool:
    """判断是否是视觉类模型"""
    if not model:
        return False
    m = model.lower()
    return any(x in m for x in ["glm-4v", "glm-4.5v", "4v-plus"])


class GLMClient:
    """GLM API客户端 - 支持文本和视觉模型"""

    def __init__(self, api_key: str = None, default_model: str = None):
        """
        初始化 GLM 客户端

        Args:
            api_key: API密钥，如果不提供则从环境变量ZHIPU_API_KEY读取
            default_model: 默认模型名称，如果不提供则从环境变量MODEL_NAME读取或使用glm-4
        """
        if not (api_key or ZHIPU_API_KEY):
            logger.warning("⚠️ ZHIPU_API_KEY not found in environment variables")
            # 不再使用硬编码，而是设为 None，让后续调用时报错
            self.api_key = None
        else:
            self.api_key = api_key or ZHIPU_API_KEY

        self.default_model = default_model or os.getenv("MODEL_NAME", "glm-4")
        self.api_url = BIGMODEL_URL
        logger.info(f"GLMClient initialized with model: {self.default_model}")

    def generate_suggestions(
        self,
        paper_content: str,
        section_content: str,
        weakness_type: str,
        score_details: Dict[str, float]
    ) -> str:
        """
        使用GLM-4生成具体的修改建议

        Args:
            paper_content: 论文全文或摘要
            section_content: 需要改进的章节内容
            weakness_type: 弱点类型（novelty, rigor, clarity等）
            score_details: 各维度评分

        Returns:
            GLM-4生成的修改建议
        """
        prompt = self._build_prompt(paper_content, section_content, weakness_type, score_details)

        try:
            response = requests.post(
                self.api_url,
                headers={
                    'Authorization': f'Bearer {self.api_key}',
                    'Content-Type': 'application/json'
                },
                json={
                    'model': 'glm-4',
                    'messages': [
                        {
                            'role': 'system',
                            'content': '你是一位专业的学术论文审稿专家，擅长提供建设性的修改意见。'
                        },
                        {
                            'role': 'user',
                            'content': prompt
                        }
                    ],
                    'temperature': 0.7,
                    'max_tokens': 2000
                },
                timeout=30
            )

            if response.status_code == 200:
                data = response.json()
                if 'choices' in data and len(data['choices']) > 0:
                    return data['choices'][0]['message']['content']
            else:
                logger.error(f"GLM API error: {response.status_code} - {response.text}")
                return "无法生成建议，请稍后重试"

        except Exception as e:
            logger.error(f"GLM API调用失败: {e}")
            return "无法生成建议，请稍后重试"

    def _build_prompt(
        self,
        paper_content: str,
        section_content: str,
        weakness_type: str,
        score_details: Dict[str, float]
    ) -> str:
        """构建GLM-4提示词"""

        weakness_descriptions = {
            'novelty': '新颖度不足',
            'rigor': '研究方法不够严谨',
            'clarity': '表达不够清晰',
            'completeness': '内容不够完整',
            'impact': '潜在影响力有限'
        }

        weakness_desc = weakness_descriptions.get(weakness_type, '需要改进')

        prompt = f"""
你正在审阅一篇学术论文，该论文在"{weakness_desc}"方面存在不足。

**论文概要：**
{paper_content[:1000]}

**问题章节内容：**
{section_content[:1500]}

**评分情况：**
- 新颖度: {score_details.get('novelty', 0)*100:.0f}分
- 严谨度: {score_details.get('rigor', 0)*100:.0f}分
- 清晰度: {score_details.get('clarity', 0)*100:.0f}分
- 完整性: {score_details.get('completeness', 0)*100:.0f}分
- 影响力: {score_details.get('impact', 0)*100:.0f}分

**任务要求：**
请针对"{weakness_desc}"这个问题，为上述章节提供3-5条具体的、可操作的修改建议。

每条建议应该包括：
1. 问题所在（指出具体的段落或表述）
2. 改进方向（建议如何修改）
3. 修改示例（如果适用，给出改写后的文字）

请用中文回答，格式清晰，语气专业但友好。
"""
        return prompt

    def generate_paragraph_improvements(
        self,
        paragraph: str,
        issue_type: str,
        context: str = ""
    ) -> Dict[str, Any]:
        """
        为特定段落生成改进建议，包括高亮位置

        Args:
            paragraph: 需要改进的段落
            issue_type: 问题类型
            context: 上下文信息

        Returns:
            包含建议和高亮信息的字典
        """
        prompt = f"""
请分析以下论文段落，指出问题并提供改进建议。

**段落内容：**
{paragraph}

**问题类型：** {issue_type}

**上下文：** {context}

请提供：
1. 问题描述：指出具体哪些词句存在问题
2. 改进建议：说明应该如何修改
3. 修改示例：给出改写后的完整段落

请以JSON格式返回，包含以下字段：
- issue: 问题描述
- suggestion: 改进建议
- improved_text: 改写后的文本
- highlights: 需要高亮的原文位置（起始和结束字符索引数组）
"""

        try:
            response = requests.post(
                self.api_url,
                headers={
                    'Authorization': f'Bearer {self.api_key}',
                    'Content-Type': 'application/json'
                },
                json={
                    'model': 'glm-4',
                    'messages': [
                        {
                            'role': 'system',
                            'content': '你是一位专业的学术编辑，擅长改进论文表达。'
                        },
                        {
                            'role': 'user',
                            'content': prompt
                        }
                    ],
                    'temperature': 0.7,
                    'max_tokens': 1500
                },
                timeout=30
            )

            if response.status_code == 200:
                data = response.json()
                if 'choices' in data and len(data['choices']) > 0:
                    content = data['choices'][0]['message']['content']
                    # 尝试解析JSON，如果失败则返回纯文本
                    try:
                        import json
                        import re
                        # 提取JSON部分
                        json_match = re.search(r'\{.*\}', content, re.DOTALL)
                        if json_match:
                            return json.loads(json_match.group())
                    except:
                        pass

                    return {
                        'issue': '需要改进',
                        'suggestion': content,
                        'improved_text': '',
                        'highlights': []
                    }

        except Exception as e:
            logger.error(f"生成段落改进失败: {e}")

        return {
            'issue': '分析失败',
            'suggestion': '无法生成建议',
            'improved_text': '',
            'highlights': []
        }

    def analyze_arxiv_paper(
        self,
        title: str,
        abstract: str,
        authors: List[str] = None
    ) -> Dict[str, str]:
        """
        分析ArXiv论文并生成详细信息

        Args:
            title: 论文标题
            abstract: 论文摘要（英文）
            authors: 作者列表

        Returns:
            包含中文摘要、核心创新、学术意义和局限性的字典
        """
        authors_str = ", ".join(authors[:3]) if authors else "N/A"
        if authors and len(authors) > 3:
            authors_str += " et al."

        prompt = f"""
请分析以下学术论文，提供详细的中文解读。

**论文标题：** {title}

**作者：** {authors_str}

**英文摘要：**
{abstract}

请提供以下内容（使用Markdown格式）：

## 📝 中文摘要
（将英文摘要翻译成流畅的中文，保留技术术语的英文原文，如有数学公式使用LaTeX格式，例如 $x^2$ 或 $$E=mc^2$$）

## 💡 核心创新
（用3-5个要点列出该论文的主要创新点，每个要点用简洁的语言描述）

## 🎓 学术意义
（分析该研究的学术价值和对领域的贡献，包括：
- 解决了什么问题
- 对现有研究的推进
- 可能的应用前景）

## ⚠️ 潜在局限
（客观指出该研究可能存在的局限性，如：
- 方法的适用范围
- 实验的局限
- 未来需要改进的方向）

请确保：
1. 中文表达专业、流畅
2. 保留所有数学公式（使用LaTeX格式：行内公式用 $...$ ，独立公式用 $$...$$ ）
3. 技术术语可保留英文并附中文解释
4. 分析客观、全面
"""

        try:
            response = requests.post(
                self.api_url,
                headers={
                    'Authorization': f'Bearer {self.api_key}',
                    'Content-Type': 'application/json'
                },
                json={
                    'model': 'glm-4',
                    'messages': [
                        {
                            'role': 'system',
                            'content': '你是一位资深的学术研究专家，擅长分析和解读最新的学术论文。你能准确翻译技术文献，深入分析研究创新点和学术价值。'
                        },
                        {
                            'role': 'user',
                            'content': prompt
                        }
                    ],
                    'temperature': 0.7,
                    'max_tokens': 3000
                },
                timeout=60
            )

            if response.status_code == 200:
                data = response.json()
                if 'choices' in data and len(data['choices']) > 0:
                    content = data['choices'][0]['message']['content']
                    return {
                        'success': True,
                        'analysis': content
                    }
                else:
                    logger.error(f"GLM API返回格式错误: {data}")
                    return {
                        'success': False,
                        'analysis': '分析失败：API返回格式错误'
                    }
            else:
                logger.error(f"GLM API error: {response.status_code} - {response.text}")
                return {
                    'success': False,
                    'analysis': f'分析失败：API错误 {response.status_code}'
                }

        except Exception as e:
            logger.error(f"ArXiv论文分析失败: {e}")
            return {
                'success': False,
                'analysis': f'分析失败：{str(e)}'
            }

    def chat_text(
        self,
        system: str,
        user: str,
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 2000
    ) -> str:
        """
        通用文本对话接口

        Args:
            system: 系统提示词
            user: 用户输入
            model: 模型名称，如果不提供则使用默认模型
            temperature: 温度参数
            max_tokens: 最大token数

        Returns:
            模型回复内容
        """
        mdl = model or self.default_model

        if not self.api_key:
            raise RuntimeError("ZHIPU_API_KEY is not set")

        payload = {
            "model": mdl,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user}
            ],
            "temperature": temperature,
            "max_tokens": max_tokens
        }

        try:
            response = requests.post(
                self.api_url,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                json=payload,
                timeout=60
            )
            response.raise_for_status()

            data = response.json()
            if "choices" in data and len(data["choices"]) > 0:
                return data["choices"][0]["message"]["content"]
            else:
                logger.error(f"Unexpected response format: {data}")
                raise ValueError("Invalid response from GLM API")

        except Exception as e:
            logger.error(f"Text chat failed: {e}")
            raise

    def chat_vision(
        self,
        prompt_text: str,
        images_base64: List[str],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_images_per_call: int = 5,
        max_tokens: int = 2000
    ) -> str:
        """
        视觉对话（传入 base64 图片列表 + 文本提示）

        Args:
            prompt_text: 文本提示
            images_base64: base64编码的图片列表
            model: 模型名称，如果不提供则使用默认模型
            temperature: 温度参数
            max_images_per_call: 每次调用最多传入的图片数（官方建议≤5）
            max_tokens: 最大token数

        Returns:
            模型回复内容（如果分批调用，会拼接所有批次的回复）
        """
        mdl = model or self.default_model

        if not self.api_key:
            raise RuntimeError("ZHIPU_API_KEY is not set")

        if not is_vision_model(mdl):
            raise ValueError(f"Vision chat called with non-vision model: {mdl}")

        if not images_base64:
            raise ValueError("No images provided for vision chat")

        logger.info(f"Vision chat with {mdl}: {len(images_base64)} images")

        # 分批处理（官方文档建议一次最多5张图）
        chunks = [
            images_base64[i:i + max_images_per_call]
            for i in range(0, len(images_base64), max_images_per_call)
        ]

        pieces = []
        for idx, chunk in enumerate(chunks):
            # 构建混合内容：文本 + 多张图片
            content_items = [{"type": "text", "text": prompt_text}]

            for b64 in chunk:
                # BigModel API 支持直接使用 base64 字符串
                content_items.append({
                    "type": "image_url",
                    "image_url": {"url": b64}
                })

            payload = {
                "model": mdl,
                "messages": [
                    {"role": "user", "content": content_items}
                ],
                "temperature": temperature,
                "max_tokens": max_tokens
            }

            logger.info(f"Processing vision batch {idx + 1}/{len(chunks)} ({len(chunk)} images)")

            try:
                response = requests.post(
                    self.api_url,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json"
                    },
                    json=payload,
                    timeout=90
                )
                response.raise_for_status()

                data = response.json()
                if "choices" in data and len(data["choices"]) > 0:
                    pieces.append(data["choices"][0]["message"]["content"])
                else:
                    logger.error(f"Unexpected response in batch {idx + 1}: {data}")

            except Exception as e:
                logger.error(f"Vision batch {idx + 1} failed: {e}")
                raise

        return "\n\n".join(pieces)
