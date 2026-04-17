"""
云端LaTeX编译服务
使用在线LaTeX编译API（如Overleaf API、LaTeX.Online等）
"""
import os
import requests
import tempfile
import shutil
import logging
import json
import base64
from typing import Optional, Dict, Any
from pathlib import Path

logger = logging.getLogger(__name__)


class CloudLatexCompiler:
    """云端LaTeX编译器"""

    # 免费的在线LaTeX编译服务
    SERVICES = {
        'latex_online': {
            'url': 'https://latexonline.cc/compile',
            'method': 'url',  # 通过URL提交
            'description': 'LaTeX.Online - 免费在线编译'
        },
        'latex_base': {
            'url': 'https://latex.ytotech.com/builds/sync',
            'method': 'api',
            'description': 'LaTeX Base - REST API'
        },
        'overleaf_community': {
            'url': 'https://www.overleaf.com/devs',
            'method': 'api',
            'description': 'Overleaf Community Edition'
        }
    }

    def __init__(self, service: str = 'latex_online'):
        self.service = service
        self.service_config = self.SERVICES.get(service, self.SERVICES['latex_online'])
        self.cache_dir = Path("./cloud_latex_cache")
        self.cache_dir.mkdir(exist_ok=True)

    def compile_with_latex_online(self, tex_content: str, output_path: str) -> bool:
        """
        使用LaTeX.Online编译

        该服务通过URL参数接收LaTeX内容
        """
        try:
            # 创建临时文件
            with tempfile.NamedTemporaryFile(mode='w', suffix='.tex', delete=False) as tmp_file:
                tmp_file.write(tex_content)
                tmp_path = tmp_file.name

            # 上传到文件共享服务（如file.io）获取临时URL
            with open(tmp_path, 'rb') as f:
                upload_response = requests.post(
                    'https://file.io',
                    files={'file': f}
                )

            if upload_response.status_code == 200:
                file_url = upload_response.json().get('link')

                # 使用LaTeX.Online编译
                compile_url = f"https://latexonline.cc/compile?url={file_url}"
                pdf_response = requests.get(compile_url, timeout=60)

                if pdf_response.status_code == 200:
                    # 保存PDF
                    with open(output_path, 'wb') as pdf_file:
                        pdf_file.write(pdf_response.content)
                    logger.info(f"Cloud compilation successful: {output_path}")
                    return True

            # 清理临时文件
            os.unlink(tmp_path)

        except Exception as e:
            logger.error(f"LaTeX.Online compilation failed: {e}")

        return False

    def compile_with_api(self, tex_content: str, output_path: str) -> bool:
        """
        使用API服务编译（需要API密钥）
        """
        # 这里可以集成其他需要API密钥的服务
        # 如LaTeX Base、Overleaf API等
        pass

    def compile_single_file(self, tex_content: str, output_dir: str, file_id: str) -> Optional[str]:
        """
        编译单个LaTeX文件

        Args:
            tex_content: LaTeX源码
            output_dir: 输出目录
            file_id: 文件ID

        Returns:
            PDF文件路径或None
        """
        output_path = os.path.join(output_dir, f"{file_id}.pdf")

        # 尝试使用LaTeX.Online
        if self.compile_with_latex_online(tex_content, output_path):
            return output_path

        return None

    def compile_project(self, project_dir: str, main_tex: str, output_dir: str, file_id: str) -> Optional[str]:
        """
        编译LaTeX项目

        对于云服务，通常需要将项目打包上传
        """
        try:
            # 读取主文件
            main_path = os.path.join(project_dir, main_tex)
            with open(main_path, 'r', encoding='utf-8', errors='ignore') as f:
                tex_content = f.read()

            # 简化处理：只编译主文件
            # 更完整的实现需要打包整个项目
            return self.compile_single_file(tex_content, output_dir, file_id)

        except Exception as e:
            logger.error(f"Cloud project compilation failed: {e}")
            return None


class HybridLatexCompiler:
    """
    混合LaTeX编译器
    按优先级尝试不同的编译方案：
    1. 本地LaTeX（如果已安装）
    2. Docker（如果有权限）
    3. 云端服务（作为备用）
    4. HTML渲染（最后手段）
    """

    def __init__(self):
        self.compilers = []
        self._init_compilers()

    def _init_compilers(self):
        """初始化所有可用的编译器"""

        # 1. 尝试本地LaTeX
        try:
            from latex_compiler import LatexCompiler
            local = LatexCompiler()
            if local.available_compiler:
                self.compilers.append(('local', local))
                logger.info("Local LaTeX compiler available")
        except Exception as e:
            logger.debug(f"Local LaTeX not available: {e}")

        # 2. 尝试Docker
        try:
            from docker_latex_service import DockerLatexManager
            docker = DockerLatexManager()
            if docker.default_compiler:
                self.compilers.append(('docker', docker))
                logger.info("Docker LaTeX compiler available")
        except Exception as e:
            logger.debug(f"Docker LaTeX not available: {e}")

        # 3. 云端服务作为备用
        try:
            cloud = CloudLatexCompiler()
            self.compilers.append(('cloud', cloud))
            logger.info("Cloud LaTeX compiler available as fallback")
        except Exception as e:
            logger.debug(f"Cloud LaTeX setup failed: {e}")

        # 4. HTML渲染器总是可用
        try:
            from latex_renderer import LatexRenderer
            renderer = LatexRenderer()
            self.compilers.append(('html', renderer))
            logger.info("HTML renderer available as last resort")
        except Exception as e:
            logger.error(f"HTML renderer failed: {e}")

    def compile(
        self,
        tex_content: Optional[str] = None,
        project_dir: Optional[str] = None,
        main_tex: Optional[str] = None,
        output_dir: str = "./rendered",
        file_id: str = "output",
        preferred_method: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        使用最佳可用方法编译LaTeX

        Returns:
            包含结果的字典：
            {
                'success': bool,
                'method': str,  # 使用的编译方法
                'output': str,  # 输出文件路径
                'type': str,  # 'pdf' 或 'html'
            }
        """
        # 如果指定了优先方法，先尝试
        if preferred_method:
            for method, compiler in self.compilers:
                if method == preferred_method:
                    result = self._try_compile(
                        method, compiler, tex_content,
                        project_dir, main_tex, output_dir, file_id
                    )
                    if result['success']:
                        return result

        # 按优先级尝试所有方法
        for method, compiler in self.compilers:
            result = self._try_compile(
                method, compiler, tex_content,
                project_dir, main_tex, output_dir, file_id
            )
            if result['success']:
                return result

        # 所有方法都失败
        return {
            'success': False,
            'method': 'none',
            'output': None,
            'type': 'error',
            'message': 'All compilation methods failed'
        }

    def _try_compile(
        self,
        method: str,
        compiler: Any,
        tex_content: Optional[str],
        project_dir: Optional[str],
        main_tex: Optional[str],
        output_dir: str,
        file_id: str
    ) -> Dict[str, Any]:
        """尝试使用特定编译器"""
        try:
            if method == 'local':
                if project_dir and main_tex:
                    result = compiler.compile_project(
                        project_dir, main_tex, output_dir, file_id
                    )
                else:
                    result = compiler.compile_single_file(
                        tex_content, output_dir, file_id
                    )
                if result:
                    return {
                        'success': True,
                        'method': 'local',
                        'output': result,
                        'type': 'pdf'
                    }

            elif method == 'docker':
                result, compiler_type = compiler.compile_with_fallback(
                    project_dir, main_tex, tex_content, output_dir, file_id
                )
                if result:
                    return {
                        'success': True,
                        'method': f'docker-{compiler_type}',
                        'output': result,
                        'type': 'pdf'
                    }

            elif method == 'cloud':
                if project_dir and main_tex:
                    result = compiler.compile_project(
                        project_dir, main_tex, output_dir, file_id
                    )
                else:
                    result = compiler.compile_single_file(
                        tex_content, output_dir, file_id
                    )
                if result:
                    return {
                        'success': True,
                        'method': 'cloud',
                        'output': result,
                        'type': 'pdf'
                    }

            elif method == 'html':
                # HTML渲染作为最后手段
                if not tex_content and project_dir and main_tex:
                    main_path = os.path.join(project_dir, main_tex)
                    with open(main_path, 'r', encoding='utf-8', errors='ignore') as f:
                        tex_content = f.read()

                if tex_content:
                    result = compiler.render_to_html(tex_content, project_dir)
                    html_path = os.path.join(output_dir, f"{file_id}.html")
                    with open(html_path, 'w', encoding='utf-8') as f:
                        f.write(result['html'])
                    return {
                        'success': True,
                        'method': 'html',
                        'output': html_path,
                        'type': 'html'
                    }

        except Exception as e:
            logger.error(f"Compilation with {method} failed: {e}")

        return {'success': False}