// src/App.js
import React, { useState, useEffect } from 'react';
import axios from 'axios';
import PaperCard from './components/PaperCard';
import Settings from './components/Settings';
import './App.css';

const API_BASE = process.env.REACT_APP_API_URL || 'http://localhost:8753';
const TIME_OPTIONS = [
  { value: 1, label: '最新论文' },
  { value: 7, label: '近 7 天' },
  { value: 14, label: '近 14 天' },
  { value: 30, label: '近 30 天' },
];

export default function App() {
  const [papers, setPapers] = useState([]);
  const [loading, setLoading] = useState(false);
  const [days, setDays] = useState(7);
  const [total, setTotal] = useState(0);
  const [lastUpdate, setLastUpdate] = useState(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settings, setSettings] = useState({
    scoringMethod: 'text',
    textModel: 'glm-4',
    visionModel: 'glm-4.5v',
  });

  // 从localStorage加载设置
  useEffect(() => {
    try {
      const saved = localStorage.getItem('arxiv_settings');
      if (saved) {
        const parsed = JSON.parse(saved);
        setSettings(prev => ({ ...prev, ...parsed }));
      }
    } catch (e) {
      console.error('加载设置失败:', e);
    }
  }, []);

  const fetchPapers = async (span) => {
    setLoading(true);
    try {
      // 构建API参数
      const params = {
        days: span,
        limit: 50,
      };

      // 添加模型和评分方法参数
      if (settings.scoringMethod === 'vision') {
        params.use_vision = true;
        params.vision_model = settings.visionModel;
      }
      params.text_model = settings.textModel;

      const { data } = await axios.get(`${API_BASE}/papers/daily`, { params });
      const list = data?.papers || [];
      setPapers(list);
      setTotal(data?.total ?? list.length);
      setLastUpdate(data?.last_update || null);
    } catch (e) {
      console.error('获取论文失败:', e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchPapers(days); }, [days, settings]);

  const toggleTheme = () => {
    const root = document.documentElement;
    const current = root.getAttribute('data-theme');
    if (current === 'dark') root.removeAttribute('data-theme');
    else root.setAttribute('data-theme', 'dark');
  };

  return (
    <div className="app-root">
      {/* 顶栏 */}
      <header className="header">
        <div className="header-inner container">
          <div className="brand">
            <div className="brand-mark" />
            <div>
              <div style={{ fontSize: 16, fontWeight: 700 }}>ArXiv Paper Agent</div>
              <div style={{ fontSize: 12, color: 'var(--muted)' }}>高分论文 · 智能推荐</div>
            </div>
          </div>

          <div style={{ display:'flex', alignItems:'center', gap:12 }}>
            <div className="segmented" role="tablist" aria-label="时间范围">
              {TIME_OPTIONS.map(o => (
                <button
                  key={o.value}
                  role="tab"
                  className={days === o.value ? 'active' : ''}
                  onClick={() => setDays(o.value)}
                >
                  {o.label}
                </button>
              ))}
            </div>
            <button className="settings-btn" onClick={() => setSettingsOpen(true)} title="评分设置">
              ⚙️
            </button>
            <button className="theme-toggle" onClick={toggleTheme} title="切换主题">🌓</button>
          </div>
        </div>
      </header>

      {/* 内容区 */}
      <main className="container">
        <section className="card" style={{ padding: 16, marginBottom: 16, marginTop: 16 }}>
          <div style={{ display:'flex', flexWrap:'wrap', gap:12, alignItems:'center' }}>
            <span className="stat" title="结果数量">📚 <b>{total}</b> 篇</span>
            {lastUpdate && (
              <span className="stat" title="最后更新">
                ⏱ {new Date(lastUpdate).toLocaleString('zh-CN', {
                  month: '2-digit',
                  day: '2-digit',
                  hour: '2-digit',
                  minute: '2-digit'
                })}
              </span>
            )}
            <span className="badge accent">时间窗：{TIME_OPTIONS.find(x=>x.value===days)?.label}</span>
            <span className="badge">
              {settings.scoringMethod === 'vision' ? '🎨 视觉评分' : '📝 文本评分'}
            </span>
            {settings.scoringMethod === 'vision' && (
              <span className="badge">{settings.visionModel}</span>
            )}
          </div>
        </section>

        {loading ? (
          <section className="grid">
            {Array.from({ length: 6 }).map((_,i) => (
              <div key={i} className="card" style={{ padding: 24 }}>
                <div style={{ height: 18, width: '65%', background:'var(--border)', borderRadius:8, marginBottom:14 }} />
                <div style={{ height: 14, width: '85%', background:'var(--border)', borderRadius:8, marginBottom:10 }} />
                <div style={{ height: 14, width: '80%', background:'var(--border)', borderRadius:8 }} />
              </div>
            ))}
          </section>
        ) : papers.length === 0 ? (
          <section className="card" style={{ padding: 48, textAlign: 'center' }}>
            <div style={{ color: 'var(--muted)', marginBottom: 16 }}>暂无论文数据</div>
            <button className="btn btn-primary" onClick={() => fetchPapers(days)}>刷新</button>
          </section>
        ) : (
          <section className="grid">
            {papers.map((paper, idx) => (
              <PaperCard key={`${paper.arxiv_id}-${idx}`} paper={paper} rank={idx + 1} />
            ))}
          </section>
        )}
      </main>

      <footer className="footer">© 2025 ArXiv Paper Agent</footer>

      {/* 设置对话框 */}
      <Settings
        isOpen={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        onSave={(newSettings) => {
          setSettings(newSettings);
          // useEffect会自动重新获取论文，无需手动调用
        }}
      />
    </div>
  );
}
