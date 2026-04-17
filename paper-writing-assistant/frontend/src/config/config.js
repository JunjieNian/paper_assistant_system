// 配置管理
// 根据环境变量自动获取配置

export const config = {
  // API配置
  API_BASE_URL: process.env.REACT_APP_API_BASE_URL || 'http://localhost:8627',
  ARXIV_AGENT_URL: process.env.REACT_APP_ARXIV_AGENT_URL || 'http://localhost:8753',
  FRONTEND_URL: process.env.REACT_APP_FRONTEND_URL || 'http://localhost:3000',

  // 数据库配置
  DB_HOST: process.env.REACT_APP_DB_HOST || 'localhost',
  DB_PORT: parseInt(process.env.REACT_APP_DB_PORT) || 5432,

  // 环境配置
  ENV: process.env.REACT_APP_ENV || 'development',
  LOG_LEVEL: process.env.REACT_APP_LOG_LEVEL || 'debug',

  // 超时配置
  TIMEOUTS: {
    API_REQUEST: 10000,
    ARXIV_REFRESH: 120000,
    PAPER_ANALYSIS: 30000
  },

  // 分页配置
  PAGINATION: {
    DEFAULT_LIMIT: 20,
    MAX_LIMIT: 100
  },

  // 评分配置
  SCORING: {
    DEFAULT_DAYS: 3,
    MAX_DAYS: 30
  }
};

// 调试信息
if (config.ENV === 'development') {
  console.log('🔧 配置信息:', {
    API_BASE_URL: config.API_BASE_URL,
    ARXIV_AGENT_URL: config.ARXIV_AGENT_URL,
    FRONTEND_URL: config.FRONTEND_URL,
    ENV: config.ENV
  });
}

export default config;