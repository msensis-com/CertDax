import { useEffect, useRef, useState } from 'react';
import { Download, ExternalLink, Loader2, AlertCircle } from 'lucide-react';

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

export default function PdfViewer({ url, downloadName = 'report.pdf' }: PdfViewerProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');

  useEffect(() => {
    let cancelled = false;
    let renderToken = 0;

    async function render() {
      setStatus('loading');
      try {
        const pdfjs = await loadPdfjs();

        const loadingTask = pdfjs.getDocument({ url });
        const pdf = await loadingTask.promise;
        if (cancelled) return;

        const container = containerRef.current;
        if (!container) return;

        const token = ++renderToken;
        container.innerHTML = '';
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const targetWidth = container.clientWidth || 800;

        for (let pageNum = 1; pageNum <= pdf.numPages; pageNum += 1) {
          const page = await pdf.getPage(pageNum);
          if (cancelled || token !== renderToken) return;

          const base = page.getViewport({ scale: 1 });
          const cssScale = targetWidth / base.width;
          const viewport = page.getViewport({ scale: cssScale * dpr });

          const canvas = document.createElement('canvas');
          canvas.width = Math.floor(viewport.width);
          canvas.height = Math.floor(viewport.height);
          canvas.style.width = '100%';
          canvas.style.height = 'auto';
          canvas.className = 'block mx-auto mb-3 rounded shadow-sm bg-white';
          const ctx = canvas.getContext('2d');
          if (!ctx) continue;

          container.appendChild(canvas);
          await page.render({ canvasContext: ctx, viewport, canvas }).promise;
        }

        if (!cancelled && token === renderToken) setStatus('ready');
      } catch {
        if (!cancelled) setStatus('error');
      }
    }

    render();

    // Re-fit pages when the viewport width changes (e.g. rotating a phone).
    let resizeTimer: number | undefined;
    const onResize = () => {
      window.clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(render, 250);
    };
    window.addEventListener('resize', onResize);

    return () => {
      cancelled = true;
      window.clearTimeout(resizeTimer);
      window.removeEventListener('resize', onResize);
    };
  }, [url]);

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
      {status === 'loading' && (
        <div className="absolute inset-0 flex items-center justify-center gap-2 text-slate-500 py-12">
          <Loader2 className="w-5 h-5 animate-spin" />
          <span className="text-sm">Rendering PDF…</span>
        </div>
      )}
      <div
        ref={containerRef}
        className="w-full overflow-auto bg-slate-100 p-2 sm:p-4"
        style={{ maxHeight: 'calc(100vh - 220px)', minHeight: '400px' }}
      />
    </div>
  );
}
