import React, { useState } from 'react';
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
import './AnalysisResults.css';
import PaperViewer from './PaperViewer';

ChartJS.register(
  RadialLinearScale,
  PointElement,
  LineElement,
  Filler,
  Tooltip,
  Legend
);

function AnalysisResults({ data, onNewUpload }) {
  const { scores, final_score, grade, strengths, weaknesses, suggestions, paper_info, detailed_analysis, file_id } = data;
  const [showViewer, setShowViewer] = useState(false);

  // 新的6维度评分体系
  const newDimensionNames = {
    architecture_primitive: '架构基础',
    alignment_posttrain: '对齐训练',
    reasoning_method: '推理方法',
    engineering_practicality: '工程实用',
    evidence_repro: '可重现性',
    responsibility_fairness: '责任公平'
  };

  // 旧的5维度评分体系（向后兼容）
  const oldDimensionNames = {
    novelty: '新颖度',
    rigor: '严谨度',
    clarity: '清晰度',
    completeness: '完整性',
    impact: '影响力'
  };

  // 检测评分系统类型并使用对应的维度名称
  const isNewScoringSystem = scores.architecture_primitive !== undefined || scores.alignment_posttrain !== undefined;
  const dimensionNames = isNewScoringSystem ? newDimensionNames : oldDimensionNames;

  // 调试信息
  console.log('评分数据:', scores);
  console.log('使用评分系统:', isNewScoringSystem ? '新6维度' : '旧5维度');

  // 准备雷达图数据
  const radarData = {
    labels: Object.values(dimensionNames),
    datasets: [
      {
        label: '论文评分',
        data: Object.keys(dimensionNames).map(key => (scores[key] || 0) * 100),
        backgroundColor: 'rgba(102, 126, 234, 0.2)',
        borderColor: 'rgba(102, 126, 234, 1)',
        borderWidth: 2,
        pointBackgroundColor: 'rgba(102, 126, 234, 1)',
        pointBorderColor: '#fff',
        pointHoverBackgroundColor: '#fff',
        pointHoverBorderColor: 'rgba(102, 126, 234, 1)',
      },
    ],
  };

  const radarOptions = {
    scales: {
      r: {
        angleLines: {
          display: true,
        },
        suggestedMin: 0,
        suggestedMax: 100,
        ticks: {
          stepSize: 20,
        },
      },
    },
    plugins: {
      legend: {
        display: false,
      },
    },
  };

  const getGradeColor = (grade) => {
    if (grade.startsWith('A')) return '#4CAF50';
    if (grade.startsWith('B')) return '#2196F3';
    return '#FF9800';
  };

  const getPriorityColor = (priority) => {
    switch (priority) {
      case 'high': return '#f44336';
      case 'medium': return '#ff9800';
      case 'low': return '#4caf50';
      default: return '#999';
    }
  };

  return (
    <div className="analysis-results">
      <div className="results-header">
        <h2>📊 论文分析结果</h2>
        <div className="header-buttons">
          <button
            className="view-paper-button"
            onClick={() => setShowViewer(!showViewer)}
          >
            {showViewer ? '📊 查看分析' : '📄 查看论文'}
          </button>
          <button className="new-upload-button" onClick={onNewUpload}>
            📤 上传新论文
          </button>
        </div>
      </div>

      {showViewer ? (
        <PaperViewer fileId={file_id} analysisData={data} />
      ) : (
        <>


      <div className="results-grid">
        {/* 总分卡片 */}
        <div className="score-card">
          <h3>总体评分</h3>
          <div className="final-score" style={{ color: getGradeColor(grade) }}>
            {(final_score * 100).toFixed(1)}
          </div>
          <div className="grade" style={{ background: getGradeColor(grade) }}>
            {grade}
          </div>
          <div className="quality-level">
            评分方法: {detailed_analysis.scoring_system === 'glm4_6_dimension' ? 'GLM-4智能评分' : '规则评分'}
          </div>
        </div>

        {/* 雷达图 */}
        <div className="radar-card">
          <h3>各维度评分</h3>
          <div className="radar-container">
            <Radar data={radarData} options={radarOptions} />
          </div>
        </div>

        {/* 论文信息 */}
        <div className="paper-info-card">
          <h3>📄 论文信息</h3>
          <div className="info-grid">
            <div className="info-item">
              <span className="info-label">标题:</span>
              <span className="info-value">{paper_info.title}</span>
            </div>
            <div className="info-item">
              <span className="info-label">字数:</span>
              <span className="info-value">{paper_info.word_count}</span>
            </div>
            <div className="info-item">
              <span className="info-label">章节数:</span>
              <span className="info-value">{paper_info.sections_count}</span>
            </div>
            <div className="info-item">
              <span className="info-label">图片:</span>
              <span className="info-value">{paper_info.figures}</span>
            </div>
            <div className="info-item">
              <span className="info-label">表格:</span>
              <span className="info-value">{paper_info.tables}</span>
            </div>
            <div className="info-item">
              <span className="info-label">参考文献:</span>
              <span className="info-value">{paper_info.references}</span>
            </div>
          </div>
        </div>

        {/* 详细分数 */}
        <div className="scores-detail-card">
          <h3>📈 详细分数</h3>
          {Object.keys(dimensionNames).map(key => {
            const value = scores[key] || 0;
            return (
              <div key={key} className="score-bar-container">
                <div className="score-bar-label">
                  <span>{dimensionNames[key]}</span>
                  <span className="score-value">{(value * 100).toFixed(0)}</span>
                </div>
                <div className="score-bar">
                  <div
                    className="score-bar-fill"
                    style={{ width: `${value * 100}%` }}
                  ></div>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* 优势和劣势 */}
      <div className="strengths-weaknesses">
        <div className="strengths-card">
          <h3>✅ 优势</h3>
          {strengths && strengths.length > 0 ? (
            <ul>
              {strengths.map((strength, index) => (
                <li key={index}>{strength}</li>
              ))}
            </ul>
          ) : (
            <p className="empty-message">暂无突出优势</p>
          )}
        </div>

        <div className="weaknesses-card">
          <h3>⚠️ 需要改进</h3>
          {weaknesses && weaknesses.length > 0 ? (
            <ul>
              {weaknesses.map((weakness, index) => (
                <li key={index}>{weakness}</li>
              ))}
            </ul>
          ) : (
            <p className="empty-message">各方面表现良好</p>
          )}
        </div>
      </div>

      {/* 改进建议 */}
      <div className="suggestions-section">
        <h3>💡 改进建议</h3>
        <div className="suggestions-grid">
          {suggestions && suggestions.map((suggestion, index) => (
            <div key={index} className="suggestion-card">
              <div className="suggestion-header">
                <span className="suggestion-category">{suggestion.category}</span>
                <span
                  className="suggestion-priority"
                  style={{ background: getPriorityColor(suggestion.priority) }}
                >
                  {suggestion.priority === 'high' ? '高优先级' :
                   suggestion.priority === 'medium' ? '中优先级' : '低优先级'}
                </span>
              </div>
              <p className="suggestion-text">{suggestion.suggestion}</p>
              <p className="suggestion-details">{suggestion.details}</p>
            </div>
          ))}
        </div>
      </div>
        </>
      )}
    </div>
  );
}

export default AnalysisResults;
