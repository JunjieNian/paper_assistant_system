import React, { useState } from 'react';
import './UploadSection.css';

function UploadSection({ onFileUpload, onAnalyze, loading }) {
  const [selectedFile, setSelectedFile] = useState(null);
  const [dragActive, setDragActive] = useState(false);
  const [useReferencePapers, setUseReferencePapers] = useState(true);
  const [referenceCount, setReferenceCount] = useState(10);

  const handleDrag = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === 'dragenter' || e.type === 'dragover') {
      setDragActive(true);
    } else if (e.type === 'dragleave') {
      setDragActive(false);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);

    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handleFile(e.dataTransfer.files[0]);
    }
  };

  const handleChange = (e) => {
    e.preventDefault();
    if (e.target.files && e.target.files[0]) {
      handleFile(e.target.files[0]);
    }
  };

  const handleFile = (file) => {
    if (file.name.endsWith('.tex') || file.name.endsWith('.zip') || file.name.endsWith('.pdf')) {
      setSelectedFile(file);
    } else {
      alert('请选择 .tex、.zip 或 .pdf 文件');
    }
  };

  const handleSubmit = async () => {
    if (!selectedFile) {
      alert('请先选择文件');
      return;
    }

    try {
      const fileId = await onFileUpload(selectedFile);

      // PDF文件上传时已经包含打分，无需再次调用analyze
      if (!selectedFile.name.endsWith('.pdf')) {
        await onAnalyze(fileId, useReferencePapers, referenceCount);
      }
    } catch (err) {
      console.error('Upload or analysis failed:', err);
    }
  };

  return (
    <div className="upload-section">
      <div className="upload-card centered">
        <h2>📄 上传论文</h2>
        <p className="upload-subtitle">支持 .tex、.zip、.pdf 格式</p>

        <div
          className={`drop-zone ${dragActive ? 'active' : ''}`}
          onDragEnter={handleDrag}
          onDragLeave={handleDrag}
          onDragOver={handleDrag}
          onDrop={handleDrop}
        >
          <input
            type="file"
            id="file-upload"
            accept=".tex,.zip,.pdf"
            onChange={handleChange}
            style={{ display: 'none' }}
          />
          <label htmlFor="file-upload" className="file-label">
            <div className="upload-icon">📁</div>
            <p className="upload-text">
              {selectedFile
                ? `已选择: ${selectedFile.name}`
                : '点击选择或拖拽文件到这里'}
            </p>
            <p className="upload-hint">支持 .tex 单文件、.zip 项目压缩包（含PDF、图片等）或 .pdf 文件</p>
          </label>
        </div>

        {selectedFile && (
          <div className="file-info">
            <p><strong>文件名:</strong> {selectedFile.name}</p>
            <p><strong>大小:</strong> {(selectedFile.size / 1024).toFixed(2)} KB</p>
          </div>
        )}

        <div className="options-section">
          <h3>📊 分析选项</h3>

          <div className="option-item">
            <label>
              <input
                type="checkbox"
                checked={useReferencePapers}
                onChange={(e) => setUseReferencePapers(e.target.checked)}
              />
              <span>使用ArXiv参考论文进行对比分析</span>
            </label>
          </div>

          {useReferencePapers && (
            <div className="option-item">
              <label>
                参考论文数量:
                <input
                  type="number"
                  min="5"
                  max="50"
                  value={referenceCount}
                  onChange={(e) => setReferenceCount(parseInt(e.target.value))}
                />
              </label>
            </div>
          )}
        </div>

        <button
          className="analyze-button"
          onClick={handleSubmit}
          disabled={!selectedFile || loading}
        >
          {loading ? '处理中...' : '🚀 开始分析'}
        </button>
      </div>
    </div>
  );
}

export default UploadSection;
