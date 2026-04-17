import React, { useState } from 'react';
import './WritingWorkshop.css';
import UploadSection from './UploadSection';
import FreeWriting from './FreeWriting';

function WritingWorkshop({ onFileUpload, onAnalyze, loading }) {
  const [activeTab, setActiveTab] = useState('upload');

  return (
    <div className="writing-workshop">
      <div className="workshop-header">
        <h2>🛠️ 写作工具台</h2>
        <p className="workshop-subtitle">上传论文或自由写作，获取AI智能建议</p>
      </div>

      <div className="workshop-tabs">
        <button
          className={`workshop-tab ${activeTab === 'upload' ? 'active' : ''}`}
          onClick={() => setActiveTab('upload')}
        >
          <span className="tab-icon">📤</span>
          <span className="tab-text">上传论文</span>
        </button>
        <button
          className={`workshop-tab ${activeTab === 'freewriting' ? 'active' : ''}`}
          onClick={() => setActiveTab('freewriting')}
        >
          <span className="tab-icon">✍️</span>
          <span className="tab-text">自由写作</span>
        </button>
      </div>

      <div className="workshop-content">
        {activeTab === 'upload' && (
          <div className="workshop-panel">
            <UploadSection
              onFileUpload={onFileUpload}
              onAnalyze={onAnalyze}
              loading={loading}
            />
          </div>
        )}

        {activeTab === 'freewriting' && (
          <div className="workshop-panel">
            <FreeWriting />
          </div>
        )}
      </div>
    </div>
  );
}

export default WritingWorkshop;
