import * as THREE from 'three';
import { ageLabel } from './timeline.js';

// The age window for the highlight can be shorter than the full event.
// Each visible frame must also have a registered mask for its own geography.
export function maskFor(site, ma, frame, mode) {
  const [younger, older] = site.view.visibleMa;
  if (!frame || ma < younger || ma > older || !site.view.maps.includes(mode)) return;
  return site.byFrame.get(frame.index);
}

async function readMask(url) {
  const image = new Image();
  image.src = url;
  await image.decode();
  const canvas = document.createElement('canvas');
  const width = canvas.width = image.naturalWidth;
  const height = canvas.height = image.naturalHeight;
  const ctx = canvas.getContext('2d');
  ctx.drawImage(image, 0, 0);
  const rgba = ctx.getImageData(0, 0, width, height).data;
  const pixels = new Uint8Array(width * height);
  for (let i = 0; i < pixels.length; i++) pixels[i] = rgba[i * 4];
  return {width, height, pixels};
}

export async function loadSites(loadJSON, loadMask = readMask) {
  const events = await loadJSON(new URL('../data/regional-events.json', import.meta.url));
  return Promise.all(events.flatMap(event => event.views.map(async view => {
    const byFrame = new Map();
    const masks = await Promise.all(view.masks.map(spec =>
      loadMask('textures/events/' + event.id + '/' + spec.file)));
    view.masks.forEach((spec, i) => {
      for (const frame of spec.frames) {
        if (byFrame.has(frame)) throw new Error('Duplicate regional mask for ' + event.id);
        byFrame.set(frame, masks[i]);
      }
    });
    return {event, view, byFrame};
  })));
}

// A grey value of 127.5 marks the basin edge. The distance gradient keeps
// the line and falloff legible in screen pixels as the camera moves.
export function footprint(globe, view, mask) {
  const {width, height, pixels} = mask;
  const [left, top] = view.origin;
  const size = view.gridWidth;
  const field = new THREE.DataTexture(pixels, width, height, THREE.RedFormat);
  field.magFilter = field.minFilter = THREE.LinearFilter;
  field.needsUpdate = true;
  const uniforms = {
    field: {value:field},
    crop: {value:new THREE.Vector4(size/width, size/(2*height), left/width, top/height)},
    emphasis: {value:0},
    pixelRatio: {value:1}
  };
  const material = new THREE.ShaderMaterial({
    uniforms, transparent:true, depthWrite:false, polygonOffset:true,
    polygonOffsetFactor:-1, polygonOffsetUnits:-1, toneMapped:false,
    vertexShader: `
      varying vec2 basinUV;
      uniform vec4 crop;
      void main() {
        basinUV = vec2(uv.x, 1.0 - uv.y) * crop.xy - crop.zw;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }`,
    fragmentShader: `
      varying vec2 basinUV;
      uniform sampler2D field;
      uniform float emphasis;
      uniform float pixelRatio;
      void main() {
        float d = (texture2D(field, basinUV).r - 0.5) * 127.5;
        float rate = length(vec2(dFdx(d), dFdy(d))) * pixelRatio;
        if (d < -63.0) discard;
        float px = d / clamp(rate, 0.4, 14.0);
        float edge = 1.0 - smoothstep(0.35, 1.35, abs(px));
        float rim = 1.0 - smoothstep(1.0, 2.2, abs(px));
        float outer = max(-px, 0.0);
        float halo = exp(-outer * mix(0.36, 0.26, emphasis)) * (1.0 - smoothstep(0.0, 1.0, px));
        halo *= smoothstep(-63.0, -40.0, d);
        vec3 amber = vec3(1.0, 0.60, 0.09);
        vec3 line = mix(vec3(1.0, 0.83, 0.39), vec3(1.0, 0.96, 0.73), emphasis);
        vec3 color = mix(amber, vec3(0.14, 0.08, 0.02), rim * 0.65);
        float alpha = max(halo * mix(0.79, 0.98, emphasis), emphasis * 0.115 * step(0.0, px));
        alpha = max(alpha, rim * 0.63);
        gl_FragColor = vec4(mix(color, line, edge), max(edge, alpha));
      }`
  });
  const remove = globe.addSurfaceOverlay(material, ratio => { uniforms.pixelRatio.value = ratio; });
  return {
    contains(uv) {
      if (!uv) return false;
      const x = Math.floor(uv.x * size) - left;
      const y = Math.floor((1 - uv.y) * size / 2) - top;
      // The visual glow extends beyond the site's selectable boundary.
      return x >= 0 && x < width && y >= 0 && y < height && pixels[y * width + x] >= 128;
    },
    highlight(value) { uniforms.emphasis.value = Number(value); },
    dispose() { remove(); field.dispose(); material.dispose(); }
  };
}

// A tap must start and finish on the same region. OrbitControls owns the
// pointer capture. Never cancel a drag, pinch or wheel gesture.
export function bindTaps(canvas, pick, select, clearHover) {
  const contacts = new Set();
  let start;
  canvas.addEventListener('pointerdown', e => {
    clearHover();
    contacts.add(e.pointerId);
    start = null;
    if (contacts.size !== 1 || e.button !== 0) return;
    const site = pick(e);
    if (site) start = {site, x:e.clientX, y:e.clientY, id:e.pointerId};
  });
  const moved = e => Math.hypot(e.clientX - start.x, e.clientY - start.y) > 6;
  canvas.addEventListener('pointermove', e => {
    if (start && moved(e)) start = null;
  });
  canvas.addEventListener('pointerup', e => {
    contacts.delete(e.pointerId);
    if (start && start.id === e.pointerId && !moved(e) && pick(e) === start.site) select(start.site);
    start = null;
  });
  const cancel = e => { contacts.delete(e.pointerId); start = null; };
  canvas.addEventListener('pointercancel', cancel);
  canvas.addEventListener('lostpointercapture', cancel);
}

export function initRegions({globe, slider, loadJSON, loadMask, clearContinent}) {
  const byId = id => document.getElementById(id);
  const toggle = byId('showRegions'), status = byId('regionStatus');
  const dock = byId('regionalDock'), buttons = byId('regionalSites');
  const card = byId('regionalCard'), close = byId('regionClose');
  const expand = byId('regionExpand'), details = byId('regionDetails');
  const comparisons = byId('regionComparisons'), tooltip = byId('regionTooltip');
  const container = byId('globeContainer');
  const markers = new Map();
  let sites, loading, pinned, hovered, focused;
  toggle.checked = false;

  // Let the key scroll in the space above the card, including after reflow.
  new ResizeObserver(() => {
    container.style.setProperty('--dock-height', dock.offsetHeight + 'px');
  }).observe(dock);

  function showDetails(visible) {
    details.hidden = !visible;
    expand.setAttribute('aria-expanded', String(visible));
    expand.title = visible ? 'Hide event details' : 'Show event details';
    expand.setAttribute('aria-label', expand.title);
    details.scrollTop = 0;
  }
  expand.addEventListener('click', () => showDetails(details.hidden));

  function updateHighlight() {
    for (const [site, marker] of markers) {
      marker.area.highlight(site === pinned || site === hovered || site === focused);
    }
    globe.holdRotation(!!(pinned || hovered || focused));
  }

  function clearHover() {
    tooltip.hidden = true;
    if (!hovered) return;
    hovered = null;
    globe.canvas.style.cursor = '';
    updateHighlight();
  }

  function siteAt(uv) {
    for (const [site, marker] of markers) if (marker.area.contains(uv)) return site;
  }

  function hover(uv, e) {
    const site = siteAt(uv);
    if (!site || e.buttons || e.pointerType === 'touch') {
      clearHover();
      return false;
    }
    hovered = site;
    globe.canvas.style.cursor = 'pointer';
    updateHighlight();
    if (site !== pinned) {
      tooltip.textContent = markers.get(site).button.textContent;
      tooltip.hidden = false;
      const rect = container.getBoundingClientRect();
      tooltip.style.left = Math.max(6, Math.min(e.clientX - rect.left + 12, rect.width - tooltip.offsetWidth - 6)) + 'px';
      tooltip.style.top = Math.max(6, e.clientY - rect.top - tooltip.offsetHeight - 12) + 'px';
    }
    return true;
  }

  function dismiss(restore = false) {
    const previous = pinned;
    pinned = null;
    card.hidden = true;
    buttons.hidden = false;
    dock.hidden = !markers.size;
    clearHover();
    updateHighlight();
    if (restore) (markers.get(previous)?.button ?? byId('timeSlider')).focus({preventScroll:true});
  }

  function compare(stop, note) {
    // Keep the requested comparison available on slow connections, but
    // only describe a shoreline once the globe has actually switched.
    for (const button of comparisons.children) {
      button.setAttribute('aria-pressed', String(Number(button.dataset.ma) === stop?.ma));
    }
    const observation = byId('regionObservation');
    const text = globe.currentSurface ? note ?? stop?.note :
      globe.requestedFrame ? 'Waiting for the ' + ageLabel(globe.requestedFrame.ma) + ' map…' :
      'Map unavailable. Select the date again to retry.';
    if (observation.textContent !== text) {
      observation.textContent = text;
      details.scrollTop = 0;
    }
  }

  function select(site) {
    if (!markers.has(site)) return;
    slider.pause();
    clearContinent();
    clearHover();
    pinned = site;
    focused = null;
    const {event, view} = site;
    byId('regionPlace').textContent = event.place + ' · ' + event.intervalMa[1] + '–' + ageLabel(event.intervalMa[0]);
    byId('regionTitle').textContent = event.title;
    byId('regionStory').textContent = event.summary;
    byId('regionCaveat').textContent = event.uncertainty;
    comparisons.replaceChildren();
    for (const stop of view.comparisons) {
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.ma = stop.ma;
      const age = document.createElement('strong');
      age.textContent = ageLabel(stop.ma);
      button.append(age, stop.label);
      button.addEventListener('click', () => slider.setMa(stop.ma));
      comparisons.append(button);
    }
    const sources = byId('regionSources');
    sources.replaceChildren('Sources');
    for (const source of event.sources) {
      const link = document.createElement('a');
      link.textContent = source.label;
      link.href = source.url;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      sources.append(link);
    }
    buttons.hidden = true;
    card.hidden = false;
    showDetails(true);
    card.scrollTop = 0;
    sync();
    close.focus({preventScroll:true});
  }

  function addMarker(site, mask) {
    const area = footprint(globe, site.view, mask);
    const button = document.createElement('button');
    button.type = 'button';
    button.setAttribute('aria-controls', card.id);
    button.addEventListener('click', () => select(site));
    button.addEventListener('focus', () => { focused = site; updateHighlight(); });
    button.addEventListener('blur', () => { focused = null; updateHighlight(); });
    buttons.append(button);
    markers.set(site, {area, button, mask});
    clearContinent();
  }

  function sync() {
    if (!sites || (!toggle.checked && !markers.size && !pinned)) return;
    const ma = slider.currentMa;
    for (const site of sites) {
      // Keep one continuous outline while the next texture loads if both
      // dates use that exact mask. Never bridge a change of registration.
      const requested = maskFor(site, ma, globe.requestedFrame, globe.mapMode);
      const visible = toggle.checked && requested && globe.displayedMode === globe.mapMode &&
        maskFor(site, ma, globe.displayedFrame, globe.mapMode) === requested;
      let marker = markers.get(site);
      if (marker && (!visible || marker.mask !== requested)) {
        if (site === hovered) clearHover();
        if (site === focused) focused = null;
        marker.area.dispose();
        marker.button.remove();
        markers.delete(site);
        marker = null;
      }
      if (visible) {
        if (!marker) addMarker(site, requested);
        const label = site.event.title + ' · ' + ageLabel(ma);
        const {button} = markers.get(site);
        if (button.textContent !== label) button.textContent = label;
        if (hovered === site) tooltip.textContent = label;
      }
    }
    if (pinned) {
      const frame = globe.requestedFrame;
      const onSite = maskFor(pinned, ma, frame, globe.mapMode);
      const note = onSite && pinned.view.observations[frame.index];
      const stop = pinned.view.comparisons.find(s => s.ma === (onSite ? frame.ma : ma));
      if (toggle.checked && (onSite || stop)) compare(note ? null : stop, note);
      else dismiss();
    }
    dock.hidden = !markers.size && !pinned;
    const example = sites[0]?.event;
    const hint = markers.size ? 'Select the outlined basin or its name on the globe.' :
      'No event on this map.' + (example ? ' Try ' + ageLabel(example.ma) + ' on ' + example.scale + '.' : '');
    if (status.textContent !== hint) status.textContent = hint;
    updateHighlight();
  }

  toggle.addEventListener('change', async () => {
    status.hidden = !toggle.checked;
    if (!toggle.checked || sites) return sync();
    status.textContent = 'Loading regional events…';
    try {
      loading ??= loadSites(loadJSON, loadMask);
      sites = await loading;
      sync();
    } catch (error) {
      console.warn('Regional events unavailable', error);
      loading = null;
      status.textContent = 'Regional events unavailable. Turn this layer off and on to retry.';
    }
  });
  close.addEventListener('click', () => dismiss(true));
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape' || !pinned || e.defaultPrevented ||
        !card.getClientRects().length || document.querySelector('dialog[open], .modal-overlay.active, .tour-popover.active, #heroLightboxModal[style*="flex"]')) return;
    e.preventDefault();
    e.stopPropagation();
    dismiss(true);
  }, true);
  bindTaps(globe.canvas, e => {
    if (!markers.size) return;
    const rect = globe.canvas.getBoundingClientRect();
    return siteAt(globe.surfaceUV(2*(e.clientX-rect.left)/rect.width - 1, 1-2*(e.clientY-rect.top)/rect.height));
  }, select, () => { clearHover(); clearContinent(); });
  globe.canvas.addEventListener('pointerleave', clearHover);
  globe.canvas.addEventListener('wheel', clearHover, {passive:true});
  byId('appContainer').addEventListener('machange', sync);
  globe.onSurfaceChange = sync;
  return {hover};
}
