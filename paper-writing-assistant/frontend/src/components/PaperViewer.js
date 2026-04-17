import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react';
import axios from 'axios';
import Editor from '@monaco-editor/react';
import PDFViewer from './PDFViewer';
import AIAssistant, { AIAssistantFAB } from './AIAssistant';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import 'katex/dist/katex.min.css';
import './PaperViewer.css';

const API_BASE_URL = process.env.REACT_APP_API_BASE_URL || 'http://localhost:8627';

function PaperViewer({ fileId, analysisData }) {
  const [latexSource, setLatexSource] = useState('');
  const [hasPDF, setHasPDF] = useState(false);
  const [pdfUrl, setPdfUrl] = useState('');
  const [hasHTMLPreview, setHasHTMLPreview] = useState(false);
  const [htmlPreviewUrl, setHtmlPreviewUrl] = useState('');
  const [previewType, setPreviewType] = useState('pdf');
  const [selectedIssue, setSelectedIssue] = useState(null);
  const [glmSuggestion, setGlmSuggestion] = useState('');
  const [loadingGLM, setLoadingGLM] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [syncEnabled, setSyncEnabled] = useState(true);
  const [pdfHighlight, setPdfHighlight] = useState(null);

  // 检测是否为纯PDF上传（无LaTeX源码）
  const isPurePDF = analysisData?.parsed_data?.file_type === 'pdf';

  // AI Assistant state
  const [aiAssistantOpen, setAiAssistantOpen] = useState(false);
  const [selectedPdfText, setSelectedPdfText] = useState('');
  const [selectedPdfRange, setSelectedPdfRange] = useState(null);
  const [srcFilePath, setSrcFilePath] = useState('');

  const editorRef = useRef(null);
  const monacoRef = useRef(null);
  const syncTimeoutRef = useRef(null);
  const resizeObserverRef = useRef(null);
  const editorContainerRef = useRef(null);

  const loadPaperSource = useCallback(async () => {
    try {
      const response = await axios.get(`${API_BASE_URL}/paper/${fileId}/source`);
      setLatexSource(response.data.source);
    } catch (err) {
      console.error('Failed to load LaTeX source:', err);
    }
  }, [fileId]);

  const checkPreview = useCallback(async () => {
    try {
      console.log('Checking for available preview...');
      const previewResponse = await axios.get(
        `${API_BASE_URL}/paper/${fileId}/preview?format=pdf`,
        {
          responseType: 'blob',
          validateStatus: (status) => status < 500
        }
      );

      const contentType = previewResponse.headers['content-type'];

      if (contentType?.includes('application/pdf')) {
        console.log('PDF preview available');
        setHasPDF(true);
        setPdfUrl(`${API_BASE_URL}/paper/${fileId}/preview?format=pdf`);
        setPreviewType('pdf');
        return;
      } else if (contentType?.includes('application/json')) {
        const text = await previewResponse.data.text();
        const jsonData = JSON.parse(text);

        if (jsonData.type === 'html' && jsonData.url) {
          console.log('Using HTML preview');
          setHasHTMLPreview(true);
          setHtmlPreviewUrl(`${API_BASE_URL}${jsonData.url}`);
          setPreviewType('html');
          return;
        }
      }
    } catch (err) {
      console.log('Preview request failed:', err.message);
    }

    try {
      const pdfResponse = await axios.head(`${API_BASE_URL}/paper/${fileId}/pdf`);
      if (pdfResponse.status === 200) {
        setHasPDF(true);
        setPdfUrl(`${API_BASE_URL}/paper/${fileId}/preview?format=pdf`);
        setPreviewType('pdf');
        return;
      }
    } catch (err) {
      console.log('No existing PDF found');
    }

    try {
      const htmlResponse = await axios.get(`${API_BASE_URL}/paper/${fileId}/preview?format=html`);
      if (htmlResponse.data && htmlResponse.data.url) {
        setHasHTMLPreview(true);
        setHtmlPreviewUrl(`${API_BASE_URL}${htmlResponse.data.url}`);
        setPreviewType('html');
      }
    } catch (err) {
      console.error('Failed to get HTML preview:', err);
    }
  }, [fileId]);

  useEffect(() => {
    if (fileId) {
      setIsLoading(true);

      // Set source file path based on fileId
      // Try common patterns: uploads/{fileId}/main.tex or uploads/{fileId}.tex
      const possiblePaths = [
        `uploads/${fileId}/main.tex`,
        `uploads/${fileId}.tex`
      ];
      // Use the first one as default, backend will try to find the correct one
      setSrcFilePath(possiblePaths[0]);

      // 如果是纯PDF上传，直接设置PDF URL，不加载源码
      if (isPurePDF) {
        console.log('[PaperViewer] Pure PDF mode detected, skipping source load');
        setHasPDF(true);
        setPdfUrl(`${API_BASE_URL}/paper/${fileId}/pdf`);
        setPreviewType('pdf');
        setIsLoading(false);
      } else {
        // LaTeX项目模式：加载源码和预览
        Promise.all([
          loadPaperSource(),
          checkPreview()
        ]).finally(() => {
          setIsLoading(false);
        });
      }
    }
  }, [fileId, isPurePDF, loadPaperSource, checkPreview]);

  // Monaco Editor 挂载
  const handleEditorDidMount = (editor, monaco) => {
    editorRef.current = editor;
    monacoRef.current = monaco;

    // 注册 LaTeX 语言高亮
    monaco.languages.register({ id: 'latex' });

    // 定义 LaTeX token 规则
    monaco.languages.setMonarchTokensProvider('latex', {
      tokenizer: {
        root: [
          // 命令（以 \ 开头）
          [/\\[a-zA-Z@]+/, 'keyword'],
          // 注释
          [/%.*$/, 'comment'],
          // 数学环境 $...$
          [/\$\$/, { token: 'string', next: '@displayMath' }],
          [/\$/, { token: 'string', next: '@inlineMath' }],
          // 大括号内容
          [/\{/, { token: 'delimiter.bracket', next: '@bracketCounting' }],
          [/\}/, 'delimiter.bracket'],
          // 方括号
          [/\[/, 'delimiter.square'],
          [/\]/, 'delimiter.square'],
          // 特殊字符
          [/[&_^~]/, 'keyword.operator'],
          // 数字
          [/\d+/, 'number'],
        ],
        inlineMath: [
          [/[^$]+/, 'string.math'],
          [/\$/, { token: 'string', next: '@pop' }],
        ],
        displayMath: [
          [/[^$]+/, 'string.math'],
          [/\$\$/, { token: 'string', next: '@pop' }],
        ],
        bracketCounting: [
          [/\{/, { token: 'delimiter.bracket', next: '@bracketCounting' }],
          [/\}/, { token: 'delimiter.bracket', next: '@pop' }],
          [/\\[a-zA-Z@]+/, 'keyword'],
          [/./, 'variable'],
        ],
      },
    });

    // 定义 LaTeX 深色主题
    monaco.editor.defineTheme('latex-dark', {
      base: 'vs-dark',
      inherit: true,
      rules: [
        { token: 'keyword', foreground: '569CD6', fontStyle: 'bold' },  // 命令 - 蓝色
        { token: 'comment', foreground: '6A9955', fontStyle: 'italic' }, // 注释 - 绿色
        { token: 'string', foreground: 'CE9178' },                       // 数学边界 - 橙色
        { token: 'string.math', foreground: 'DCDCAA' },                  // 数学内容 - 黄色
        { token: 'delimiter.bracket', foreground: 'FFD700' },            // 大括号 - 金色
        { token: 'delimiter.square', foreground: 'DA70D6' },             // 方括号 - 紫色
        { token: 'keyword.operator', foreground: 'D4D4D4' },             // 特殊字符
        { token: 'number', foreground: 'B5CEA8' },                       // 数字 - 浅绿
        { token: 'variable', foreground: '9CDCFE' },                     // 变量 - 浅蓝
      ],
      colors: {},
    });

    // 定义 LaTeX 浅色主题
    monaco.editor.defineTheme('latex-light', {
      base: 'vs',
      inherit: true,
      rules: [
        { token: 'keyword', foreground: '0000FF', fontStyle: 'bold' },  // 命令 - 蓝色
        { token: 'comment', foreground: '008000', fontStyle: 'italic' }, // 注释 - 绿色
        { token: 'string', foreground: 'A31515' },                       // 数学边界 - 红色
        { token: 'string.math', foreground: '795E26' },                  // 数学内容 - 棕色
        { token: 'delimiter.bracket', foreground: 'AF00DB' },            // 大括号 - 紫色
        { token: 'delimiter.square', foreground: 'FF00FF' },             // 方括号 - 品红
        { token: 'keyword.operator', foreground: '000000' },             // 特殊字符 - 黑色
        { token: 'number', foreground: '098658' },                       // 数字 - 深绿
        { token: 'variable', foreground: '001080' },                     // 变量 - 深蓝
      ],
      colors: {},
    });

    // 动态应用主题的函数
    const applyMonacoTheme = () => {
      const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
      monaco.editor.setTheme(isDark ? 'latex-dark' : 'latex-light');
      console.log(`[Monaco] Theme switched to: ${isDark ? 'latex-dark' : 'latex-light'}`);
    };

    // 初始化时应用主题
    applyMonacoTheme();

    // 监听主题变化
    const themeObserver = new MutationObserver(() => {
      applyMonacoTheme();
    });
    themeObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['data-theme']
    });

    // 手动处理编辑器 resize，避免 ResizeObserver 循环
    // 使用 requestAnimationFrame 延迟布局更新
    if (editorContainerRef.current) {
      resizeObserverRef.current = new ResizeObserver((entries) => {
        // 只读取尺寸，不立即触发布局更新
        const entry = entries[0];
        if (entry && entry.target.offsetParent !== null) {
          // 延迟到下一帧再调用 layout
          requestAnimationFrame(() => {
            if (editorRef.current) {
              editorRef.current.layout();
            }
          });
        }
      });
      resizeObserverRef.current.observe(editorContainerRef.current);
    }
  };

  // 清理 ResizeObserver 和 Theme Observer
  useEffect(() => {
    return () => {
      if (resizeObserverRef.current) {
        resizeObserverRef.current.disconnect();
      }
    };
  }, []);

  // 监控 pdfHighlight 状态变化（用于调试）
  useEffect(() => {
    console.log('[SyncTeX] pdfHighlight state changed:', pdfHighlight);
  }, [pdfHighlight]);

  const viewerScores = useMemo(() => {
    if (!analysisData) return {};
    const primaryScores = analysisData.scores;
    if (primaryScores && Object.keys(primaryScores).length > 0) {
      return primaryScores;
    }

    const detailed = analysisData.detailed_analysis || {};
    const candidateMaps = [
      detailed.dimension_scores,
      detailed.scores,
      Array.isArray(detailed.dimension_details)
        ? detailed.dimension_details.reduce((acc, item) => {
            if (item?.key && typeof item.value === 'number') {
              acc[item.key] = item.value;
            }
            return acc;
          }, {})
        : null
    ];

    for (const candidate of candidateMaps) {
      if (candidate && Object.keys(candidate).length > 0) {
        return candidate;
      }
    }

    return {};
  }, [analysisData]);

  // 源码→PDF 正向跳转（防抖）
  const syncSourceToPDF = useCallback((lineNumber) => {
    if (!syncEnabled || !hasPDF) return;

    console.log(`[SyncTeX] Forward sync triggered: line ${lineNumber}`);

    // 清除之前的定时器
    if (syncTimeoutRef.current) {
      clearTimeout(syncTimeoutRef.current);
    }

    // 设置新的定时器
    syncTimeoutRef.current = setTimeout(async () => {
      try {
        console.log(`[SyncTeX] Calling API: /sync/source-to-preview/${fileId}?line=${lineNumber}`);
        const response = await axios.post(
          `${API_BASE_URL}/sync/source-to-preview/${fileId}`,
          null,
          {
            params: {
              line: lineNumber,
              column: 0,
              tex_file: 'main.tex' // 可以根据实际主文件调整
            }
          }
        );

        if (response.data) {
          console.log('[SyncTeX] Forward response:', response.data);
          console.log('[SyncTeX] Setting PDF highlight:', response.data);
          setPdfHighlight(response.data);
        } else {
          console.warn('[SyncTeX] API returned empty data');
        }
      } catch (err) {
        console.error('[SyncTeX] Forward search failed:', err);
        if (err.response) {
          console.error('[SyncTeX] Error response:', err.response.status, err.response.data);
        }
      }
    }, 200);
  }, [fileId, hasPDF, syncEnabled]);

  // 监听编辑器光标变化
  const handleCursorChange = useCallback((e) => {
    if (!editorRef.current) return;
    const position = editorRef.current.getPosition();
    if (position) {
      syncSourceToPDF(position.lineNumber);
    }
  }, [syncSourceToPDF]);

  // PDF→源码 反向跳转
  const handlePDFClick = useCallback(async ({ page, x, y }) => {
    if (!syncEnabled) return;

    console.log(`[SyncTeX] Reverse sync triggered: page=${page}, x=${x}, y=${y}`);

    try {
      console.log(`[SyncTeX] Calling API: /sync/preview-to-source/${fileId}?page=${page}&x=${x}&y=${y}`);
      const response = await axios.post(
        `${API_BASE_URL}/sync/preview-to-source/${fileId}`,
        null,
        {
          params: { page, x, y }
        }
      );

      if (response.data && editorRef.current) {
        const { line } = response.data;
        console.log('[SyncTeX] Reverse response:', response.data);
        console.log(`[SyncTeX] Jumping to line ${line} and adding highlight`);

        // 跳转到对应行并高亮
        editorRef.current.revealLineInCenter(line);
        editorRef.current.setPosition({ lineNumber: line, column: 1 });
        editorRef.current.focus();

        // 高亮该行
        const decorations = editorRef.current.deltaDecorations([], [
          {
            range: new monacoRef.current.Range(line, 1, line, 1),
            options: {
              isWholeLine: true,
              className: 'lineHighlight',
              linesDecorationsClassName: 'lineHighlightDecoration'
            }
          }
        ]);

        console.log('[SyncTeX] Editor decorations applied:', decorations);

        // 1.5秒后移除高亮
        setTimeout(() => {
          if (editorRef.current) {
            editorRef.current.deltaDecorations(decorations, []);
            console.log('[SyncTeX] Editor highlight removed');
          }
        }, 1500);
      }
    } catch (err) {
      console.error('[SyncTeX] Reverse search failed:', err);
    }
  }, [fileId, syncEnabled]);

  // AI Assistant handlers
  const handlePDFTextSelection = useCallback(async ({ page, x, y, text }) => {
    if (!text || text.trim().length === 0) return;

    console.log('[AI Assistant] PDF text selected:', { page, x, y, text });
    setSelectedPdfText(text);

    // 如果是纯PDF模式，直接使用选中的文本，不需要映射到源码
    if (isPurePDF) {
      console.log('[AI Assistant] Pure PDF mode: using selected text directly');
      setSelectedPdfRange(null); // 纯PDF没有源码范围
      setSrcFilePath(''); // 纯PDF没有源文件
      // 自动打开AI助手
      setAiAssistantOpen(true);
      return;
    }

    // LaTeX项目模式：使用syncmap API获取精确的行映射
    try {
      const response = await axios.post(
        `${API_BASE_URL}/map/pdf-to-source`,
        {
          pdf_path: `${API_BASE_URL}/paper/${fileId}/preview?format=pdf`,
          page,
          x,
          y,
          pdf_snippet: text,
          window: 80
        }
      );

      if (response.data && response.data.file) {
        console.log('[AI Assistant] Mapped to source:', response.data);
        setSelectedPdfRange({
          start_line: response.data.start_line,
          end_line: response.data.end_line
        });
        setSrcFilePath(response.data.file);

        // Auto-open AI assistant drawer
        setAiAssistantOpen(true);
      }
    } catch (err) {
      console.error('[AI Assistant] Failed to map PDF to source:', err);
      // Fallback: use reverse sync
      handlePDFClick({ page, x, y });
    }
  }, [fileId, isPurePDF, handlePDFClick]);

  const handleApplyPatches = useCallback(async () => {
    console.log('[AI Assistant] Patches applied, refreshing preview...');

    // Reload PDF preview
    await checkPreview();

    // Reload source
    await loadPaperSource();
  }, [checkPreview, loadPaperSource]);

  const generateGLMSuggestion = async (weaknessType) => {
    setLoadingGLM(true);
    setSelectedIssue(weaknessType);

    try {
      const response = await axios.post(
        `${API_BASE_URL}/glm/suggestions/${fileId}?weakness_type=${weaknessType}`
      );
      setGlmSuggestion(response.data.suggestion);
    } catch (err) {
      setGlmSuggestion('生成建议失败: ' + err.message);
    } finally {
      setLoadingGLM(false);
    }
  };

  const getWeaknessButtons = () => {
    if (!analysisData || !analysisData.weaknesses) return null;

    // 检测评分系统类型并使用对应的维度
    const isNewScoringSystem = viewerScores?.architecture_primitive !== undefined ||
                                viewerScores?.alignment_posttrain !== undefined;

    // 新的6维度评分体系
    const newWeaknessTypes = {
      '架构基础': 'architecture_primitive',
      '对齐训练': 'alignment_posttrain',
      '推理方法': 'reasoning_method',
      '工程实用': 'engineering_practicality',
      '可重现性': 'evidence_repro',
      '责任公平': 'responsibility_fairness',
    };

    // 旧的5维度评分体系（向后兼容）
    const oldWeaknessTypes = {
      '新颖度': 'novelty',
      '严谨度': 'rigor',
      '清晰度': 'clarity',
      '完整性': 'completeness',
      '影响力': 'impact',
    };

    const weaknessTypes = isNewScoringSystem ? newWeaknessTypes : oldWeaknessTypes;

    return (
      <div className="weakness-actions">
        <h4>🤖 AI智能建议（基于GLM-4）</h4>
        <p className="hint">点击下方按钮，获取针对性的修改建议：</p>
        <div className="weakness-buttons">
          {Object.entries(weaknessTypes).map(([label, type]) => (
            <button
              key={type}
              className={`weakness-btn ${selectedIssue === type ? 'active' : ''}`}
              onClick={() => generateGLMSuggestion(type)}
              disabled={loadingGLM}
            >
              {label}
            </button>
          ))}
        </div>

        {loadingGLM && (
          <div className="loading-glm">
            <div className="spinner-small"></div>
            <span>AI正在分析并生成建议...</span>
          </div>
        )}

        {glmSuggestion && !loadingGLM && (
          <div className="glm-suggestion-box">
            <h5>💡 AI建议 - {selectedIssue}</h5>
            <div className="suggestion-content">
              <ReactMarkdown
                remarkPlugins={[remarkGfm, remarkMath]}
                rehypePlugins={[rehypeKatex]}
              >
                {glmSuggestion}
              </ReactMarkdown>
            </div>
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="paper-viewer">
      <div className="viewer-header">
        <h2>📄 论文查看器</h2>
        <div className="view-controls">
          {/* 仅在非纯PDF模式显示同步开关 */}
          {!isPurePDF && (
            <label className="sync-toggle">
              <input
                type="checkbox"
                checked={syncEnabled}
                onChange={(e) => setSyncEnabled(e.target.checked)}
              />
              <span>源码-PDF 同步</span>
            </label>
          )}
          {hasPDF && (
            <a
              href={`${API_BASE_URL}/paper/${fileId}/pdf`}
              target="_blank"
              rel="noopener noreferrer"
              className="btn-view-pdf"
            >
              📖 在新窗口打开PDF
            </a>
          )}
        </div>
      </div>

      {isLoading ? (
        <div className="loading-container">
          <div className="spinner"></div>
          <p>加载中...</p>
        </div>
      ) : (
        <div className="viewer-layout">
          {/* PDF 预览区域 */}
          {hasPDF && previewType === 'pdf' && (
            <div className={`pdf-panel ${isPurePDF ? 'full-width' : ''}`}>
              <h3>PDF预览</h3>
              <div>
                <PDFViewer
                  pdfUrl={pdfUrl}
                  onPageClick={handlePDFClick}
                  onTextSelection={handlePDFTextSelection}
                  highlightPosition={pdfHighlight}
                />
              </div>
            </div>
          )}

          {/* HTML 预览（回退方案） */}
          {hasHTMLPreview && previewType === 'html' && (
            <div className="pdf-panel">
              <h3>HTML预览</h3>
              <div>
                <iframe
                  src={htmlPreviewUrl}
                  title="HTML Preview"
                  width="100%"
                  height="100%"
                  style={{ background: 'white', border: 'none' }}
                />
                <div className="preview-notice">
                  ℹ️ 系统暂无LaTeX编译器，使用HTML预览（支持数学公式渲染）
                </div>
              </div>
            </div>
          )}

          {/* LaTeX 编辑器区域 - 仅在非纯PDF模式显示 */}
          {!isPurePDF && (
            <div className={`latex-panel ${(hasPDF || hasHTMLPreview) ? '' : 'full-width'}`}>
              <h3>LaTeX源码</h3>
              <div ref={editorContainerRef}>
                <Editor
                  height="100%"
                  defaultLanguage="latex"
                  value={latexSource}
                  onChange={(value) => setLatexSource(value || '')}
                  onMount={handleEditorDidMount}
                  options={{
                    readOnly: false,
                    minimap: { enabled: true },
                    fontSize: 14,
                    lineNumbers: 'on',
                    glyphMargin: true,
                    folding: true,
                    automaticLayout: false,
                    scrollBeyondLastLine: false,
                    wordWrap: 'on',
                    bracketPairColorization: { enabled: true },
                    matchBrackets: 'always',
                  }}
                  onCursorSelectionChange={handleCursorChange}
                />
              </div>
            </div>
          )}
        </div>
      )}

      {/* GLM建议区域 */}
      {getWeaknessButtons()}

      {/* AI Assistant */}
      <AIAssistantFAB onClick={() => setAiAssistantOpen(true)} />
      <AIAssistant
        isOpen={aiAssistantOpen}
        onClose={() => setAiAssistantOpen(false)}
        selectedText={selectedPdfText}
        selectedRange={selectedPdfRange}
        srcPath={srcFilePath}
        onApplyPatches={handleApplyPatches}
        isPurePDF={isPurePDF}
      />
    </div>
  );
}

export default PaperViewer;
