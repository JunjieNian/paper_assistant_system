import React, { useState } from 'react';
import './HomePage.css';

function HomePage({ onNavigate, user }) {
  const [showInfo, setShowInfo] = useState(false);

  const quickActions = [
    {
      icon: '📤',
      title: '上传论文',
      description: '上传您的LaTeX论文进行智能评分',
      action: () => onNavigate('upload'),
      color: '#667eea'
    },
    {
      icon: '📚',
      title: '参考论文',
      description: '浏览ArXiv最新高分论文',
      action: () => onNavigate('references'),
      color: '#f093fb'
    },
    {
      icon: '⭐',
      title: '我的收藏',
      description: '查看收藏的优质论文',
      action: () => onNavigate('favorites'),
      color: '#4facfe'
    }
  ];

  return (
    <div className="home-page">
      {/* Hero Section */}
      <div className="hero-section">
        <div className="hero-content">
          <h1 className="hero-title">
            <span className="gradient-text">Paper Writing Assistant</span>
          </h1>
          <p className="hero-subtitle">
            基于ArXiv高分论文的智能评分系统，助力学术写作
          </p>
          <p className="hero-description">
            使用AI技术分析您的论文，从多个维度提供专业评分和改进建议
          </p>
          <div className="hero-actions">
            <button
              className="hero-button primary"
              onClick={() => onNavigate('upload')}
            >
              立即开始 →
            </button>
            <button
              className="hero-button secondary"
              onClick={() => setShowInfo(true)}
            >
              了解更多
            </button>
          </div>
        </div>
      </div>

      {/* Quick Actions */}
      <div className="quick-actions-section">
        <h2 className="section-title">快速开始</h2>
        <div className="quick-actions-grid">
          {quickActions.map((action, index) => (
            <div
              key={index}
              className="action-card"
              onClick={action.action}
              style={{ '--card-color': action.color }}
            >
              <div className="action-icon">{action.icon}</div>
              <h3 className="action-title">{action.title}</h3>
              <p className="action-description">{action.description}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Features Section */}
      <div className="features-section">
        <h2 className="section-title">核心功能</h2>
        <div className="features-grid">
          <div className="feature-item">
            <div className="feature-icon">🎯</div>
            <h3>多维度评分</h3>
            <p>从架构基础、对齐训练、推理方法、工程实用、可重现性、责任公平六个维度全面评估</p>
          </div>
          <div className="feature-item">
            <div className="feature-icon">🤖</div>
            <h3>AI智能分析</h3>
            <p>基于GLM-4大模型，提供专业的学术写作建议和改进方案</p>
          </div>
          <div className="feature-item">
            <div className="feature-icon">📊</div>
            <h3>对比分析</h3>
            <p>参考ArXiv高分论文，了解您论文的优势和改进空间</p>
          </div>
          <div className="feature-item">
            <div className="feature-icon">✨</div>
            <h3>实时编译</h3>
            <p>支持LaTeX项目编译，实时查看PDF预览和源码同步</p>
          </div>
        </div>
      </div>

      {/* Stats Section */}
      <div className="stats-section">
        <div className="stat-item">
          <div className="stat-number">6</div>
          <div className="stat-label">评分维度</div>
        </div>
        <div className="stat-item">
          <div className="stat-number">1000+</div>
          <div className="stat-label">参考论文</div>
        </div>
        <div className="stat-item">
          <div className="stat-number">AI</div>
          <div className="stat-label">智能分析</div>
        </div>
      </div>

      {/* Information Modal */}
      {showInfo && (
        <>
          <div className="modal-overlay" onClick={() => setShowInfo(false)}></div>
          <div className="info-modal">
            <div className="modal-header">
              <h2>系统说明</h2>
              <button className="close-button" onClick={() => setShowInfo(false)}>
                ✕
              </button>
            </div>
            <div className="modal-body">
              <section className="info-section">
                <h3>💡 使用说明</h3>
                <ul>
                  <li>上传您的LaTeX论文文件（支持.tex、.zip项目包、.pdf文件）</li>
                  <li>系统将自动解析论文结构和内容</li>
                  <li>获取ArXiv高分论文作为参考基准</li>
                  <li>从六个维度对论文进行全面评分</li>
                  <li>提供详细的改进建议和优化方向</li>
                  <li>支持PDF预览和源码同步编辑</li>
                  <li>AI助手可对选中段落提供改进建议</li>
                </ul>
              </section>

              <section className="info-section">
                <h3>✨ 评分维度说明</h3>
                <div className="dimension-list">
                  <div className="dimension-detail">
                    <div className="dimension-header">
                      <span className="dimension-icon">🏗️</span>
                      <span className="dimension-name">架构基础 (Architecture)</span>
                    </div>
                    <p className="dimension-desc">
                      评估模型的架构设计、理论基础和技术创新的深度和广度
                    </p>
                  </div>
                  <div className="dimension-detail">
                    <div className="dimension-header">
                      <span className="dimension-icon">🎯</span>
                      <span className="dimension-name">对齐训练 (Alignment)</span>
                    </div>
                    <p className="dimension-desc">
                      考察模型对齐训练的质量、安全性以及与人类价值观的一致性
                    </p>
                  </div>
                  <div className="dimension-detail">
                    <div className="dimension-header">
                      <span className="dimension-icon">🧠</span>
                      <span className="dimension-name">推理方法 (Reasoning)</span>
                    </div>
                    <p className="dimension-desc">
                      评价模型推理能力的复杂性、创新性和方法论的科学性
                    </p>
                  </div>
                  <div className="dimension-detail">
                    <div className="dimension-header">
                      <span className="dimension-icon">⚙️</span>
                      <span className="dimension-name">工程实用 (Engineering)</span>
                    </div>
                    <p className="dimension-desc">
                      检查实现的工程实用性、可扩展性和实际应用的可操作性
                    </p>
                  </div>
                  <div className="dimension-detail">
                    <div className="dimension-header">
                      <span className="dimension-icon">🔬</span>
                      <span className="dimension-name">可重现性 (Reproducibility)</span>
                    </div>
                    <p className="dimension-desc">
                      验证实验的可重现性、数据的完整性和结果的可验证性
                    </p>
                  </div>
                  <div className="dimension-detail">
                    <div className="dimension-header">
                      <span className="dimension-icon">⚖️</span>
                      <span className="dimension-name">责任公平 (Responsibility)</span>
                    </div>
                    <p className="dimension-desc">
                      评估研究的道德考量、公平性分析和负责任AI实践的深度
                    </p>
                  </div>
                </div>
              </section>

              <section className="info-section">
                <h3>🎯 支持的文件格式</h3>
                <div className="format-list">
                  <div className="format-item">
                    <strong>.tex</strong> - 单个LaTeX源文件
                  </div>
                  <div className="format-item">
                    <strong>.zip</strong> - LaTeX项目压缩包（包含源文件、图片、PDF等）
                  </div>
                  <div className="format-item">
                    <strong>.pdf</strong> - PDF文件（提供基础评分和段落改进建议）
                  </div>
                </div>
              </section>

              <section className="info-section">
                <h3>🚀 特色功能</h3>
                <ul>
                  <li><strong>AI写作助手：</strong>选中PDF中的段落，获取GLM-4的改进建议</li>
                  <li><strong>源码同步：</strong>PDF预览与LaTeX源码双向同步定位</li>
                  <li><strong>实时编译：</strong>支持多种编译方式（Tectonic、TexLive、在线服务）</li>
                  <li><strong>参考论文：</strong>浏览ArXiv最新高分论文，获取写作灵感</li>
                  <li><strong>收藏管理：</strong>收藏感兴趣的论文，随时查看和管理</li>
                </ul>
              </section>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

export default HomePage;
