// src/components/PaperCard.js
import React from 'react';
import './PaperCard.css';

export default function PaperCard({ paper, rank }) {
  const { title, authors = [], summary, published, pdf_url, final_score, scores } = paper;

  const formatDate = (s) => {
    if (!s) return '';
    const d = new Date(s);
    // 使用UTC时间格式化，避免时区转换导致的日期显示错误
    return d.getUTCFullYear() + '/' +
           String(d.getUTCMonth() + 1).padStart(2, '0') + '/' +
           String(d.getUTCDate()).padStart(2, '0');
  };

  return (
    <article className="paper-card card">
      <header className="paper-head">
        <div className="rank">#{rank}</div>
        <a className="paper-title" href={pdf_url} target="_blank" rel="noreferrer">{title || '未命名论文'}</a>
      </header>

      <div className="paper-meta">
        <span className="badge" title="发布日期">📅 {formatDate(published)}</span>
        {final_score != null && (
          <span className="badge accent" title="综合评分">⭐ {(final_score * 100).toFixed(0)}</span>
        )}
        {authors.length > 0 && (
          <span className="badge" title="作者数量">👤 {authors.length} 位作者</span>
        )}
      </div>

      {summary && <p className="paper-summary line-clamp-3">{summary}</p>}

      {scores && (
        <div className="paper-scores">
          {[
            { key: 'architecture_primitive', label: '体系架构', className: 'architecture' },
            { key: 'alignment_posttrain', label: '对齐范式', className: 'alignment' },
            { key: 'reasoning_method', label: '推理方法', className: 'reasoning' },
            { key: 'engineering_practicality', label: '工程可用', className: 'engineering' },
          ].map(({ key, label, className }) => {
            const v = (scores?.[key] ?? 0) * 100;
            return (
              <div key={key} className="score-row">
                <span className="score-label">{label}</span>
                <div className="progress">
                  <div className={`progress-bar ${className}`} style={{ width: `${v}%` }} />
                </div>
                <span className="score-val">{Math.round(v)}</span>
              </div>
            );
          })}
        </div>
      )}

      <footer className="paper-actions">
        <a className="btn btn-primary" href={pdf_url} target="_blank" rel="noreferrer">打开 PDF</a>
      </footer>
    </article>
  );
}
