"""
LaTeX论文解析模块
"""
import re
import os
import subprocess
from typing import Dict, Any, List, Optional
import logging

logger = logging.getLogger(__name__)


class LatexParser:
    """LaTeX文档解析器"""

    def __init__(self):
        self.sections = {}
        self.metadata = {}

    def parse_latex(self, latex_content: str) -> Dict[str, Any]:
        """
        解析LaTeX文档

        Returns:
            包含标题、摘要、章节等信息的字典
        """
        result = {
            'title': self._extract_title(latex_content),
            'authors': self._extract_authors(latex_content),
            'abstract': self._extract_abstract(latex_content),
            'sections': self._extract_sections(latex_content),
            'references': self._extract_references(latex_content),
            'figures': self._count_figures(latex_content),
            'tables': self._count_tables(latex_content),
            'equations': self._count_equations(latex_content),
            'word_count': self._estimate_word_count(latex_content),
            'raw_content': latex_content
        }

        return result

    def _extract_title(self, content: str) -> str:
        """提取论文标题"""
        # 尝试匹配 \title{...}
        match = re.search(r'\\title\{([^}]+)\}', content, re.DOTALL)
        if match:
            title = match.group(1).strip()
            # 清理LaTeX命令
            title = re.sub(r'\\[a-zA-Z]+\{([^}]*)\}', r'\1', title)
            title = re.sub(r'\\[a-zA-Z]+', '', title)
            return title.strip()
        return "未找到标题"

    def _extract_authors(self, content: str) -> List[str]:
        """提取作者列表"""
        authors = []
        # 匹配 \author{...}
        match = re.search(r'\\author\{([^}]+)\}', content, re.DOTALL)
        if match:
            author_text = match.group(1)
            # 清理LaTeX命令
            author_text = re.sub(r'\\[a-zA-Z]+\{([^}]*)\}', r'\1', author_text)
            author_text = re.sub(r'\\[a-zA-Z]+', '', author_text)
            # 分割作者（通过and, comma等）
            author_text = re.sub(r'\s+and\s+', ',', author_text)
            authors = [a.strip() for a in author_text.split(',') if a.strip()]

        return authors

    def _extract_abstract(self, content: str) -> str:
        """提取摘要"""
        # 匹配 \begin{abstract}...\end{abstract}
        match = re.search(
            r'\\begin\{abstract\}(.*?)\\end\{abstract\}',
            content,
            re.DOTALL | re.IGNORECASE
        )
        if match:
            abstract = match.group(1).strip()
            # 清理LaTeX命令
            abstract = self._clean_latex_text(abstract)
            return abstract
        return ""

    def _extract_sections(self, content: str) -> List[Dict[str, Any]]:
        """提取章节结构"""
        sections = []

        # 匹配各级标题
        patterns = [
            (r'\\section\{([^}]+)\}', 1, 'section'),
            (r'\\subsection\{([^}]+)\}', 2, 'subsection'),
            (r'\\subsubsection\{([^}]+)\}', 3, 'subsubsection'),
        ]

        for pattern, level, section_type in patterns:
            for match in re.finditer(pattern, content):
                title = self._clean_latex_text(match.group(1))
                sections.append({
                    'title': title,
                    'level': level,
                    'type': section_type,
                    'position': match.start()
                })

        # 按位置排序
        sections.sort(key=lambda x: x['position'])

        # 提取每个章节的内容
        for i, section in enumerate(sections):
            start = section['position']
            end = sections[i + 1]['position'] if i + 1 < len(sections) else len(content)
            section_content = content[start:end]
            section['content'] = self._clean_latex_text(section_content[:500])  # 限制长度
            section['word_count'] = len(section_content.split())

        return sections

    def _extract_references(self, content: str) -> int:
        """统计参考文献数量"""
        # 匹配 \bibitem 或 \cite
        bibitem_count = len(re.findall(r'\\bibitem', content))
        if bibitem_count > 0:
            return bibitem_count

        # 或者统计引用数量
        cite_matches = set(re.findall(r'\\cite\{([^}]+)\}', content))
        return len(cite_matches)

    def _count_figures(self, content: str) -> int:
        """统计图片数量"""
        return len(re.findall(r'\\begin\{figure\}', content, re.IGNORECASE))

    def _count_tables(self, content: str) -> int:
        """统计表格数量"""
        return len(re.findall(r'\\begin\{table\}', content, re.IGNORECASE))

    def _count_equations(self, content: str) -> int:
        """统计公式数量"""
        # 统计各种公式环境
        equation_count = 0
        equation_count += len(re.findall(r'\\begin\{equation\}', content, re.IGNORECASE))
        equation_count += len(re.findall(r'\\begin\{align\}', content, re.IGNORECASE))
        equation_count += len(re.findall(r'\$\$', content)) // 2  # 行间公式
        equation_count += len(re.findall(r'\\\[', content))  # 另一种行间公式
        return equation_count

    def _estimate_word_count(self, content: str) -> int:
        """估算单词数（去除LaTeX命令后）"""
        # 移除注释
        content = re.sub(r'%.*?\n', '\n', content)
        # 移除LaTeX命令
        content = re.sub(r'\\[a-zA-Z]+(\[[^\]]*\])?\{[^}]*\}', ' ', content)
        content = re.sub(r'\\[a-zA-Z]+', ' ', content)
        # 移除特殊字符
        content = re.sub(r'[{}$\\]', ' ', content)
        # 统计单词
        words = content.split()
        return len(words)

    def _clean_latex_text(self, text: str) -> str:
        """清理LaTeX命令，获取纯文本"""
        # 移除注释
        text = re.sub(r'%.*?\n', '\n', text)
        # 移除常见LaTeX命令但保留内容
        text = re.sub(r'\\textbf\{([^}]*)\}', r'\1', text)
        text = re.sub(r'\\textit\{([^}]*)\}', r'\1', text)
        text = re.sub(r'\\emph\{([^}]*)\}', r'\1', text)
        text = re.sub(r'\\cite\{[^}]*\}', '[citation]', text)
        text = re.sub(r'\\ref\{[^}]*\}', '[ref]', text)
        # 移除其他LaTeX命令
        text = re.sub(r'\\[a-zA-Z]+(\[[^\]]*\])?\{([^}]*)\}', r'\2', text)
        text = re.sub(r'\\[a-zA-Z]+', '', text)
        # 移除特殊字符
        text = re.sub(r'[{}$]', '', text)
        # 清理多余空白
        text = re.sub(r'\s+', ' ', text)
        return text.strip()

    def render_latex_to_pdf(self, latex_content: str, output_dir: str, filename: str) -> Optional[str]:
        """
        将LaTeX渲染为PDF

        Args:
            latex_content: LaTeX源码
            output_dir: 输出目录
            filename: 文件名（不含扩展名）

        Returns:
            PDF文件路径，失败返回None
        """
        try:
            os.makedirs(output_dir, exist_ok=True)

            # 保存.tex文件
            tex_path = os.path.join(output_dir, f"{filename}.tex")
            with open(tex_path, 'w', encoding='utf-8') as f:
                f.write(latex_content)

            # 编译LaTeX
            # 使用pdflatex编译（需要系统安装LaTeX）
            result = subprocess.run(
                ['pdflatex', '-interaction=nonstopmode', '-output-directory', output_dir, tex_path],
                capture_output=True,
                text=True,
                timeout=30
            )

            pdf_path = os.path.join(output_dir, f"{filename}.pdf")
            if os.path.exists(pdf_path):
                logger.info(f"PDF生成成功: {pdf_path}")
                return pdf_path
            else:
                logger.error(f"PDF生成失败: {result.stderr}")
                return None

        except subprocess.TimeoutExpired:
            logger.error("LaTeX编译超时")
            return None
        except FileNotFoundError:
            logger.warning("系统未安装pdflatex，跳过PDF生成")
            return None
        except Exception as e:
            logger.error(f"LaTeX渲染错误: {e}")
            return None

    def extract_key_contributions(self, parsed_paper: Dict[str, Any]) -> List[str]:
        """提取论文的关键贡献点"""
        contributions = []

        # 从摘要中提取
        abstract = parsed_paper.get('abstract', '')
        if abstract:
            # 查找贡献相关的句子
            sentences = re.split(r'[.!?]', abstract)
            for sentence in sentences:
                if any(keyword in sentence.lower() for keyword in
                       ['contribute', 'propose', 'present', 'introduce', 'novel', 'first']):
                    contributions.append(sentence.strip())

        # 从章节中查找Introduction或Contribution章节
        sections = parsed_paper.get('sections', [])
        for section in sections:
            if 'contribution' in section['title'].lower() or 'introduction' in section['title'].lower():
                content = section.get('content', '')
                # 提取要点
                points = re.findall(r'(?:^|\n)\s*[-•*]\s*(.+)', content)
                contributions.extend(points)

        return contributions[:5]  # 限制数量