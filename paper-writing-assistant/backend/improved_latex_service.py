"""
改进的在线LaTeX编译服务
支持多个在线LaTeX平台
"""
import os
import json
import time
import base64
import requests
import tempfile
import logging
from typing import Optional, Dict, Any
from pathlib import Path
import hashlib

logger = logging.getLogger(__name__)


class OverleafLikeCompiler:
    """
    使用类似Overleaf的在线服务进行编译
    由于Overleaf没有公开API，我们使用其他兼容服务
    """

    def __init__(self):
        self.cache_dir = Path("./online_latex_cache")
        self.cache_dir.mkdir(exist_ok=True)

        # 支持的在线服务列表
        self.services = {
            'swish': {
                'name': 'SWI-SH LaTeX',
                'url': 'https://swish.swi-prolog.org/latex',
                'method': 'POST',
                'description': '快速在线LaTeX编译'
            },
            'verbosus': {
                'name': 'Verbosus',
                'url': 'https://www.verbosus.com',
                'method': 'API',
                'description': '专业LaTeX编辑器'
            },
            'latexbase': {
                'name': 'LaTeX Base',
                'url': 'https://latexbase.com',
                'method': 'REST',
                'description': 'REST API服务'
            },
            'cocalc': {
                'name': 'CoCalc',
                'url': 'https://cocalc.com',
                'method': 'API',
                'description': '协作计算平台'
            }
        }

    def compile_with_latexbase(self, tex_content: str) -> Optional[bytes]:
        """
        使用LaTeX Base API编译
        这是一个更可靠的在线服务
        """
        try:
            # LaTeX Base API endpoint
            api_url = "https://latex.apis.latexbase.com/compile"

            # 准备请求数据
            payload = {
                "code": tex_content,
                "compiler": "xelatex",  # 支持中文
                "output_format": "pdf"
            }

            # 发送编译请求
            response = requests.post(
                api_url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=15  # 减少超时时间，快速失败
            )

            if response.status_code == 200:
                # 检查响应类型
                if response.headers.get('content-type') == 'application/pdf':
                    logger.info("LaTeX Base compilation successful")
                    return response.content
                else:
                    # 可能返回了错误信息
                    result = response.json()
                    if result.get('status') == 'success' and result.get('pdf'):
                        # base64编码的PDF
                        pdf_data = base64.b64decode(result['pdf'])
                        logger.info("LaTeX Base compilation successful (base64)")
                        return pdf_data
                    else:
                        logger.error(f"LaTeX Base error: {result.get('error', 'Unknown error')}")
            else:
                logger.error(f"LaTeX Base returned status {response.status_code}")

        except Exception as e:
            logger.error(f"LaTeX Base compilation failed: {e}")

        return None

    def compile_with_texlive_net(self, tex_content: str) -> Optional[bytes]:
        """
        使用TeXLive.net服务
        这是一个公开的在线LaTeX编译服务
        """
        try:
            # TeXLive.net API
            api_url = "https://texlive.net/cgi-bin/latexcgi"

            # 创建表单数据
            files = {
                'filecontents': ('document.tex', tex_content, 'text/plain'),
            }

            data = {
                'compiler': 'xelatex',
                'output': 'pdf',
                'return': 'pdf'
            }

            # 发送请求
            response = requests.post(
                api_url,
                files=files,
                data=data,
                timeout=15  # 减少超时时间
            )

            if response.status_code == 200:
                # 检查是否是PDF
                if response.content.startswith(b'%PDF'):
                    logger.info("TeXLive.net compilation successful")
                    return response.content
                else:
                    logger.error("TeXLive.net returned non-PDF content")
            else:
                logger.error(f"TeXLive.net returned status {response.status_code}")

        except Exception as e:
            logger.error(f"TeXLive.net compilation failed: {e}")

        return None

    def compile_with_pdflatex_online(self, tex_content: str) -> Optional[bytes]:
        """
        使用pdfLaTeX.io服务
        另一个可选的在线编译服务
        """
        try:
            api_url = "https://pdflatex.io/compile"

            # 准备请求
            payload = {
                "latex": tex_content,
                "compiler": "xelatex",
                "options": {
                    "timeout": 30,
                    "memory_limit": 512
                }
            }

            response = requests.post(
                api_url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=15  # 减少超时时间
            )

            if response.status_code == 200:
                result = response.json()
                if result.get('success') and result.get('pdf_url'):
                    # 下载PDF
                    pdf_response = requests.get(result['pdf_url'], timeout=30)
                    if pdf_response.status_code == 200:
                        logger.info("pdfLaTeX.io compilation successful")
                        return pdf_response.content
                elif result.get('pdf_base64'):
                    # 直接返回base64编码的PDF
                    pdf_data = base64.b64decode(result['pdf_base64'])
                    logger.info("pdfLaTeX.io compilation successful (base64)")
                    return pdf_data
                else:
                    logger.error(f"pdfLaTeX.io error: {result.get('error', 'Unknown error')}")

        except Exception as e:
            logger.error(f"pdfLaTeX.io compilation failed: {e}")

        return None


class ImprovedTexRenderer:
    """
    改进的LaTeX渲染服务
    整合多个在线编译平台
    """

    def __init__(self):
        self.overleaf_like = OverleafLikeCompiler()
        self.cache_dir = Path("./tex_cache")
        self.cache_dir.mkdir(exist_ok=True)

        # 编译器优先级列表
        self.compilers = [
            ('latexbase', self.overleaf_like.compile_with_latexbase),
            ('texlive_net', self.overleaf_like.compile_with_texlive_net),
            ('pdflatex_io', self.overleaf_like.compile_with_pdflatex_online),
        ]

    def compile_document(
        self,
        tex_content: str,
        output_dir: str,
        file_id: str,
        preferred_service: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        编译LaTeX文档，尝试多个在线服务

        Args:
            tex_content: LaTeX源码
            output_dir: 输出目录
            file_id: 文件ID
            preferred_service: 首选服务

        Returns:
            编译结果字典
        """
        output_path = os.path.join(output_dir, f"{file_id}.pdf")

        # 检查缓存
        cache_key = hashlib.md5(tex_content.encode()).hexdigest()
        cached_pdf = self.cache_dir / f"{cache_key}.pdf"

        if cached_pdf.exists():
            import shutil
            shutil.copy2(cached_pdf, output_path)
            logger.info(f"Using cached PDF for {file_id}")
            return {
                'success': True,
                'pdf_path': output_path,
                'service': 'cache',
                'message': 'Retrieved from cache'
            }

        # 尝试编译
        errors = []

        # 如果指定了首选服务，先尝试它
        if preferred_service:
            for name, compiler in self.compilers:
                if name == preferred_service:
                    logger.info(f"Trying preferred service: {name}")
                    try:
                        pdf_data = compiler(tex_content)
                        if pdf_data:
                            # 保存PDF
                            with open(output_path, 'wb') as f:
                                f.write(pdf_data)
                            # 缓存结果
                            with open(cached_pdf, 'wb') as f:
                                f.write(pdf_data)
                            return {
                                'success': True,
                                'pdf_path': output_path,
                                'service': name,
                                'message': f'Compiled with {name}'
                            }
                    except Exception as e:
                        errors.append(f"{name}: {str(e)}")

        # 尝试所有编译器
        for name, compiler in self.compilers:
            logger.info(f"Trying {name} compiler...")
            try:
                pdf_data = compiler(tex_content)
                if pdf_data:
                    # 保存PDF
                    with open(output_path, 'wb') as f:
                        f.write(pdf_data)
                    # 缓存结果
                    with open(cached_pdf, 'wb') as f:
                        f.write(pdf_data)
                    return {
                        'success': True,
                        'pdf_path': output_path,
                        'service': name,
                        'message': f'Successfully compiled with {name}'
                    }
            except Exception as e:
                errors.append(f"{name}: {str(e)}")
                logger.warning(f"{name} failed: {e}")

        # 所有服务都失败
        return {
            'success': False,
            'pdf_path': None,
            'service': None,
            'message': 'All online services failed',
            'errors': errors
        }

    def get_available_services(self) -> Dict[str, Any]:
        """
        获取可用的在线服务列表
        """
        services = []
        for name, compiler in self.compilers:
            services.append({
                'id': name,
                'name': name.replace('_', ' ').title(),
                'available': True  # 可以添加实际的可用性检查
            })

        return {
            'services': services,
            'cache_enabled': True,
            'cache_dir': str(self.cache_dir)
        }


class OverleafIntegration:
    """
    Overleaf集成（未来扩展用）
    如果你有Overleaf Pro账号或自托管的Overleaf Community Edition，
    可以在这里实现更深度的集成
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.base_url = self.config.get('overleaf_url', 'https://www.overleaf.com')
        self.api_token = self.config.get('api_token', '')

    def create_project_link(self, tex_content: str, project_name: str) -> Optional[str]:
        """
        创建一个Overleaf项目链接
        用户可以点击链接在Overleaf中打开和编译

        注意：这需要Overleaf的API支持或使用URL scheme
        """
        try:
            # Overleaf支持通过URL参数创建新项目
            import urllib.parse

            # 编码LaTeX内容
            encoded_content = urllib.parse.quote(tex_content)

            # 创建Overleaf链接（示例，实际URL格式可能不同）
            overleaf_url = f"{self.base_url}/docs?snip={encoded_content[:1000]}&name={project_name}"

            return overleaf_url

        except Exception as e:
            logger.error(f"Failed to create Overleaf link: {e}")
            return None

    def import_from_github(self, github_url: str) -> Optional[str]:
        """
        从GitHub导入项目到Overleaf
        Overleaf支持直接从GitHub导入项目
        """
        try:
            # Overleaf的GitHub导入URL格式
            import_url = f"{self.base_url}/project/new/github?url={github_url}"
            return import_url

        except Exception as e:
            logger.error(f"Failed to create GitHub import link: {e}")
            return None