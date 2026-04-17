import React, { useEffect, useRef, useState } from 'react';
import * as pdfjsLib from 'pdfjs-dist';
import 'pdfjs-dist/web/pdf_viewer.css'; // 导入PDF.js官方样式（包含文本层样式）
import './PDFViewer.css';

// 配置 PDF.js worker (使用 public 目录中的本地文件)
pdfjsLib.GlobalWorkerOptions.workerSrc = '/pdf.worker.min.mjs';

function PDFViewer({ pdfUrl, onPageClick, onTextSelection, highlightPosition }) {
  const containerRef = useRef(null);
  const [pdfDoc, setPdfDoc] = useState(null);
  const [totalPages, setTotalPages] = useState(0);
  const [scale, setScale] = useState(1.5);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const canvasRefs = useRef([]);
  const highlightRef = useRef(null);
  const isRenderingRef = useRef(false);
  const textLayersRef = useRef([]);

  // 加载 PDF 文档
  useEffect(() => {
    if (!pdfUrl) return;

    // 再次确保 worker 路径正确设置
    pdfjsLib.GlobalWorkerOptions.workerSrc = '/pdf.worker.min.mjs';
    console.log('PDF.js worker set to:', pdfjsLib.GlobalWorkerOptions.workerSrc);

    setLoading(true);
    setError(null);

    // 配置 PDF 加载选项，包括 CMap 支持（用于中文字体）
    const loadingTask = pdfjsLib.getDocument({
      url: pdfUrl,
      cMapUrl: '/cmaps/',
      cMapPacked: true,
    });
    loadingTask.promise
      .then((pdf) => {
        setPdfDoc(pdf);
        setTotalPages(pdf.numPages);
        setLoading(false);
      })
      .catch((err) => {
        console.error('Error loading PDF:', err);
        setError('Failed to load PDF');
        setLoading(false);
      });

    return () => {
      if (pdfDoc) {
        pdfDoc.destroy();
      }
    };
  }, [pdfUrl]);

  // 渲染所有页面
  useEffect(() => {
    if (!pdfDoc || !containerRef.current) return;

    const renderAllPages = async () => {
      // 使用 ref 防止重复渲染
      if (isRenderingRef.current) {
        console.log('[PDFViewer] Already rendering, skipping...');
        return;
      }

      isRenderingRef.current = true;
      console.log('[PDFViewer] Starting page rendering...');

      const container = containerRef.current;
      if (!container) {
        isRenderingRef.current = false;
        return;
      }

      container.innerHTML = ''; // 清空容器
      canvasRefs.current = [];

      for (let pageNum = 1; pageNum <= totalPages; pageNum++) {
        try {
          const page = await pdfDoc.getPage(pageNum);
          const viewport = page.getViewport({ scale });

          // 创建页面容器
          const pageDiv = document.createElement('div');
          pageDiv.className = 'pdf-page';
          pageDiv.setAttribute('data-page-number', pageNum);

          // 创建 canvas
          const canvas = document.createElement('canvas');
          const context = canvas.getContext('2d');
          canvas.height = viewport.height;
          canvas.width = viewport.width;
          canvas.setAttribute('data-page-number', pageNum);

          pageDiv.appendChild(canvas);
          container.appendChild(pageDiv);
          canvasRefs.current[pageNum - 1] = { canvas, viewport };

          // 渲染页面
          const renderContext = {
            canvasContext: context,
            viewport: viewport,
          };
          await page.render(renderContext).promise;

          // 创建文本层使文本可选（使用PDF.js官方类名）
          const textLayerDiv = document.createElement('div');
          textLayerDiv.className = 'textLayer'; // 使用PDF.js官方类名
          textLayerDiv.style.width = `${viewport.width}px`;
          textLayerDiv.style.height = `${viewport.height}px`;

          pageDiv.appendChild(textLayerDiv);

          // 渲染文本层
          try {
            const textContent = await page.getTextContent();
            console.log(`[PDFViewer] Text content for page ${pageNum}:`, textContent.items.length, 'items');

            // 使用 TextLayer 类（PDF.js 导出的正确 API）
            console.log(`[PDFViewer] Creating TextLayer for page ${pageNum}`);
            const textLayer = new pdfjsLib.TextLayer({
              textContentSource: textContent,
              container: textLayerDiv,
              viewport: viewport,
              textDivs: []
            });
            await textLayer.render();

            console.log(`[PDFViewer] Text layer rendered for page ${pageNum}, textLayer children:`, textLayerDiv.children.length);
          } catch (err) {
            console.error(`[PDFViewer] Failed to render text layer for page ${pageNum}:`, err);
          }

          // 点击事件已由统一的mouseup处理，这里不再重复添加
        } catch (err) {
          console.error(`Error rendering page ${pageNum}:`, err);
        }
      }

      isRenderingRef.current = false;
      console.log('[PDFViewer] Page rendering complete');
    };

    renderAllPages();
  }, [pdfDoc, scale, totalPages]);

  // 统一处理文本选择和点击事件 - 必须在PDF渲染完成后注册
  useEffect(() => {
    // 检查所有必要条件
    if (!onTextSelection && !onPageClick) {
      console.log('[PDFViewer] No event handlers provided');
      return;
    }

    if (!containerRef.current) {
      console.log('[PDFViewer] Container not ready');
      return;
    }

    if (!pdfDoc || canvasRefs.current.length === 0) {
      console.log('[PDFViewer] PDF not rendered yet, skipping event registration');
      return;
    }

    console.log('[PDFViewer] All conditions met, registering mouseup event handler');

    const handleMouseUp = (e) => {
      console.log('[PDFViewer] MouseUp event triggered', e.target);

      const selection = window.getSelection();
      const selectedText = selection?.toString().trim();

      console.log('[PDFViewer] Selection info:', {
        selectedText: selectedText,
        length: selectedText?.length || 0
      });

      // 判断是文本选择还是点击（必须有实际选中的文本内容，且不是空白）
      const hasSelection = selectedText && selectedText.length > 5; // 至少5个字符才算真正的选择

      // Find the page div
      let pageDiv = e.target.closest('.pdf-page');
      if (!pageDiv) {
        console.warn('[PDFViewer] Click not on pdf-page');
        return;
      }

      console.log('[PDFViewer] Page div found:', pageDiv);

      const pageNum = parseInt(pageDiv.getAttribute('data-page-number'));
      const pageIndex = pageNum - 1;

      if (pageIndex < 0 || pageIndex >= canvasRefs.current.length) {
        console.warn('[PDFViewer] Invalid page index:', pageIndex);
        return;
      }

      const { canvas, viewport } = canvasRefs.current[pageIndex];
      const rect = canvas.getBoundingClientRect();

      let viewportX, viewportY;

      if (hasSelection) {
        // 文本选择：使用选区中心
        console.log('[PDFViewer] Text selected:', selectedText);
        const range = selection.getRangeAt(0);
        const selectionRect = range.getBoundingClientRect();
        viewportX = selectionRect.left - rect.left + selectionRect.width / 2;
        viewportY = selectionRect.top - rect.top + selectionRect.height / 2;
      } else {
        // 点击：使用点击坐标
        viewportX = e.clientX - rect.left;
        viewportY = e.clientY - rect.top;
      }

      // Convert to PDF coordinates
      const [pdfX, pdfY] = viewport.convertToPdfPoint(viewportX, viewportY);

      if (hasSelection && onTextSelection) {
        console.log('[PDFViewer] Calling onTextSelection with:', {
          page: pageNum,
          x: pdfX,
          y: pdfY,
          text: selectedText
        });
        onTextSelection({
          page: pageNum,
          x: pdfX,
          y: pdfY,
          text: selectedText
        });
        // Clear selection
        selection.removeAllRanges();
      } else if (!hasSelection && onPageClick) {
        console.log(`[PDFViewer] Click: viewport(${viewportX.toFixed(1)}, ${viewportY.toFixed(1)}) -> PDF(${pdfX.toFixed(2)}, ${pdfY.toFixed(2)})`);
        onPageClick({
          page: pageNum,
          x: pdfX,
          y: pdfY,
        });
      }
    };

    const container = containerRef.current;
    container.addEventListener('mouseup', handleMouseUp);
    console.log('[PDFViewer] MouseUp listener added to container');

    return () => {
      console.log('[PDFViewer] Removing mouseup listener');
      if (container) {
        container.removeEventListener('mouseup', handleMouseUp);
      }
    };
  }, [onTextSelection, onPageClick, pdfDoc, canvasRefs.current.length]);

  // 高亮指定位置
  useEffect(() => {
    console.log('[PDFViewer] Highlight effect triggered:', highlightPosition);
    console.log('[PDFViewer] Canvas refs length:', canvasRefs.current.length);

    if (!highlightPosition || !canvasRefs.current.length) {
      console.log('[PDFViewer] Highlight skipped: missing position or canvas not ready');
      return;
    }

    const { page, x, y, h = 12 } = highlightPosition;
    const pageIndex = page - 1;

    console.log(`[PDFViewer] Highlighting page ${page} (index ${pageIndex}) at (${x}, ${y}), h=${h}`);

    if (pageIndex < 0 || pageIndex >= canvasRefs.current.length) {
      console.log('[PDFViewer] Highlight skipped: page index out of range');
      return;
    }

    const { canvas, viewport } = canvasRefs.current[pageIndex];
    if (!canvas) {
      console.log('[PDFViewer] Highlight skipped: canvas not found');
      return;
    }

    // 移除旧的高亮
    if (highlightRef.current) {
      highlightRef.current.remove();
      highlightRef.current = null;
      console.log('[PDFViewer] Previous highlight removed');
    }

    // 创建高亮元素
    const highlight = document.createElement('div');
    highlight.className = 'pdf-highlight';

    // ✅ 使用 PDF.js API 正确转换 PDF 坐标为 viewport 坐标（自动处理 scale 和 Y 轴翻转）
    const [viewportX, viewportY] = viewport.convertToViewportPoint(x, y);

    console.log(`[PDFViewer] PDF(${x.toFixed(2)}, ${y.toFixed(2)}) -> viewport(${viewportX.toFixed(1)}, ${viewportY.toFixed(1)}), scale=${viewport.scale}`);

    // 设置位置和尺寸（高度也要考虑 scale）
    const highlightHeight = Math.max((h || 12) * viewport.scale, 12);
    highlight.style.position = 'absolute';
    highlight.style.left = `${viewportX}px`;
    highlight.style.top = `${viewportY - highlightHeight}px`;
    highlight.style.width = `${viewport.width - viewportX - 20}px`;
    highlight.style.height = `${highlightHeight}px`;
    highlight.style.backgroundColor = 'rgba(255, 230, 100, 0.4)';
    highlight.style.pointerEvents = 'none'; // 高亮层不接收事件
    highlight.style.transition = 'opacity 0.3s';
    // 不设置z-index，让CSS控制

    // 添加到页面容器
    const pageDiv = canvas.parentElement;
    pageDiv.style.position = 'relative';
    pageDiv.appendChild(highlight);
    highlightRef.current = highlight;

    console.log('[PDFViewer] Highlight element added to DOM');

    // 滚动到高亮位置
    pageDiv.scrollIntoView({ behavior: 'smooth', block: 'center' });

    // 1.5秒后淡出
    setTimeout(() => {
      if (highlight.parentElement) {
        highlight.style.opacity = '0';
        setTimeout(() => {
          if (highlight.parentElement) {
            highlight.remove();
            console.log('[PDFViewer] Highlight faded out and removed');
          }
        }, 300);
      }
    }, 1500);
  }, [highlightPosition]);

  if (loading) {
    return (
      <div className="pdf-viewer-loading">
        <div className="spinner"></div>
        <p>Loading PDF...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="pdf-viewer-error">
        <p>{error}</p>
      </div>
    );
  }

  return (
    <div className="pdf-viewer-container">
      <div className="pdf-controls">
        <button onClick={() => setScale(s => Math.max(0.5, s - 0.25))}>-</button>
        <span>{Math.round(scale * 100)}%</span>
        <button onClick={() => setScale(s => Math.min(3, s + 0.25))}>+</button>
        <span className="page-info">
          Total: {totalPages} pages
        </span>
      </div>
      <div className="pdf-canvas-container" ref={containerRef}></div>
    </div>
  );
}

export default PDFViewer;
