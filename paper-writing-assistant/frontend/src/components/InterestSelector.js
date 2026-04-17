import React, { useState } from 'react';
import './InterestSelector.css';

function InterestSelector({ onConfirm, onSkip }) {
  const [selectedTopics, setSelectedTopics] = useState([]);
  const [customTopic, setCustomTopic] = useState('');

  // 预定义的研究主题
  const predefinedTopics = [
    { id: 'computer-vision', name: '计算机视觉', keywords: ['computer vision', 'image processing', 'object detection', 'segmentation'] },
    { id: 'nlp', name: '自然语言处理', keywords: ['natural language processing', 'NLP', 'language model', 'text generation'] },
    { id: 'machine-learning', name: '机器学习', keywords: ['machine learning', 'deep learning', 'neural network', 'training'] },
    { id: 'robotics', name: '机器人', keywords: ['robotics', 'robot', 'manipulation', 'navigation', 'control'] },
    { id: 'reinforcement-learning', name: '强化学习', keywords: ['reinforcement learning', 'RL', 'policy', 'reward', 'agent'] },
    { id: 'generative-ai', name: '生成式AI', keywords: ['generative', 'diffusion', 'GAN', 'VAE', 'generation'] },
    { id: 'multimodal', name: '多模态学习', keywords: ['multimodal', 'vision-language', 'CLIP', 'cross-modal'] },
    { id: 'graph-learning', name: '图学习', keywords: ['graph neural network', 'GNN', 'graph learning', 'knowledge graph'] },
    { id: 'autonomous-driving', name: '自动驾驶', keywords: ['autonomous driving', 'self-driving', 'vehicle', 'planning'] },
    { id: 'medical-ai', name: '医疗AI', keywords: ['medical', 'healthcare', 'diagnosis', 'clinical'] },
    { id: 'explainable-ai', name: '可解释AI', keywords: ['explainable', 'interpretable', 'XAI', 'transparency'] },
    { id: 'federated-learning', name: '联邦学习', keywords: ['federated learning', 'privacy', 'distributed learning'] },
  ];

  const toggleTopic = (topic) => {
    setSelectedTopics(prev => {
      const isSelected = prev.some(t => t.id === topic.id);
      if (isSelected) {
        return prev.filter(t => t.id !== topic.id);
      } else {
        return [...prev, topic];
      }
    });
  };

  const addCustomTopic = () => {
    if (customTopic.trim()) {
      const newTopic = {
        id: `custom-${Date.now()}`,
        name: customTopic.trim(),
        keywords: [customTopic.trim().toLowerCase()],
        isCustom: true
      };
      setSelectedTopics(prev => [...prev, newTopic]);
      setCustomTopic('');
    }
  };

  const removeCustomTopic = (topicId) => {
    setSelectedTopics(prev => prev.filter(t => t.id !== topicId));
  };

  const handleConfirm = () => {
    // 合并所有选中主题的关键词
    const allKeywords = selectedTopics.flatMap(topic => topic.keywords);
    onConfirm(allKeywords);
  };

  const handleSkip = () => {
    onSkip();
  };

  return (
    <div className="interest-selector">
      <div className="selector-container">
        <div className="selector-header">
          <h2>🎯 选择您感兴趣的研究主题</h2>
          <p>选择您感兴趣的领域，系统将优先推荐相关论文</p>
        </div>

        <div className="topics-grid">
          {predefinedTopics.map(topic => (
            <button
              key={topic.id}
              className={`topic-chip ${selectedTopics.some(t => t.id === topic.id) ? 'selected' : ''}`}
              onClick={() => toggleTopic(topic)}
            >
              {topic.name}
            </button>
          ))}
        </div>

        <div className="custom-topic-section">
          <h3>添加自定义主题</h3>
          <div className="custom-input-group">
            <input
              type="text"
              value={customTopic}
              onChange={(e) => setCustomTopic(e.target.value)}
              onKeyPress={(e) => e.key === 'Enter' && addCustomTopic()}
              placeholder="输入自定义主题，如：transformer、3D reconstruction"
              className="custom-topic-input"
            />
            <button onClick={addCustomTopic} className="add-button">
              ➕ 添加
            </button>
          </div>
        </div>

        {selectedTopics.length > 0 && (
          <div className="selected-topics">
            <h3>已选择的主题 ({selectedTopics.length})</h3>
            <div className="selected-chips">
              {selectedTopics.map(topic => (
                <div key={topic.id} className="selected-chip">
                  <span>{topic.name}</span>
                  <button
                    onClick={() => removeCustomTopic(topic.id)}
                    className="remove-button"
                  >
                    ×
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="selector-actions">
          <button onClick={handleSkip} className="skip-button">
            跳过，浏览所有论文
          </button>
          <button
            onClick={handleConfirm}
            className="confirm-button"
            disabled={selectedTopics.length === 0}
          >
            确认选择 ({selectedTopics.length})
          </button>
        </div>

        <div className="hint-box">
          <p>💡 提示：选择主题后，相关论文的"相关性"评分会更高，帮助您快速找到感兴趣的研究</p>
        </div>
      </div>
    </div>
  );
}

export default InterestSelector;
