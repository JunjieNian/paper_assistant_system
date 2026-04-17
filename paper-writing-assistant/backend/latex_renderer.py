"""
LaTeX渲染器模块 - 使用Python库进行LaTeX渲染
提供不依赖系统LaTeX编译器的替代方案
"""
import os
import re
import json
import base64
import tempfile
import logging
from typing import Optional, Dict, Any, List
from pathlib import Path

logger = logging.getLogger(__name__)

class LatexRenderer:
    """LaTeX渲染器 - 提供多种渲染方案"""

    def __init__(self):
        self.check_renderers()

    def check_renderers(self):
        """检查可用的渲染方案"""
        self.renderers = {
            'matplotlib': self._check_matplotlib(),
            'sympy': self._check_sympy(),
            'pylatex': self._check_pylatex(),
            'docker': self._check_docker(),
        }

        logger.info(f"Available renderers: {[k for k, v in self.renderers.items() if v]}")

    def _check_matplotlib(self) -> bool:
        """检查matplotlib是否可用"""
        try:
            import matplotlib
            matplotlib.use('Agg')  # 使用非GUI后端
            return True
        except ImportError:
            return False

    def _check_sympy(self) -> bool:
        """检查sympy是否可用"""
        try:
            import sympy
            return True
        except ImportError:
            return False

    def _check_pylatex(self) -> bool:
        """检查pylatex是否可用"""
        try:
            import pylatex
            return True
        except ImportError:
            return False

    def _check_docker(self) -> bool:
        """检查Docker是否可用"""
        try:
            import subprocess
            result = subprocess.run(['docker', '--version'], capture_output=True, text=True)
            return result.returncode == 0
        except:
            return False

    def render_to_html(self, tex_content: str, project_dir: Optional[str] = None) -> Dict[str, Any]:
        """
        将LaTeX渲染为HTML格式（带MathJax支持）

        Args:
            tex_content: LaTeX源码
            project_dir: 项目目录（包含图片等资源）

        Returns:
            包含HTML内容和元数据的字典
        """
        # 预处理LaTeX内容
        html_content = self._preprocess_latex_to_html(tex_content, project_dir)

        # 生成带MathJax的HTML
        full_html = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>LaTeX Preview</title>
    <!-- Polyfill removed as polyfill.io is no longer available -->
    <script id="MathJax-script" async src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js"></script>
    <script>
    window.MathJax = {{
        tex: {{
            inlineMath: [['$', '$'], ['\\\\(', '\\\\)']],
            displayMath: [['$$', '$$'], ['\\\\[', '\\\\]']],
            processEscapes: true,
            processEnvironments: true
        }},
        options: {{
            skipHtmlTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code']
        }}
    }};
    </script>
    <!-- Prism.js for code highlighting -->
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/themes/prism.min.css">
    <script src="https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/prism.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/components/prism-python.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/components/prism-java.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/components/prism-c.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/components/prism-cpp.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/components/prism-javascript.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/components/prism-bash.min.js"></script>
    <style>
        body {{
            font-family: 'Times New Roman', serif;
            line-height: 1.6;
            max-width: 800px;
            margin: 0 auto;
            padding: 20px;
            background: white;
        }}
        h1 {{ font-size: 2em; margin-top: 1.5em; }}
        h2 {{ font-size: 1.5em; margin-top: 1.3em; }}
        h3 {{ font-size: 1.3em; margin-top: 1.2em; }}
        h4 {{ font-size: 1.1em; margin-top: 1.1em; }}
        .section {{ margin: 1em 0; }}
        .figure {{
            text-align: center;
            margin: 2em 0;
            padding: 1em;
            border: 1px solid #e0e0e0;
            background: #fafafa;
        }}
        .figure img {{
            max-width: 100%;
            height: auto;
            margin-bottom: 0.5em;
        }}
        .figure .caption {{
            font-style: italic;
            margin-top: 0.5em;
            color: #666;
        }}
        dl {{
            margin: 1em 0;
            padding: 0 1em;
        }}
        dt {{
            font-weight: bold;
            margin-top: 0.5em;
            color: #333;
        }}
        dd {{
            margin-left: 2em;
            margin-bottom: 0.5em;
        }}
        .equation {{ margin: 1em 0; overflow-x: auto; }}
        .table-container {{
            margin: 2em auto;
            text-align: center;
        }}
        .table-caption {{
            font-style: italic;
            margin-bottom: 0.5em;
            color: #666;
        }}
        .table {{
            margin: 0 auto;
            border-collapse: collapse;
        }}
        .table td, .table th {{
            padding: 0.5em 1em;
            border: 1px solid #ccc;
        }}
        .table th {{
            background: #f0f0f0;
            font-weight: bold;
        }}
        .abstract {{
            background: #f5f5f5;
            padding: 1em;
            border-left: 4px solid #333;
            margin: 1em 0;
        }}
        .theorem, .lemma, .proof {{
            margin: 1em 0;
            padding: 0.5em;
            border-left: 3px solid #667eea;
        }}
        code {{
            background: #f4f4f4;
            padding: 0.2em 0.4em;
            border-radius: 3px;
            font-family: 'Courier New', monospace;
        }}
        pre {{
            background: #f4f4f4;
            padding: 1em;
            border-radius: 5px;
            overflow-x: auto;
        }}
    </style>
</head>
<body>
    {html_content}
</body>
</html>
        """

        return {
            'html': full_html,
            'content': html_content,
            'type': 'html',
            'renderer': 'mathjax'
        }

    def _preprocess_latex_to_html(self, tex_content: str, project_dir: Optional[str] = None) -> str:
        """预处理LaTeX内容转换为HTML"""
        html = tex_content

        # 保存原始内容用于数学公式处理
        original = tex_content

        # 保存project_dir供闭包函数使用
        self._current_project_dir = project_dir

        # 移除注释行
        html = re.sub(r'^%.*$', '', html, flags=re.MULTILINE)
        html = re.sub(r'(?<!\\)%.*$', '', html, flags=re.MULTILINE)

        # 移除或处理LaTeX preamble命令（但保留供参考）
        html = re.sub(r'\\documentclass\[.*?\]\{.*?\}', '', html)
        html = re.sub(r'\\documentclass\{.*?\}', '', html)
        html = re.sub(r'\\usepackage\[.*?\]\{.*?\}', '', html)
        html = re.sub(r'\\usepackage\{.*?\}', '', html)

        # 移除其他设置命令 - 使用更贪婪的匹配
        html = re.sub(r'\\geometry\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', '', html)
        html = re.sub(r'\\setlength\{[^}]+\}\{[^}]+\}', '', html)
        html = re.sub(r'\\linespread\{[^}]+\}', '', html)
        html = re.sub(r'\\pagestyle\{[^}]+\}', '', html)
        html = re.sub(r'\\fancyhf\{[^}]*\}', '', html)
        html = re.sub(r'\\fancyhead\[.*?\]\{.*?\}', '', html)
        html = re.sub(r'\\fancyfoot\[.*?\]\{.*?\}', '', html)

        # 移除titleformat命令（更复杂的嵌套结构）
        html = re.sub(r'\\titleformat[^{]*(?:\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\})+', '', html)
        html = re.sub(r'\\titlespacing[^{]*(?:\{[^{}]*\})+', '', html)

        # 移除其他命令
        html = re.sub(r'\\renewcommand[^{]*\{[^}]+\}\{[^}]*\}', '', html)
        html = re.sub(r'\\setlist\[.*?\]\{.*?\}', '', html)
        html = re.sub(r'\\makeatletter.*?\\makeatother', '', html, flags=re.DOTALL)
        html = re.sub(r'\\patchcmd[^}]*\}[^}]*\}[^}]*\}[^}]*\}', '', html)
        html = re.sub(r'\\setlength\{\\cft[^}]+\}\{[^}]+\}', '', html)

        # 处理document环境
        html = re.sub(r'\\begin\{document\}', '', html)
        html = re.sub(r'\\end\{document\}', '', html)

        # 处理titlepage环境
        html = re.sub(r'\\begin\{titlepage\}.*?\\end\{titlepage\}', '', html, flags=re.DOTALL)

        # 处理centering和其他格式命令
        html = re.sub(r'\\centering', '', html)
        html = re.sub(r'\\vspace\*?\{[^}]+\}', '', html)
        html = re.sub(r'\\hspace\*?\{[^}]+\}', '', html)
        html = re.sub(r'\\quad', ' ', html)
        html = re.sub(r'\\qquad', '  ', html)
        html = re.sub(r'\\par\b', '<br/>', html)
        html = re.sub(r'\\newpage', '', html)
        html = re.sub(r'\\clearpage', '', html)
        html = re.sub(r'\\tableofcontents', '<h2>目录</h2>', html)
        html = re.sub(r'\\noindent', '', html)

        # 处理中文特殊格式
        html = re.sub(r'\{\\LARGE\s+([^}]+)\}', r'<h2 style="font-size:1.5em">\1</h2>', html)
        html = re.sub(r'\{\\Large\s+([^}]+)\}', r'<span style="font-size:1.2em">\1</span>', html)
        html = re.sub(r'\{\\large\s+([^}]+)\}', r'<span style="font-size:1.1em">\1</span>', html)
        html = re.sub(r'\{\\Huge\s+([^}]+)\}', r'<h1 style="font-size:2em">\1</h1>', html)
        html = re.sub(r'\\Huge\\bfseries\s+([^\\]+)', r'<h1 style="font-size:2em;font-weight:bold">\1</h1>', html)

        # 处理标题和作者
        title_match = re.search(r'\\title\{([^}]+)\}', html)
        author_match = re.search(r'\\author\{([^}]+)\}', html)

        if title_match:
            html = re.sub(r'\\title\{[^}]+\}', '', html)
            html = re.sub(r'\\maketitle', f'<h1 class="title">{title_match.group(1)}</h1>', html)

        if author_match:
            html = re.sub(r'\\author\{[^}]+\}', '', html)
            html = f'<div class="author">{author_match.group(1)}</div>\n' + html

        # 处理章节（支持中文章节格式）
        # 首先收集所有章节，然后统一编号
        section_pattern = r'\\section\{([^}]+)\}'
        subsection_pattern = r'\\subsection\{([^}]+)\}'
        subsubsection_pattern = r'\\subsubsection\{([^}]+)\}'

        # 创建章节映射
        sections = []
        for match in re.finditer(section_pattern, html):
            sections.append(('section', match.group(1), match.start()))
        for match in re.finditer(subsection_pattern, html):
            sections.append(('subsection', match.group(1), match.start()))
        for match in re.finditer(subsubsection_pattern, html):
            sections.append(('subsubsection', match.group(1), match.start()))

        # 按位置排序
        sections.sort(key=lambda x: x[2])

        # 生成替换映射
        replacements = []
        section_num = 0
        subsection_num = 0
        subsubsection_num = 0

        for sec_type, title, pos in sections:
            if sec_type == 'section':
                section_num += 1
                subsection_num = 0
                subsubsection_num = 0
                old = f'\\section{{{title}}}'
                new = f'<h2 id="sec{section_num}">第 {section_num} 章 {title}</h2>'
                replacements.append((old, new))
            elif sec_type == 'subsection':
                if section_num == 0:  # 如果还没有section，先设为1
                    section_num = 1
                subsection_num += 1
                subsubsection_num = 0
                old = f'\\subsection{{{title}}}'
                new = f'<h3 id="sec{section_num}.{subsection_num}">{section_num}.{subsection_num} {title}</h3>'
                replacements.append((old, new))
            elif sec_type == 'subsubsection':
                if section_num == 0:
                    section_num = 1
                if subsection_num == 0:
                    subsection_num = 1
                subsubsection_num += 1
                old = f'\\subsubsection{{{title}}}'
                new = f'<h4 id="sec{section_num}.{subsection_num}.{subsubsection_num}">{section_num}.{subsection_num}.{subsubsection_num} {title}</h4>'
                replacements.append((old, new))

        # 应用替换
        for old, new in replacements:
            html = html.replace(old, new, 1)

        # 处理chapter
        html = re.sub(r'\\chapter\{([^}]+)\}', r'<h1>\1</h1>', html)

        # 处理不带星号的subsubsection命令
        html = re.sub(r'\\subsubsection\*\{([^}]+)\}', r'<h4>\1</h4>', html)
        html = re.sub(r'\\subsection\*\{([^}]+)\}', r'<h3>\1</h3>', html)
        html = re.sub(r'\\section\*\{([^}]+)\}', r'<h2>\1</h2>', html)

        html = re.sub(r'\\paragraph\{([^}]+)\}', r'<h5>\1</h5>', html)

        # 处理center环境
        html = re.sub(r'\\begin\{center\}(.*?)\\end\{center\}',
                     r'<div style="text-align:center">\1</div>',
                     html, flags=re.DOTALL)

        # 处理摘要
        html = re.sub(r'\\begin\{abstract\}(.*?)\\end\{abstract\}',
                     r'<div class="abstract"><h3>摘要</h3>\1</div>',
                     html, flags=re.DOTALL)

        # 处理列表
        html = re.sub(r'\\begin\{itemize\}', r'<ul>', html)
        html = re.sub(r'\\end\{itemize\}', r'</ul>', html)
        html = re.sub(r'\\begin\{enumerate\}', r'<ol>', html)
        html = re.sub(r'\\end\{enumerate\}', r'</ol>', html)

        # 处理description环境
        html = re.sub(r'\\begin\{description\}', r'<dl>', html)
        html = re.sub(r'\\end\{description\}', r'</dl>', html)
        # 处理description中的item
        html = re.sub(r'\\item\[([^\]]+)\]\s*', r'<dt>\1</dt><dd>', html)
        # 处理普通item
        html = re.sub(r'\\item\s+', r'<li>', html)

        # 处理强调
        html = re.sub(r'\\textbf\{([^}]+)\}', r'<strong>\1</strong>', html)
        html = re.sub(r'\\textit\{([^}]+)\}', r'<em>\1</em>', html)
        html = re.sub(r'\\emph\{([^}]+)\}', r'<em>\1</em>', html)
        html = re.sub(r'\\texttt\{([^}]+)\}', r'<code>\1</code>', html)

        # 处理引用
        html = re.sub(r'\\cite\{([^}]+)\}', r'[\1]', html)
        html = re.sub(r'\\ref\{([^}]+)\}', r'(\1)', html)
        html = re.sub(r'\\label\{([^}]+)\}', r'<span id="\1"></span>', html)

        # 处理figure环境
        def process_figure(match):
            content = match.group(1)
            caption_match = re.search(r'\\caption\{([^}]+)\}', content)
            label_match = re.search(r'\\label\{([^}]+)\}', content)

            figure_html = '<div class="figure">'
            # 提取图片（如果有）
            graphics_match = re.search(r'\\includegraphics(?:\[.*?\])?\{([^}]+)\}', content)
            if graphics_match:
                img_path = graphics_match.group(1)
                if self._current_project_dir:
                    # 尝试读取实际图片文件
                    img_full_path = os.path.join(self._current_project_dir, img_path)
                    if os.path.exists(img_full_path):
                        import base64
                        with open(img_full_path, 'rb') as f:
                            img_data = base64.b64encode(f.read()).decode('utf-8')
                        ext = os.path.splitext(img_path)[1].lower()
                        if ext in ['.png', '.jpg', '.jpeg', '.gif']:
                            mime_type = f'image/{ext[1:]}'.replace('jpg', 'jpeg')
                            figure_html += f'<img src="data:{mime_type};base64,{img_data}" alt="{img_path}"/>'
                    else:
                        figure_html += f'<div>[图片: {img_path}]</div>'
                else:
                    figure_html += f'<div>[图片: {img_path}]</div>'

            # 添加caption
            if caption_match:
                caption_text = caption_match.group(1)
                figure_html += f'<div class="caption">{caption_text}</div>'

            # 添加label锚点
            if label_match:
                label = label_match.group(1)
                figure_html = f'<div class="figure" id="{label}">' + figure_html[19:]

            figure_html += '</div>'
            return figure_html

        html = re.sub(r'\\begin\{figure\}(?:\[.*?\])?(.*?)\\end\{figure\}',
                      process_figure,
                      html, flags=re.DOTALL)

        # 处理图片（非figure环境中的）
        if self._current_project_dir:
            def replace_graphics(match):
                img_path = match.group(1)
                # 尝试查找图片文件
                for ext in ['.png', '.jpg', '.jpeg', '.pdf', '.eps']:
                    full_path = os.path.join(self._current_project_dir, img_path + ext)
                    if os.path.exists(full_path):
                        # 将图片转换为base64
                        with open(full_path, 'rb') as f:
                            img_data = base64.b64encode(f.read()).decode()
                        if ext == '.pdf' or ext == '.eps':
                            # PDF/EPS需要特殊处理，这里简单跳过
                            return f'<div class="figure">[图片: {img_path}]</div>'
                        else:
                            mime_type = f'image/{ext[1:]}'.replace('jpg', 'jpeg')
                            return f'<div class="figure"><img src="data:{mime_type};base64,{img_data}" alt="{img_path}"/></div>'
                return f'<div class="figure">[图片: {img_path}]</div>'

            html = re.sub(r'\\includegraphics(?:\[.*?\])?\{([^}]+)\}', replace_graphics, html)
        else:
            html = re.sub(r'\\includegraphics(?:\[.*?\])?\{([^}]+)\}', r'<div class="figure">[图片: \1]</div>', html)

        # 处理数学环境 - 保留LaTeX语法供MathJax处理
        # equation环境
        html = re.sub(r'\\begin\{equation\}(.*?)\\end\{equation\}',
                     r'<div class="equation">\\[\1\\]</div>',
                     html, flags=re.DOTALL)

        # align环境
        html = re.sub(r'\\begin\{align\*?\}(.*?)\\end\{align\*?\}',
                     r'<div class="equation">\\begin{align}\1\\end{align}</div>',
                     html, flags=re.DOTALL)

        # 处理表格
        def process_table(match):
            content = match.group(0)
            caption_match = re.search(r'\\caption\{([^}]+)\}', content)
            label_match = re.search(r'\\label\{([^}]+)\}', content)
            tabular_match = re.search(r'\\begin\{tabular\}\{.*?\}(.*?)\\end\{tabular\}', content, re.DOTALL)

            table_html = '<div class="table-container"'
            if label_match:
                table_html += f' id="{label_match.group(1)}"'
            table_html += '>'

            if caption_match:
                table_html += f'<div class="table-caption">{caption_match.group(1)}</div>'

            if tabular_match:
                table_html += self._convert_table(tabular_match.group(1))

            table_html += '</div>'
            return table_html

        html = re.sub(r'\\begin\{table\}(?:\[.*?\])?.*?\\end\{table\}',
                      process_table,
                      html, flags=re.DOTALL)

        # 处理代码块（lstlisting 和 minted）
        def process_code_block(match):
            """处理代码块，提取语言和内容"""
            content = match.group(0)

            # 提取语言参数
            language = 'python'  # 默认语言
            lang_match = re.search(r'language=(\w+)', content)
            if lang_match:
                language = lang_match.group(1).lower()

            # 提取代码内容
            code_match = re.search(r'\\begin\{(?:lstlisting|minted)\}.*?\n(.*?)\\end\{(?:lstlisting|minted)\}',
                                  content, re.DOTALL)
            if code_match:
                code = code_match.group(1).strip()
                # 转义 HTML 特殊字符
                code = code.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
                return f'<pre><code class="language-{language}">{code}</code></pre>'

            return content

        # 处理 lstlisting 环境
        html = re.sub(r'\\begin\{lstlisting\}(?:\[.*?\])?(.*?)\\end\{lstlisting\}',
                     process_code_block,
                     html, flags=re.DOTALL)

        # 处理 minted 环境
        html = re.sub(r'\\begin\{minted\}(?:\[.*?\])?\{.*?\}(.*?)\\end\{minted\}',
                     process_code_block,
                     html, flags=re.DOTALL)

        # 处理内联代码（verbatim）
        html = re.sub(r'\\verb\|([^|]+)\|', r'<code>\1</code>', html)
        html = re.sub(r'\\verb\"([^"]+)\"', r'<code>\1</code>', html)

        # 处理定理环境
        html = re.sub(r'\\begin\{theorem\}(.*?)\\end\{theorem\}',
                     r'<div class="theorem"><strong>定理:</strong>\1</div>',
                     html, flags=re.DOTALL)
        html = re.sub(r'\\begin\{lemma\}(.*?)\\end\{lemma\}',
                     r'<div class="lemma"><strong>引理:</strong>\1</div>',
                     html, flags=re.DOTALL)
        html = re.sub(r'\\begin\{proof\}(.*?)\\end\{proof\}',
                     r'<div class="proof"><strong>证明:</strong>\1</div>',
                     html, flags=re.DOTALL)

        # 处理段落
        html = re.sub(r'\n\n+', '</p><p>', html)
        html = f'<p>{html}</p>'

        # 清理多余的标签
        html = re.sub(r'<p>\s*</p>', '', html)
        html = re.sub(r'<p>\s*<h', '<h', html)
        html = re.sub(r'</h(\d)>\s*</p>', r'</h\1>', html)

        return html

    def _convert_table(self, table_content: str) -> str:
        """转换LaTeX表格为HTML"""
        html = '<table class="table" border="1"><tbody>'

        # 按行分割
        rows = table_content.strip().split('\\\\')
        for row in rows:
            if row.strip():
                html += '<tr>'
                # 按列分割
                cells = row.split('&')
                for cell in cells:
                    cell = cell.strip()
                    # 移除\hline等命令
                    cell = re.sub(r'\\hline', '', cell)
                    cell = re.sub(r'\\cline\{.*?\}', '', cell)
                    html += f'<td>{cell}</td>'
                html += '</tr>'

        html += '</tbody></table>'
        return html

    def render_with_docker(self, tex_content: str, output_dir: str, file_id: str) -> Optional[str]:
        """
        使用Docker容器进行LaTeX编译

        Args:
            tex_content: LaTeX源码
            output_dir: 输出目录
            file_id: 文件ID

        Returns:
            PDF文件路径或None
        """
        if not self.renderers.get('docker'):
            logger.warning("Docker not available for LaTeX compilation")
            return None

        import subprocess

        with tempfile.TemporaryDirectory() as temp_dir:
            try:
                # 写入tex文件
                tex_path = os.path.join(temp_dir, 'document.tex')
                with open(tex_path, 'w', encoding='utf-8') as f:
                    f.write(tex_content)

                # 使用Docker运行LaTeX编译
                # 使用texlive镜像
                cmd = [
                    'docker', 'run', '--rm',
                    '-v', f'{temp_dir}:/data',
                    'blang/latex:ubuntu',
                    'xelatex', '-interaction=nonstopmode', '/data/document.tex'
                ]

                logger.info("Running Docker LaTeX compilation...")
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)

                if result.returncode != 0:
                    logger.error(f"Docker LaTeX compilation failed: {result.stderr[:500]}")

                # 检查PDF是否生成
                pdf_path = os.path.join(temp_dir, 'document.pdf')
                if os.path.exists(pdf_path):
                    output_path = os.path.join(output_dir, f"{file_id}.pdf")
                    import shutil
                    shutil.copy2(pdf_path, output_path)
                    logger.info(f"Docker compilation successful: {output_path}")
                    return output_path

            except subprocess.TimeoutExpired:
                logger.error("Docker LaTeX compilation timed out")
            except Exception as e:
                logger.error(f"Docker compilation error: {e}")

        return None

    def extract_sections(self, tex_content: str) -> List[Dict[str, Any]]:
        """提取LaTeX文档的章节结构"""
        sections = []
        lines = tex_content.split('\n')

        section_patterns = [
            (r'\\chapter\{([^}]+)\}', 'chapter'),
            (r'\\section\{([^}]+)\}', 'section'),
            (r'\\subsection\{([^}]+)\}', 'subsection'),
            (r'\\subsubsection\{([^}]+)\}', 'subsubsection'),
            (r'\\paragraph\{([^}]+)\}', 'paragraph'),
        ]

        for i, line in enumerate(lines):
            for pattern, level in section_patterns:
                match = re.search(pattern, line)
                if match:
                    sections.append({
                        'line': i + 1,
                        'level': level,
                        'title': match.group(1),
                        'content_start': i + 1
                    })
                    break

        # 计算内容范围
        for i in range(len(sections) - 1):
            sections[i]['content_end'] = sections[i + 1]['line'] - 1
        if sections:
            sections[-1]['content_end'] = len(lines)

        return sections