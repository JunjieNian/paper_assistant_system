import React, { useState, useRef, useEffect } from 'react';
import './FreeWriting.css';
import AIAssistant from './AIAssistant';
import { Document, Paragraph, TextRun, Packer } from 'docx';
import { saveAs } from 'file-saver';
import jsPDF from 'jspdf';

function FreeWriting() {
  const [content, setContent] = useState('');
  const [selectedText, setSelectedText] = useState('');
  const [showAIAssistant, setShowAIAssistant] = useState(false);
  const [showExportMenu, setShowExportMenu] = useState(false);
  const editorRef = useRef(null);
  const exportMenuRef = useRef(null);

  // 处理文本选择
  const handleTextSelection = () => {
    const selection = window.getSelection();
    const text = selection.toString().trim();

    if (text.length > 0) {
      setSelectedText(text);
    } else {
      setSelectedText('');
    }
  };

  // 处理内容变化
  const handleContentChange = (e) => {
    setContent(e.target.value);
  };

  // 监听选择事件
  useEffect(() => {
    const editor = editorRef.current;
    if (editor) {
      editor.addEventListener('mouseup', handleTextSelection);
      editor.addEventListener('keyup', handleTextSelection);

      return () => {
        editor.removeEventListener('mouseup', handleTextSelection);
        editor.removeEventListener('keyup', handleTextSelection);
      };
    }
  }, []);

  // 打开AI助手
  const handleOpenAIAssistant = () => {
    if (selectedText.length === 0) {
      alert('请先选择要改进的文本');
      return;
    }
    setShowAIAssistant(true);
  };

  // 保存草稿到本地存储
  const handleSaveDraft = () => {
    localStorage.setItem('freewriting_draft', content);
    alert('草稿已保存！');
  };

  // 加载草稿
  const handleLoadDraft = () => {
    const draft = localStorage.getItem('freewriting_draft');
    if (draft) {
      if (content && !window.confirm('加载草稿将覆盖当前内容，确定继续？')) {
        return;
      }
      setContent(draft);
    } else {
      alert('未找到保存的草稿');
    }
  };

  // 清空内容
  const handleClear = () => {
    if (window.confirm('确定要清空所有内容吗？')) {
      setContent('');
    }
  };

  // 复制全文
  const handleCopyAll = () => {
    navigator.clipboard.writeText(content);
    alert('全文已复制到剪贴板');
  };

  // 导出为 Word (.docx)
  const handleExportWord = async () => {
    if (!content) {
      alert('没有内容可导出');
      return;
    }

    try {
      // 按段落分割内容
      const paragraphs = content.split('\n').map(text =>
        new Paragraph({
          children: [new TextRun(text || ' ')],
          spacing: { after: 200 }
        })
      );

      const doc = new Document({
        sections: [{
          properties: {},
          children: paragraphs
        }]
      });

      const blob = await Packer.toBlob(doc);
      saveAs(blob, `写作内容_${new Date().toLocaleDateString()}.docx`);
      setShowExportMenu(false);
      alert('Word文档已导出！');
    } catch (error) {
      console.error('导出Word失败:', error);
      alert('导出失败，请重试');
    }
  };

  // 导出为 PDF
  const handleExportPDF = () => {
    if (!content) {
      alert('没有内容可导出');
      return;
    }

    try {
      const doc = new jsPDF();

      // 设置字体（需要支持中文）
      doc.setFontSize(12);

      // 按行分割并添加到PDF
      const lines = content.split('\n');
      const pageHeight = doc.internal.pageSize.height;
      let y = 20;

      lines.forEach(line => {
        // 简单处理：每行文本
        if (y > pageHeight - 20) {
          doc.addPage();
          y = 20;
        }

        // 由于中文支持问题，我们使用简单的方法
        // 如果文本太长，需要换行
        const textLines = doc.splitTextToSize(line || ' ', 180);
        doc.text(textLines, 15, y);
        y += textLines.length * 7;
      });

      doc.save(`写作内容_${new Date().toLocaleDateString()}.pdf`);
      setShowExportMenu(false);
      alert('PDF已导出！');
    } catch (error) {
      console.error('导出PDF失败:', error);
      alert('导出失败，请重试');
    }
  };

  // 导出为 Markdown (.md)
  const handleExportMarkdown = () => {
    if (!content) {
      alert('没有内容可导出');
      return;
    }

    const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' });
    saveAs(blob, `写作内容_${new Date().toLocaleDateString()}.md`);
    setShowExportMenu(false);
    alert('Markdown文件已导出！');
  };

  // 导出为纯文本 (.txt)
  const handleExportText = () => {
    if (!content) {
      alert('没有内容可导出');
      return;
    }

    const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
    saveAs(blob, `写作内容_${new Date().toLocaleDateString()}.txt`);
    setShowExportMenu(false);
    alert('文本文件已导出！');
  };

  // 点击外部关闭导出菜单
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (exportMenuRef.current && !exportMenuRef.current.contains(event.target)) {
        setShowExportMenu(false);
      }
    };

    if (showExportMenu) {
      document.addEventListener('mousedown', handleClickOutside);
    }

    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [showExportMenu]);

  return (
    <div className="free-writing-container">
      <div className="free-writing-header">
        <div className="header-left">
          <h3>✍️ 自由写作</h3>
          <p className="writing-hint">在此自由撰写内容，选中文本后点击"AI建议"获取改进建议</p>
        </div>
        <div className="header-actions">
          <button
            className="action-btn"
            onClick={handleLoadDraft}
            title="加载草稿"
          >
            📂 加载草稿
          </button>
          <button
            className="action-btn"
            onClick={handleSaveDraft}
            title="保存草稿"
          >
            💾 保存草稿
          </button>
          <button
            className="action-btn"
            onClick={handleCopyAll}
            disabled={!content}
            title="复制全文"
          >
            📋 复制全文
          </button>
          <div className="export-dropdown" ref={exportMenuRef}>
            <button
              className="action-btn export-btn"
              onClick={() => setShowExportMenu(!showExportMenu)}
              disabled={!content}
              title="导出文件"
            >
              📥 导出 {showExportMenu ? '▲' : '▼'}
            </button>
            {showExportMenu && (
              <div className="export-menu">
                <button onClick={handleExportWord}>
                  📄 Word (.docx)
                </button>
                <button onClick={handleExportPDF}>
                  📕 PDF (.pdf)
                </button>
                <button onClick={handleExportMarkdown}>
                  📝 Markdown (.md)
                </button>
                <button onClick={handleExportText}>
                  📃 纯文本 (.txt)
                </button>
              </div>
            )}
          </div>
          <button
            className="action-btn danger"
            onClick={handleClear}
            disabled={!content}
            title="清空内容"
          >
            🗑️ 清空
          </button>
        </div>
      </div>

      <div className="writing-workspace">
        <div className="editor-container">
          <textarea
            ref={editorRef}
            className="writing-editor"
            value={content}
            onChange={handleContentChange}
            placeholder={`开始在这里写作...\n\n💡 提示：\n• 选中文本后点击右侧「AI建议」按钮获取改进建议\n• 支持随时保存和加载草稿\n• 可以自由编辑、复制、删除文本`}
            spellCheck="false"
          />

          {/* 字数统计 */}
          <div className="editor-stats">
            <span>字数: {content.length}</span>
            {selectedText && (
              <span className="selected-info">
                已选择: {selectedText.length} 字
              </span>
            )}
          </div>
        </div>

        {/* AI助手触发按钮 */}
        {selectedText && (
          <div className="ai-trigger-panel">
            <button
              className="ai-trigger-btn"
              onClick={handleOpenAIAssistant}
            >
              <span className="ai-icon">✦</span>
              <span className="ai-text">AI建议</span>
            </button>
            <p className="ai-trigger-hint">
              已选择 {selectedText.length} 个字符
            </p>
          </div>
        )}
      </div>

      {/* AI助手抽屉 */}
      <AIAssistant
        isOpen={showAIAssistant}
        onClose={() => setShowAIAssistant(false)}
        selectedText={selectedText}
        selectedRange={null}
        srcPath={null}
        isPurePDF={true}
        onApplyPatches={null}
      />
    </div>
  );
}

export default FreeWriting;
