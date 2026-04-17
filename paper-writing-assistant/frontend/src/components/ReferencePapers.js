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
import InterestSelector from './InterestSelector';
import { config } from '../config/config';
import './ReferencePapers.css';

ChartJS.register(
  RadialLinearScale,
  PointElement,
  LineElement,
  Filler,
  Tooltip,
  Legend
);

function ReferencePapers() {
  const [papers, setPapers] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [expandedAbstracts, setExpandedAbstracts] = useState({});
  const [userInterests, setUserInterests] = useState(null);
  const [showSelector, setShowSelector] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [selectedPaper, setSelectedPaper] = useState(null);
  const [selectedPaperIndex, setSelectedPaperIndex] = useState(null);
  const [paperDetails, setPaperDetails] = useState({});
  const [loadingDetails, setLoadingDetails] = useState(false);
  const [favoritePapers, setFavoritePapers] = useState(new Set());
  const [favoritingPaper, setFavoritingPaper] = useState(null);
  const [days, setDays] = useState(3); // 时间跨度，默认3天（"最新论文"选项）
  const [isReloading, setIsReloading] = useState(false); // 自动reload状态
  const [modalLanguage, setModalLanguage] = useState('zh'); // 模态窗口语言：'zh' 中文 或 'en' 英文

  useEffect(() => {
    // 组件加载时自动获取论文
    fetchPapers();
  }, []);

  const fetchPapers = async (interests = null, daysParam = null) => {
    setLoading(true);
    setError(null);

    try {
      const currentDays = daysParam !== null ? daysParam : days;

      // 根据天数决定使用哪个端点
      // days=3: 使用 ArXiv Agent 获取最新的 daily papers
      // days>3: 使用缓存聚合历史论文
      const useCache = currentDays > 3;
      const endpoint = useCache ? '/arxiv/papers/cached' : '/arxiv/papers';
      const timeout = useCache ? 5000 : 20000; // 缓存查询快，直接获取需要更长时间

      // 根据天数动态设置论文显示数量
      let paperLimit = 20; // 默认3天显示20篇
      if (currentDays === 7) {
        paperLimit = 50;
      } else if (currentDays === 14) {
        paperLimit = 70;
      } else if (currentDays === 30) {
        paperLimit = 100;
      }

      console.log(`Fetching papers for ${currentDays} days using ${useCache ? 'cache' : 'ArXiv Agent'}, limit: ${paperLimit}`);

      const response = await axios.get(`${config.API_BASE_URL}${endpoint}`, {
        params: {
          limit: paperLimit,
          days: currentDays,
          user_interests: interests ? interests.join(',') : undefined
        },
        timeout: timeout,
      });

      let papers = response.data.papers || [];
      console.log('Received papers:', papers.length);
      if (papers.length > 0) {
        console.log('First paper final_score:', papers[0].final_score);
        console.log('First paper has scores:', papers[0].scores);

        // 按分数从高到低排序
        papers = papers.sort((a, b) => (b.final_score || 0) - (a.final_score || 0));
        console.log('Sorted papers - Top score:', papers[0]?.final_score);
        console.log('Sorted papers - Bottom score:', papers[papers.length - 1]?.final_score);
      }
      setPapers(papers);

      const initialDetails = {};
      papers.forEach((paper, idx) => {
        if (paper.analysis) {
          initialDetails[idx] = paper.analysis;
        }
      });
      setPaperDetails(initialDetails);
    } catch (err) {
      setError('获取论文失败: ' + (err.response?.data?.detail || err.message));
    } finally {
      setLoading(false);
    }
  };

  const handleInterestConfirm = (interests) => {
    setUserInterests(interests);
    setShowSelector(false);
    fetchPapers(interests);
  };

  const handleSkip = () => {
    setShowSelector(false);
    fetchPapers();
  };

  const handleChangeInterests = () => {
    setShowSelector(true);
  };

  const formatDate = (dateString) => {
    if (!dateString) return 'N/A';
    const date = new Date(dateString);
    // 使用UTC时间格式化，避免时区转换导致的日期显示错误
    return date.getUTCFullYear() + '/' +
           String(date.getUTCMonth() + 1).padStart(2, '0') + '/' +
           String(date.getUTCDate()).padStart(2, '0');
  };

  const toggleAbstract = (index) => {
    setExpandedAbstracts(prev => ({
      ...prev,
      [index]: !prev[index]
    }));
  };

  const toggleDetails = async (index, paper) => {
    setSelectedPaper(paper);
    setSelectedPaperIndex(index);
    setModalOpen(true);

    // 如果已经有缓存的详细信息，直接使用
    if (paperDetails[index]) {
      setLoadingDetails(false);
      return;
    }

    // 如果论文对象已经包含分析结果，直接缓存
    if (paper.analysis) {
      setPaperDetails(prev => ({
        ...prev,
        [index]: paper.analysis
      }));
      setLoadingDetails(false);
      return;
    }

    // 否则，调用API获取详细信息
    setLoadingDetails(true);
    try {
      const response = await axios.post(`${config.API_BASE_URL}/arxiv/paper/analyze`, {
        title: paper.title,
        abstract: paper.abstract,
        authors: paper.authors
      });

      if (response.data.success) {
        setPaperDetails(prev => ({
          ...prev,
          [index]: response.data.analysis
        }));
      } else {
        setPaperDetails(prev => ({
          ...prev,
          [index]: '分析失败，请稍后重试'
        }));
      }
    } catch (err) {
      console.error('获取论文详细信息失败:', err);
      setPaperDetails(prev => ({
        ...prev,
        [index]: '获取详细信息失败: ' + (err.response?.data?.detail || err.message)
      }));
    } finally {
      setLoadingDetails(false);
    }
  };

  const closeModal = () => {
    setModalOpen(false);
    setSelectedPaper(null);
    setSelectedPaperIndex(null);
    setModalLanguage('zh'); // 重置为中文
  };

  const handleFavorite = async (paper, index) => {
    const arxivId = paper.id || paper.arxiv_id || `paper_${index}`;

    // 检查是否已收藏
    if (favoritePapers.has(arxivId)) {
      alert('该论文已在收藏夹中');
      return;
    }

    setFavoritingPaper(arxivId);

    try {
      const response = await axios.post(`${config.API_BASE_URL}/favorites`, {
        arxiv_id: arxivId,
        title: paper.title,
        authors: paper.authors,
        abstract: paper.abstract,
        categories: paper.categories?.[0] || paper.categories,
        published: paper.published,
        updated: paper.updated,
        pdf_url: paper.pdf_url,
        entry_id: paper.entry_id,
        scores: paper.scores,
        final_score: paper.final_score,
        analysis: paperDetails[index] || null
      });

      if (response.data.success) {
        setFavoritePapers(prev => new Set([...prev, arxivId]));
        alert('收藏成功！');
      } else {
        alert(response.data.message || '收藏失败');
      }
    } catch (err) {
      console.error('收藏失败:', err);
      alert(err.response?.data?.detail || '收藏失败，请重试');
    } finally {
      setFavoritingPaper(null);
    }
  };

  const handleAutoReload = async () => {
    setIsReloading(true);

    try {
      console.log('开始自动reload流程...');

      // 步骤1: 刷新ArXiv Agent缓存
      console.log('步骤1: 刷新ArXiv Agent缓存...');
      const arxivResponse = await axios.post(`${config.ARXIV_AGENT_URL}/refresh`, {}, {
        timeout: config.TIMEOUTS.ARXIV_REFRESH,
        headers: {
          'Content-Type': 'application/json'
        }
      });
      console.log('ArXiv Agent缓存刷新成功:', arxivResponse.data);

      // 步骤2: 更新论文缓存到数据库
      console.log('步骤2: 更新论文缓存到数据库...');
      const cacheResponse = await axios.post(`${config.API_BASE_URL}/admin/cache/update`, {}, {
        timeout: config.TIMEOUTS.ARXIV_REFRESH,
        headers: {
          'Content-Type': 'application/json'
        }
      });
      console.log('数据库缓存更新成功:', cacheResponse.data);

      // 步骤3: 重新获取论文数据
      console.log('步骤3: 重新获取论文数据...');
      await fetchPapers(userInterests);

      alert(`✅ 自动reload完成！\n` +
            `• ArXiv Agent: ${arxivResponse.data.papers_count || '未知'} 篇论文已刷新\n` +
            `• 数据库: ${cacheResponse.data.cached_count || '未知'} 篇高分论文已缓存\n` +
            `• 前端界面已更新`);

    } catch (error) {
      console.error('自动reload失败:', error);
      let errorMessage = '❌ 自动reload失败！\n\n';

      if (error.response) {
        // 显示详细的HTTP错误信息
        const url = error.config?.url || 'unknown';
        const status = error.response.status;
        const data = error.response.data || {};

        if (url.includes('8753')) {
          errorMessage += `ArXiv Agent服务异常:\n`;
          errorMessage += `• 状态码: ${status}\n`;
          errorMessage += `• 错误信息: ${data.detail || data.message || error.message}\n`;
          errorMessage += `• 服务地址: ${url}`;
        } else if (url.includes('8627')) {
          errorMessage += `数据库更新异常:\n`;
          errorMessage += `• 状态码: ${status}\n`;
          errorMessage += `• 错误信息: ${data.detail || data.message || error.message}\n`;
          errorMessage += `• 服务地址: ${url}`;
        }
      } else if (error.code === 'ECONNABORTED') {
        errorMessage += `请求超时！\n\n`;
        errorMessage += `可能原因:\n`;
        errorMessage += `• ArXiv Agent正在处理大量论文\n`;
        errorMessage += `• 网络连接不稳定\n`;
        errorMessage += `建议: 稍后重试或检查服务状态`;
      } else if (error.code === 'ECONNREFUSED') {
        errorMessage += `连接被拒绝！\n\n`;
        errorMessage += `可能原因:\n`;
        errorMessage += `• ArXiv Agent服务未启动\n`;
        errorMessage += `• 端口8753不可访问\n`;
        errorMessage += `建议: 检查ArXiv Agent服务状态`;
      } else {
        errorMessage += `网络错误: ${error.message}\n`;
        errorMessage += `错误代码: ${error.code || 'unknown'}`;
      }

      alert(errorMessage);
    } finally {
      setIsReloading(false);
    }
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
    responsive: true,
    maintainAspectRatio: false,
    scales: {
      r: {
        angleLines: { display: true },
        suggestedMin: 0,
        suggestedMax: 100,
        ticks: { stepSize: 20 },
        pointLabels: { font: { size: 10 } }
      }
    },
    plugins: {
      legend: { display: false }
    }
  };

  // 如果需要显示主题选择器
  if (showSelector) {
    return (
      <InterestSelector
        onConfirm={handleInterestConfirm}
        onSkip={handleSkip}
      />
    );
  }

  return (
    <div className="reference-papers">
      <div className="reference-header">
        <div>
          <h2>📚 ArXiv高分参考论文</h2>
          <p>
            {userInterests && userInterests.length > 0
              ? `已选择 ${userInterests.length} 个兴趣主题，论文已按相关性排序`
              : '来自ArXiv Agent的高质量论文推荐'}
            {' · '}
            <span style={{color: '#667eea', fontWeight: 500}}>
              {days === 3 ? '最新论文' : `最近${days}天`}
            </span>
          </p>
        </div>
        <div className="header-actions">
          <div className="time-selector-wrapper">
            <label style={{marginRight: '8px', fontWeight: 500}}>时间跨度：</label>
            <select
              className="time-selector-dropdown"
              value={days}
              onChange={(e) => {
                const newDays = parseInt(e.target.value);
                setDays(newDays);
                fetchPapers(userInterests, newDays);
              }}
              disabled={loading}
            >
              <option value={3}>最新论文</option>
              <option value={7}>最近7天</option>
              <option value={14}>最近14天</option>
              <option value={30}>最近30天</option>
            </select>
          </div>
          <button className="change-interests-button" onClick={handleChangeInterests}>
            {userInterests && userInterests.length > 0 ? '🎯 修改兴趣' : '🎯 选择兴趣'}
          </button>
          <button
            className="auto-reload-button"
            onClick={handleAutoReload}
            disabled={loading || isReloading}
            title="自动刷新ArXiv Agent缓存并更新数据库"
          >
            {isReloading ? '🔄 自动更新中...' : '⚡ 自动reload'}
          </button>
        </div>
      </div>

      {error && (
        <div className="error-box">
          {error}
        </div>
      )}

      {loading ? (
        <div className="loading-container">
          <div className="spinner"></div>
          <p>加载中...</p>
        </div>
      ) : (
        <div className="papers-grid">
          {papers.length === 0 ? (
            <div className="empty-state">
              <p>暂无论文数据</p>
              <p className="hint">请确保ArXiv Agent服务正在运行</p>
            </div>
          ) : (
            papers.map((paper, index) => (
              <div key={paper.id || index} className="paper-card">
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
                        {paper.authors.slice(0, 3).join(', ')}
                        {paper.authors.length > 3 && ` et al.`}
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
                      {paper.categories && paper.categories.length > 0 && (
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
                        className="action-button favorite-button"
                        onClick={() => handleFavorite(paper, index)}
                        disabled={favoritingPaper === (paper.id || paper.arxiv_id || `paper_${index}`)}
                      >
                        {favoritingPaper === (paper.id || paper.arxiv_id || `paper_${index}`)
                          ? '收藏中...'
                          : favoritePapers.has(paper.id || paper.arxiv_id || `paper_${index}`)
                          ? '⭐ 已收藏'
                          : '⭐ 收藏'}
                      </button>
                      {(paper.entry_id || paper.html_url) && (
                        <a
                          href={paper.entry_id || paper.html_url}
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
            ))
          )}
        </div>
      )}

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
                  {selectedPaper.authors.slice(0, 5).join(', ')}
                  {selectedPaper.authors.length > 5 && ` et al.`}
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

              {loadingDetails ? (
                <div className="modal-loading">
                  <div className="spinner-small"></div>
                  <p>正在分析论文...</p>
                </div>
              ) : paperDetails[selectedPaperIndex] ? (
                <div className="modal-details">
                  {/* 摘要部分：可切换中英文 */}
                  {modalLanguage === 'zh' ? (
                    // 显示中文摘要部分
                    <ReactMarkdown
                      remarkPlugins={[remarkGfm, remarkMath]}
                      rehypePlugins={[rehypeKatex]}
                    >
                      {paperDetails[selectedPaperIndex].split('## 💡 核心创新')[0]}
                    </ReactMarkdown>
                  ) : (
                    // 显示英文摘要
                    selectedPaper.abstract ? (
                      <div style={{
                        width: '100%',
                        maxWidth: '100%',
                        marginBottom: '25px',
                        boxSizing: 'border-box'
                      }}>
                        <h2 style={{
                          color: '#667eea',
                          marginBottom: '15px',
                          fontSize: '20px',
                          fontWeight: 'bold',
                          width: '100%'
                        }}>
                          📄 Abstract
                        </h2>
                        <p style={{
                          color: '#333',
                          width: '100%',
                          maxWidth: '100%',
                          margin: 0,
                          marginBottom: '1rem',
                          lineHeight: '1.8',
                          fontSize: '15px',
                          textAlign: 'justify',
                          boxSizing: 'border-box',
                          display: 'block',
                          wordWrap: 'break-word',
                          overflowWrap: 'break-word'
                        }}>
                          {selectedPaper.abstract.replace(/\n/g, ' ')}
                        </p>
                      </div>
                    ) : (
                      <div style={{ marginBottom: '25px', color: '#999' }}>
                        <p>No English abstract available</p>
                      </div>
                    )
                  )}

                  {/* 其他部分：始终显示（核心创新、学术意义、潜在局限） */}
                  {paperDetails[selectedPaperIndex].includes('## 💡 核心创新') && (
                    <ReactMarkdown
                      remarkPlugins={[remarkGfm, remarkMath]}
                      rehypePlugins={[rehypeKatex]}
                    >
                      {'## 💡 核心创新' + paperDetails[selectedPaperIndex].split('## 💡 核心创新')[1]}
                    </ReactMarkdown>
                  )}
                </div>
              ) : (
                <div className="modal-loading">
                  <p>加载中...</p>
                </div>
              )}
            </div>

            <div className="modal-footer">
              {selectedPaper.entry_id && (
                <a
                  href={selectedPaper.entry_id}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="modal-button"
                >
                  🔗 arXiv 链接
                </a>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default ReferencePapers;
