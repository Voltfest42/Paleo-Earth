import * as THREE from 'three';
import { textureKey } from './config.js';
import { ageLabel, SCALES } from './timeline.js';

// The age window for the highlight can be shorter than the full event.
// Each visible frame must also have a registered mask for its own geography.
export function maskFor(site, ma, frame, mode) {
  const [younger, older] = site.view.visibleMa;
  if (!frame || ma < younger || ma > older || !site.view.maps.includes(mode)) return;
  return site.byFrame.get(textureKey(frame.index));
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

export async function loadSites(loadJSON) {
  const events = await loadJSON(new URL('../data/regional-events.json', import.meta.url));
  return events.flatMap(event => event.views.map(view => {
    const byFrame = new Map();
    for (const spec of view.masks) {
      for (const frame of spec.frames) {
        if (byFrame.has(frame)) throw new Error('Duplicate regional mask for ' + event.id);
        byFrame.set(frame, spec);
      }
    }
    return {event, view, byFrame, cache:new Map()};
  }));
}

// A grey value of 127.5 marks the region edge. The distance gradient keeps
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
      uniform vec4 crop;
      uniform float emphasis;
      uniform float pixelRatio;
      void main() {
        // Wrap in the fragment shader so a crop can cross the date line.
        vec2 sampleUV = vec2(mod(basinUV.x, crop.x), basinUV.y);
        float d = (texture2D(field, sampleUV).r - 0.5) * 127.5;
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
      const x = (Math.floor(uv.x * size) - left + size) % size;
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

// A date can have several independently selectable sites. Sort by age,
// retaining catalogue order for sites at the same age.
export function groupSites(sites) {
  const groups = new Map();
  for (const site of sites) {
    const ma = site.event.ma;
    if (!groups.has(ma)) groups.set(ma, []);
    groups.get(ma).push(site);
  }
  return [...groups].sort(([a],[b]) => b - a);
}

export function initRegions({globe, slider, keyframes, loadJSON, loadMask = readMask, clearContinent, openChapter}) {
  const byId = id => document.getElementById(id);
  const toggle = byId('showRegions'), status = byId('regionStatus');
  const dock = byId('regionalDock'), buttons = byId('regionalSites');
  const card = byId('regionalCard'), close = byId('regionClose');
  const expand = byId('regionExpand'), details = byId('regionDetails');
  const comparisons = byId('regionComparisons'), tooltip = byId('regionTooltip');
  const container = byId('globeContainer');
  const settings = byId('layerSettings'), browse = byId('browseRegions');
  const browser = byId('regionBrowser'), back = byId('regionBack');
  const here = byId('regionHere'), all = byId('regionAll'), chapter = byId('regionChapter');
  const legend = byId('mapLegend');
  let restoreLegend = false;
  const markers = new Map();
  let sites, loading, pinned, hovered, focused;
  toggle.checked = false;
  legend.addEventListener('toggle', () => {
    if (legend.open) restoreLegend = false;
  });

  function showBrowser(open) {
    settings.hidden = open;
    browser.hidden = !open;
    byId('layerOptions').scrollTop = 0;
  }
  byId('layerOptions').addEventListener('menuclose', () => showBrowser(false));
  back.addEventListener('click', () => {
    showBrowser(false);
    browse.focus({preventScroll:true});
  });

  function jump(site, current) {
    const {event, view} = site;
    // Keep an on-globe selection at the reader's date. The catalogue
    // jumps to the representative age, using its preferred scale.
    if (!current && (slider.currentMa !== event.ma || !globe.requestedFrame)) {
      const index = SCALES.findIndex(scale => scale.label === event.scale);
      slider.setMa(event.ma, index < 0 ? 0 : index);
    }
    // Focusing the card also closes the Layers menu. The new map may
    // still be loading, so do not depend on having its marker yet.
    const compact = container.clientWidth < 1000 || container.clientHeight < 560;
    select(site, compact);
    if (compact && legend.open) {
      restoreLegend = true;
      legend.open = false;
    }
    globe.focusRegion(view.target, compact);
  }

  function entry(site, current, date) {
    const button = document.createElement('button');
    button.type = 'button';
    const title = document.createElement('span');
    title.textContent = site.event.title;
    const place = document.createElement('small');
    const article = site.event.chapter && keyframes.find(k => k.id === site.event.chapter &&
      (!current || slider.activeKeyframe?.id === k.id));
    place.textContent = article?.label ?? site.event.place;
    title.append(place);
    button.append(title);
    if (date) {
      const age = document.createElement('strong');
      age.textContent = date;
      button.append(age);
    }
    button.addEventListener('click', () => jump(site, current));
    return button;
  }

  function listCurrent() {
    here.replaceChildren();
    if (!markers.size) {
      const empty = document.createElement('p');
      empty.textContent = 'No events at this date.';
      here.append(empty);
    }
    for (const site of markers.keys()) here.append(entry(site, true));
  }
  browse.addEventListener('click', () => {
    listCurrent();
    all.replaceChildren();
    for (const [ma, group] of groupSites(sites)) {
      const section = document.createElement('div');
      section.className = 'region-date';
      if (group.length > 1) {
        const heading = document.createElement('h4');
        heading.textContent = ageLabel(ma);
        section.append(heading);
      }
      const date = group.length === 1 ? ageLabel(ma) : null;
      for (const site of group) section.append(entry(site, false, date));
      all.append(section);
    }
    showBrowser(true);
    back.focus({preventScroll:true});
  });
  chapter.addEventListener('click', () => {
    if (pinned?.event.chapter && pinned.event.chapter === slider.activeKeyframe?.id) openChapter();
  });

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
    globe.cancelFocus();
    if (restoreLegend) legend.open = true;
    restoreLegend = false;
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
    // only describe a landscape once the globe has actually switched.
    for (const button of comparisons.children) {
      button.setAttribute('aria-pressed', String(Number(button.dataset.ma) === stop?.ma));
    }
    const observation = byId('regionObservation');
    const mapNote = globe.mapMode === 'surface' ? undefined : stop?.mapNote;
    const text = globe.currentSurface ? note ?? mapNote ?? stop?.note ?? '' :
      globe.requestedFrame ? 'Waiting for the ' + ageLabel(globe.requestedFrame.ma) + ' map…' :
      'Map unavailable. Select the date again to retry.';
    if (observation.textContent !== text) {
      observation.textContent = text;
      details.scrollTop = 0;
    }
  }

  function select(site, compact = false) {
    slider.pause();
    clearContinent();
    clearHover();
    pinned = site;
    focused = null;
    const {event, view} = site;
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
      button.addEventListener('click', () => {
        globe.finishFocus();
        if (stop.scale) return slider.setMa(stop.ma, SCALES.findIndex(scale => scale.label === stop.scale));
        return slider.setMa(stop.ma);
      });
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
    showDetails(!compact);
    card.scrollTop = 0;
    sync();
    close.focus({preventScroll:true});
  }

  // Start loading alongside the map. Retain only a few nearby outlines per
  // site, even when a sequence spans dozens of different coastlines.
  function requestMask(site, spec) {
    const {cache} = site;
    let slot = cache.get(spec);
    if (slot) {
      cache.delete(spec);
      cache.set(spec, slot);
      return slot;
    }
    slot = {};
    cache.set(spec, slot);
    if (cache.size > 3) cache.delete(cache.keys().next().value);
    async function fetchMask() {
      try {
        slot.data = await loadMask('textures/events/' + site.event.id + '/' + spec.file);
      } catch (error) {
        console.warn('Regional outline unavailable', spec.file, error);
        slot.failed = true;
      }
      if (cache.get(spec) === slot) sync();
    }
    fetchMask();
    return slot;
  }

  function addMarker(site, mask, data) {
    const area = footprint(globe, site.view, data);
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
    let changed = false;
    let loadingOutline = false, missingOutline = false;
    for (const site of sites) {
      // Keep the outline paired with the map still on screen during loading
      // and skipped playback frames. A late download can never select a date.
      const requested = toggle.checked && maskFor(site, ma, globe.requestedFrame, globe.mapMode);
      const displayed = requested && globe.displayedMode === globe.mapMode &&
        maskFor(site, ma, globe.displayedFrame, globe.mapMode);
      if (requested && requested !== displayed) requestMask(site, requested);
      const slot = displayed && requestMask(site, displayed);
      if (slot && !slot.data) {
        if (slot.failed) missingOutline = true;
        else loadingOutline = true;
      }
      let marker = markers.get(site);
      if (marker && marker.mask !== displayed) {
        if (site === hovered) clearHover();
        if (site === focused) focused = null;
        marker.area.dispose();
        marker.button.remove();
        markers.delete(site);
        changed = true;
        marker = null;
      }
      if (slot?.data) {
        if (!marker) {
          addMarker(site, displayed, slot.data);
          changed = true;
        }
        const label = site.event.title + ' · ' + ageLabel(ma);
        const {button} = markers.get(site);
        if (button.textContent !== label) button.textContent = label;
        if (hovered === site) tooltip.textContent = label;
      }
    }
    if (changed && !browser.hidden) listCurrent();
    if (pinned) {
      const article = slider.activeKeyframe;
      chapter.hidden = !pinned.event.chapter || pinned.event.chapter !== article?.id;
      if (!chapter.hidden) chapter.textContent = 'Read about the ' + article.label + ' →';
      const frame = globe.requestedFrame;
      const onSite = maskFor(pinned, ma, frame, globe.mapMode);
      const note = onSite && pinned.view.observations?.[onSite.observation ?? textureKey(frame.index)];
      const stop = pinned.view.comparisons.find(s => s.ma === (onSite ? frame.ma : ma));
      const {place, intervalMa} = pinned.event;
      const date = intervalMa ? intervalMa[1] + '–' + ageLabel(intervalMa[0]) : ageLabel(frame?.ma ?? ma);
      byId('regionPlace').textContent = place + ' · ' + date;
      if (toggle.checked && (onSite || stop)) compare(note ? null : stop, note);
      else dismiss();
    }
    dock.hidden = !markers.size && !pinned;
    const hint = missingOutline ? 'Outline unavailable. Turn this layer off and on to retry.' :
      loadingOutline ? 'Loading regional outline…' :
      markers.size ? 'Select a highlighted area or its name.' : 'No events at this date.';
    if (status.textContent !== hint) status.textContent = hint;
    updateHighlight();
  }

  toggle.addEventListener('change', async () => {
    status.hidden = !toggle.checked;
    browse.hidden = !toggle.checked || !sites;
    if (!toggle.checked) {
      showBrowser(false);
      for (const site of sites ?? []) site.cache.clear();
    }
    if (!toggle.checked || sites) return sync();
    status.textContent = 'Loading regional events…';
    try {
      loading ??= loadSites(loadJSON);
      sites = await loading;
      browse.hidden = !toggle.checked;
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
