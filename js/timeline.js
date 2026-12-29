// Public dates use Ma, like the globe and frame manifest. Construct the
// regular grid in years so strict lookups such as 0.021 always work.
import { MIN_MA, MAX_MA, GEOLOGIC_PERIODS, TEXTURE_FRAMES, recentSurfaceAges, formatAge } from './config.js';

const MILLION = 1_000_000;

// International Chronostratigraphic Chart, December 2024.
// https://stratigraphy.org/ICSchart/ChronostratChart2024-12.pdf
const holocene = { name: 'Holocene', id: 'H', start: 0, end: .0117, color: '255, 230, 155' };
const late = { name: 'Late Pleistocene', id: 'Late', start: .0117, end: .129, color: '116, 200, 220' };
const epochs = [
  holocene,
  { name: 'Pleistocene', id: 'Pleist.', start: .0117, end: 2.58, color: '110, 179, 218' },
  { name: 'Pliocene', id: 'Plio.', start: 2.58, end: 5.333, color: '249, 216, 92' }
];
const subdivisions = [
  holocene, late,
  { name: 'Middle Pleistocene', id: 'Middle', start: .129, end: .774, color: '120, 146, 216' }
];
const stages = [
  { name: 'Meghalayan', id: 'M', start: 0, end: .0042, color: '250, 210, 132' },
  { name: 'Northgrippian', id: 'N', start: .0042, end: .0082, color: '209, 211, 135' },
  { name: 'Greenlandian', id: 'G', start: .0082, end: .0117, color: '122, 200, 150' },
  late
];

export const SCALES = [
  { label: 'Deep time', min: MIN_MA, max: MAX_MA, stepYears: MILLION, bands: GEOLOGIC_PERIODS },
  { label: 'Last 5 Ma', min: 0, max: 5, stepYears: 10000, bands: epochs },
  { label: 'Last 500 ka', min: 0, max: .5, stepYears: 1000, bands: subdivisions },
  { label: 'Last 100 ka', min: 0, max: .1, stepYears: 100, bands: stages }
];

export const ageLabel = ma => ma === 0 ? 'Today' : formatAge(ma);
export const stepLabel = years => years < 1000 ? years + ' years' : formatAge(years / MILLION);
export const contains = (scale, ma) => ma >= scale.min && ma <= scale.max;

export function timeWindow(scale, frames = TEXTURE_FRAMES) {
  const {min, max, stepYears} = scale;
  const start = Math.round(min * MILLION), end = Math.round(max * MILLION);
  if (!(start < end && Number.isInteger(stepYears) && stepYears > 0)) throw new RangeError('Invalid time window');
  const grid = new Set([max]);
  for (let year = start; year < end; year += stepYears) grid.add(year / MILLION);
  // Keep the 100-year ticks and allow exact 250/750 BP samples between
  // them. Samples add no event markers, chapter changes or playback holds.
  for (const age of recentSurfaceAges(stepYears)) if (contains(scale, age)) grid.add(age);
  const included = frames.filter(f => contains(scale, f.ma));
  const stops = new Set(grid);
  for (const frame of included) {
    stops.add(frame.ma);
    // Keep point events out of the full 540 Ma drag intervals. Include them
    // in the finer grids and in keyboard navigation at every scale.
    if (!frame.event || stepYears < MILLION) grid.add(frame.ma);
  }
  const ordered = values => [...values].sort((a,b) => a-b);
  const bands = scale.bands.filter(b => b.end > min && b.start < max).map(b => ({
    ...b, start: Math.max(min, b.start), end: Math.min(max, b.end)
  }));
  return {...scale, bands, stops: ordered(stops), grid: ordered(grid),
          holds: included.filter(f => f.holdMs), span: max-min};
}

export function nearest(value, stops) {
  let lo = 0, hi = stops.length - 1;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (value < (stops[mid] + stops[mid+1])/2) hi = mid;
    else lo = mid + 1;
  }
  return stops[lo];
}

export function nextStop(age, direction, stops) {
  const index = stops.findIndex(s => s >= age);
  if (index < 0) return stops.at(-1);
  const next = direction < 0 ? index - 1 : index + Number(stops[index] === age);
  return stops[next] ?? age;
}

export function ageFromText(text, unit) {
  const match = text.trim().match(/^(\d[\d.,\s]*|[.,]\d+)\s*(ma|ka|years?|yr)?$/i);
  if (!match) return null;
  const scale = (match[2] || unit).toLowerCase();
  let number = match[1].trim();
  const years = !['ma', 'ka'].includes(scale);
  if (years && /^\d{1,3}([, ]\d{3})+$/.test(number)) number = number.replace(/[, ]/g, '');
  if (!/^(?:\d+(?:[.,]\d+)?|[.,]\d+)$/.test(number)) return null;
  const value = Number(number.replace(',', '.')) * (years ? 1 : scale === 'ka' ? 1000 : MILLION);
  if (!Number.isFinite(value) || value > MAX_MA * MILLION || Math.abs(value-Math.round(value)) > 1e-7) return null;
  return Math.round(value) / MILLION;
}

// Prefer the current scale when it can represent a typed date. Preserve
// off-grid ages exactly even when no preset has a matching tick.
export function scaleForDate(ma, current) {
  const year = Math.round(ma * MILLION);
  const fits = s => contains(s, ma) && (year - Math.round(s.min*MILLION)) % s.stepYears === 0;
  if (fits(SCALES[current])) return current;
  const exact = SCALES.findIndex(fits);
  return exact >= 0 ? exact : SCALES.findLastIndex(s => contains(s, ma));
}

export function recentContext(ma) {
  if (ma <= holocene.end) return 'holocene';
  if (ma <= late.end) return 'late_pleistocene';
  if (ma <= .774) return 'mid_pleistocene';
  if (ma <= 2.58) return 'early_quaternary';
  return null;
}

export function bindTimelineData({slider, globe, gauges, chat, keyframes, climateTimeline,
                                  container, sources, gaugeContainer, gaugeOptions}) {
  // The selected age, displayed frame and available observations can differ.
  const readings = new Map(keyframes.filter(k => k.climateData).map(k => [k.ma, k.climateData]));
  for (const [age, values] of Object.entries(climateTimeline ?? {})) readings.set(Number(age), values);

  function updateSources() {
    const ma = slider.currentMa;
    const details = [];
    if (globe.estimatedSurface) {
      details.push('Estimated globe · ' + ageLabel(globe.displayedMa));
    } else if (globe.displayedMa != null && globe.displayedMa !== ma) {
      details.push('Globe · ' + ageLabel(globe.displayedMa));
    }
    if (!readings.has(ma) && !gaugeContainer.hidden) {
      details.push('No gauge data');
    }
    sources.textContent = details.join('  /  ');
    sources.title = globe.estimatedSurface
      ? 'Beyond 120 ka, ice and vegetation are estimated from younger maps using regional ice volumes, northern temperatures and sea level. Coastlines use modern bedrock.'
      : details.length ? 'The globe uses dated reconstructions. Gauges show only readings for the selected date.' : '';
  }
  globe.onFrameChange = updateSources;
  container.addEventListener('machange', e => {
    const { ma, source, direction } = e.detail;
    globe.setMa(ma, source, SCALES[slider.scaleIndex].stepYears, direction);
    gauges.updateGauges(readings.get(ma));
    chat.setSelectedAge(ma);
    updateSources();
  });
  for (const input of gaugeOptions) {
    input.checked = false;
    input.addEventListener('change', () => {
      gauges.setVisible(input.value, input.checked);
      updateSources();
    });
  }
  updateSources();
}
