/**
 * The selected age is independent of the visible time window, educational
 * keyframe and globe texture. All event payloads keep the public Ma unit.
 */
import {
  SLIDER_DEBOUNCE_MS, SLIDER_PLAY_DURATION_SEC, EVENT_SNAP_RADIUS,
  GEOLOGIC_PERIODS, TEXTURE_FRAMES, TIMELINE_STOPS, SCRUB_STOPS, formatAge
} from './config.js';
import {
  SCALES, timeWindow, contains, nearest, nextStop, recentContext,
  ageFromText, ageLabel, stepLabel, scaleForDate
} from './timeline.js';

const byId = id => document.getElementById(id);

export function nearestStop(value, range) {
  const {stops, grid} = range ?? {stops: TIMELINE_STOPS, grid: SCRUB_STOPS};
  return stops.includes(value) ? value : nearest(value, grid);
}

export class Slider {
  constructor(container, inputEl, trackOverlay, maLabel, periodLabel, eraLabel, keyframes, playBtn = null) {
    this._container = container;
    this._input = inputEl;
    this._overlay = trackOverlay;
    this._maLabel = maLabel;
    this._periodLabel = periodLabel;
    this._eraLabel = eraLabel;
    this._keyframes = keyframes;
    this._buttons = [[playBtn, 1], [byId('sliderPresentBtn'), -1]];
    this._currentMa = 0;
    this._activeKeyframe = null;
    this._isPlaying = false;
    this._playDurationSec = SLIDER_PLAY_DURATION_SEC;
    this._input.step = 'any';
    this._input.setAttribute('autocomplete', 'off');

    this._shortcuts = [];
    for (const frame of TEXTURE_FRAMES) {
      if (!frame.shortcut) continue;
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'frame-shortcut';
      button.addEventListener('click', () => this.setMa(this._currentMa === frame.ma ? 0 : frame.ma));
      this._maLabel.parentElement.appendChild(button);
      this._shortcuts.push({ button, frame });
    }

    this._initControls();
    this._configureScale(0);
    this._attach();
    this._input.value = '0';
    this._update(0);
  }

  get currentMa() { return this._currentMa; }
  get activeKeyframe() { return this._activeKeyframe; }
  get scaleIndex() { return this._scaleIndex; }

  _initControls() {
    for (const [button, direction] of this._buttons) {
      button?.addEventListener('click', () => this.togglePlay(direction));
    }
    const select = byId('timeScale');
    if (!select) return;
    SCALES.forEach((s,i) => {
      const option = document.createElement('option');
      option.value = String(i);
      option.textContent = s.label;
      select.appendChild(option);
    });
    select.addEventListener('change', () => this.setScale(Number(select.value)));
    byId('timelineOut').addEventListener('click', () => this.setScale(this._scaleIndex-1));
    byId('timelineIn').addEventListener('click', () => this.setScale(this._scaleIndex+1));
    byId('timelineOverview').addEventListener('click', () => this.setScale(0));
    const miniature = byId('timelineOverview').querySelector('.time-miniature');
    miniature.style.backgroundImage = 'linear-gradient(to left,' + GEOLOGIC_PERIODS.map(p =>
      'rgb(' + p.color + ') ' + (p.start / SCALES[0].max * 100) + '% ' +
      (p.end / SCALES[0].max * 100) + '%').join(',') + ')';

    const dialog = byId('ageDialog'), amount = byId('ageAmount');
    const unit = byId('ageUnit'), error = byId('ageError');
    this._maLabel.addEventListener('click', () => {
      this.pause();
      const years = Math.round(this.currentMa * 1e6);
      unit.value = years >= 1e6 ? 'Ma' : years >= 1000 ? 'ka' : 'years';
      amount.value = String(years / (unit.value === 'Ma' ? 1e6 : unit.value === 'ka' ? 1000 : 1));
      error.textContent = '';
      dialog.showModal();
      amount.select();
    });
    byId('ageCancel').addEventListener('click', () => dialog.close());
    byId('ageForm').addEventListener('submit', event => {
      event.preventDefault();
      const ma = ageFromText(amount.value, unit.value);
      if (ma === null) {
        error.textContent = 'Enter a whole number of years, or a decimal age in ka or Ma, within the timeline.';
        amount.focus();
        return;
      }
      dialog.close();
      this.setMa(ma, scaleForDate(ma, this._scaleIndex));
    });
  }

  _configureScale(index) {
    this._scaleIndex = index;
    const range = this._range = timeWindow(SCALES[index]);
    this._input.min = String(range.min);
    this._input.max = String(range.max);
    this._buildGeologicTimeBar();
    this._buildMarkers();
    const select = byId('timeScale');
    if (!select) return;
    select.value = String(index);
    byId('timelineOut').disabled = index === 0;
    byId('timelineIn').disabled = index === SCALES.length - 1;
    const overview = byId('timelineOverview');
    overview.hidden = index === 0;
    overview.style.setProperty('--extent', (range.span / SCALES[0].max * 100) + '%');
    byId('timeStep').textContent = 'Step · ' + stepLabel(range.stepYears);
    const axis = byId('sliderAxis');
    const ticks = index === 0 ? 2 : index === 1 ? range.span : 5;
    axis.replaceChildren();
    for (let i = 0; i <= ticks; i++) {
      const tick = document.createElement('span');
      tick.textContent = ageLabel(Number((range.max - range.span*i/ticks).toFixed(6)));
      axis.appendChild(tick);
    }
  }

  setScale(index) {
    if (!SCALES[index] || this._scaleIndex === index) return;
    const {min, max} = SCALES[index];
    this.setMa(Math.max(min, Math.min(max, this._currentMa)), index);
  }

  _buildGeologicTimeBar() {
    const bar = byId('geologicTimeBar');
    if (!bar) return;
    // Keep the Samsung browser's canvas when the periods are rebuilt.
    bar.querySelectorAll('.period-block').forEach(el => el.remove());
    const {bands, span, min, max} = this._range;
    for (const period of bands) {
      const block = document.createElement('button');
      block.type = 'button';
      block.className = 'period-block';
      const frac = (period.end - period.start)/span;
      const edges = Number(period.start === min) + Number(period.end === max);
      const inset = '(var(--slider-thumb-radius, 8px) - 1px)';
      block.style.width = 'calc((100% - ' + inset + ' * 2) * ' + frac + ' + ' + inset + ' * ' + edges + ')';
      block.dataset.periodColor = period.color;
      block.style.backgroundColor = 'rgba(' + period.color + ', 0.25)';
      block.textContent = this._scaleIndex && frac > .17 ? period.name : period.id;
      block.title = period.name + ' (' + ageLabel(period.end) + ' – ' + ageLabel(period.start) + ')';
      block.setAttribute('aria-label', 'Jump to ' + block.title);
      block.addEventListener('click', () => {
        const middle = (period.start + period.end)/2;
        const target = nearestStop(middle, this._range);
        this.setMa(target >= period.start && target <= period.end ? target : middle);
      });
      bar.appendChild(block);
    }
    bar.dispatchEvent(new Event('bandschange'));
  }

  _buildMarkers() {
    this._overlay.replaceChildren();
    this._markers = [];
    for (const kf of this._keyframes) {
      if (!contains(this._range, kf.ma)) continue;
      const pct = (kf.ma - this._range.min) / this._range.span * 100;
      const el = document.createElement('button');
      el.type = 'button';
      el.className = 'slider-marker' + (kf.type === 'event' ? ' event' : '');
      // Leave the drag handle usable when a marker is too close to an endpoint.
      if (pct > 1 && pct < 99) el.className += ' selectable';
      el.style.right = pct + '%';
      el.title = kf.label + ' (' + ageLabel(kf.ma) + ')';
      el.setAttribute('aria-label', 'Jump to ' + el.title);
      el.addEventListener('click', () => this.setMa(kf.ma));
      this._overlay.appendChild(el);
      this._markers.push({kf, el});
    }
  }

  _attach() {
    const input = this._input;
    input.addEventListener('pointerdown', () => this.pause());
    input.addEventListener('keydown', e => {
      const delta = {ArrowLeft: 1, ArrowUp: 1, ArrowRight: -1, ArrowDown: -1}[e.key];
      const {stops, min, max} = this._range;
      if (delta) this.setMa(nextStop(this.currentMa, delta, stops));
      else if (e.key === 'Home') this.setMa(min);
      else if (e.key === 'End') this.setMa(max);
      else return;
      e.preventDefault();
    });
    input.addEventListener('input', () => {
      this.pause();
      // Several ticks now show the lowstand. A wider snap would hide nearby stages.
      const ma = nearestStop(Number(input.value), this._range);
      this._setSliderValue(ma, 'drag');
      clearTimeout(this._debounceTimer);
      this._debounceTimer = setTimeout(() => this._settle(), SLIDER_DEBOUNCE_MS);
    });
    input.addEventListener('change', () => {
      input.value = String(this.currentMa);
      this._emit('machange', { ma: this.currentMa, source: 'settle' });
    });
  }

  _emit(name, detail) {
    this._container.dispatchEvent(new CustomEvent(name, { detail, bubbles: true }));
  }

  _settle() {
    if (this._activeKeyframe) {
      this._emit('keyframesettle', {keyframe: this._activeKeyframe, ma: this.currentMa});
    }
  }

  setMa(ma, index = this._scaleIndex) {
    this.pause();
    clearTimeout(this._debounceTimer);
    const value = Number(ma);
    if (!Number.isFinite(value)) return;
    if (!contains(SCALES[index], value)) index = 0;
    if (index !== this._scaleIndex) this._configureScale(index);
    const {min, max} = this._range;
    this._setSliderValue(Math.min(max, Math.max(min, value)), 'direct');
    this._settle();
  }

  reset() { this.setMa(0, 0); }

  togglePlay(direction = 1) {
    if (this._isPlaying && direction === this._direction) this.pause();
    else this.play(direction);
  }

  play(direction = 1) {
    if (this._isPlaying && direction === this._direction) return;
    this.pause();
    clearTimeout(this._debounceTimer);
    this._direction = direction;
    this._isPlaying = true;
    this._updatePlayButtonUI();

    const {min, max, span, holds} = this._range;
    const past = direction > 0;
    const start = past ? min : max, end = past ? max : min;
    if (this.currentMa === end) this._setSliderValue(start, 'play');
    let position = this.currentMa, holdUntil = 0;
    const stops = past ? holds : holds.slice().reverse();
    const rate = direction * span / (this._playDurationSec * 1000);
    this._lastPlayTimestamp = performance.now();

    const step = timestamp => {
      if (!this._isPlaying) return;
      const elapsed = Math.max(0, timestamp - Math.max(holdUntil, this._lastPlayTimestamp));
      this._lastPlayTimestamp = timestamp;
      if (timestamp >= holdUntil) {
        const next = position + elapsed * rate;
        // Test the unsnapped interval in either direction. A slow frame can
        // cross the entire event, even before the first normal step.
        const stop = stops.find(f => (f.ma-position)*direction > 0);
        if (stop && (next-stop.ma)*direction >= 0) {
          position = stop.ma;
          holdUntil = timestamp + stop.holdMs;
          if (position !== this.currentMa) this._setSliderValue(position, 'play');
        } else if ((next-end)*direction >= 0) {
          if (end !== this.currentMa) this._setSliderValue(end, 'play');
          this.pause();
          return;
        } else {
          position = next;
          const age = nearestStop(position, this._range);
          if ((age-this.currentMa)*direction > 0 && (!stop || (age-stop.ma)*direction < 0)) {
            this._setSliderValue(age, 'play');
          }
        }
      }
      this._playAnimId = requestAnimationFrame(step);
    };
    this._playAnimId = requestAnimationFrame(step);
  }

  pause() {
    if (!this._isPlaying) return;
    this._isPlaying = false;
    cancelAnimationFrame(this._playAnimId);
    this._updatePlayButtonUI();
    this._settle();
  }

  _updatePlayButtonUI() {
    for (const [button, direction] of this._buttons) {
      if (!button) continue;
      const active = this._isPlaying && this._direction === direction;
      button.classList.toggle('playing', active);
      button.title = active ? 'Pause playback' : direction > 0 ? 'Play toward the past' : 'Play toward today';
      button.setAttribute('aria-label', button.title);
    }
  }

  _setSliderValue(ma, source) {
    this._currentMa = ma;
    this._input.value = String(ma);
    const previous = this._activeKeyframe;
    this._update(ma);
    this._emit('machange', { ma, source, direction: source === 'play' ? this._direction : undefined });
    if (this._activeKeyframe && this._activeKeyframe !== previous) {
      this._emit('keyframechange', { keyframe: this._activeKeyframe, ma });
    }
  }

  _update(ma) {
    this._maLabel.textContent = ageLabel(ma);
    this._maLabel.setAttribute('aria-label', ageLabel(ma) + ' · Go to an age');
    this._input.setAttribute('aria-valuetext', ma === 0 ? 'Today' :
      Math.round(ma * 1e6).toLocaleString('en-US') + ' years ago');
    for (const {button, frame} of this._shortcuts) {
      const active = frame.ma === ma;
      button.hidden = !contains(this._range, frame.ma);
      button.textContent = active ? 'Today' : frame.shortcut + ' · ' + formatAge(frame.ma);
      button.title = active ? 'Return to the present' :
        (this._keyframes.find(k => k.id === frame.event)?.label || frame.shortcut)
        + ' (' + formatAge(frame.ma) + ')';
    }

    const kf = this._activeKeyframe = this._findBestKeyframe(ma);
    if (kf) {
      const band = this._range.bands.find(b => b.start <= ma && ma <= b.end);
      const name = kf.type === 'event' ? kf.label : band?.name || kf.period || kf.label;
      this._periodLabel.textContent = name;
      this._periodLabel.title = name;
      if (this._eraLabel) this._eraLabel.textContent = name + ' · ' + ageLabel(ma);
    }
    for (const marker of this._markers) {
      marker.el.classList.toggle('active', marker.kf === kf);
    }
  }

  _findBestKeyframe(ma) {
    // 1. Check event keyframes first if within their snap radius
    let bestEvent = null, bestEventDist = Infinity;
    for (const kf of this._keyframes) {
      if (kf.type === 'event') {
        const radius = kf.snapRadius !== undefined ? kf.snapRadius : EVENT_SNAP_RADIUS;
        const d = Math.abs(kf.ma - ma);
        if (d <= radius && d < bestEventDist) {
          bestEventDist = d;
          bestEvent = kf;
        }
      }
    }
    if (bestEvent) return bestEvent;

    const context = recentContext(ma);
    const recent = context && this._keyframes.find(kf => kf.id === context);
    if (recent) return recent;

    // 2. Determine which geologic period (from GEOLOGIC_PERIODS) contains `ma`,
    //    so period transitions align with the true ICS boundaries on the GTS ribbon.
    const currentGeoPeriod = GEOLOGIC_PERIODS
      ? GEOLOGIC_PERIODS.find(p => ma >= p.start && ma <= p.end)
      : null;

    if (currentGeoPeriod) {
      let bestInPeriod = null, bestInPeriodDist = Infinity;
      for (const kf of this._keyframes) {
        if (kf.type === 'period' && kf.period === currentGeoPeriod.name) {
          const d = Math.abs(kf.ma - ma);
          if (d < bestInPeriodDist) {
            bestInPeriodDist = d;
            bestInPeriod = kf;
          }
        }
      }
      if (bestInPeriod) return bestInPeriod;
    }

    // 3. Fallback: closest period keyframe overall
    let bestPeriod = null, bestPeriodDist = Infinity;
    for (const kf of this._keyframes) {
      if (kf.type === 'period') {
        const d = Math.abs(kf.ma - ma);
        if (d < bestPeriodDist) {
          bestPeriodDist = d;
          bestPeriod = kf;
        }
      }
    }
    if (bestPeriod) return bestPeriod;

    // 4. Fallback to closest keyframe of any type
    let best = null, bestDist = Infinity;
    for (const kf of this._keyframes) {
      const d = Math.abs(kf.ma - ma);
      if (d < bestDist) {
        bestDist = d;
        best = kf;
      }
    }
    return best || this._keyframes[0];
  }
}
