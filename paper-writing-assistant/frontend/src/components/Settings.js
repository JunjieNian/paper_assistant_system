// src/components/Settings.js
import React, { useState, useEffect } from 'react';
import './Settings.css';

// 可用的模型配置
const AVAILABLE_MODELS = {
  text: [
    { value: 'glm-4', label: 'GLM-4', description: '标准文本模型' },
  ],
  vision: [
    { value: 'glm-4v-plus', label: 'GLM-4V Plus', description: '视觉模型（推荐）' },
    { value: 'glm-4.5v', label: 'GLM-4.5V', description: '最新视觉模型' },
  ]
};

const SCORING_METHODS = [
  { value: 'text', label: '文本评分', description: '基于论文文本内容评分' },
  { value: 'vision', label: '视觉评分', description: '基于PDF视觉内容评分' },
];

export default function Settings({ isOpen, onClose, onSave }) {
  const [settings, setSettings] = useState({
    scoringMethod: 'text',      // 'text' or 'vision'
    textModel: 'glm-4',         // 文本模型
    visionModel: 'glm-4.5v',    // 视觉模型
  });

  // 从localStorage加载设置
  useEffect(() => {
    try {
      const saved = localStorage.getItem('paper_assistant_settings');
      if (saved) {
        const parsed = JSON.parse(saved);
        setSettings(prev => ({ ...prev, ...parsed }));
      }
    } catch (e) {
      console.error('加载设置失败:', e);
    }
  }, []);

  const handleSave = () => {
    try {
      localStorage.setItem('paper_assistant_settings', JSON.stringify(settings));
      onSave(settings);
      onClose();
    } catch (e) {
      console.error('保存设置失败:', e);
      alert('保存失败，请重试');
    }
  };

  const handleReset = () => {
    const defaults = {
      scoringMethod: 'text',
      textModel: 'glm-4',
      visionModel: 'glm-4.5v',
    };
    setSettings(defaults);
    localStorage.setItem('paper_assistant_settings', JSON.stringify(defaults));
    onSave(defaults);
  };

  if (!isOpen) return null;

  return (
    <div className="settings-overlay" onClick={onClose}>
      <div className="settings-modal" onClick={(e) => e.stopPropagation()}>
        <div className="settings-header">
          <h2>⚙️ 评分设置</h2>
          <button className="close-btn" onClick={onClose}>✕</button>
        </div>

        <div className="settings-content">
          {/* 评分方法选择 */}
          <div className="setting-section">
            <h3>评分方法</h3>
            <div className="setting-options">
              {SCORING_METHODS.map(method => (
                <label key={method.value} className="setting-option">
                  <input
                    type="radio"
                    name="scoringMethod"
                    value={method.value}
                    checked={settings.scoringMethod === method.value}
                    onChange={(e) => setSettings({...settings, scoringMethod: e.target.value})}
                  />
                  <div className="option-content">
                    <div className="option-label">{method.label}</div>
                    <div className="option-description">{method.description}</div>
                  </div>
                </label>
              ))}
            </div>

            {settings.scoringMethod === 'vision' && (
              <div className="setting-note">
                <span>💡</span>
                <span>视觉评分会使用视觉模型分析PDF页面内容，提供更准确的评分</span>
              </div>
            )}
          </div>

          {/* 文本模型选择 */}
          <div className="setting-section">
            <h3>文本模型</h3>
            <div className="setting-dropdown">
              <select
                value={settings.textModel}
                onChange={(e) => setSettings({...settings, textModel: e.target.value})}
              >
                {AVAILABLE_MODELS.text.map(model => (
                  <option key={model.value} value={model.value}>
                    {model.label} - {model.description}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* 视觉模型选择 */}
          {settings.scoringMethod === 'vision' && (
            <div className="setting-section">
              <h3>视觉模型</h3>
              <div className="setting-dropdown">
                <select
                  value={settings.visionModel}
                  onChange={(e) => setSettings({...settings, visionModel: e.target.value})}
                >
                  {AVAILABLE_MODELS.vision.map(model => (
                    <option key={model.value} value={model.value}>
                      {model.label} - {model.description}
                    </option>
                  ))}
                </select>
              </div>

              <div className="setting-info">
                <div className="info-row">
                  <span className="info-label">推荐模型:</span>
                  <span className="info-value">GLM-4.5V（最新版本，评分质量最佳）</span>
                </div>
                <div className="info-row">
                  <span className="info-label">渲染页数:</span>
                  <span className="info-value">10页/论文</span>
                </div>
              </div>
            </div>
          )}

          {/* 当前配置总结 */}
          <div className="setting-summary">
            <h4>当前配置</h4>
            <div className="summary-grid">
              <div className="summary-item">
                <span className="summary-label">评分方法</span>
                <span className="summary-value">
                  {SCORING_METHODS.find(m => m.value === settings.scoringMethod)?.label}
                </span>
              </div>
              <div className="summary-item">
                <span className="summary-label">文本模型</span>
                <span className="summary-value">{settings.textModel}</span>
              </div>
              {settings.scoringMethod === 'vision' && (
                <div className="summary-item">
                  <span className="summary-label">视觉模型</span>
                  <span className="summary-value">{settings.visionModel}</span>
                </div>
              )}
            </div>
          </div>
        </div>

        <div className="settings-footer">
          <button className="btn btn-secondary" onClick={handleReset}>
            重置默认
          </button>
          <div style={{ display: 'flex', gap: '8px' }}>
            <button className="btn btn-secondary" onClick={onClose}>
              取消
            </button>
            <button className="btn btn-primary" onClick={handleSave}>
              保存设置
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
