/**
 * samsungFix.js — Canvas-backed UI rendering for Samsung Internet Browser
 *
 * Samsung Internet enables a proprietary "Force Dark Mode" by default
 * (Settings -> Labs -> "Use website dark theme" is OFF by default), which
 * ignores <meta name="color-scheme"> and @media (prefers-color-scheme: dark).
 * Its CSS color remapper crushes dark navy backgrounds below CIELAB L* ~ 40
 * toward black/electric-blue and inverts mid-tone colors above L* ~ 40 to
 * bright pastel white (which broke Silurian/Neogene/Quaternary on the GTS
 * ribbon and turned the slider track and resize handle black).
 *
 * Because HTML5 <canvas> elements bypass Samsung Internet's CSS color
 * inversion/remapping pass, this module paints exact theme-accurate surfaces
 * behind the affected UI components ONLY when SamsungBrowser is detected.
 * Non-Samsung browsers (Chrome, Safari, Firefox, Desktop) return immediately
 * with zero DOM changes or runtime overhead.
 */

export function isSamsungBrowser() {
  return typeof navigator !== 'undefined' && /SamsungBrowser/i.test(navigator.userAgent);
}

function drawRoundedRect(ctx, x, y, w, h, r) {
  const radius = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.arcTo(x + w, y, x + w, y + h, radius);
  ctx.arcTo(x + w, y + h, x, y + h, radius);
  ctx.arcTo(x, y + h, x, y, radius);
  ctx.arcTo(x, y, x + w, y, radius);
  ctx.closePath();
}

function attachManagedCanvas(container, drawFn, options = {}) {
  if (!container) return null;

  const canvas = document.createElement('canvas');
  canvas.className = options.className ? `samsung-bg-canvas ${options.className}` : 'samsung-bg-canvas';
  canvas.setAttribute('aria-hidden', 'true');

  if (options.insertBefore && options.insertBefore.parentNode === container) {
    container.insertBefore(canvas, options.insertBefore);
  } else {
    container.insertBefore(canvas, container.firstChild);
  }

  const redraw = () => {
    const w = options.getWidth ? options.getWidth(container) : container.clientWidth;
    const h = options.getHeight ? options.getHeight(container) : container.clientHeight;
    if (w <= 0 || h <= 0) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 3);
    const targetW = Math.max(1, Math.round(w * dpr));
    const targetH = Math.max(1, Math.round(h * dpr));

    if (canvas.width !== targetW || canvas.height !== targetH) {
      canvas.width = targetW;
      canvas.height = targetH;
    }

    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    drawFn(ctx, w, h, container);
  };

  if (typeof ResizeObserver !== 'undefined') {
    const ro = new ResizeObserver(() => redraw());
    ro.observe(container);
  }

  window.addEventListener('resize', redraw);
  requestAnimationFrame(redraw);
  // Second pass after fonts/flex settle
  setTimeout(redraw, 150);

  return { canvas, redraw };
}

export function initSamsungCanvasFix() {
  if (!isSamsungBrowser()) return;

  // 1. Geologic Time Scale (GTS) Ribbon — renders all 12 period blocks in exact
  //    Chrome colors without hitting Samsung's L*=40 inversion cliff.
  const barEl = document.getElementById('geologicTimeBar');
  if (barEl) {
    const ribbon = attachManagedCanvas(barEl, (ctx, w, h, el) => {
      // Base dark backdrop matching Chrome's rgba(0,0,0,0.4) over #0a0f18
      ctx.fillStyle = '#070a10';
      ctx.fillRect(0, 0, w, h);

      const barRect = el.getBoundingClientRect();
      const originX = barRect.left + el.clientLeft;
      const blocks = el.querySelectorAll('.period-block');

      blocks.forEach((block) => {
        const color = block.dataset.periodColor;
        if (!color) return;
        const r = block.getBoundingClientRect();
        const x = r.left - originX;
        const bw = r.width;
        if (bw <= 0) return;

        ctx.fillStyle = `rgba(${color}, 0.25)`;
        ctx.fillRect(x, 0, bw + 0.5, h);

        // Subtle left divider between adjacent periods
        if (x > 1) {
          ctx.fillStyle = 'rgba(0, 0, 0, 0.45)';
          ctx.fillRect(Math.round(x), 0, 1, h);
        }
      });

      // Subtle outer border matching rgba(255,255,255,0.15)
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.15)';
      ctx.lineWidth = 1;
      ctx.strokeRect(0.5, 0.5, w - 1, h - 1);
    }, { className: 'samsung-gts-canvas' });
    barEl.addEventListener('bandschange', ribbon.redraw);
  }

  // 2. Timeline Slider Track — semi-transparent 3px bar sitting above markers
  //    (z-index: 1) and below the <input type="range"> blue thumb (z-index: 2).
  const sliderWrapper = document.querySelector('.slider-wrapper');
  const timeSlider = document.getElementById('timeSlider');
  if (sliderWrapper && timeSlider) {
    attachManagedCanvas(sliderWrapper, (ctx, w, h) => {
      ctx.fillStyle = 'rgba(255, 255, 255, 0.28)';
      drawRoundedRect(ctx, 0, 0, w, h, 1.5);
      ctx.fill();
    }, {
      className: 'samsung-slider-track-canvas',
      insertBefore: timeSlider,
      getHeight: () => 3,
    });
  }

  // 3. Draggable Resize Handle Bar & Center Pill
  const resizeHandle = document.getElementById('resizeHandle');
  if (resizeHandle) {
    attachManagedCanvas(resizeHandle, (ctx, w, h) => {
      if (w >= h) {
        // Mobile horizontal splitter bar matching Chrome's exact slate & pill
        ctx.fillStyle = '#3c3f48';
        ctx.fillRect(0, 0, w, h);

        // Subtle top and bottom edges
        ctx.fillStyle = '#53565d';
        ctx.fillRect(0, 0, w, 1);
        ctx.fillRect(0, h - 1, w, 1);

        // Centered visual grip pill (48x4)
        const pillW = 48;
        const pillH = 4;
        const px = (w - pillW) / 2;
        const py = (h - pillH) / 2;
        ctx.fillStyle = '#b0b1b5';
        drawRoundedRect(ctx, px, py, pillW, pillH, 2);
        ctx.fill();
      } else {
        // Desktop / landscape vertical splitter bar
        ctx.fillStyle = '#222936';
        ctx.fillRect(0, 0, w, h);

        const pillW = 2;
        const pillH = 40;
        ctx.fillStyle = '#556680';
        drawRoundedRect(ctx, (w - pillW) / 2, (h - pillH) / 2, pillW, pillH, 1);
        ctx.fill();
      }
    }, { className: 'samsung-resize-canvas' });
  }

  // 4. Primary Dark-Navy Surface Backdrops (prevents OLED black / electric-blue crushing)
  const globeFooter = document.querySelector('.globe-footer');
  if (globeFooter) {
    attachManagedCanvas(globeFooter, (ctx, w, h) => {
      ctx.fillStyle = '#070a10';
      ctx.fillRect(0, 0, w, h);
      ctx.fillStyle = 'rgba(255, 255, 255, 0.12)';
      ctx.fillRect(0, 0, w, 1);
    });
  }

  const panelRight = document.getElementById('panelRight');
  if (panelRight) {
    attachManagedCanvas(panelRight, (ctx, w, h) => {
      ctx.fillStyle = '#101826';
      ctx.fillRect(0, 0, w, h);
    });

    const rightTopbar = panelRight.querySelector('.panel-topbar');
    if (rightTopbar) {
      attachManagedCanvas(rightTopbar, (ctx, w, h) => {
        ctx.fillStyle = '#0a0f18';
        ctx.fillRect(0, 0, w, h);
        ctx.fillStyle = 'rgba(255, 255, 255, 0.12)';
        ctx.fillRect(0, h - 1, w, 1);
      });
    }
  }

  const summaryCard = document.getElementById('summaryCard');
  if (summaryCard) {
    attachManagedCanvas(summaryCard, (ctx, w, h) => {
      ctx.fillStyle = '#151f32';
      ctx.fillRect(0, 0, w, h);
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.10)';
      ctx.lineWidth = 1;
      ctx.strokeRect(0.5, 0.5, w - 1, h - 1);
    });
  }

  const panelTabs = document.querySelector('.panel-tabs');
  if (panelTabs) {
    attachManagedCanvas(panelTabs, (ctx, w, h) => {
      ctx.fillStyle = '#0c121d';
      ctx.fillRect(0, 0, w, h);
      ctx.fillStyle = 'rgba(255, 255, 255, 0.12)';
      ctx.fillRect(0, h - 1, w, 1);
    });
  }
}
