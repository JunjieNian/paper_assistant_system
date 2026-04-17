import React, { useState, useEffect } from 'react';
import axios from 'axios';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import 'katex/dist/katex.min.css';
import { Radar } from 'react-chartjs-2';
import {
  Chart as ChartJS,
  RadialLinearScale,
  PointElement,
  LineElement,
  Filler,
  Tooltip,
  Legend
} from 'chart.js';
import './Favorites.css';

ChartJS.register(
  RadialLinearScale,
  PointElement,
  LineElement,
  Filler,
  Tooltip,
  Legend
);

const API_BASE_URL = process.env.REACT_APP_API_BASE_URL || 'http://localhost:8627';

const Favorites = () => {
  const [favorites, setFavorites] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selectedPaper, setSelectedPaper] = useState(null);
  const [selectedPaperIndex, setSelectedPaperIndex] = useState(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [expandedAbstracts, setExpandedAbstracts] = useState({});
  const [modalLanguage, setModalLanguage] = useState('zh');

  useEffect(() => {
    fetchFavorites();
  }, []);

  const fetchFavorites = async () => {
    setLoading(true);
    setError(null);

    try {
      const response = await axios.get(`${API_BASE_URL}/favorites`);

      if (response.data.success) {
        setFavorites(response.data.favorites);
      }
    } catch (err) {
      console.error('获取收藏失败:', err);
      setError(err.response?.data?.detail || '获取收藏失败');
    } finally {
      setLoading(false);
    }
  };

  const handleRemoveFavorite = async (favoriteId) => {
    if (!window.confirm('确定要取消收藏这篇论文吗？')) {
      return;
    }

    try {
      const response = await axios.delete(`${API_BASE_URL}/favorites/${favoriteId}`);

      if (response.data.success) {
        setFavorites(favorites.filter(fav => fav.id !== favoriteId));
        if (selectedPaper?.id === favoriteId) {
          closeModal();
        }
      }
    } catch (err) {
      console.error('取消收藏失败:', err);
      alert(err.response?.data?.detail || '取消收藏失败');
    }
  };

  const toggleAbstract = (index) => {
    setExpandedAbstracts(prev => ({
      ...prev,
      [index]: !prev[index]
    }));
  };

  const toggleDetails = (index, paper) => {
    setSelectedPaper(paper);
    setSelectedPaperIndex(index);
    setModalOpen(true);
  };

  const closeModal = () => {
    setModalOpen(false);
    setSelectedPaper(null);
    setSelectedPaperIndex(null);
    setModalLanguage('zh');
  };

  const formatDate = (dateString) => {
    if (!dateString) return 'N/A';
    const date = new Date(dateString);
    return date.getUTCFullYear() + '/' +
           String(date.getUTCMonth() + 1).padStart(2, '0') + '/' +
           String(date.getUTCDate()).padStart(2, '0');
  };

  const getRadarData = (scores) => {
    if (!scores) return null;

    const labels = {
      architecture_primitive: '架构基础',
      alignment_posttrain: '对齐训练',
      reasoning_method: '推理方法',
      engineering_practicality: '工程实用',
      evidence_repro: '可重现性',
      responsibility_fairness: '责任公平'
    };

    return {
      labels: Object.keys(scores).map(key => labels[key] || key),
      datasets: [{
        label: '评分',
        data: Object.values(scores).map(score => score * 100),
        backgroundColor: 'rgba(102, 126, 234, 0.2)',
        borderColor: 'rgba(102, 126, 234, 1)',
        borderWidth: 2,
        pointBackgroundColor: 'rgba(102, 126, 234, 1)',
        pointBorderColor: '#fff',
        pointBorderWidth: 2,
        pointRadius: 4,
        pointHoverRadius: 6
      }]
    };
  };

  const radarOptions = {
    scales: {
      r: {
        beginAtZero: true,
        max: 100,
        ticks: {
          stepSize: 20,
          font: {
            size: 10
          }
        },
        pointLabels: {
          font: {
            size: 11
          }
        }
      }
    },
    plugins: {
      legend: {
        display: false
      }
    },
    maintainAspectRatio: true
  };

  if (loading) {
    return (
      <div className="favorites-container">
        <div className="loading-container">
          <div className="spinner"></div>
          <p>加载收藏中...</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="favorites-container">
        <div className="error-box">{error}</div>
      </div>
    );
  }

  if (favorites.length === 0) {
    return (
      <div className="favorites-container">
        <div className="empty-state">
          <h3>📚 还没有收藏的论文</h3>
          <p>在"参考论文"页面浏览并收藏感兴趣的论文</p>
        </div>
      </div>
    );
  }

  return (
    <div className="favorites-container">
      <div className="favorites-header">
        <h2>📚 我的收藏 ({favorites.length})</h2>
      </div>

      <div className="papers-grid">
        {favorites.map((paper, index) => (
          <div key={paper.id} className="paper-card">
            <div className="paper-rank">#{index + 1}</div>

            <div className="paper-content">
              <div className="paper-info">
                <h3
                  className="paper-title clickable-title"
                  onClick={() => toggleDetails(index, paper)}
                  style={{ cursor: 'pointer' }}
                  title="点击查看详情"
                >
                  {paper.title}
                </h3>

                {paper.authors && paper.authors.length > 0 && (
                  <p className="paper-authors">
                    {Array.isArray(paper.authors)
                      ? paper.authors.slice(0, 3).join(', ')
                      : paper.authors}
                    {Array.isArray(paper.authors) && paper.authors.length > 3 && ` et al.`}
                  </p>
                )}

                {paper.abstract && (
                  <div className="abstract-container">
                    <p className="paper-abstract">
                      {expandedAbstracts[index]
                        ? paper.abstract
                        : `${paper.abstract.substring(0, 200)}${paper.abstract.length > 200 ? '...' : ''}`
                      }
                    </p>
                    {paper.abstract.length > 200 && (
                      <button
                        className="expand-button"
                        onClick={() => toggleAbstract(index)}
                      >
                        {expandedAbstracts[index] ? '收起' : '展开全部'}
                      </button>
                    )}
                  </div>
                )}

                <div className="paper-meta">
                  <span className="paper-date">
                    📅 {formatDate(paper.published || paper.updated)}
                  </span>
                  {paper.categories && (
                    <span className="paper-category">
                      🏷️ {Array.isArray(paper.categories) ? paper.categories.join(', ') : paper.categories}
                    </span>
                  )}
                </div>

                {paper.final_score !== undefined && paper.final_score !== null && (
                  <div className="paper-score">
                    <span className="score-label">总评分:</span>
                    <span className="score-value">
                      {(paper.final_score * 100).toFixed(1)}
                    </span>
                  </div>
                )}

                <div className="paper-actions">
                  <button
                    className="action-button detail-button"
                    onClick={() => toggleDetails(index, paper)}
                  >
                    📖 查看详情
                  </button>
                  <button
                    className="action-button remove-favorite-button"
                    onClick={() => handleRemoveFavorite(paper.id)}
                  >
                    💔 取消收藏
                  </button>
                  {(paper.entry_id || paper.html_url || paper.pdf_url) && (
                    <a
                      href={paper.entry_id || paper.html_url || paper.pdf_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="action-button"
                    >
                      🔗 arXiv
                    </a>
                  )}
                </div>
              </div>

              {paper.scores && (
                <div className="paper-radar">
                  <div className="radar-chart-container">
                    <Radar data={getRadarData(paper.scores)} options={radarOptions} />
                  </div>
                </div>
              )}
            </div>
          </div>
        ))}
      </div>

      {/* 论文详情模态窗口 */}
      {modalOpen && selectedPaper && (
        <div className="modal-overlay" onClick={closeModal}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h2>{selectedPaper.title}</h2>
              <button className="modal-close" onClick={closeModal}>✕</button>
            </div>

            <div className="modal-body">
              {selectedPaper.authors && selectedPaper.authors.length > 0 && (
                <p className="modal-authors">
                  <strong>作者：</strong>
                  {Array.isArray(selectedPaper.authors)
                    ? selectedPaper.authors.slice(0, 5).join(', ')
                    : selectedPaper.authors}
                  {Array.isArray(selectedPaper.authors) && selectedPaper.authors.length > 5 && ` et al.`}
                </p>
              )}

              {selectedPaper.published && (
                <p className="modal-meta">
                  <strong>发表时间：</strong> {formatDate(selectedPaper.published)}
                </p>
              )}

              {/* 语言切换按钮 */}
              <div className="language-toggle" style={{
                marginBottom: '20px',
                display: 'flex',
                gap: '10px',
                borderBottom: '1px solid #e0e0e0',
                paddingBottom: '10px'
              }}>
                <button
                  onClick={() => setModalLanguage('zh')}
                  className={`language-button ${modalLanguage === 'zh' ? 'active' : ''}`}
                  style={{
                    padding: '8px 16px',
                    border: modalLanguage === 'zh' ? '2px solid #667eea' : '1px solid #ddd',
                    borderRadius: '6px',
                    background: modalLanguage === 'zh' ? '#667eea' : 'white',
                    color: modalLanguage === 'zh' ? 'white' : '#333',
                    cursor: 'pointer',
                    fontWeight: modalLanguage === 'zh' ? 'bold' : 'normal',
                    transition: 'all 0.2s'
                  }}
                >
                  🇨🇳 中文摘要
                </button>
                <button
                  onClick={() => setModalLanguage('en')}
                  className={`language-button ${modalLanguage === 'en' ? 'active' : ''}`}
                  style={{
                    padding: '8px 16px',
                    border: modalLanguage === 'en' ? '2px solid #667eea' : '1px solid #ddd',
                    borderRadius: '6px',
                    background: modalLanguage === 'en' ? '#667eea' : 'white',
                    color: modalLanguage === 'en' ? 'white' : '#333',
                    cursor: 'pointer',
                    fontWeight: modalLanguage === 'en' ? 'bold' : 'normal',
                    transition: 'all 0.2s'
                  }}
                >
                  🇬🇧 English Abstract
                </button>
              </div>

              {/* 摘要部分：可切换中英文 */}
              {modalLanguage === 'zh' ? (
                // 显示中文摘要部分（从analysis中提取）
                selectedPaper.analysis ? (
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm, remarkMath]}
                    rehypePlugins={[rehypeKatex]}
                    components={{
                      h2: ({node, ...props}) => {
                        if (props.children && props.children[0] === '📝 中文摘要') {
                          return <h2 style={{
                            color: '#667eea',
                            fontSize: '1.3rem',
                            marginTop: '1.5rem',
                            marginBottom: '1rem',
                            paddingBottom: '0.5rem',
                            borderBottom: '2px solid #667eea',
                            fontWeight: 'bold',
                            width: '100%'
                          }} {...props} />;
                        }
                        return null; // 只显示中文摘要部分
                      },
                      p: ({node, ...props}) => <p style={{
                        color: '#333',
                        lineHeight: '1.8',
                        marginBottom: '1rem'
                      }} {...props} />,
                      h3: () => null, // 隐藏其他标题
                      h4: () => null,
                    }}
                  >
                    {selectedPaper.analysis.split('## 💡 核心创新')[0]}
                  </ReactMarkdown>
                ) : (
                  <div className="detail-section">
                    <h4>📄 摘要</h4>
                    <div className="abstract-box">
                      {selectedPaper.abstract}
                    </div>
                  </div>
                )
              ) : (
                // 显示英文原文摘要
                <div className="detail-section">
                  <h2 style={{
                    color: '#667eea',
                    fontSize: '1.3rem',
                    marginTop: '1.5rem',
                    marginBottom: '1rem',
                    paddingBottom: '0.5rem',
                    borderBottom: '2px solid #667eea',
                    fontWeight: 'bold',
                    width: '100%'
                  }}>
                    📄 Abstract
                  </h2>
                  <p style={{
                    color: '#333',
                    lineHeight: '1.8',
                    marginBottom: '1rem'
                  }}>
                    {selectedPaper.abstract}
                  </p>
                </div>
              )}

              {/* AI分析 */}
              {selectedPaper.analysis && (
                <div className="detail-section">
                  <h4>🤖 AI 详细分析</h4>
                  <div className="analysis-content markdown-body">
                    <ReactMarkdown
                      remarkPlugins={[remarkGfm, remarkMath]}
                      rehypePlugins={[rehypeKatex]}
                    >
                      {selectedPaper.analysis}
                    </ReactMarkdown>
                  </div>
                </div>
              )}

              {/* 评分雷达图 */}
              {selectedPaper.scores && Object.keys(selectedPaper.scores).length > 0 && (
                <div className="detail-section">
                  <h4>📊 评分详情</h4>
                  <div className="modal-radar-container">
                    <Radar data={getRadarData(selectedPaper.scores)} options={radarOptions} />
                  </div>
                  <div className="scores-detail">
                    {Object.entries(selectedPaper.scores).map(([key, value]) => {
                      const labels = {
                        architecture_primitive: '架构基础',
                        alignment_posttrain: '对齐训练',
                        reasoning_method: '推理方法',
                        engineering_practicality: '工程实用',
                        evidence_repro: '可重现性',
                        responsibility_fairness: '责任公平'
                      };
                      return (
                        <div key={key} className="score-detail-item">
                          <span className="score-detail-label">{labels[key] || key}:</span>
                          <div className="score-detail-bar">
                            <div
                              className="score-detail-fill"
                              style={{ width: `${value * 100}%` }}
                            />
                          </div>
                          <span className="score-detail-value">{(value * 100).toFixed(1)}</span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>

            <div className="modal-footer">
              <button
                className="modal-button remove-button"
                onClick={() => handleRemoveFavorite(selectedPaper.id)}
              >
                💔 取消收藏
              </button>
              {(selectedPaper.entry_id || selectedPaper.html_url) && (
                <a
                  href={selectedPaper.entry_id || selectedPaper.html_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="modal-button primary-button"
                >
                  🔗 访问 arXiv
                </a>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default Favorites;
