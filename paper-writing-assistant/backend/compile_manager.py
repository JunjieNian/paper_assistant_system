"""
统一编译调度器
整合多种 LaTeX 编译方案，提供自动降级策略
"""
import os
import logging
import hashlib
from typing import Optional, Dict, Any, List
from pathlib import Path

logger = logging.getLogger(__name__)


class CompileManager:
    """
    编译管理器

    编译策略优先级（已优化为本地优先）：
    1. Tectonic（如果可用）- 用户态，无需 sudo，自动生成 SyncTeX
    2. 本地 TeX Live（如果在 PATH 中找到）- 功能完整，生成 SyncTeX
    3. HTML 渲染（最终兜底）- 不编译 PDF

    ⚠️  在线编译已禁用（不生成 SyncTeX，导致同步失效）
    """

    def __init__(self, allow_online_fallback: bool = False):
        """
        初始化编译管理器

        Args:
            allow_online_fallback: 是否允许降级到在线编译（默认 False）
                                  设为 False 确保所有 PDF 都有 SyncTeX
        """
        # 延迟导入以避免循环依赖
        from tectonic_compiler import TectonicCompiler
        from latex_compiler import LatexCompiler
        from improved_latex_service import ImprovedTexRenderer
        from latex_renderer import LatexRenderer
        from online_latex_clients import OnlineLatexRouter

        # 初始化各种编译器
        self.tectonic = TectonicCompiler()
        self.local_texlive = LatexCompiler()
        self.online_renderer = ImprovedTexRenderer()
        self.html_renderer = LatexRenderer()

        # 初始化在线编译路由器(支持多个在线服务)
        self.online_router = OnlineLatexRouter()

        # 配置：是否允许在线编译降级
        self.allow_online_fallback = allow_online_fallback

        # 缓存目录
        self.cache_dir = Path("./compile_cache")
        self.cache_dir.mkdir(exist_ok=True)

        # 检测可用的编译器
        self._detect_compilers()

        # 启动时记录配置
        if not self.allow_online_fallback:
            logger.info("⚠️  在线编译降级已禁用 - 确保所有 PDF 生成 SyncTeX")
        else:
            logger.warning("⚠️  在线编译降级已启用 - 可能导致 SyncTeX 缺失")

    def _detect_compilers(self):
        """检测可用的编译器"""
        self.available_compilers = {
            'tectonic': self.tectonic.available,
            'texlive': self.local_texlive.available_compiler is not None,
            'online': True,  # 在线服务始终可用（尝试）
            'html': True     # HTML 渲染始终可用
        }

        logger.info(f"Available compilers: {self.available_compilers}")

    def get_status(self) -> Dict[str, Any]:
        """
        获取编译器状态

        Returns:
            状态信息字典
        """
        return {
            'compilers': {
                'tectonic': {
                    'available': self.available_compilers['tectonic'],
                    'path': self.tectonic.bin if self.tectonic.available else None,
                    'description': 'Modern XeTeX-based compiler, user-space installation'
                },
                'texlive': {
                    'available': self.available_compilers['texlive'],
                    'compiler': self.local_texlive.available_compiler,
                    'description': 'Traditional TeX Live installation'
                },
                'online': {
                    'available': self.available_compilers['online'],
                    'services': ['latexbase', 'texlive_net', 'pdflatex_io'],
                    'description': 'Multiple online LaTeX compilation services'
                },
                'html': {
                    'available': self.available_compilers['html'],
                    'description': 'HTML rendering with MathJax (fallback)'
                }
            },
            'recommended': self._get_recommended_compiler(),
            'cache_dir': str(self.cache_dir)
        }

    def _get_recommended_compiler(self) -> str:
        """获取推荐的编译器"""
        if self.available_compilers['tectonic']:
            return 'tectonic'
        elif self.available_compilers['texlive']:
            return 'texlive'
        elif self.available_compilers['online']:
            return 'online'
        else:
            return 'html'

    def compile(self, source: str, output_dir: str, file_id: str,
               source_type: str = "file", main_tex: Optional[str] = None,
               preferred_compiler: Optional[str] = None) -> Dict[str, Any]:
        """
        统一编译接口

        Args:
            source: 源文件路径（ZIP 或 .tex）或 LaTeX 内容
            output_dir: 输出目录
            file_id: 文件 ID
            source_type: 源类型 ("file"=ZIP/tex文件, "content"=LaTeX内容字符串)
            main_tex: 主 .tex 文件名（ZIP 时可选）
            preferred_compiler: 首选编译器

        Returns:
            编译结果字典
        """
        # 检查缓存（基于内容哈希）
        cache_result = self._check_cache(source, source_type, output_dir, file_id)
        if cache_result:
            return cache_result

        # 编译策略列表
        strategies = []

        # 根据首选编译器调整顺序
        if preferred_compiler:
            if preferred_compiler == 'tectonic' and self.available_compilers['tectonic']:
                strategies.append(('tectonic', self._compile_with_tectonic))
            elif preferred_compiler == 'texlive' and self.available_compilers['texlive']:
                strategies.append(('texlive', self._compile_with_texlive))
            elif preferred_compiler == 'online':
                strategies.append(('online', self._compile_with_online))
            elif preferred_compiler == 'html':
                strategies.append(('html', self._compile_with_html))

        # 添加默认策略顺序（本地编译优先）
        if self.available_compilers['tectonic']:
            strategies.append(('tectonic', self._compile_with_tectonic))

        if self.available_compilers['texlive']:
            strategies.append(('texlive', self._compile_with_texlive))

        # 在线编译（仅在明确允许时添加）
        if self.allow_online_fallback and self.available_compilers['online']:
            logger.warning("⚠️  将尝试在线编译（可能导致 SyncTeX 缺失）")
            strategies.append(('online', self._compile_with_online))

        # HTML 作为最后的兜底（不生成 PDF）
        strategies.append(('html', self._compile_with_html))

        # 去重（保持顺序）
        seen = set()
        strategies = [(name, func) for name, func in strategies
                     if not (name in seen or seen.add(name))]

        # 依次尝试各种编译策略
        errors = []

        for compiler_name, compile_func in strategies:
            try:
                logger.info(f"Trying {compiler_name} compiler...")

                result = compile_func(source, source_type, output_dir, file_id, main_tex)

                if result['success']:
                    # 缓存成功的结果
                    if result.get('pdf_path'):
                        self._cache_result(source, source_type, result['pdf_path'])

                    result['compiler'] = compiler_name
                    result['tried_compilers'] = [compiler_name]
                    return result

                errors.append(f"{compiler_name}: {result.get('message', 'Unknown error')}")
                logger.warning(f"{compiler_name} failed: {result.get('message')}")

            except Exception as e:
                errors.append(f"{compiler_name}: {str(e)}")
                logger.error(f"{compiler_name} error: {e}")

        # 所有策略都失败
        logger.error(f"❌ 所有编译策略失败 (file_id={file_id})")
        logger.error(f"   尝试过的编译器: {[name for name, _ in strategies]}")
        logger.error(f"   错误详情: {errors}")

        # 提供用户友好的错误信息
        if not self.allow_online_fallback:
            suggestion = (
                "💡 建议:\n"
                "  1. 检查 LaTeX 项目是否缺少宏包\n"
                "  2. 查看编译日志了解具体错误\n"
                "  3. 使用 TeX Live 安装缺失的宏包\n"
                "  4. 如果确实需要在线编译，请联系管理员启用"
            )
        else:
            suggestion = "检查 LaTeX 项目是否有语法错误"

        return {
            'success': False,
            'pdf_path': None,
            'compiler': None,
            'message': 'All compilation strategies failed',
            'errors': errors,
            'tried_compilers': [name for name, _ in strategies],
            'suggestion': suggestion
        }

    def _compile_with_tectonic(self, source: str, source_type: str,
                              output_dir: str, file_id: str, main_tex: Optional[str]) -> Dict[str, Any]:
        """使用 Tectonic 编译"""
        if source_type == "file":
            # 判断是 ZIP 还是单个 .tex 文件
            if source.endswith('.zip'):
                return self.tectonic.compile_zip(source, main_tex, output_dir, file_id)
            else:
                # 单个 .tex 文件
                with open(source, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                return self.tectonic.compile_single_file(content, output_dir, file_id)
        else:
            # LaTeX 内容字符串
            return self.tectonic.compile_single_file(source, output_dir, file_id)

    def _compile_with_texlive(self, source: str, source_type: str,
                             output_dir: str, file_id: str, main_tex: Optional[str]) -> Dict[str, Any]:
        """使用本地 TeX Live 编译"""
        if source_type == "file":
            if source.endswith('.zip'):
                # 需要先解压
                import tempfile
                import zipfile
                with tempfile.TemporaryDirectory() as temp_dir:
                    with zipfile.ZipFile(source) as z:
                        z.extractall(temp_dir)

                    # 查找主文件
                    if not main_tex:
                        tex_files = []
                        for root, dirs, files in os.walk(temp_dir):
                            for f in files:
                                if f.endswith('.tex'):
                                    tex_files.append(os.path.relpath(os.path.join(root, f), temp_dir))

                        logger.info(f"Found {len(tex_files)} .tex files: {tex_files}")

                        # 找到包含 \documentclass 的文件
                        for tex_file in tex_files:
                            with open(os.path.join(temp_dir, tex_file), 'r', encoding='utf-8', errors='ignore') as f:
                                if '\\documentclass' in f.read():
                                    main_tex = tex_file
                                    logger.info(f"Found main tex file with \\documentclass: {main_tex}")
                                    break
                        if not main_tex and tex_files:
                            main_tex = tex_files[0]
                            logger.info(f"No \\documentclass found, using first .tex: {main_tex}")

                    if not main_tex:
                        logger.error("No .tex file found in ZIP")
                        return {'success': False, 'message': 'No .tex file found'}

                    logger.info(f"Calling compile_project with main_tex={main_tex}, temp_dir={temp_dir}")
                    pdf_path = self.local_texlive.compile_project(temp_dir, main_tex, output_dir, file_id)
                    logger.info(f"compile_project returned pdf_path={pdf_path}")

                    if pdf_path:
                        return {
                            'success': True,
                            'pdf_path': pdf_path,
                            'compiler': 'texlive',
                            'message': 'Compilation successful'
                        }
                    else:
                        return {'success': False, 'message': 'Compilation failed'}
            else:
                # 单个 .tex 文件
                with open(source, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                pdf_path = self.local_texlive.compile_single_file(content, output_dir, file_id)

                if pdf_path:
                    return {'success': True, 'pdf_path': pdf_path, 'message': 'Compilation successful'}
                else:
                    return {'success': False, 'message': 'Compilation failed'}
        else:
            # LaTeX 内容
            pdf_path = self.local_texlive.compile_single_file(source, output_dir, file_id)
            if pdf_path:
                return {'success': True, 'pdf_path': pdf_path, 'message': 'Compilation successful'}
            else:
                return {'success': False, 'message': 'Compilation failed'}

    def _compile_with_online(self, source: str, source_type: str,
                           output_dir: str, file_id: str, main_tex: Optional[str]) -> Dict[str, Any]:
        """
        使用在线服务编译
        支持多个在线服务(YtoTech, TeXLive.net, LaTeX.Online)
        失败时自动尝试下一个服务
        """
        logger.info(f"开始使用在线服务编译: source={source}, type={source_type}")

        try:
            # 如果是 ZIP 文件,直接读取 ZIP 字节
            if source.endswith('.zip') and os.path.exists(source):
                logger.info(f"读取ZIP文件: {source}")
                with open(source, 'rb') as f:
                    zip_bytes = f.read()

                # 使用在线路由器编译
                result = self.online_router.compile_zip(zip_bytes, main_tex, engine="xelatex")

                if result['ok']:
                    # 保存 PDF 到输出目录
                    pdf_path = os.path.join(output_dir, f"{file_id}.pdf")
                    with open(pdf_path, 'wb') as f:
                        f.write(result['pdf'])

                    logger.info(f"在线编译成功,使用服务: {result['provider']}, PDF大小: {len(result['pdf'])} bytes")

                    return {
                        'success': True,
                        'pdf_path': pdf_path,
                        'compiler': f"online_{result['provider']}",
                        'message': f"在线编译成功 (服务: {result['provider']})"
                    }
                else:
                    logger.error(f"在线编译失败: {result.get('log', 'Unknown error')}")
                    return {
                        'success': False,
                        'message': f"所有在线服务编译失败",
                        'error_log': result.get('log', '')
                    }

            # 对于单个 .tex 文件或 content,先打包成 ZIP
            elif source_type == "content" or (source_type == "file" and source.endswith('.tex')):
                tex_content = None

                if source_type == "file":
                    # 读取单个 .tex 文件
                    with open(source, 'r', encoding='utf-8', errors='ignore') as f:
                        tex_content = f.read()
                elif source_type == "content":
                    tex_content = source

                if not tex_content:
                    return {'success': False, 'message': 'No LaTeX content to compile'}

                # 创建临时 ZIP
                import tempfile
                import zipfile
                with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as tmp:
                    tmp_zip = tmp.name

                with zipfile.ZipFile(tmp_zip, 'w', zipfile.ZIP_DEFLATED) as zf:
                    zf.writestr('main.tex', tex_content)

                # 读取 ZIP 字节
                with open(tmp_zip, 'rb') as f:
                    zip_bytes = f.read()

                # 清理临时文件
                try:
                    os.unlink(tmp_zip)
                except:
                    pass

                # 使用在线路由器编译
                result = self.online_router.compile_zip(zip_bytes, 'main.tex', engine="xelatex")

                if result['ok']:
                    # 保存 PDF 到输出目录
                    pdf_path = os.path.join(output_dir, f"{file_id}.pdf")
                    with open(pdf_path, 'wb') as f:
                        f.write(result['pdf'])

                    logger.info(f"在线编译成功,使用服务: {result['provider']}")

                    return {
                        'success': True,
                        'pdf_path': pdf_path,
                        'compiler': f"online_{result['provider']}",
                        'message': f"在线编译成功 (服务: {result['provider']})"
                    }
                else:
                    return {
                        'success': False,
                        'message': f"所有在线服务编译失败",
                        'error_log': result.get('log', '')
                    }

            else:
                return {'success': False, 'message': 'Unsupported source type for online compilation'}

        except Exception as e:
            logger.error(f"在线编译异常: {e}", exc_info=True)
            return {
                'success': False,
                'message': f"在线编译异常: {str(e)}"
            }

    def _compile_with_html(self, source: str, source_type: str,
                          output_dir: str, file_id: str, main_tex: Optional[str]) -> Dict[str, Any]:
        """使用 HTML 渲染（兜底方案）"""
        # 获取 LaTeX 内容
        tex_content = None
        project_dir = None

        if source_type == "file":
            if source.endswith('.zip'):
                # 从 ZIP 提取
                import tempfile
                import zipfile
                with tempfile.TemporaryDirectory() as temp_dir:
                    with zipfile.ZipFile(source) as z:
                        z.extractall(temp_dir)

                    project_dir = temp_dir

                    if not main_tex:
                        for root, dirs, files in os.walk(temp_dir):
                            for f in files:
                                if f.endswith('.tex'):
                                    full_path = os.path.join(root, f)
                                    with open(full_path, 'r', encoding='utf-8', errors='ignore') as file:
                                        content = file.read()
                                        if '\\documentclass' in content:
                                            tex_content = content
                                            break
                            if tex_content:
                                break

                    # HTML 渲染
                    if tex_content:
                        result = self.html_renderer.render_to_html(tex_content, project_dir)
                        # 保存 HTML
                        html_path = os.path.join(output_dir, f"{file_id}.html")
                        with open(html_path, 'w', encoding='utf-8') as f:
                            f.write(result['html'])

                        return {
                            'success': True,
                            'pdf_path': None,
                            'html_path': html_path,
                            'type': 'html',
                            'message': 'HTML rendering successful',
                            'content': result['content']
                        }
            else:
                # 单个 .tex 文件
                with open(source, 'r', encoding='utf-8', errors='ignore') as f:
                    tex_content = f.read()
        else:
            tex_content = source

        if not tex_content:
            return {'success': False, 'message': 'No LaTeX content to render'}

        # 渲染为 HTML
        result = self.html_renderer.render_to_html(tex_content, project_dir)
        html_path = os.path.join(output_dir, f"{file_id}.html")
        with open(html_path, 'w', encoding='utf-8') as f:
            f.write(result['html'])

        return {
            'success': True,
            'pdf_path': None,
            'html_path': html_path,
            'type': 'html',
            'message': 'HTML rendering successful',
            'content': result['content']
        }

    def _check_cache(self, source: str, source_type: str, output_dir: str, file_id: str) -> Optional[Dict[str, Any]]:
        """检查缓存"""
        try:
            # 计算内容哈希
            if source_type == "file":
                with open(source, 'rb') as f:
                    content_hash = hashlib.md5(f.read()).hexdigest()
            else:
                content_hash = hashlib.md5(source.encode()).hexdigest()

            cached_pdf = self.cache_dir / f"{content_hash}.pdf"

            if cached_pdf.exists():
                # 复制到输出目录
                import shutil
                out_pdf = os.path.join(output_dir, f"{file_id}.pdf")
                shutil.copy2(cached_pdf, out_pdf)

                logger.info(f"Using cached PDF for {file_id}")
                return {
                    'success': True,
                    'pdf_path': out_pdf,
                    'compiler': 'cache',
                    'message': 'Retrieved from cache'
                }

        except Exception as e:
            logger.warning(f"Cache check failed: {e}")

        return None

    def _cache_result(self, source: str, source_type: str, pdf_path: str):
        """缓存编译结果"""
        try:
            # 计算内容哈希
            if source_type == "file":
                with open(source, 'rb') as f:
                    content_hash = hashlib.md5(f.read()).hexdigest()
            else:
                content_hash = hashlib.md5(source.encode()).hexdigest()

            cached_pdf = self.cache_dir / f"{content_hash}.pdf"

            # 复制 PDF 到缓存
            import shutil
            shutil.copy2(pdf_path, cached_pdf)
            logger.info(f"Cached compilation result: {cached_pdf}")

        except Exception as e:
            logger.warning(f"Failed to cache result: {e}")
