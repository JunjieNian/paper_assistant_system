import React, { useState, useEffect, useCallback } from 'react';
import './App.css';
import Auth from './components/Auth';
import HomePage from './components/HomePage';
import WritingWorkshop from './components/WritingWorkshop';
import AnalysisResults from './components/AnalysisResults';
import ReferencePapers from './components/ReferencePapers';
import Favorites from './components/Favorites';
import Settings from './components/Settings';
import axios from 'axios';

const API_BASE_URL = process.env.REACT_APP_API_BASE_URL || 'http://localhost:8627';

// 配置axios默认headers
axios.interceptors.request.use((config) => {
  const token = localStorage.getItem('token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

function App() {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [user, setUser] = useState(null);
  const [currentView, setCurrentView] = useState('home');
  const [fileId, setFileId] = useState(null);
  const [analysisData, setAnalysisData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settings, setSettings] = useState({
    scoringMethod: 'text',
    textModel: 'glm-4',
    visionModel: 'glm-4.5v',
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

  // 检查登录状态
  useEffect(() => {
    const token = localStorage.getItem('token');
    const savedUser = localStorage.getItem('user');

    if (token && savedUser) {
      setUser(JSON.parse(savedUser));
      setIsAuthenticated(true);
    }
  }, []);

  const handleFileUpload = async (file) => {
    setLoading(true);
    setError(null);

    try {
      const formData = new FormData();
      formData.append('file', file);

      // 根据文件类型选择上传端点
      let uploadEndpoint;
      if (file.name.endsWith('.zip')) {
        uploadEndpoint = `${API_BASE_URL}/upload/project`;
      } else if (file.name.endsWith('.pdf')) {
        uploadEndpoint = `${API_BASE_URL}/upload/pdf`;
      } else {
        uploadEndpoint = `${API_BASE_URL}/upload/latex`;
      }

      const response = await axios.post(uploadEndpoint, formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      });

      const uploadedFileId = response.data.file_id;
      setFileId(uploadedFileId);

      if (file.name.endsWith('.pdf')) {
        setAnalysisData(response.data);
        setCurrentView('results');
        setLoading(false);
        return uploadedFileId;
      }

      setLoading(false);
      return uploadedFileId;
    } catch (err) {
      setError('上传失败: ' + (err.response?.data?.detail || err.message));
      setLoading(false);
      throw err;
    }
  };

  const handleAnalyze = useCallback(
    async (uploadedFileId, useReferencePapers = true, referenceCount = 10) => {
      setLoading(true);
      setError(null);

      try {
        const targetFileId = uploadedFileId || fileId;
        if (!targetFileId) {
          throw new Error('缺少文件ID，无法执行分析');
        }

        // 构建请求参数
        const requestData = {
          use_reference_papers: useReferencePapers,
          reference_count: referenceCount,
          text_model: settings.textModel,
        };

        if (settings.scoringMethod === 'vision') {
          requestData.use_vision = true;
          requestData.vision_model = settings.visionModel;
        }

        const response = await axios.post(
          `${API_BASE_URL}/analyze/${targetFileId}`,
          requestData
        );

        setAnalysisData(response.data);
        setCurrentView('results');
      } catch (err) {
        setError('分析失败: ' + (err.response?.data?.detail || err.message));
        throw err;
      } finally {
        setLoading(false);
      }
    },
    [fileId, settings.textModel, settings.scoringMethod, settings.visionModel]
  );

  const handleNewUpload = () => {
    setFileId(null);
    setAnalysisData(null);
    setCurrentView('upload');
    setError(null);
    setLoading(false);  // 重置loading状态，防止卡住
  };

  const handleLogin = (userData, token) => {
    setUser(userData);
    setIsAuthenticated(true);
  };

  const handleLogout = () => {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    setUser(null);
    setIsAuthenticated(false);
    setCurrentView('home');
    setFileId(null);
    setAnalysisData(null);
  };

  // 如果未登录，显示登录页面
  if (!isAuthenticated) {
    return <Auth onLogin={handleLogin} />;
  }

  const toggleTheme = () => {
    const root = document.documentElement;
    const current = root.getAttribute('data-theme');
    if (current === 'dark') root.removeAttribute('data-theme');
    else root.setAttribute('data-theme', 'dark');
  };

  return (
    <div className="App">
      <header className="App-header">
        <div className="header-content">
          <div className="header-title">
            <h1>📝 Paper Writing Assistant</h1>
            <p>论文辅助写作系统 - 基于ArXiv高分论文的智能评分</p>
          </div>
          <div className="user-section">
            <nav className="nav-tabs">
              <button
                className={currentView === 'home' ? 'active' : ''}
                onClick={() => setCurrentView('home')}
              >
                🏠 主页
              </button>
              <button
                className={currentView === 'upload' ? 'active' : ''}
                onClick={() => {
                  setCurrentView('upload');
                  setLoading(false);
                }}
              >
                🛠️ 写作工具台
              </button>
              <button
                className={currentView === 'results' ? 'active' : ''}
                onClick={() => setCurrentView('results')}
                disabled={!analysisData}
              >
                分析结果
              </button>
              <button
                className={currentView === 'references' ? 'active' : ''}
                onClick={() => setCurrentView('references')}
              >
                参考论文
              </button>
              <button
                className={currentView === 'favorites' ? 'active' : ''}
                onClick={() => setCurrentView('favorites')}
              >
                我的收藏
              </button>
            </nav>
            <span className="welcome-text">欢迎, {user?.username}</span>
            <button className="logout-button" onClick={handleLogout}>
              退出登录
            </button>
            <button className="theme-toggle" onClick={() => setSettingsOpen(true)} title="评分设置">
              ⚙️
            </button>
            <button className="theme-toggle" onClick={toggleTheme} title="切换主题">
              🌓
            </button>
          </div>
        </div>
      </header>

      <main className="main-content">
        {error && (
          <div className="error-message">
            <strong>错误:</strong> {error}
            <button onClick={() => setError(null)}>×</button>
          </div>
        )}

        {loading && (
          <div className="loading-overlay">
            <div className="spinner"></div>
            <p>处理中...</p>
          </div>
        )}

        {currentView === 'home' && (
          <HomePage
            onNavigate={setCurrentView}
            user={user}
          />
        )}

        {currentView === 'upload' && (
          <WritingWorkshop
            onFileUpload={handleFileUpload}
            onAnalyze={handleAnalyze}
            loading={loading}
          />
        )}

        {currentView === 'results' && analysisData && (
          <AnalysisResults
            data={analysisData}
            onNewUpload={handleNewUpload}
          />
        )}

        {currentView === 'references' && (
          <ReferencePapers />
        )}

        {currentView === 'favorites' && (
          <Favorites />
        )}
      </main>

      <footer className="App-footer">
        <p>© 2024 Paper Writing Assistant | Powered by ArXiv Agent</p>
      </footer>

      {/* 设置对话框 */}
      <Settings
        isOpen={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        onSave={(newSettings) => {
          setSettings(newSettings);
        }}
      />
    </div>
  );
}

export default App;
