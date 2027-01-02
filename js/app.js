/**
 * app.js — Main entry point for Paleo Earth
 *
 * Loads all data, initialises modules, wires events.
 *
 * Run locally with:
 *   python scripts/serve_local.py
 *   then open the printed URL
 * (ES modules cannot be loaded from file:// in most browsers.)
 */

import { DEV_MODE, configureFrames, configureRecentFrames, SLIDER_DEBOUNCE_MS, getTextureQuality, setTextureQuality, CONTINENT_COLORS } from './config.js';
import { Globe    } from './globe.js?v=13';
import { initRegions } from './regions.js?v=4';
import { GaugeSet } from './gauges.js?v=4';
import { Slider   } from './slider.js?v=6';
import { bindTimelineData } from './timeline.js';
import { initSamsungCanvasFix } from './samsungFix.js?v=4';
import { Chat     } from './chat.js?v=2';
import { speak, stopAll, getPollyVoice, setPollyVoice, playStatic } from './tts.js';
import { TourGuide } from './tour.js?v=8';

// ─── Data loading ──────────────────────────────────────────────────────────
async function loadJSON(path) {
  // Local data files keep the same URLs across edits. Revalidate them together
  // so new keyframes don't end up paired with old summaries or articles.
  const local = ['127.0.0.1', 'localhost'].includes(window.location.hostname);
  const res = await fetch(path, { cache: local ? 'no-cache' : 'default' });
  if (!res.ok) throw new Error(`Failed to load ${path}: ${res.status}`);
  return res.json();
}

// Disclosure buttons keep the globe interactive while the user compares options.
function initViewMenus() {
  let openMenu = null;
  function close(restoreFocus = false) {
    if (!openMenu) return;
    const trigger = openMenu.querySelector('button');
    const panel = openMenu.querySelector('fieldset');
    panel.hidden = true;
    panel.dispatchEvent(new Event('menuclose'));
    trigger.setAttribute('aria-expanded', 'false');
    openMenu = null;
    if (restoreFocus) trigger.focus({preventScroll: true});
  }
  function closeOutside(event) {
    if (openMenu && !openMenu.contains(event.target)) close();
  }
  document.addEventListener('pointerdown', closeOutside);
  document.addEventListener('focusin', closeOutside);
  document.addEventListener('keydown', event => {
    if (openMenu && event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      close(true);
    }
  }, true);

  for (const menu of document.querySelectorAll('.view-menu')) {
    const trigger = menu.querySelector('button');
    const panel = menu.querySelector('fieldset');
    const count = trigger.querySelector('.view-count');
    trigger.addEventListener('click', () => {
      const wasOpen = menu === openMenu;
      close();
      if (wasOpen) return;
      panel.hidden = false;
      trigger.setAttribute('aria-expanded', 'true');
      openMenu = menu;
    });
    if (count) {
      const updateCount = () => {
        const total = panel.querySelectorAll('input:checked').length;
        count.hidden = !total;
        count.textContent = total || '';
      };
      panel.addEventListener('change', updateCount);
      updateCount();
    } else {
      // Arrow keys can cycle the radios without closing the picker.
      panel.addEventListener('click', event => {
        if (event.target.type === 'radio' && !event.target.matches(':focus-visible')) close(true);
      });
      panel.addEventListener('keydown', event => {
        if (event.key === 'Enter') close(true);
      });
    }
  }
}

// The same palettes drive the generator and the map key.
function initBaseMaps(globe) {
  const choices = Array.from(document.querySelectorAll('input[name="mapType"]'));
  const trigger = document.getElementById('mapTypeBtn');
  const legend = document.getElementById('mapLegend');
  const scales = legend.querySelector('.map-scales');
  const title = legend.querySelector('summary strong');
  const unit = legend.querySelector('summary span');
  const notice = document.getElementById('mapNotice');
  const palettes = new Map();
  let current = 'surface';
  let context = 'main';
  let noticeTimer;

  function addScale(label, stops, column, openEnded = true) {
    const heading = document.createElement('div');
    heading.textContent = label;
    const ramp = document.createElement('div');
    ramp.className = 'map-ramp';
    ramp.style.backgroundImage = `linear-gradient(to right, ${stops.map(s => s[column]).join(',')})`;
    stops.forEach(([value], i) => {
      const tick = document.createElement('span');
      tick.style.left = `${100 * i / (stops.length - 1)}%`;
      tick.textContent = (openEnded && i === 0 && value < 0 ? '\u2264' : '') + value +
                         (openEnded && i === stops.length - 1 ? '+' : '');
      ramp.append(tick);
    });
    scales.append(heading, ramp);
  }

  async function drawKey(mode, source) {
    current = mode;
    context = source;
    legend.hidden = mode === 'surface';
    if (legend.hidden) return;
    title.textContent = 'Map key';
    unit.textContent = '';
    scales.textContent = 'Loading scales\u2026';
    const relief = mode === 'topography';
    const name = relief ? 'topography' : 'climate-maps';
    if (!palettes.has(name)) {
      palettes.set(name, loadJSON(new URL(`../data/${name}.json`, import.meta.url)));
    }
    try {
      const data = await palettes.get(name);
      if (mode !== current || source !== context) return;
      scales.replaceChildren();
      if (relief) {
        title.textContent = 'Topography';
        unit.textContent = 'Metres';
        if (source === 'messinian') {
          const note = document.createElement('p');
          note.textContent = 'Exposed seabed lies below global sea level. Water depths start at the local water surface.';
          scales.append(note);
        } else if (source === 'impact-winter') {
          const note = document.createElement('p');
          note.textContent = 'The depression off northern Yucatán represents the newly flooded Chicxulub crater.';
          scales.append(note);
        } else if (source !== 'main') {
          const note = document.createElement('p');
          note.textContent = 'Heights include grounded ice. Depths use the sea level at this date.';
          if (source === 'analogue') note.textContent += ' Ice is estimated from younger reconstructions.';
          scales.append(note);
        }
        addScale('Land elevation', data.land, 1);
        if (source === 'messinian') addScale('Exposed basin floor', data.depression, 1, false);
        addScale(source === 'messinian' ? 'Water depth' : 'Ocean depth', data.ocean, 1);
      } else {
        const palette = data[mode];
        title.textContent = palette.label;
        unit.textContent = palette.unit;
        const note = document.createElement('p');
        note.textContent = palette.note;
        if (source === 'messinian') {
          note.textContent += '. The coastline shows a possible Messinian lowstand. Climate estimates exclude its local effects.';
        } else if (source === 'impact-winter') {
          note.textContent += mode === 'temperature'
            ? '. This map illustrates a brief impact winter. The intensity and pattern of cooling are uncertain.'
            : '. This map shows background rainfall. It excludes the short-term effects of the impact.';
        } else if (source === 'pliocene') {
          note.textContent += '. Land uses modelled Pliocene climate blended with the 5 Ma map. Oceans use 5 Ma estimates.';
        } else if (source !== 'main') {
          note.textContent += source === 'analogue'
            ? '. Land uses younger climate maps with similar conditions.'
            : '. Land uses Beyer et al. climate grids.';
          note.textContent += ' Oceans, ice and gaps use modern and glacial estimates.';
        }
        scales.append(note);
        addScale('Land', palette.stops, 1);
        addScale('Ocean', palette.stops, 2);
      }
    } catch {
      palettes.delete(name);
      if (mode === current) scales.textContent = 'Map key unavailable';
    }
  }

  function syncSelection(mode, displayed) {
    trigger.setAttribute('aria-busy', String(mode !== displayed));
    if (trigger.dataset.selected === mode && trigger.getAttribute('aria-label')) return;
    const selected = choices.find(input => input.value === mode);
    selected.checked = true;
    const label = selected.labels[0].textContent.trim();
    trigger.dataset.selected = mode;
    trigger.querySelector('span').textContent = mode === 'surface' ? 'Map Type' : label;
    trigger.setAttribute('aria-label', `Map Type, ${label}`);
  }

  globe.onMapChange = (mode, displayed, failed) => {
    syncSelection(mode, displayed);
    // Keep the key for the visible texture while the next one is loading.
    const source = globe.displayedFrame?.scenario ??
      (globe.displayedFrame?.terrainMa != null ? 'pliocene' :
      !globe.recentFrame ? 'main' : globe.estimatedFrame ? 'analogue' : 'recent');
    if (current !== displayed || source !== context) drawKey(displayed, source);
    if (failed) {
      notice.textContent = 'Map unavailable. Try again.';
      notice.hidden = false;
      clearTimeout(noticeTimer);
      noticeTimer = setTimeout(() => { notice.hidden = true; }, 4000);
    }
  };
  syncSelection(globe.mapMode, globe.mapMode);
  for (const input of choices) {
    input.addEventListener('change', () => {
      notice.hidden = true;
      globe.setMapMode(input.value);
    });
  }
}

function initFullscreen() {
  const panelLeft  = document.getElementById('panelLeft');
  const panelRight = document.getElementById('panelRight');
  const handle     = document.getElementById('resizeHandle');
  const btnLeft    = document.getElementById('fullscreenLeft');
  const btnRight   = document.getElementById('fullscreenRight');

  btnLeft.addEventListener('click', () => {
    const active = panelLeft.classList.toggle('fullscreen');
    panelRight.style.display = active ? 'none' : '';
    // handle stays visible to allow dragging out of fullscreen
    btnLeft.title = active ? 'Exit fullscreen' : 'Expand globe';
    window.dispatchEvent(new CustomEvent('panelresize'));
  });

  btnRight.addEventListener('click', () => {
    const active = panelRight.classList.toggle('fullscreen');
    panelLeft.style.display  = active ? 'none' : '';
    // handle stays visible to allow dragging out of fullscreen
    btnRight.title = active ? 'Exit fullscreen' : 'Expand info panel';
    window.dispatchEvent(new CustomEvent('panelresize'));
  });

  // Escape key exits any fullscreen panel
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !document.getElementById('ageDialog').open) {
      if (panelLeft.classList.contains('fullscreen')) btnLeft.click();
      if (panelRight.classList.contains('fullscreen')) btnRight.click();
    }
  });
}

// ─── Panel resize (drag handle) ────────────────────────────────────────────
function initResize() {
  const handle    = document.getElementById('resizeHandle');
  const panelLeft = document.getElementById('panelLeft');
  const container = document.getElementById('appContainer');
  let dragging    = false;
  let startX      = 0;
  let startY      = 0;
  let startWidth  = 0;
  let startHeight = 0;
  let isMobile    = false;

  const dragStart = (x, y) => {
    dragging    = true;
    isMobile    = window.innerWidth <= 768;
    startX      = x;
    startY      = y;

    // Auto-exit fullscreen if user grabs the handle
    if (panelLeft.classList.contains('fullscreen')) {
      document.getElementById('fullscreenLeft').click();
      if (isMobile) panelLeft.style.height = `${window.innerHeight - 18}px`;
      else panelLeft.style.width = `${window.innerWidth - 5}px`;
    }
    if (panelRight.classList.contains('fullscreen')) {
      document.getElementById('fullscreenRight').click();
      if (isMobile) panelLeft.style.height = `0px`;
      else panelLeft.style.width = `0px`;
    }

    const rect  = panelLeft.getBoundingClientRect();
    startWidth  = rect.width;
    startHeight = rect.height;
    handle.classList.add('dragging');
    document.body.style.cursor     = isMobile ? 'row-resize' : 'col-resize';
    document.body.style.userSelect = 'none';
    window.dispatchEvent(new CustomEvent('panelresizestart'));
  };

  const dragMove = (x, y) => {
    if (!dragging) return;
    if (isMobile) {
      const delta     = y - startY;
      const targetY   = startHeight + delta;

      // Snap to fullscreen if dragged near the edges
      if (targetY < 50) { // Dragged to the top (Text Fullscreen)
        panelLeft.style.height = '45%'; // Reset for when they exit fullscreen
        const btn = document.getElementById('fullscreenRight');
        if (btn && !document.getElementById('panelRight').classList.contains('fullscreen')) btn.click();
        dragEnd();
        return;
      }
      if (targetY > container.clientHeight - 90) { // Dragged to the bottom (Globe Fullscreen)
        panelLeft.style.height = '45%'; // Reset for when they exit fullscreen
        const btn = document.getElementById('fullscreenLeft');
        if (btn && !document.getElementById('panelLeft').classList.contains('fullscreen')) btn.click();
        dragEnd();
        return;
      }

      const newHeight = Math.max(50, Math.min(targetY, container.clientHeight - 90));
      panelLeft.style.height = `${newHeight}px`;
    } else {
      const delta    = x - startX;
      const newWidth = Math.max(320, Math.min(startWidth + delta, container.clientWidth - 280));
      panelLeft.style.width = `${newWidth}px`;
    }
    window.dispatchEvent(new CustomEvent('panelresize'));
  };

  const dragEnd = () => {
    if (!dragging) return;
    dragging = false;
    handle.classList.remove('dragging');
    document.body.style.cursor     = '';
    document.body.style.userSelect = '';
    window.dispatchEvent(new CustomEvent('panelresizeend'));
  };

  // Mouse events
  handle.addEventListener('mousedown', e => dragStart(e.clientX, e.clientY));
  document.addEventListener('mousemove', e => dragMove(e.clientX, e.clientY));
  document.addEventListener('mouseup', dragEnd);

  // Touch events (for mobile)
  handle.addEventListener('touchstart', e => dragStart(e.touches[0].clientX, e.touches[0].clientY), { passive: true });
  document.addEventListener('touchmove', e => {
    if (dragging) {
      // Prevent scrolling while dragging the resizer
      if (e.cancelable) e.preventDefault();
      dragMove(e.touches[0].clientX, e.touches[0].clientY);
    }
  }, { passive: false });
  document.addEventListener('touchend', dragEnd);
}

// ─── Main ─────────────────────────────────────────────────────────────────
async function main() {
  // Show DEV mode badge
  if (DEV_MODE) {
    const badge = document.getElementById('devModeIndicator');
    if (badge) badge.style.display = 'inline-block';
    console.info(
      '%cPaleo Earth — DEV MODE%c\nChat uses mock responses. TTS uses browser speechSynthesis.\nSet DEV_MODE = false in js/config.js when deploying to AWS.',
      'font-weight:bold;color:#f0a500', 'color:inherit'
    );
  }

  // Panel layout
  initFullscreen();
  initResize();

  // "?"?"? Settings Modal Logic "?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?"?
  const settingsBtn = document.getElementById('settingsBtn');
  const settingsModal = document.getElementById('settingsModal');
  const settingsCloseBtn = document.getElementById('settingsCloseBtn');
  const ttsVoiceSelect = document.getElementById('ttsVoiceSelect');
  const textureQualitySelect = document.getElementById('textureQualitySelect');
  const settingsApplyBtn = document.getElementById('settingsApplyBtn');
  const settingsCancelBtn = document.getElementById('settingsCancelBtn');

  if (settingsBtn && settingsModal && settingsCloseBtn && ttsVoiceSelect && textureQualitySelect) {
    // Open
    settingsBtn.addEventListener('click', () => {
      // Sync UI with current preference
      ttsVoiceSelect.value = getPollyVoice();
      textureQualitySelect.value = getTextureQuality();
      settingsModal.classList.add('active');
    });

    // Close logic
    const closeModal = () => settingsModal.classList.remove('active');
    settingsCloseBtn.addEventListener('click', closeModal);
    if (settingsCancelBtn) settingsCancelBtn.addEventListener('click', closeModal);
    
    settingsModal.addEventListener('click', (e) => {
      if (e.target === settingsModal) closeModal();
    });

    // Apply logic
    if (settingsApplyBtn) {
      settingsApplyBtn.addEventListener('click', () => {
        // Save Voice
        setPollyVoice(ttsVoiceSelect.value);

        // Save Texture Quality
        const newQuality = textureQualitySelect.value;
        const oldQuality = getTextureQuality();
        
        if (newQuality !== oldQuality) {
          setTextureQuality(newQuality);
          if (window._globeInstance) {
            window._globeInstance.reloadTextures();
          }
        }
        
        closeModal();
      });
    }
  }




  // --- Credits Modal Logic ---
  const creditsBtn = document.getElementById('creditsBtn');
  const creditsModal = document.getElementById('creditsModal');
  const closeCreditsBtn = document.getElementById('closeCreditsBtn');

  if (creditsBtn && creditsModal && closeCreditsBtn) {
    creditsBtn.addEventListener('click', () => {
      creditsModal.classList.add('active');
    });

    const closeCreditsModal = () => creditsModal.classList.remove('active');
    closeCreditsBtn.addEventListener('click', closeCreditsModal);
    
    creditsModal.addEventListener('click', (e) => {
      if (e.target === creditsModal) closeCreditsModal();
    });
  }

  // --- Tour Guide & Onboarding ----------------------------------------------
  const tourGuide = new TourGuide();
  tourGuide.init();

  const settingsRestartTourBtn = document.getElementById('settingsRestartTourBtn');
  if (settingsRestartTourBtn && settingsModal) {
    settingsRestartTourBtn.addEventListener('click', () => {
      settingsModal.classList.remove('active');
      setTimeout(() => {
        tourGuide.start();
      }, 250);
    });
  }

  // Wiki DOM and TTS initialization
  let currentWikiText = '';
  let currentKeyframeId = '';
  const wikiHeader = document.querySelector('.wiki-header');
  const wikiSubtitle = document.getElementById('wikiSubtitle');
  const wikiTtsBtn = document.getElementById('wikiTtsBtn');

  if (wikiTtsBtn) {
    wikiTtsBtn.addEventListener('click', () => {
      if (currentWikiText) {
        if (DEV_MODE || keyframes.find(k => k.id === currentKeyframeId)?.staticAudio === false) {
          speak(currentWikiText, wikiTtsBtn);
        } else {
          const voice = getPollyVoice().toLowerCase();
          const url = `audio/wiki/${currentKeyframeId}_${voice}.mp3`;
          playStatic(url, wikiTtsBtn);
        }
      }
    });
  }

  // Load data
  let keyframes, summaries, imageLibrary, climateTimeline, keyframeImages, wikiArticles, recentGauges;
  try {
    [keyframes, summaries, imageLibrary, climateTimeline, keyframeImages, wikiArticles, recentGauges] = await Promise.all([
      loadJSON(new URL('../data/keyframes.json', import.meta.url)),
      loadJSON(new URL('../data/summaries.json', import.meta.url)),
      loadJSON('data/image-library.json').then(d => d.images || []),
      loadJSON(new URL('../data/climate.json', import.meta.url)).catch(() => null),
      loadJSON('data/keyframe-images.json').catch(() => ({})),
      loadJSON(new URL('../data/wiki.json', import.meta.url)).catch(() => ({})),
      loadJSON(new URL('../data/recent-gauges.json', import.meta.url))
        .catch(err => console.warn('Recent gauges unavailable, using exact readings', err)),
      loadJSON(new URL('../data/frames.json', import.meta.url)).then(configureFrames),
      loadJSON(new URL('../data/recent-frames.json', import.meta.url)).then(configureRecentFrames)
        .catch(err => console.warn('Recent surfaces unavailable, using the main schedule', err)),
    ]);
  } catch (err) {
    console.error('Failed to load data files:', err);
    document.getElementById('summaryText').textContent =
      'Error loading data. Make sure you are running from a local HTTP server (python -m http.server 8000).';
    return;
  }

  // Globe
  const globeContainer = document.getElementById('globeContainer');
  const globe          = new Globe(globeContainer);
  window._globeInstance = globe; // Export for settings modal

  // Load the initial texture (0 Ma / frame 1)
  await globe.setMa(0);
  globe.setLoading(false);
  initBaseMaps(globe);
  const borders = document.getElementById('showBorders');
  const continents = document.getElementById('showContinents');
  borders.checked = globe.getBordersEnabled();
  continents.checked = globe._showContinents;
  borders.addEventListener('change', () => globe.setBordersEnabled(borders.checked));
  continents.addEventListener('change', () => {
    globe.setContinentsEnabled(continents.checked);
    clearHover();
  });

  // Independent gauges share the same timeline on desktop and mobile.
  const gaugeContainer = document.getElementById('gaugesContainer');
  const gauges = new GaugeSet(gaugeContainer);
  initViewMenus();

  // Continent Hover Raycasting
  const tooltip = document.getElementById('continentTooltip');
  let currentHover = null;

  // Helper to find closest continent color (solves aliasing/compression issues)
  function findClosestContinent(r, g, b) {
    let bestDist = 100000;
    let bestContinent = null;
    let bestKey = null;
    let bestRawColor = null;

    for (const [key, c] of Object.entries(CONTINENT_COLORS)) {
      const parts = key.split(',').map(Number);
      const dr = parts[0] - r;
      const dg = parts[1] - g;
      const db = parts[2] - b;
      const dist2 = dr*dr + dg*dg + db*db;
      if (dist2 < bestDist && dist2 < 8000) { // Tolerance threshold
        bestDist = dist2;
        bestContinent = c;
        bestKey = key;
        bestRawColor = parts;
      }
    }
    return { key: bestKey, continent: bestContinent, raw: bestRawColor };
  }

  globeContainer.addEventListener('pointermove', (e) => {
    if (e.target !== globe.canvas || e.pointerType === 'touch' || e.buttons) return clearHover();
    const rect = globeContainer.getBoundingClientRect();
    const x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
    const y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
    
    const uv = globe.surfaceUV(x, y);
    if (regions.hover(uv, e)) return clearHover();
    const rgbStr = globe.getContinentColorAt(uv);
    if (rgbStr) {
      const [r, g, b] = rgbStr.split(',').map(Number);
      const match = findClosestContinent(r, g, b);
      
      if (match.continent) {
        if (currentHover !== match.key) {
          currentHover = match.key;
        }
        
        // Show tooltip ALWAYS
        tooltip.textContent = match.continent.name;
        tooltip.style.display = 'block';
        tooltip.style.left = (e.clientX + 15) + 'px';
        tooltip.style.top = (e.clientY + 15) + 'px';
        
        // Only glow if Continents toggle is active
        if (globe._showContinents) {
          globe.setHoveredContinent({r: match.raw[0], g: match.raw[1], b: match.raw[2], uiColor: match.continent.uiColor}, 0.6);
        } else {
          globe.setHoveredContinent(null, 0.0);
        }
      } else {
        clearHover();
      }
    } else {
      clearHover();
    }
  });

  function clearHover() {
    if (currentHover !== null) {
      currentHover = null;
      globe.setHoveredContinent(null, 0.0);
      tooltip.style.display = 'none';
    }
  }

  globeContainer.addEventListener('mouseleave', clearHover);
  globe.canvas.addEventListener('pointerleave', clearHover);

  // Chat
  const chat = new Chat({
    sendBtn:              document.getElementById('sendBtn'),
    chatInput:            document.getElementById('chatInput'),
    chatMessages:         document.getElementById('chatMessages'),
    summaryText:          document.getElementById('summaryText'),
    summarySubtitle:      document.getElementById('summarySubtitle'),
    summaryTtsBtn:        document.getElementById('summaryTtsBtn'),
    summaryHeroToggleBtn: document.getElementById('summaryHeroToggleBtn'),
    keyframeTitle:        document.getElementById('keyframeTitle'),
    keyframeBadge:        document.getElementById('keyframeBadge'),
  }, imageLibrary, keyframeImages);

  // Wiki image lightbox click & keyboard interaction
  const wikiContentEl = document.getElementById('wikiContent');
  if (wikiContentEl) {
    const handleWikiImageClick = (e) => {
      const img = e.target.closest('.wiki-img');
      if (!img) return;
      const figure = img.closest('.wiki-figure');
      const captionEl = figure ? figure.querySelector('figcaption') : null;
      const caption = captionEl ? captionEl.textContent : (img.alt || '');
      chat.openLightbox(img.src, caption);
    };

    wikiContentEl.addEventListener('click', handleWikiImageClick);
    wikiContentEl.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        const img = e.target.closest('.wiki-img');
        if (img) {
          e.preventDefault();
          handleWikiImageClick(e);
        }
      }
    });
  }

  // Set initial keyframe (holocene, 0 Ma)
  const initialKeyframe = keyframes.find(k => k.id === 'holocene') || keyframes[0];
  const initialSummary  = summaries[initialKeyframe.id];
  chat.setKeyframe(initialKeyframe, initialSummary);
  renderWiki(initialKeyframe.id);

  // Slider
  const slider = new Slider(
    document.getElementById('appContainer'),      // event target
    document.getElementById('timeSlider'),
    document.getElementById('sliderTrackOverlay'),
    document.getElementById('sliderMaLabel'),
    document.getElementById('sliderPeriodLabel'),
    document.getElementById('eraLabel'),
    keyframes,
    document.getElementById('sliderPlayBtn'),
  );

  // Canvas-backed UI surfaces for Samsung Internet Force Dark Mode immunity
  initSamsungCanvasFix();

  // Ensure initial clean state at 0 Ma
  slider.setMa(0);

  // ── Wire slider events ──────────────────────────────────────────────────

  bindTimelineData({
    slider, globe, gauges, chat, keyframes, climateTimeline, recentGauges, gaugeContainer,
    container: document.getElementById('appContainer'),
    sources: document.getElementById('timeSources'),
    gaugeOptions: document.querySelectorAll('#gaugeOptions input')
  });
  const regions = initRegions({
    globe, slider, keyframes, loadJSON, clearContinent:clearHover,
    openChapter() {
      if (document.getElementById('panelLeft').classList.contains('fullscreen')) {
        document.getElementById('fullscreenLeft').click();
      }
      const tab = document.querySelector('[data-tab="wikiTab"]');
      tab.click();
      tab.focus({preventScroll:true});
    }
  });

  // Real-time: update keyframe summary card immediately
  document.getElementById('appContainer').addEventListener('keyframechange', e => {
    const kf = e.detail.keyframe;
    if (!kf) return;

    const summary = summaries[kf.id];
    if (summary) chat.setKeyframe(kf, summary);
    renderWiki(kf.id);
  });

  // Tab switching logic
  document.querySelectorAll('.panel-tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.panel-tab-btn').forEach(b => b.classList.remove('active'));
      document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
      btn.classList.add('active');
      document.getElementById(btn.dataset.tab).classList.add('active');
    });
  });

  document.getElementById('appContainer').addEventListener('keyframesettle', e => {
    const kf = e.detail.keyframe;
    if (kf) chat.onKeyframeSettled({...kf, ma: e.detail.ma});
  });

  // --- Wiki Tab Renderer -----------------------------------------------------

  function renderWiki(keyframeId) {
    currentKeyframeId = keyframeId;
    const el = document.getElementById('wikiContent');
    if (!el) return;

    const article = wikiArticles && wikiArticles[keyframeId];
    if (!article) {
      if (wikiHeader) wikiHeader.style.display = 'none';
      currentWikiText = '';
      el.innerHTML = '<p style="padding:24px;color:var(--text-muted);text-align:center;font-style:italic;">No detailed article available for this period yet.<br>Check back soon!</p>';
      return;
    }

    if (wikiHeader) {
      wikiHeader.style.display = 'flex';
      if (wikiSubtitle) wikiSubtitle.textContent = article.subtitle || '';
    }

    let html = '';
    let textForTTS = article.title + '. ' + (article.subtitle ? article.subtitle + '. ' : '');

    for (const section of article.sections) {
      html += `<div class="wiki-section">`;
      html += `<h3 class="wiki-heading">${section.heading}</h3>`;
      const isSources = section.heading.toLowerCase().includes('source') || section.heading.toLowerCase().includes('reference');
      if (!isSources) {
        textForTTS += section.heading + '. ';
      }
      
      // Inject image if present
      if (section.image) {
        const alignClass = section.image.align === 'left' ? 'wiki-img-left' : 'wiki-img-right';
        html += `<figure class="wiki-figure ${alignClass}">
                   <img src="${section.image.src}" alt="${section.image.caption || ''}" class="wiki-img" tabindex="0" role="button" aria-label="View larger image: ${section.image.caption || ''}" title="Click to view full size">
                   ${section.image.caption ? `<figcaption>${section.image.caption}</figcaption>` : ''}
                 </figure>`;
      }

      const paragraphs = section.body.split('\n\n');
      for (const p of paragraphs) {
        if (!p.trim()) continue;
        html += `<p class="wiki-body">${p.trim()}</p>`;
        if (!isSources) {
          textForTTS += p.trim() + ' ';
        }
      }
      html += `</div>`;
    }
    el.innerHTML = html;
    el.scrollTop = 0; // scroll back to top on keyframe change
    textForTTS = textForTTS.replace(/\[\d+(,\s*\d+)*\]/g, '');
    currentWikiText = textForTTS.trim();
  }
}

main().catch(err => {
  console.error('Fatal error during startup:', err);
});











