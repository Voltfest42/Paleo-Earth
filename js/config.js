/**
 * config.js — Global configuration for Paleo Earth
 *
 * â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
 * â”‚  DEV_MODE = true  â†’ local development, no AWS needed    â”‚
 * â”‚  DEV_MODE = false â†’ production mode, calls Lambda APIs  â”‚
 * â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
 *
 * For local testing:
 *   python scripts/serve_local.py
 *   open the printed URL
 */

// â”€â”€â”€ Mode switch â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
export const DEV_MODE = false;

// AWS API Gateway base URL
// Dynamic API routing based on environment
let _apiBase = 'https://zazc8i568e.execute-api.us-east-1.amazonaws.com/prod';
if (window.location.hostname === 'localhost' || 
    window.location.hostname === '127.0.0.1' || 
    window.location.hostname.includes('staging') ||
    window.location.hostname.includes('dev.')) {
    _apiBase = 'https://5h9f59awah.execute-api.us-east-1.amazonaws.com/staging';
}
export const API_BASE = _apiBase;

// Amazon Polly neural voice ID used for TTS
export const POLLY_VOICE_ID = 'Matthew';

// â”€â”€â”€ Keyframe Hero Illustrations â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
// Master feature flag for displaying hero mood illustrations in the summary card.
// Set to false to disable this feature globally across the entire app.
export const ENABLE_KEYFRAME_HERO_IMAGES = false;

// â”€â”€â”€ Time range â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
export const MIN_MA = 0;
export const MAX_MA = 540;

// â”€â”€â”€ Texture manifest â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
// IDs identify source bakes and cache entries. Public filenames use the map age.
let textureKeys = new Map();
export function textureKey(index) {
  if (typeof index === 'string' && /^\d{5,}bp$/.test(index)) return index;
  const key = textureKeys.get(index);
  if (!key) throw new Error('Unknown texture frame ' + index);
  return key;
}

function frameKey({ma, detailOnly}) {
  if (detailOnly) return Math.round(ma * 1e6) + 'bp';
  const [whole, fraction] = String(ma).split('.');
  return whole.padStart(3, '0') + (fraction ? '.' + fraction : '') + 'ma';
}

export let TEXTURE_FRAMES = [];
export let TIMELINE_STOPS = [];
export let SCRUB_STOPS = [];
let background = [];
let messinianFrames = [];
let exactFrames = new Map();

export function configureFrames(rows) {
  const ids = new Set();
  for (const [i, row] of rows.entries()) {
    if (!Number.isInteger(row.index) || row.index <= 0 || ids.has(row.index) ||
        !Number.isFinite(row.ma) || (i && rows[i - 1].ma >= row.ma) ||
        (row.exactOnly !== undefined && typeof row.exactOnly !== 'boolean') ||
        (row.detailOnly != null && (row.detailOnly !== true || !row.exactOnly || row.ma <= 5 || row.ma >= 6)) ||
        (row.holdMs != null && (!Number.isFinite(row.holdMs) || row.holdMs < 0))) {
      throw new Error('Invalid or unsorted texture frame at position ' + i);
    }
    ids.add(row.index);
  }
  if (rows[0]?.ma !== MIN_MA || rows.at(-1)?.ma !== MAX_MA || rows[0].exactOnly || rows.at(-1).exactOnly) {
    throw new Error('Incomplete texture frame manifest');
  }
  const keys = new Map(rows.map(row => [row.index, frameKey(row)]));
  if (new Set(keys.values()).size !== rows.length) throw new Error('Duplicate texture age');
  textureKeys = keys;
  TEXTURE_FRAMES = rows;
  // Map selection is independent of the optional link to an educational event.
  background = rows.filter(row => !row.exactOnly);
  messinianFrames = rows.filter(row => row.ma >= 5 && row.ma <= 6);
  exactFrames = new Map(rows.filter(row => row.exactOnly).map(row => [row.ma, row]));
  const integers = Array.from({length: MAX_MA - MIN_MA + 1}, (_, i) => MIN_MA + i);
  TIMELINE_STOPS = [...new Set([...integers, ...rows.filter(row => !row.detailOnly).map(row => row.ma)])].sort((a, b) => a - b);
  // Exact fractional stops remain accessible by age entry and keyboard.
  SCRUB_STOPS = TIMELINE_STOPS.filter(ma => Number.isInteger(ma) || !exactFrames.has(ma));
}

export function formatAge(ma) {
  return ma > 0 && ma < 1 ? `${Number((ma * 1000).toFixed(3))} ka` : `${ma} Ma`;
}

// Texture Quality State
// Detect mobile client to set appropriate default texture tier
const isMobile = typeof window !== 'undefined' && 
  (/Mobi|Android|iPhone|iPad/i.test(navigator.userAgent) || window.innerWidth <= 768);

export let ACTIVE_TEXTURE_QUALITY = isMobile ? 'medium' : 'high';

export function setTextureQuality(q) {
  if (['high', 'medium', 'low'].includes(q)) {
    ACTIVE_TEXTURE_QUALITY = q;
  }
}
export function getTextureQuality() {
  return ACTIVE_TEXTURE_QUALITY;
}

// Shared reconstructions retain one path regardless of timeline zoom.
export const SURFACE_ROOT = 'textures/surface';
export const MAP_ROOTS = {
  surface: SURFACE_ROOT,
  topography: 'textures/topography',
  temperature: 'textures/temperature',
  rainfall: 'textures/rainfall'
};
export const BORDERS_ROOT = 'textures/borders';
const QUALITY_RES_MAP = {
  high: { surface: '4k', rough: '2k', borders: '4k' },
  medium: { surface: '2k', rough: '1k', borders: '2k' },
  low: { surface: '1k', rough: '1k', borders: '1k' }
};

function textureFolder(root, key) {
  return root + (key.endsWith('bp') ? '/recent' : '/deep_time');
}

function surfacePath(channel, index, root = SURFACE_ROOT) {
  const tier = QUALITY_RES_MAP[ACTIVE_TEXTURE_QUALITY];
  const res = channel === 'roughness' ? tier.rough : tier.surface;
  const key = textureKey(index);
  return `${textureFolder(root, key)}/${ACTIVE_TEXTURE_QUALITY}/earth_${channel}_${res}_${key}.jpg`;
}

export function diffusePath(index, ma) {
  return surfacePath('diffuse', index);
}

export function normalPath(index, ma) {
  return surfacePath('normal', index);
}

export function roughnessPath(index, ma) {
  return surfacePath('roughness', index);
}

// Mutually exclusive base maps. A null channel leaves its shader slot empty.
export function baseMapPaths(mode, index, ma) {
  if (mode !== 'surface') {
    return [surfacePath('diffuse', index, MAP_ROOTS[mode]), null, null];
  }
  return [diffusePath(index, ma), normalPath(index, ma), roughnessPath(index, ma)];
}

export function bordersPath(index, ma) {
  const res = QUALITY_RES_MAP[ACTIVE_TEXTURE_QUALITY].borders;
  const key = textureKey(index);
  return `${textureFolder(BORDERS_ROOT, key)}/${ACTIVE_TEXTURE_QUALITY}/earth_borders_${res}_${key}.png`;
}

// The 2K continent data is shared across all three globe quality settings.
export function continentIdPath(index, ma) {
  const key = textureKey(index);
  return textureFolder('textures/continents_color_id', key) + '/medium/earth_continent_id_2k_' + key + '.png';
}
export function continentOutlinePath(index, ma) {
  const key = textureKey(index);
  return textureFolder('textures/continents_outlines', key) + '/medium/earth_continent_outline_2k_' + key + '.png';
}

export const CONTINENT_COLORS = {
  "255,0,0": { id: "eurasia", name: "Eurasia", uiColor: [1.0, 0.4, 0.4] },
  "0,255,0": { id: "africa", name: "Africa", uiColor: [0.4, 1.0, 0.4] },
  "0,0,255": { id: "north_america", name: "North America", uiColor: [0.4, 0.4, 1.0] },
  "255,255,0": { id: "south_america", name: "South America", uiColor: [1.0, 1.0, 0.4] },
  "0,255,255": { id: "australia", name: "Australia", uiColor: [0.4, 1.0, 1.0] },
  "255,0,255": { id: "antarctica", name: "Antarctica", uiColor: [1.0, 0.4, 1.0] },
  "255,129,0": { id: "indian_subcontinent", name: "Indian Subcontinent", uiColor: [1.0, 0.6, 0.2] },
  "4,154,255": { id: "laurasia", name: "Laurasia", uiColor: [0.2, 0.7, 1.0] },
  "0,255,132": { id: "gondwana", name: "Gondwana", uiColor: [0.2, 1.0, 0.7] },
  "152,0,255": { id: "pangaea", name: "Pangaea", uiColor: [0.7, 0.2, 1.0] },
  "255,174,133": { id: "laurussia", name: "Laurussia", uiColor: [1.0, 0.68, 0.52] },
  "255,131,236": { id: "siberia", name: "Siberia", uiColor: [1.0, 0.51, 0.92] },
  "194,255,137": { id: "laurentia", name: "Laurentia", uiColor: [0.76, 1.0, 0.53] },
  "255,155,160": { id: "baltica", name: "Baltica", uiColor: [1.0, 0.6, 0.62] }
};

// Backwards compatibility alias
export const texturePath = diffusePath;

// Exact event stops never extend into surrounding background ages. Break
// a midpoint tie toward the older frame, preserving the original behaviour.
export function getFrameForMa(ma) {
  const age = Math.min(MAX_MA, Math.max(MIN_MA, Number(ma) || 0));
  if (exactFrames.has(age)) return exactFrames.get(age);
  if (!background.length) throw new Error('Texture frames have not been loaded');
  let lo = 0, hi = background.length - 1;
  while (lo < hi) {
    const mid = Math.floor((lo + hi) / 2);
    if (age < (background[mid].ma + background[mid + 1].ma) / 2) hi = mid;
    else lo = mid + 1;
  }
  return background[lo];
}

export function adjacentFrame(ma, forward) {
  const step = forward ? 1 : -1;
  let pos = TEXTURE_FRAMES.findIndex(frame => frame.ma === ma);
  if (pos < 0) return;
  do { pos += step; } while (TEXTURE_FRAMES[pos]?.detailOnly);
  return TEXTURE_FRAMES[pos];
}

// At 7 Ma the globe is back on the 5 Ma map. Follow the selected age
// through the playback grid instead of preloading the lowstand again.
function nextPlaybackFrame(ma, forward) {
  const current = getFrameForMa(ma);
  const step = forward ? 1 : -1;
  const start = forward ? TIMELINE_STOPS.findIndex(age => age > ma)
                        : TIMELINE_STOPS.findLastIndex(age => age < ma);
  for (let i = start; i >= 0 && i < TIMELINE_STOPS.length; i += step) {
    const age = TIMELINE_STOPS[i];
    const next = getFrameForMa(age);
    if (next.exactOnly && !Number.isInteger(age) && !next.holdMs) continue;
    if (next !== current) return next;
  }
}

// Each map samples a subset of the same dated geography. The selected age,
// event stops and gauge readings stay independent of the sampling rate.
const recentSchedules = new Map();
let pliocene = [];
export function configureRecentFrames({yearsBP, coarseBP, topographyBP, climateBP, plioceneBP = []}) {
  if (!Array.isArray(plioceneBP) || plioceneBP.some((y, i) => !Number.isInteger(y) ||
      y % 10000 || y <= 2580000 || y >= 5000000 || (i && y <= plioceneBP[i-1]))) {
    throw new Error('Invalid Pliocene surface dates');
  }
  for (const dates of [yearsBP, coarseBP, topographyBP, climateBP]) {
    if (!Array.isArray(dates) || dates[0] !== 0 || dates.at(-1) !== 2580000 ||
        dates.some((y, i) => !Number.isInteger(y) || (i && y <= dates[i-1]))) {
      throw new Error('Invalid recent map dates');
    }
  }
  const years = new Set(yearsBP), coarse = new Set(coarseBP);
  for (let year = 0; year <= 500000; year += year < 32000 ? 1000 : year < 120000 ? 2000 : 10000) {
    if (!years.has(year)) throw new Error('Missing recent surface at ' + year + ' BP');
  }
  if ([21000,100000,120000,500000].some(y => !coarse.has(y)) ||
      coarseBP.some((y, i) => !years.has(y) || (y !== 21000 && y % 10000) || (i && y - coarseBP[i-1] > 50000)) ||
      yearsBP.some(y => y > 500000 && !coarse.has(y))) {
    throw new Error('Invalid coarse surface dates');
  }
  const frames = new Map(yearsBP.map(year => [year, {
    year, ma: year / 1e6, index: String(year).padStart(5, '0') + 'bp', estimated: year > 120000
  }]));
  const wide = coarseBP.map(y => frames.get(y));
  function schedule(dates) {
    const available = new Set(dates);
    if (dates.some(y => !years.has(y)) || coarseBP.some(y => !available.has(y)) ||
        yearsBP.some(y => y > 120000 && !available.has(y))) {
      throw new Error('Inconsistent recent map dates');
    }
    const samples = dates.map(y => frames.get(y));
    return new Map([
      [10000, wide],
      [1000, samples.filter(f => f.year <= 500000 && f.year % 1000 === 0)],
      [100, samples.filter(f => f.year <= 100000)]
    ]);
  }
  const terrain = schedule(topographyBP), climate = schedule(climateBP);
  pliocene = plioceneBP.map(year => ({
    year, ma: year / 1e6, index: year + 'bp', terrainMa: 5
  }));
  recentSchedules.set('surface', schedule(yearsBP));
  recentSchedules.set('topography', terrain);
  recentSchedules.set('temperature', climate);
  recentSchedules.set('rainfall', climate);
}

export function recentSurfaceAges(stepYears) {
  return recentSchedules.get('surface')?.get(stepYears)?.map(frame => frame.ma) ?? [];
}

// The rapidly changing Mediterranean needs two hard boundaries. Ordinary
// midpoint selection would start the drawdown too early and smear the flood.
function messinianPlan(ma, forward, younger) {
  const year = Math.round(ma * 1e6);
  let i = 0;
  while (i + 1 < messinianFrames.length) {
    const a = messinianFrames[i], b = messinianFrames[i+1];
    if (b.scenario === 'messinian' && a.scenario !== 'messinian') {
      if (year <= 5333000) break;
    } else if (a.scenario === 'messinian' && b.scenario !== 'messinian') {
      if (year <= 5600000) break;
    } else if (year < Math.round((a.ma + b.ma) * 500000)) break;
    i++;
  }
  return {frame: messinianFrames[i], next: forward ? messinianFrames[i+1] : messinianFrames[i-1] ?? younger};
}

// The Pliocene snapshots share one relief map. Older frames have their own coasts.
function neogenePlan(ma, mode, forward, quaternary) {
  const dates = mode === 'topography' ? [] : pliocene;
  const base = getFrameForMa(5);
  const last = quaternary.at(-1);
  const year = Math.round(ma * 1e6);
  let i = 0;
  while (i < dates.length && year * 2 >= dates[i].year + (dates[i+1]?.year ?? 5000000)) i++;
  if (i === dates.length) return messinianPlan(ma, forward, dates.at(-1) ?? last);
  return {frame: dates[i], next: forward ? dates[i+1] ?? base : dates[i-1] ?? last};
}

// Resolve foreground and lookahead together so the latter cannot accidentally
// walk the fine series during a coarser traversal. Midpoint ties go older.
export function texturePlan(ma, mode, stepYears, forward, playing = false) {
  const schedule = recentSchedules.get(mode)?.get(stepYears);
  if (schedule && stepYears === 10000 && ma > schedule.at(-1).ma && ma <= 6) {
    return neogenePlan(ma, mode, forward, schedule);
  }
  if (schedule && ma >= 0 && ma <= schedule.at(-1).ma) {
    const year = Math.round(ma * 1e6);
    let i = 0;
    while (i + 1 < schedule.length && year * 2 >= schedule[i].year + schedule[i+1].year) i++;
    // The last Quaternary map can already be visible before its date.
    if (forward && stepYears === 10000 && i === schedule.length - 1) {
      return {frame: schedule[i], next: mode === 'topography' ? getFrameForMa(5) : pliocene[0] ?? getFrameForMa(5)};
    }
    return {frame: schedule[i], next: schedule[i + (forward ? 1 : -1)]};
  }
  const frame = getFrameForMa(ma);
  if (schedule) return {frame};
  return {frame, next: playing ? nextPlaybackFrame(ma, forward) : adjacentFrame(frame.ma, forward)};
}

// â”€â”€â”€ Keyframe detection threshold â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
// How close (in Ma) the slider must be to an event keyframe to snap to it.
export const PERIOD_SNAP_RADIUS = 8;  // Ma
export const EVENT_SNAP_RADIUS  = 5;  // Ma

// Debounce delay (ms) after slider stops before updating chat context divider
export const SLIDER_DEBOUNCE_MS = 300;

// Texture cache size (number of frames kept in GPU memory; only the surface uses normals and roughness)
export const TEXTURE_CACHE_SIZE = 16;

// Timeline animation duration in seconds for full 0 to 540 Ma playback
// 24 seconds provides a smooth, cinematic cadence (~4.5 frames/sec) with ample lookahead headroom
export const SLIDER_PLAY_DURATION_SEC = 24.0;

// The offline comparison viewer also reads the original strength.
export const NORMAL_MAP_SCALE = 2.0;
export const LEGACY_NORMAL_MAP_SCALE = 0.1;

// â”€â”€â”€ Globe Lighting & Shading Settings â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
// Ambient light intensity (higher keeps unlit terrain readable and prevents pitch-black shadows)
export const GLOBE_AMBIENT_LIGHT = 0.95;

// Directional sunlight intensity (soft key light for specular ocean glints and subtle 3D curvature)
export const GLOBE_SUN_LIGHT = 0.65;

// Shadow lift power applied in the shader to soften deep hillshade crevices
// 1.0 = untouched texture; 0.80 = lifts deep shadows while preserving bright summits
export const GLOBE_SHADOW_LIFT_GAMMA = 0.80;

// Political borders overlay color (0xffffff = crisp white, 0x000000 = black)
export const GLOBE_BORDERS_COLOR = 0xffffff;

// --- Geologic Time Scale Periods -----------------------------------------
// Used for the visual time bar above the slider. Values map exactly to the 0-540 Ma scale.
export const GEOLOGIC_PERIODS = [
  { id: 'Q',  name: 'Quaternary',    start: 0,      end: 2.58,   color: '249, 249, 127' },
  { id: 'N',  name: 'Neogene',       start: 2.58,   end: 23.0,   color: '255, 230, 25' },
  { id: 'Pg', name: 'Paleogene',     start: 23.0,   end: 66.0,   color: '253, 167, 95' },
  { id: 'K',  name: 'Cretaceous',    start: 66.0,   end: 145.0,  color: '127, 198, 78' },
  { id: 'J',  name: 'Jurassic',      start: 145.0,  end: 201.3,  color: '52, 178, 201' },
  { id: 'T',  name: 'Triassic',      start: 201.3,  end: 251.9,  color: '129, 43, 146' },
  { id: 'P',  name: 'Permian',       start: 251.9,  end: 298.9,  color: '240, 64, 40' },
  { id: 'C',  name: 'Carboniferous', start: 298.9,  end: 358.9,  color: '103, 165, 153' },
  { id: 'D',  name: 'Devonian',      start: 358.9,  end: 419.2,  color: '203, 140, 55' },
  { id: 'S',  name: 'Silurian',      start: 419.2,  end: 443.8,  color: '179, 225, 182' },
  { id: 'O',  name: 'Ordovician',    start: 443.8,  end: 485.4,  color: '0, 146, 112' },
  { id: '\u0404', name: 'Cambrian', start: 485.4,  end: 540.0,  color: '127, 160, 86' }
];


