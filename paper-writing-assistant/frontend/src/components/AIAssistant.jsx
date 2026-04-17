import React, { useState, useEffect } from 'react';
import './AIAssistant.css';

const API_BASE_URL = process.env.REACT_APP_API_BASE_URL || 'http://localhost:8627';

const AIAssistant = ({
  isOpen,
  onClose,
  selectedText,
  selectedRange,
  srcPath,
  onApplyPatches,
  isPurePDF = false  // 新增：标识是否为纯PDF模式
}) => {
  const [mode, setMode] = useState('suggest'); // 'suggest' | 'analyze'
  const [task, setTask] = useState('improve');
  const [loading, setLoading] = useState(false);
  const [suggestions, setSuggestions] = useState(null);
  const [error, setError] = useState(null);

  // 任务类型选项
  const taskOptions = [
    { value: 'improve', label: '改进表达' },
    { value: 'fix_grammar', label: '修正语法' },
    { value: 'enhance_clarity', label: '增强清晰度' },
    { value: 'add_citations', label: '添加引用' },
    { value: 'simplify', label: '简化表达' }
  ];

  // 当选中文本变化时重置状态
  useEffect(() => {
    if (selectedText && selectedRange) {
      setSuggestions(null);
      setError(null);
    }
  }, [selectedText, selectedRange]);

  // 请求AI建议
  const handleRequestSuggestion = async () => {
    // 纯PDF模式：使用选中的文本直接请求GLM改进建议
    if (isPurePDF) {
      if (!selectedText || selectedText.trim().length === 0) {
        setError('请先选择PDF中的文本');
        return;
      }

      setLoading(true);
      setError(null);

      try {
        const response = await fetch(`${API_BASE_URL}/glm/paragraph-improvement`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json'
          },
          body: JSON.stringify({
            paragraph: selectedText,
            issue_type: task,
            context: ''
          })
        });

        if (!response.ok) {
          throw new Error(`请求失败: ${response.status}`);
        }

        const data = await response.json();

        // 格式化为统一的建议格式
        setSuggestions({
          type: 'pdf_improvement',
          original_text: selectedText,
          improved_text: data.improved_text || data.suggestion,
          explanation: data.explanation || data.reason || '根据您的要求进行了改进',
          highlights: data.highlights || []
        });

      } catch (err) {
        console.error('请求AI建议失败:', err);
        setError(`请求失败: ${err.message}`);
      } finally {
        setLoading(false);
      }
      return;
    }

    // LaTeX项目模式：使用源码路径
    if (!selectedRange || !srcPath) {
      setError('请先选择PDF中的段落');
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const response = await fetch(`${API_BASE_URL}/ai/suggest`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          src_path: srcPath,
          start_line: selectedRange.start_line,
          end_line: selectedRange.end_line,
          context_lines: 10,
          task: task
        })
      });

      if (!response.ok) {
        throw new Error(`请求失败: ${response.status}`);
      }

      const data = await response.json();

      if (data.success) {
        setSuggestions(data);
      } else {
        setError('AI建议生成失败');
      }
    } catch (err) {
      console.error('请求AI建议失败:', err);
      setError(`请求失败: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  // 应用补丁
  const handleApplyPatches = async () => {
    if (!suggestions || !suggestions.patches) {
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const response = await fetch(`${API_BASE_URL}/ai/apply`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          src_path: srcPath,
          patches: suggestions.patches,
          auto_compile: true
        })
      });

      if (!response.ok) {
        throw new Error(`应用失败: ${response.status}`);
      }

      const data = await response.json();

      if (data.success) {
        alert('修改已应用并重新编译！');
        // 通知父组件刷新PDF
        if (onApplyPatches) {
          onApplyPatches();
        }
        // 清空建议
        setSuggestions(null);
      } else {
        setError('应用补丁失败');
      }
    } catch (err) {
      console.error('应用补丁失败:', err);
      setError(`应用失败: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  // 分析整篇文档
  const handleAnalyzeDocument = async () => {
    // 纯PDF模式暂不支持全文分析
    if (isPurePDF) {
      setError('纯PDF上传暂不支持全文分析功能，请使用"段落改写"功能对选中的段落进行改进');
      return;
    }

    if (!srcPath) {
      setError('未找到源文件路径');
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const response = await fetch(`${API_BASE_URL}/ai/analyze-full?src_path=${encodeURIComponent(srcPath)}`, {
        method: 'POST'
      });

      if (!response.ok) {
        throw new Error(`分析失败: ${response.status}`);
      }

      const data = await response.json();

      if (data.success) {
        setSuggestions({
          type: 'analysis',
          data: data
        });
      } else {
        setError('文档分析失败');
      }
    } catch (err) {
      console.error('文档分析失败:', err);
      setError(`分析失败: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  if (!isOpen) return null;

  return (
    <>
      {/* 遮罩层 */}
      <div className="ai-modal-overlay" onClick={onClose}></div>

      {/* 侧边抽屉 */}
      <div className="ai-drawer">
        <div className="ai-drawer-header">
          <h2>✦ AI 写作助手</h2>
          <button className="ai-close-btn" onClick={onClose}>✕</button>
        </div>

        <div className="ai-drawer-body">
          {/* 模式切换 */}
          <div className="ai-mode-tabs">
            <button
              className={`ai-tab ${mode === 'suggest' ? 'active' : ''}`}
              onClick={() => setMode('suggest')}
            >
              段落改写
            </button>
            <button
              className={`ai-tab ${mode === 'analyze' ? 'active' : ''}`}
              onClick={() => setMode('analyze')}
            >
              全文分析
            </button>
          </div>

          {/* 段落改写模式 */}
          {mode === 'suggest' && (
            <div className="ai-suggest-section">
              {/* 显示选中的文本 */}
              {selectedText && (
                <div className="selected-text-box">
                  <h4>选中内容：</h4>
                  <p className="selected-snippet">{selectedText.substring(0, 200)}...</p>
                  {!isPurePDF && selectedRange && (
                    <p className="selected-range">
                      行范围: {selectedRange.start_line} - {selectedRange.end_line}
                    </p>
                  )}
                </div>
              )}

              {/* 任务选择 */}
              <div className="task-selector">
                <label>改进类型：</label>
                <select
                  value={task}
                  onChange={(e) => setTask(e.target.value)}
                  disabled={loading}
                >
                  {taskOptions.map(opt => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>

              {/* 操作按钮 */}
              <button
                className="ai-action-btn primary"
                onClick={handleRequestSuggestion}
                disabled={loading || (isPurePDF ? !selectedText : !selectedRange)}
              >
                {loading ? '生成中...' : '生成AI建议'}
              </button>

              {/* 显示建议 - 纯PDF模式 */}
              {suggestions && suggestions.type === 'pdf_improvement' && (
                <div className="suggestions-box">
                  <h4>AI 改进建议：</h4>
                  <div className="pdf-improvement-box">
                    <div className="improvement-section">
                      <h5>原文：</h5>
                      <div className="original-text">
                        {suggestions.original_text}
                      </div>
                    </div>

                    <div className="improvement-section">
                      <h5>改进后：</h5>
                      <div className="improved-text">
                        {suggestions.improved_text}
                      </div>
                    </div>

                    {suggestions.explanation && (
                      <div className="improvement-section">
                        <h5>改进说明：</h5>
                        <div className="explanation-text">
                          {suggestions.explanation}
                        </div>
                      </div>
                    )}

                    <div className="pdf-suggestion-hint">
                      <p>💡 由于是纯PDF上传，无法直接应用修改到源文件。请手动复制改进后的文本。</p>
                    </div>

                    <div className="patch-actions">
                      <button
                        className="ai-action-btn secondary"
                        onClick={() => {
                          navigator.clipboard.writeText(suggestions.improved_text);
                          alert('改进后的文本已复制到剪贴板');
                        }}
                      >
                        📋 复制改进文本
                      </button>
                      <button
                        className="ai-action-btn secondary"
                        onClick={() => setSuggestions(null)}
                      >
                        ✕ 关闭
                      </button>
                    </div>
                  </div>
                </div>
              )}

              {/* 显示建议 - LaTeX项目模式 */}
              {suggestions && suggestions.patches && (
                <div className="suggestions-box">
                  <h4>AI 建议：</h4>
                  {suggestions.patches.map((patch, idx) => (
                    <div key={idx} className="patch-item">
                      <div className="patch-header">
                        <span className="patch-range">
                          第 {patch.start_line}-{patch.end_line} 行
                        </span>
                      </div>
                      <div className="patch-reason">
                        <strong>改进原因：</strong>
                        <p>{patch.reason}</p>
                      </div>
                      <div className="patch-diff">
                        <div className="code-block old">
                          <h5>原内容：</h5>
                          <pre>{patch.old_content || '(保持不变)'}</pre>
                        </div>
                        <div className="code-block new">
                          <h5>新内容：</h5>
                          <pre>{patch.new_content}</pre>
                        </div>
                      </div>
                    </div>
                  ))}

                  <div className="patch-actions">
                    <button
                      className="ai-action-btn success"
                      onClick={handleApplyPatches}
                      disabled={loading}
                    >
                      {loading ? '应用中...' : '✓ 应用修改'}
                    </button>
                    <button
                      className="ai-action-btn secondary"
                      onClick={() => setSuggestions(null)}
                    >
                      ✕ 拒绝修改
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* 全文分析模式 */}
          {mode === 'analyze' && (
            <div className="ai-analyze-section">
              <p className="analyze-hint">
                AI将分析整篇论文，识别需要改进的章节
              </p>

              <button
                className="ai-action-btn primary"
                onClick={handleAnalyzeDocument}
                disabled={loading}
              >
                {loading ? '分析中...' : '开始全文分析'}
              </button>

              {/* 显示分析结果 */}
              {suggestions && suggestions.type === 'analysis' && (
                <div className="analysis-results">
                  <h4>分析结果：</h4>
                  {suggestions.data.suggestions && suggestions.data.suggestions.length > 0 ? (
                    <div className="suggestions-list">
                      {suggestions.data.suggestions.map((item, idx) => (
                        <div key={idx} className="suggestion-item">
                          <div className="suggestion-header">
                            <span className="section-name">{item.section}</span>
                            <span className={`priority-badge ${item.priority}`}>
                              {item.priority === 'high' ? '高' : item.priority === 'medium' ? '中' : '低'}
                            </span>
                          </div>
                          <div className="suggestion-issues">
                            {item.issues.map((issue, i) => (
                              <p key={i}>• {issue}</p>
                            ))}
                          </div>
                          {item.line_range && (
                            <p className="line-range">
                              行范围: {item.line_range[0]} - {item.line_range[1]}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="raw-response">
                      <pre>{suggestions.data.raw_response}</pre>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* 错误信息 */}
          {error && (
            <div className="ai-error-box">
              <strong>错误：</strong>
              <p>{error}</p>
            </div>
          )}

          {/* 加载指示器 */}
          {loading && (
            <div className="ai-loading">
              <div className="spinner"></div>
              <p>AI正在处理中...</p>
            </div>
          )}
        </div>

        <div className="ai-drawer-footer">
          <p className="ai-hint">
            💡 提示：选择PDF中的段落后点击"生成AI建议"获取改进建议
          </p>
        </div>
      </div>
    </>
  );
};

// 浮动操作按钮
export const AIAssistantFAB = ({ onClick }) => {
  return (
    <button className="ai-fab" onClick={onClick} title="AI写作助手">
      ✦
    </button>
  );
};

export default AIAssistant;
