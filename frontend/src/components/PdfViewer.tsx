import { useEffect, useRef, useState } from 'react';
import { Download, ExternalLink, Loader2, AlertCircle, ZoomIn, ZoomOut } from 'lucide-react';

interface PdfViewerProps {
  /** Object URL (or any fetchable URL) of the PDF to render. */
  url: string;
  /** Filename used when the user downloads the PDF. */
  downloadName?: string;
}

/**
 * HTML5 PDF viewer that renders pages to <canvas> with pdf.js.
 *
 * Unlike an <iframe src="blob:…">, this works on mobile browsers (iOS
 * Safari / Android Chrome) which have no built-in inline PDF viewer. pdf.js
 * is loaded lazily so it only ships in this route's chunk, and eval is
 * disabled to stay within the app's strict CSP (no 'unsafe-eval').
 *
 * Pages are capped at a readable width and centred, so on a wide desktop the
 * document sits in a column with margins instead of stretching edge to edge;
 * on narrow (mobile) screens it fills the width. A zoom control re-rasterises
 * the pages (crisp at any level) and lets the viewer scroll when zoomed in.
 */

// Load the pdf.js worker through Vite's `?worker` import instead of pointing
// `workerSrc` at a standalone `.mjs` URL. Vite bundles the worker as a hashed
// asset and generates the instantiation code itself, so we hand pdf.js a ready
// Worker via `workerPort`. This sidesteps the fragile chain that previously
// broke in-browser rendering in production — the worker no longer depends on
// the server returning the exact JS MIME type for `.mjs`, on the service
// worker not intercepting it, or on an upstream reverse proxy / cache leaving
// the module response untouched. The worker is created once and reused.
let pdfjsModulePromise: Promise<typeof import('pdfjs-dist')> | null = null;

async function loadPdfjs() {
  if (!pdfjsModulePromise) {
    pdfjsModulePromise = (async () => {
      const pdfjs = await import('pdfjs-dist');
      const PdfWorker = (await import('pdfjs-dist/build/pdf.worker.min.mjs?worker'))
        .default;
      pdfjs.GlobalWorkerOptions.workerPort = new PdfWorker();
      return pdfjs;
    })();
  }
  return pdfjsModulePromise;
}

// Readable page column on wide screens; narrower viewports fill their width.
const MAX_FIT_WIDTH = 900;
const SIDE_PADDING = 40;
const MIN_ZOOM = 0.5;
const MAX_ZOOM = 3;
const ZOOM_STEP = 0.25;

type PdfDoc = Awaited<ReturnType<Awaited<ReturnType<typeof loadPdfjs>>['getDocument']>['promise']>;

export default function PdfViewer({ url, downloadName = 'report.pdf' }: PdfViewerProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const pdfRef = useRef<PdfDoc | null>(null);
  const renderTokenRef = useRef(0);
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [loadedUrl, setLoadedUrl] = useState<string | null>(null);
  const [zoom, setZoom] = useState(1);

  // Load the document once per url (separate from rendering so zooming and
  // resizing re-rasterise without re-fetching the PDF).
  useEffect(() => {
    let cancelled = false;
    let doc: PdfDoc | null = null;
    setStatus('loading');
    setLoadedUrl(null);
    setZoom(1);
    (async () => {
      try {
        const pdfjs = await loadPdfjs();
        doc = await pdfjs.getDocument({ url }).promise;
        if (cancelled) { (doc as { destroy?: () => void }).destroy?.(); return; }
        pdfRef.current = doc;
        setLoadedUrl(url);
      } catch {
        if (!cancelled) setStatus('error');
      }
    })();
    return () => {
      cancelled = true;
      pdfRef.current = null;
      try { (doc as { destroy?: () => void } | null)?.destroy?.(); } catch { /* ignore */ }
    };
  }, [url]);

  // Render (and re-render on zoom / resize) once the document is loaded.
  useEffect(() => {
    if (loadedUrl !== url || !pdfRef.current) return;
    let cancelled = false;

    const renderPages = async () => {
      const pdf = pdfRef.current;
      const container = containerRef.current;
      if (!pdf || !container) return;
      const token = ++renderTokenRef.current;
      try {
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const avail = Math.max(160, (container.clientWidth || 800) - SIDE_PADDING);
        const fitWidth = Math.min(avail, MAX_FIT_WIDTH);
        const displayWidth = Math.max(160, Math.round(fitWidth * zoom));

        container.innerHTML = '';
        for (let pageNum = 1; pageNum <= pdf.numPages; pageNum += 1) {
          if (cancelled || token !== renderTokenRef.current) return;
          const page = await pdf.getPage(pageNum);
          if (cancelled || token !== renderTokenRef.current) return;

          const base = page.getViewport({ scale: 1 });
          const cssScale = displayWidth / base.width;
          const viewport = page.getViewport({ scale: cssScale * dpr });

          const canvas = document.createElement('canvas');
          canvas.width = Math.floor(viewport.width);
          canvas.height = Math.floor(viewport.height);
          canvas.style.width = `${displayWidth}px`;
          canvas.style.height = 'auto';
          canvas.style.maxWidth = 'none';
          canvas.className = 'block mx-auto mb-3 rounded shadow-sm bg-white';
          const ctx = canvas.getContext('2d');
          if (!ctx) continue;

          container.appendChild(canvas);
          await page.render({ canvasContext: ctx, viewport, canvas }).promise;
        }
        if (!cancelled && token === renderTokenRef.current) setStatus('ready');
      } catch {
        if (!cancelled) setStatus('error');
      }
    };

    renderPages();

    let resizeTimer: number | undefined;
    const onResize = () => {
      window.clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(renderPages, 250);
    };
    window.addEventListener('resize', onResize);

    return () => {
      cancelled = true;
      window.clearTimeout(resizeTimer);
      window.removeEventListener('resize', onResize);
    };
  }, [loadedUrl, url, zoom]);

  const changeZoom = (delta: number) =>
    setZoom((z) => Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, Math.round((z + delta) * 100) / 100)));

  if (status === 'error') {
    return (
      <div className="flex flex-col items-center justify-center gap-3 py-12 px-4 text-center">
        <AlertCircle className="w-10 h-10 text-amber-500" />
        <p className="text-sm text-slate-600">
          This PDF could not be rendered in the browser.
        </p>
        <div className="flex flex-wrap items-center justify-center gap-2">
          <a
            href={url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-2 bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 px-4 py-2 rounded-lg text-sm font-medium"
          >
            <ExternalLink className="w-4 h-4" />
            Open in new tab
          </a>
          <a
            href={url}
            download={downloadName}
            className="inline-flex items-center gap-2 bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 rounded-lg text-sm font-medium"
          >
            <Download className="w-4 h-4" />
            Download
          </a>
        </div>
      </div>
    );
  }

  return (
    <div className="relative">
      <div className="flex items-center justify-end gap-1 px-2 py-1.5 border-b border-slate-200 bg-white">
        <button
          type="button"
          onClick={() => changeZoom(-ZOOM_STEP)}
          disabled={zoom <= MIN_ZOOM}
          aria-label="Zoom out"
          className="p-1.5 rounded-md text-slate-600 hover:bg-slate-100 disabled:opacity-40 disabled:cursor-not-allowed"
        >
          <ZoomOut className="w-4 h-4" />
        </button>
        <button
          type="button"
          onClick={() => setZoom(1)}
          aria-label="Reset zoom"
          className="min-w-[3rem] text-center text-xs font-medium text-slate-600 hover:bg-slate-100 rounded-md py-1"
        >
          {Math.round(zoom * 100)}%
        </button>
        <button
          type="button"
          onClick={() => changeZoom(ZOOM_STEP)}
          disabled={zoom >= MAX_ZOOM}
          aria-label="Zoom in"
          className="p-1.5 rounded-md text-slate-600 hover:bg-slate-100 disabled:opacity-40 disabled:cursor-not-allowed"
        >
          <ZoomIn className="w-4 h-4" />
        </button>
      </div>
      {status === 'loading' && (
        <div className="absolute inset-0 flex items-center justify-center gap-2 text-slate-500 py-12">
          <Loader2 className="w-5 h-5 animate-spin" />
          <span className="text-sm">Rendering PDF…</span>
        </div>
      )}
      <div
        ref={containerRef}
        className="w-full overflow-auto bg-slate-100 p-2 sm:p-4"
        style={{ maxHeight: 'calc(100vh - 260px)', minHeight: '400px' }}
      />
    </div>
  );
}
