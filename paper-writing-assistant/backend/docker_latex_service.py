"""
Docker-based LaTeX编译服务
提供完整的LaTeX到PDF编译功能，支持中文和复杂的LaTeX项目
"""
import os
import shutil
import tempfile
import subprocess
import logging
import json
import hashlib
import time
from typing import Optional, Dict, Any, Tuple
from pathlib import Path

logger = logging.getLogger(__name__)


class DockerLatexCompiler:
    """基于Docker的LaTeX编译器"""

    # 支持的LaTeX Docker镜像
    DOCKER_IMAGES = {
        'texlive-full': 'danteev/texlive:latest',  # 完整版，支持所有包
        'texlive-chinese': 'liumingcheng/texlive-full:latest',  # 中文支持优化版
        'tectonic': 'dxjoke/tectonic-docker:latest',  # 轻量级，自动依赖
    }

    def __init__(self, image_type: str = 'texlive-full'):
        self.image_type = image_type
        self.image_name = self.DOCKER_IMAGES.get(image_type, self.DOCKER_IMAGES['texlive-full'])
        self.cache_dir = Path("./latex_cache")
        self.cache_dir.mkdir(exist_ok=True)

        # 检查Docker可用性
        self.docker_available = self._check_docker()
        if self.docker_available:
            logger.info(f"Docker LaTeX compiler initialized with image: {self.image_name}")
            # 预热：拉取Docker镜像
            self._pull_image_if_needed()
        else:
            logger.warning("Docker is not available or not running")

    def _check_docker(self) -> bool:
        """检查Docker是否可用"""
        try:
            result = subprocess.run(
                ['docker', 'info'],
                capture_output=True,
                text=True,
                timeout=5
            )
            return result.returncode == 0
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return False

    def _pull_image_if_needed(self):
        """检查并拉取Docker镜像"""
        try:
            # 检查镜像是否存在
            check_cmd = ['docker', 'images', '-q', self.image_name]
            result = subprocess.run(check_cmd, capture_output=True, text=True)

            if not result.stdout.strip():
                logger.info(f"Pulling Docker image: {self.image_name}")
                pull_cmd = ['docker', 'pull', self.image_name]
                subprocess.run(pull_cmd, timeout=300)  # 5分钟超时
                logger.info("Docker image pulled successfully")
        except Exception as e:
            logger.error(f"Failed to pull Docker image: {e}")

    def _get_cache_key(self, content: str) -> str:
        """生成内容的缓存键"""
        return hashlib.md5(content.encode()).hexdigest()

    def _get_cached_pdf(self, cache_key: str) -> Optional[str]:
        """获取缓存的PDF"""
        cached_path = self.cache_dir / f"{cache_key}.pdf"
        if cached_path.exists():
            # 检查缓存是否过期（24小时）
            if time.time() - cached_path.stat().st_mtime < 86400:
                logger.info(f"Using cached PDF: {cache_key}")
                return str(cached_path)
        return None

    def compile_project(
        self,
        project_dir: str,
        main_tex: str,
        output_dir: str,
        file_id: str,
        use_cache: bool = True
    ) -> Optional[str]:
        """
        编译LaTeX项目

        Args:
            project_dir: 项目目录
            main_tex: 主tex文件（相对路径）
            output_dir: 输出目录
            file_id: 文件ID
            use_cache: 是否使用缓存

        Returns:
            PDF文件路径，失败返回None
        """
        if not self.docker_available:
            logger.error("Docker is not available")
            return None

        try:
            # 读取主文件内容用于缓存
            main_tex_path = os.path.join(project_dir, main_tex)
            with open(main_tex_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()

            # 检查缓存
            if use_cache:
                cache_key = self._get_cache_key(content)
                cached_pdf = self._get_cached_pdf(cache_key)
                if cached_pdf:
                    output_path = os.path.join(output_dir, f"{file_id}.pdf")
                    shutil.copy2(cached_pdf, output_path)
                    return output_path

            # 创建临时目录
            with tempfile.TemporaryDirectory() as temp_dir:
                # 复制项目到临时目录
                temp_project = os.path.join(temp_dir, "project")
                shutil.copytree(project_dir, temp_project)

                # 确定主文件路径
                main_tex_abs = os.path.join(temp_project, main_tex)
                work_dir = os.path.dirname(main_tex_abs)
                tex_filename = os.path.basename(main_tex_abs)

                # Docker运行命令
                docker_cmd = [
                    'docker', 'run',
                    '--rm',  # 运行后自动删除容器
                    '-v', f'{temp_project}:/data',  # 挂载项目目录
                    '-w', '/data/' + os.path.relpath(work_dir, temp_project),  # 设置工作目录
                    self.image_name
                ]

                # 根据镜像类型选择编译命令
                if 'tectonic' in self.image_name:
                    # Tectonic自动处理依赖
                    compile_cmd = ['tectonic', tex_filename]
                else:
                    # 使用XeLaTeX（支持中文）
                    compile_cmd = [
                        'xelatex',
                        '-interaction=nonstopmode',
                        '-halt-on-error',
                        tex_filename
                    ]

                full_cmd = docker_cmd + compile_cmd

                logger.info(f"Running Docker command: {' '.join(full_cmd[:5])}...")

                # 运行编译（通常需要运行两次）
                for i in range(2):
                    logger.info(f"LaTeX compilation pass {i+1}/2")
                    result = subprocess.run(
                        full_cmd,
                        capture_output=True,
                        text=True,
                        timeout=120  # 2分钟超时
                    )

                    if result.returncode != 0:
                        logger.warning(f"LaTeX compilation warning: {result.stderr[:500]}")

                # 查找生成的PDF
                pdf_name = tex_filename.replace('.tex', '.pdf')
                pdf_path = os.path.join(work_dir, pdf_name)

                if os.path.exists(pdf_path):
                    # 保存到输出目录
                    output_path = os.path.join(output_dir, f"{file_id}.pdf")
                    shutil.copy2(pdf_path, output_path)

                    # 保存到缓存
                    if use_cache:
                        cache_path = self.cache_dir / f"{cache_key}.pdf"
                        shutil.copy2(pdf_path, cache_path)

                    logger.info(f"PDF compiled successfully: {output_path}")
                    return output_path
                else:
                    logger.error(f"PDF not found after compilation: {pdf_path}")

        except subprocess.TimeoutExpired:
            logger.error("Docker LaTeX compilation timed out")
        except Exception as e:
            logger.error(f"Docker compilation error: {e}")

        return None

    def compile_single_file(
        self,
        tex_content: str,
        output_dir: str,
        file_id: str,
        use_cache: bool = True
    ) -> Optional[str]:
        """
        编译单个LaTeX文件

        Args:
            tex_content: LaTeX内容
            output_dir: 输出目录
            file_id: 文件ID
            use_cache: 是否使用缓存

        Returns:
            PDF文件路径，失败返回None
        """
        if not self.docker_available:
            logger.error("Docker is not available")
            return None

        # 检查缓存
        if use_cache:
            cache_key = self._get_cache_key(tex_content)
            cached_pdf = self._get_cached_pdf(cache_key)
            if cached_pdf:
                output_path = os.path.join(output_dir, f"{file_id}.pdf")
                shutil.copy2(cached_pdf, output_path)
                return output_path

        with tempfile.TemporaryDirectory() as temp_dir:
            try:
                # 写入tex文件
                tex_path = os.path.join(temp_dir, 'document.tex')
                with open(tex_path, 'w', encoding='utf-8') as f:
                    f.write(tex_content)

                # Docker命令
                docker_cmd = [
                    'docker', 'run',
                    '--rm',
                    '-v', f'{temp_dir}:/data',
                    '-w', '/data',
                    self.image_name
                ]

                if 'tectonic' in self.image_name:
                    compile_cmd = ['tectonic', 'document.tex']
                else:
                    compile_cmd = [
                        'xelatex',
                        '-interaction=nonstopmode',
                        '-halt-on-error',
                        'document.tex'
                    ]

                full_cmd = docker_cmd + compile_cmd

                # 运行编译
                for i in range(2):
                    result = subprocess.run(
                        full_cmd,
                        capture_output=True,
                        text=True,
                        timeout=60
                    )

                    if result.returncode != 0:
                        logger.warning(f"Compilation warning: {result.stderr[:500]}")

                # 检查PDF
                pdf_path = os.path.join(temp_dir, 'document.pdf')
                if os.path.exists(pdf_path):
                    output_path = os.path.join(output_dir, f"{file_id}.pdf")
                    shutil.copy2(pdf_path, output_path)

                    # 缓存
                    if use_cache:
                        cache_path = self.cache_dir / f"{cache_key}.pdf"
                        shutil.copy2(pdf_path, cache_path)

                    logger.info(f"Single file PDF compiled: {output_path}")
                    return output_path

            except Exception as e:
                logger.error(f"Single file compilation error: {e}")

        return None

    def get_compiler_info(self) -> Dict[str, Any]:
        """获取编译器信息"""
        info = {
            'available': self.docker_available,
            'image_type': self.image_type,
            'image_name': self.image_name,
            'cache_size': len(list(self.cache_dir.glob('*.pdf'))),
        }

        if self.docker_available:
            try:
                # 获取镜像信息
                cmd = ['docker', 'images', self.image_name, '--format', '{{.Size}}']
                result = subprocess.run(cmd, capture_output=True, text=True)
                info['image_size'] = result.stdout.strip()
            except:
                pass

        return info

    def clean_cache(self, max_age_days: int = 7):
        """清理过期缓存"""
        cleaned = 0
        max_age_seconds = max_age_days * 86400
        now = time.time()

        for pdf_file in self.cache_dir.glob('*.pdf'):
            if now - pdf_file.stat().st_mtime > max_age_seconds:
                pdf_file.unlink()
                cleaned += 1

        logger.info(f"Cleaned {cleaned} cached PDF files")
        return cleaned


class DockerLatexManager:
    """Docker LaTeX编译管理器"""

    def __init__(self):
        self.compilers = {}
        self.default_compiler = None
        self._initialize_compilers()

    def _initialize_compilers(self):
        """初始化可用的编译器"""
        # 尝试初始化不同的Docker镜像
        for image_type in ['texlive-chinese', 'texlive-full', 'tectonic']:
            try:
                compiler = DockerLatexCompiler(image_type)
                if compiler.docker_available:
                    self.compilers[image_type] = compiler
                    if not self.default_compiler:
                        self.default_compiler = compiler
                    logger.info(f"Initialized {image_type} compiler")
            except Exception as e:
                logger.warning(f"Failed to initialize {image_type}: {e}")

    def get_compiler(self, preferred_type: Optional[str] = None) -> Optional[DockerLatexCompiler]:
        """获取编译器实例"""
        if preferred_type and preferred_type in self.compilers:
            return self.compilers[preferred_type]
        return self.default_compiler

    def compile_with_fallback(
        self,
        project_dir: Optional[str],
        main_tex: Optional[str],
        tex_content: Optional[str],
        output_dir: str,
        file_id: str
    ) -> Tuple[Optional[str], str]:
        """
        使用回退机制编译

        Returns:
            (PDF路径, 使用的编译器类型)
        """
        # 优先使用中文优化版
        compiler_order = ['texlive-chinese', 'texlive-full', 'tectonic']

        for compiler_type in compiler_order:
            compiler = self.compilers.get(compiler_type)
            if not compiler:
                continue

            try:
                if project_dir and main_tex:
                    # 编译项目
                    result = compiler.compile_project(
                        project_dir, main_tex, output_dir, file_id
                    )
                elif tex_content:
                    # 编译单文件
                    result = compiler.compile_single_file(
                        tex_content, output_dir, file_id
                    )
                else:
                    continue

                if result:
                    return result, compiler_type

            except Exception as e:
                logger.warning(f"Compiler {compiler_type} failed: {e}")
                continue

        return None, "none"

    def get_status(self) -> Dict[str, Any]:
        """获取管理器状态"""
        return {
            'available_compilers': list(self.compilers.keys()),
            'default_compiler': self.default_compiler.image_type if self.default_compiler else None,
            'docker_available': any(c.docker_available for c in self.compilers.values()),
            'compiler_info': {
                name: compiler.get_compiler_info()
                for name, compiler in self.compilers.items()
            }
        }