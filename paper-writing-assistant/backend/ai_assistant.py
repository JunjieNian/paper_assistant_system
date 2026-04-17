"""
AI助手后端服务
支持主动建议和交互式段落改写
"""

import os
import re
import json
import shutil
import subprocess
from typing import Dict, List, Optional, Any, Tuple
from pathlib import Path
from datetime import datetime
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
import logging

from glm_client import GLMClient

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ai", tags=["AI Assistant"])

# 全局GLM客户端
glm_client = GLMClient()


# ==================== 数据模型 ====================

class SuggestRequest(BaseModel):
    """AI建议请求"""
    src_path: str
    start_line: int
    end_line: int
    context_lines: int = 10  # 上下文行数
    task: str = "improve"  # improve, fix_grammar, enhance_clarity, etc.


class Patch(BaseModel):
    """代码补丁"""
    start_line: int
    end_line: int
    old_content: str
    new_content: str
    reason: str


class ApplyRequest(BaseModel):
    """应用补丁请求"""
    src_path: str
    patches: List[Patch]
    auto_compile: bool = True


# ==================== 辅助函数 ====================

def find_main_tex_file(file_path: str) -> str:
    """
    智能查找主 tex 文件

    Args:
        file_path: 可能的文件路径

    Returns:
        实际的主 tex 文件路径
    """
    # 如果文件存在，直接返回
    if os.path.exists(file_path):
        return file_path

    # 尝试从路径中提取信息
    path = Path(file_path)

    # 获取 uploads 目录
    if 'uploads' in path.parts:
        uploads_idx = path.parts.index('uploads')
        base_dir = Path(*path.parts[:uploads_idx+1])
        file_id_or_name = path.parts[uploads_idx+1] if len(path.parts) > uploads_idx+1 else None

        if file_id_or_name:
            # 尝试几种常见模式
            candidates = [
                base_dir / file_id_or_name / 'main.tex',
                base_dir / file_id_or_name / 'paper.tex',
                base_dir / f'{file_id_or_name}.tex',
                base_dir / file_id_or_name / f'{file_id_or_name}.tex',
            ]

            for candidate in candidates:
                if candidate.exists():
                    logger.info(f"Found tex file: {candidate}")
                    return str(candidate)

            # 如果是目录，查找第一个 .tex 文件
            dir_path = base_dir / file_id_or_name
            if dir_path.is_dir():
                tex_files = list(dir_path.glob('*.tex'))
                if tex_files:
                    logger.info(f"Found tex file in directory: {tex_files[0]}")
                    return str(tex_files[0])

    # 如果都找不到，返回原路径（会在后续操作中报错）
    logger.warning(f"Could not find tex file, using original path: {file_path}")
    return file_path


def read_lines(file_path: str, start: int, end: int, context: int = 0) -> Dict[str, Any]:
    """
    读取文件指定行范围（含上下文）

    Args:
        file_path: 文件路径
        start: 起始行号（1-based）
        end: 结束行号（1-based）
        context: 上下文行数

    Returns:
        {
            "target": "目标行内容",
            "before": "上文内容",
            "after": "下文内容",
            "full": "完整内容"
        }
    """
    try:
        # 智能查找实际的文件
        actual_file_path = find_main_tex_file(file_path)

        with open(actual_file_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        total = len(lines)
        # 转为0-based索引
        start_idx = max(0, start - 1)
        end_idx = min(total, end)

        # 上下文范围
        ctx_start = max(0, start_idx - context)
        ctx_end = min(total, end_idx + context)

        return {
            "target": ''.join(lines[start_idx:end_idx]),
            "before": ''.join(lines[ctx_start:start_idx]),
            "after": ''.join(lines[end_idx:ctx_end]),
            "full": ''.join(lines[ctx_start:ctx_end]),
            "start_line": start,
            "end_line": end
        }
    except Exception as e:
        logger.error(f"读取文件失败: {e}")
        return {
            "error": str(e),
            "target": "",
            "before": "",
            "after": "",
            "full": ""
        }


def call_glm4(system: str, user: str) -> str:
    """
    调用GLM-4 API（已废弃，建议使用GLMClient）

    Args:
        system: 系统提示
        user: 用户提示

    Returns:
        AI回复文本
    """
    try:
        # 使用GLMClient替代直接调用
        api_key = os.getenv('ZHIPU_API_KEY')
        if not api_key:
            logger.error("ZHIPU_API_KEY not set")
            return "API密钥未配置，请设置ZHIPU_API_KEY环境变量"

        import requests
        api_url = 'https://open.bigmodel.cn/api/paas/v4/chat/completions'

        response = requests.post(
            api_url,
            headers={
                'Authorization': f'Bearer {api_key}',
                'Content-Type': 'application/json'
            },
            json={
                'model': 'glm-4',
                'messages': [
                    {'role': 'system', 'content': system},
                    {'role': 'user', 'content': user}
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

        logger.error(f"GLM API错误: {response.status_code} - {response.text}")
        return "AI服务暂时不可用，请稍后重试"

    except Exception as e:
        logger.error(f"调用GLM失败: {e}")
        return f"AI调用失败: {str(e)}"


def parse_patches(ai_response: str, src_path: str, start: int, end: int) -> List[Patch]:
    """
    解析AI返回的补丁建议

    期望格式：
    ```json
    [
      {
        "start_line": 10,
        "end_line": 12,
        "old_content": "原始内容...",
        "new_content": "改进后内容...",
        "reason": "改进原因"
      }
    ]
    ```

    Args:
        ai_response: AI回复文本
        src_path: 源文件路径
        start: 原始起始行
        end: 原始结束行

    Returns:
        补丁列表
    """
    try:
        # 尝试提取JSON部分
        json_match = re.search(r'```json\s*(.*?)\s*```', ai_response, re.DOTALL)
        if json_match:
            json_str = json_match.group(1)
        else:
            # 尝试直接解析整个响应
            json_str = ai_response

        patches_data = json.loads(json_str)

        # 转换为Patch对象
        patches = []
        for p in patches_data:
            patches.append(Patch(
                start_line=p.get('start_line', start),
                end_line=p.get('end_line', end),
                old_content=p.get('old_content', ''),
                new_content=p.get('new_content', ''),
                reason=p.get('reason', '')
            ))

        return patches

    except Exception as e:
        logger.error(f"解析补丁失败: {e}")
        # 回退：将整个AI响应作为新内容
        return [Patch(
            start_line=start,
            end_line=end,
            old_content='',
            new_content=ai_response,
            reason='AI建议（自动格式化）'
        )]


def apply_patch(src_path: str, patch: Patch) -> Tuple[bool, str]:
    """
    应用单个补丁到源文件

    Args:
        src_path: 源文件路径
        patch: 补丁对象

    Returns:
        (是否成功, 错误信息)
    """
    try:
        with open(src_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        # 验证行号范围
        if patch.start_line < 1 or patch.end_line > len(lines):
            return False, f"行号超出范围: {patch.start_line}-{patch.end_line}"

        # 替换指定行
        start_idx = patch.start_line - 1
        end_idx = patch.end_line

        # 保留新内容的换行符
        new_lines = patch.new_content.split('\n')
        new_lines = [line + '\n' for line in new_lines[:-1]] + [new_lines[-1]]
        if not new_lines[-1].endswith('\n'):
            new_lines[-1] += '\n'

        lines[start_idx:end_idx] = new_lines

        # 写回文件
        with open(src_path, 'w', encoding='utf-8') as f:
            f.writelines(lines)

        return True, ""

    except Exception as e:
        logger.error(f"应用补丁失败: {e}")
        return False, str(e)


def backup_file(src_path: str) -> str:
    """
    备份文件

    Args:
        src_path: 源文件路径

    Returns:
        备份文件路径
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = f"{src_path}.backup_{timestamp}"
    shutil.copy2(src_path, backup_path)
    return backup_path


def restore_file(src_path: str, backup_path: str):
    """
    恢复文件

    Args:
        src_path: 源文件路径
        backup_path: 备份文件路径
    """
    shutil.copy2(backup_path, src_path)


def compile_local_synctex(tex_path: str) -> Tuple[bool, str]:
    """
    本地编译生成SyncTeX（仅用于同步，不生成完整PDF）

    Args:
        tex_path: .tex文件路径

    Returns:
        (是否成功, 日志信息)
    """
    try:
        tex_dir = Path(tex_path).parent
        tex_name = Path(tex_path).stem

        # 使用xelatex快速生成synctex
        result = subprocess.run(
            ['xelatex', '-synctex=1', '-interaction=nonstopmode', '-halt-on-error', f'{tex_name}.tex'],
            cwd=tex_dir,
            capture_output=True,
            text=True,
            timeout=30
        )

        synctex_file = tex_dir / f"{tex_name}.synctex.gz"

        if synctex_file.exists():
            return True, "SyncTeX生成成功"
        else:
            return False, f"SyncTeX生成失败: {result.stderr}"

    except subprocess.TimeoutExpired:
        return False, "编译超时"
    except Exception as e:
        return False, f"编译异常: {str(e)}"


def compile_online_pdf(tex_path: str) -> Tuple[bool, str]:
    """
    在线编译生成PDF（使用YtoTech或其他服务）

    Args:
        tex_path: .tex文件路径

    Returns:
        (是否成功, 错误信息)
    """
    try:
        # 使用现有的CompileManager
        from compile_manager import CompileManager

        compiler = CompileManager()
        tex_dir = Path(tex_path).parent
        tex_name = Path(tex_path).stem

        # 调用在线编译
        result = compiler.online_router.compile_latex(tex_path)

        if result.get('success'):
            # 下载PDF
            pdf_url = result.get('pdf_url')
            pdf_path = tex_dir / f"{tex_name}.pdf"

            import requests
            pdf_response = requests.get(pdf_url, timeout=60)
            if pdf_response.status_code == 200:
                with open(pdf_path, 'wb') as f:
                    f.write(pdf_response.content)
                return True, ""
            else:
                return False, f"下载PDF失败: {pdf_response.status_code}"
        else:
            return False, result.get('error', '在线编译失败')

    except Exception as e:
        logger.error(f"在线编译失败: {e}")
        return False, str(e)


# ==================== API端点 ====================

@router.post("/suggest")
async def suggest_improvements(req: SuggestRequest):
    """
    生成AI改进建议（返回结构化补丁）

    工作流程：
    1. 读取指定行范围及上下文
    2. 调用GLM-4生成建议
    3. 解析为结构化补丁
    4. 返回给前端预览
    """
    # 读取源码
    content = read_lines(req.src_path, req.start_line, req.end_line, req.context_lines)

    if "error" in content:
        raise HTTPException(status_code=500, detail=content["error"])

    # 构建提示词
    task_prompts = {
        "improve": "改进LaTeX代码的表达和学术规范性",
        "fix_grammar": "修正语法错误和拼写问题",
        "enhance_clarity": "增强表达清晰度和逻辑连贯性",
        "add_citations": "添加必要的引用和参考文献",
        "simplify": "简化复杂表达，提高可读性"
    }

    task_desc = task_prompts.get(req.task, "改进代码")

    system_prompt = """你是一位专业的LaTeX论文编辑专家。
你的任务是分析用户提供的LaTeX代码片段，并提供改进建议。

请以JSON格式返回建议，格式如下：
```json
[
  {
    "start_line": 原始起始行号,
    "end_line": 原始结束行号,
    "old_content": "原始内容（可选）",
    "new_content": "改进后的LaTeX代码",
    "reason": "改进原因说明"
  }
]
```

注意：
1. 保留LaTeX命令和格式
2. 仅修改必要部分
3. new_content应该是完整可用的LaTeX代码
"""

    user_prompt = f"""
请{task_desc}。

**上文：**
```latex
{content['before']}
```

**待改进代码（第{req.start_line}-{req.end_line}行）：**
```latex
{content['target']}
```

**下文：**
```latex
{content['after']}
```

请提供改进建议（JSON格式）。
"""

    # 调用AI
    ai_response = call_glm4(system_prompt, user_prompt)

    # 解析补丁
    patches = parse_patches(ai_response, req.src_path, req.start_line, req.end_line)

    return {
        "success": True,
        "patches": [p.dict() for p in patches],
        "raw_response": ai_response
    }


@router.post("/apply")
async def apply_patches(req: ApplyRequest):
    """
    应用补丁并重新编译

    工作流程：
    1. 备份原文件
    2. 应用所有补丁
    3. 生成SyncTeX（本地）
    4. 生成PDF（在线）
    5. 如果失败，自动回滚
    """
    if not os.path.exists(req.src_path):
        raise HTTPException(status_code=404, detail="源文件不存在")

    # 备份文件
    backup_path = backup_file(req.src_path)

    try:
        # 应用所有补丁
        for patch in req.patches:
            success, error = apply_patch(req.src_path, patch)
            if not success:
                # 回滚
                restore_file(req.src_path, backup_path)
                raise HTTPException(status_code=500, detail=f"应用补丁失败: {error}")

        if not req.auto_compile:
            return {
                "success": True,
                "message": "补丁已应用（未编译）",
                "backup": backup_path
            }

        # 编译SyncTeX
        synctex_ok, synctex_log = compile_local_synctex(req.src_path)

        if not synctex_ok:
            logger.warning(f"SyncTeX生成失败: {synctex_log}")

        # 在线编译PDF
        pdf_ok, pdf_error = compile_online_pdf(req.src_path)

        if not pdf_ok:
            # 编译失败，回滚
            restore_file(req.src_path, backup_path)
            raise HTTPException(
                status_code=500,
                detail=f"编译失败，已自动回滚: {pdf_error}"
            )

        return {
            "success": True,
            "message": "补丁已应用，编译成功",
            "backup": backup_path,
            "synctex_ok": synctex_ok,
            "pdf_ok": pdf_ok
        }

    except HTTPException:
        raise
    except Exception as e:
        # 未知错误，回滚
        restore_file(req.src_path, backup_path)
        logger.error(f"应用补丁时异常: {e}")
        raise HTTPException(status_code=500, detail=f"应用失败: {str(e)}")


# ==================== API路由端点 ====================

@router.post("/suggest")
async def suggest_improvements(req: SuggestRequest):
    """
    根据选定的段落生成AI改进建议

    Args:
        req: 包含源文件路径、行号范围、任务类型的请求

    Returns:
        包含补丁列表的响应
    """
    try:
        # 读取选定范围的内容
        content_data = read_lines(
            req.src_path,
            req.start_line,
            req.end_line,
            req.context_lines
        )

        if not content_data['target']:
            raise HTTPException(status_code=400, detail="选定范围为空")

        # 根据任务类型构建提示词
        task_prompts = {
            'improve': '改进学术表达，使其更加正式、准确、流畅',
            'fix_grammar': '修正语法错误和拼写错误',
            'enhance_clarity': '增强清晰度，使表达更加明确',
            'add_citations': '建议添加引用文献的位置',
            'simplify': '简化复杂的表达，使其更易理解'
        }

        task_desc = task_prompts.get(req.task, '改进文本质量')

        system_prompt = f"""你是一位LaTeX论文写作专家。请{task_desc}。

返回JSON格式的补丁列表：
```json
[
  {{
    "start_line": {req.start_line},
    "end_line": {req.end_line},
    "old_content": "原始内容",
    "new_content": "改进后的内容",
    "reason": "改进原因说明"
  }}
]
```
"""

        user_prompt = f"""
上下文（仅供参考）：
{content_data['before'][-500:] if content_data['before'] else '(无前文)'}

**需要改进的内容：**
{content_data['target']}

{content_data['after'][:500] if content_data['after'] else '(无后文)'}

请针对"需要改进的内容"提供修改建议，返回JSON格式的补丁列表。
"""

        # 调用AI
        ai_response = call_glm4(system_prompt, user_prompt)

        # 解析补丁
        patches = parse_patches(ai_response, req.src_path, req.start_line, req.end_line)

        return {
            "success": True,
            "patches": [p.dict() for p in patches],
            "original_content": content_data['target']
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"生成建议失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/apply")
async def apply_patches(req: ApplyRequest):
    """
    应用AI建议的补丁并重新编译

    Args:
        req: 包含源文件路径和补丁列表的请求

    Returns:
        应用结果和编译状态
    """
    try:
        # 转换为Patch对象
        patches = [Patch(**p) for p in req.patches]

        if not patches:
            raise HTTPException(status_code=400, detail="补丁列表为空")

        # 备份原文件
        backup_path = backup_file(req.src_path)
        logger.info(f"已备份文件到: {backup_path}")

        # 应用所有补丁
        applied_count = 0
        failed_patches = []

        for i, patch in enumerate(patches):
            success, error_msg = apply_patch(req.src_path, patch)
            if success:
                applied_count += 1
            else:
                failed_patches.append({"index": i, "error": error_msg})

        if applied_count == 0:
            # 所有补丁都失败，恢复备份
            shutil.copy2(backup_path, req.src_path)
            raise HTTPException(
                status_code=500,
                detail=f"所有补丁应用失败: {failed_patches}"
            )

        # 如果需要自动编译
        compile_result = None
        if req.auto_compile:
            try:
                compile_result = recompile_latex(req.src_path)

                if not compile_result['success']:
                    # 编译失败，自动回滚
                    logger.warning(f"编译失败，回滚到备份: {compile_result.get('error')}")
                    shutil.copy2(backup_path, req.src_path)
                    return {
                        "success": False,
                        "applied_patches": applied_count,
                        "failed_patches": failed_patches,
                        "compile_result": compile_result,
                        "rolled_back": True,
                        "message": "编译失败，已自动回滚"
                    }
            except Exception as e:
                logger.error(f"编译异常: {e}")
                # 编译异常，回滚
                shutil.copy2(backup_path, req.src_path)
                return {
                    "success": False,
                    "applied_patches": applied_count,
                    "compile_error": str(e),
                    "rolled_back": True,
                    "message": "编译异常，已自动回滚"
                }

        return {
            "success": True,
            "applied_patches": applied_count,
            "failed_patches": failed_patches,
            "compile_result": compile_result,
            "backup_path": backup_path,
            "message": "补丁应用成功" + ("，PDF已更新" if req.auto_compile else "")
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"应用补丁失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


def analyze_full(src_path: str) -> Dict[str, Any]:
    """
    分析整篇LaTeX文档的核心函数

    Args:
        src_path: LaTeX源文件绝对路径

    Returns:
        包含章节分析结果的字典
    """
    try:
        if not os.path.exists(src_path):
            return {"error": f"文件不存在: {src_path}"}

        # 读取完整文件
        with open(src_path, 'r', encoding='utf-8') as f:
            content = f.read()

        # 提取章节结构（简化版：按 \section 分割）
        section_pattern = r'\\(section|subsection)\{([^}]+)\}'
        sections = []
        matches = list(re.finditer(section_pattern, content))

        for i, match in enumerate(matches):
            section_type = match.group(1)
            section_title = match.group(2)
            start_pos = match.end()

            # 获取该节内容（到下一节或文件末尾）
            if i + 1 < len(matches):
                end_pos = matches[i + 1].start()
            else:
                end_pos = len(content)

            section_content = content[start_pos:end_pos].strip()

            # 只分析有实质内容的章节（超过100字符）
            if len(section_content) > 100:
                sections.append({
                    "type": section_type,
                    "title": section_title,
                    "content": section_content[:500],  # 限制长度
                    "line_start": content[:start_pos].count('\n') + 1
                })

        if not sections:
            return {
                "success": False,
                "message": "未找到可分析的章节",
                "sections": []
            }

        # 调用GLM-4分析文档结构
        prompt = f"""请分析这篇LaTeX论文，识别需要改进的章节。
论文包含以下章节：
{chr(10).join([f"{i+1}. {s['title']}" for i, s in enumerate(sections)])}

对于每个章节，评估其：
1. 逻辑清晰度
2. 表达准确性
3. 内容完整性

返回JSON格式：
{{
  "analysis": [
    {{
      "section_index": 0,
      "section_title": "章节标题",
      "issues": ["问题1", "问题2"],
      "suggestions": ["建议1", "建议2"],
      "priority": "high|medium|low"
    }}
  ]
}}"""

        try:
            response = call_glm4(
                system="你是LaTeX论文写作助手，擅长识别论文中需要改进的部分。",
                user=prompt
            )

            # 尝试解析JSON
            import json
            try:
                analysis_data = json.loads(response)
                return {
                    "success": True,
                    "file": src_path,
                    "total_sections": len(sections),
                    "sections": sections,
                    "analysis": analysis_data.get("analysis", [])
                }
            except json.JSONDecodeError:
                # 如果AI返回的不是标准JSON，返回原始文本
                return {
                    "success": True,
                    "file": src_path,
                    "total_sections": len(sections),
                    "sections": sections,
                    "analysis_text": response
                }

        except Exception as e:
            logger.error(f"GLM-4调用失败: {e}")
            return {
                "success": False,
                "error": f"AI分析失败: {str(e)}",
                "sections": sections
            }

    except Exception as e:
        logger.error(f"文档分析失败: {e}")
        return {
            "success": False,
            "error": str(e)
        }


@router.post("/analyze-full")
async def analyze_full_document(src_path: str = None):
    """
    分析整篇LaTeX文档，识别需要改进的章节

    Args:
        src_path: 源文件路径（通过query参数传递）

    Returns:
        包含各章节改进建议的响应
    """
    if not src_path:
        raise HTTPException(status_code=400, detail="src_path参数缺失")
    return analyze_full(src_path)
