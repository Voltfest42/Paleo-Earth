/**
 * globe.js — Three.js globe with discrete texture frame switching
 *
 * Uses MeshStandardMaterial for high-fidelity PBR rendering and lighting.
 * Atmosphere is rendered via a dedicated additive Fresnel shell that stays
 * strictly locked to the silhouette rim at all camera rotations and angles.
 *
 * Generated normals use the diffuse resolution and full tangent-space slopes.
 */

import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import {
  TEXTURE_CACHE_SIZE,
  NORMAL_MAP_SCALE,
  MAP_ROOTS,
  GLOBE_AMBIENT_LIGHT,
  GLOBE_SUN_LIGHT,
  GLOBE_SHADOW_LIFT_GAMMA,
  getFrameForMa,
  texturePlan,
  baseMapPaths,
  bordersPath,
  GLOBE_BORDERS_COLOR,
  continentIdPath,
  continentOutlinePath,
} from './config.js';

// ─── Atmosphere Fresnel Shaders (Pure View Space) ───────────────────────
const ATMO_VERT = /* glsl */`
  varying vec3 vViewNormal;
  varying vec3 vViewPosition;

  void main() {
    vViewNormal   = normalize(normalMatrix * normal);
    vec4 mvPos    = modelViewMatrix * vec4(position, 1.0);
    vViewPosition = -mvPos.xyz;
    gl_Position   = projectionMatrix * mvPos;
  }
`;

const ATMO_FRAG = /* glsl */`
  varying vec3 vViewNormal;
  varying vec3 vViewPosition;

  void main() {
    vec3 N = normalize(vViewNormal);
    vec3 V = normalize(vViewPosition);

    // In View Space, facing the camera directly gives dotNV = 1.0 -> fresnel = 0.0 (fully transparent)
    // Grazing silhouette edges give dotNV -> 0.0 -> fresnel -> 1.0 (crisp glowing rim)
    float dotNV = dot(N, V);
    if (dotNV <= 0.0) discard;

    float fresnel = pow(1.0 - dotNV, 3.5);
    vec3 atmoColor = vec3(0.38, 0.68, 1.0);

    gl_FragColor = vec4(atmoColor, fresnel * 0.7);
  }
`;

// ─── LRU texture cache ──────────────────────────────────────────────────
function disposeFrame(frame) {
  frame?.diffuse.dispose();
  frame?.normal?.dispose();
  frame?.roughness?.dispose();
}

class TextureCache {
  constructor(loader, maxSize) {
    this._loader    = loader;
    this._maxSize   = maxSize;
    this._map       = new Map();
    this._pending   = new Map();
    this._activeKey = null;
    this.mode = 'surface';
    this._retained = null;
  }

  has(key) {
    return this._map.has(key);
  }

  isPending(key) {
    return this._pending.has(key);
  }

  setActiveKey(key) {
    disposeFrame(this._retained);
    this._retained = null;
    this._activeKey = key;
    if (this._map.has(key)) {
      this._map.get(key).lastUsed = Date.now();
    }
  }

  async getFrame(index, ma) {
    const key = `${index}_${ma}`;
    if (this._map.has(key)) {
      const entry = this._map.get(key);
      entry.lastUsed = Date.now();
      return entry;
    }

    if (this._pending.has(key)) {
      return this._pending.get(key);
    }

    const mode = this.mode;
    const paths = baseMapPaths(mode, index, ma);
    const promise = Promise.allSettled(paths.map(path => path ? this._load(path) : null)).then(results => {
      // Quality or base map changes invalidate pending loads, even for the same frame.
      const failed = results.find(r => r.status === 'rejected');
      if (this._pending.get(key) !== promise || failed) {
        for (const result of results) result.value?.dispose();
        if (failed && this._pending.get(key) === promise) throw failed.reason;
        return null;
      }
      this._pending.delete(key);

      const [diffuse, normal, roughness] = results.map(r => r.value);
      diffuse.colorSpace   = THREE.SRGBColorSpace;
      if (normal) normal.colorSpace = THREE.NoColorSpace;
      if (roughness) roughness.colorSpace = THREE.NoColorSpace;

      const entry = { mode, diffuse, normal, roughness, lastUsed: Date.now() };
      this._map.set(key, entry);
      this._evict();
      return entry;
    }).catch(err => {
      if (this._pending.get(key) === promise) this._pending.delete(key);
      throw err;
    });

    this._pending.set(key, promise);
    return promise;
  }

  preload(index, ma) {
    const key = `${index}_${ma}`;
    if (this._map.has(key) || this._pending.has(key)) return;
    this.getFrame(index, ma).catch(() => {});
  }

  _load(path) {
    return new Promise((resolve, reject) => {
      this._loader.load(path, resolve, undefined, reject);
    });
  }

  _evict() {
    while (this._map.size > this._maxSize) {
      let oldest = Infinity, oldestKey = null;
      for (const [key, entry] of this._map) {
        if (key === this._activeKey) continue;
        if (entry.lastUsed < oldest) {
          oldest = entry.lastUsed;
          oldestKey = key;
        }
      }
      if (!oldestKey) break;
      disposeFrame(this._map.get(oldestKey));
      this._map.delete(oldestKey);
    }
  }

  dispose(keepDisplayed = false) {
    // Keep at most one old frame live until the replacement is ready to draw.
    if (!keepDisplayed) {
      disposeFrame(this._retained);
      this._retained = null;
    }
    for (const [key, entry] of this._map) {
      if (keepDisplayed && key === this._activeKey) this._retained = entry;
      else disposeFrame(entry);
    }
    this._activeKey = null;
    this._map.clear();
    this._pending.clear();
  }
}

// ─── LRU border texture cache ───────────────────────────────────────────
class BorderTextureCache {
  constructor(loader, maxSize) {
    this._loader  = loader;
    this._maxSize = maxSize;
    this._map     = new Map();
    this._pending = new Map();
  }

  has(key) {
    return this._map.has(key);
  }

  async getBorder(index, ma) {
    const key = `${index}_${ma}`;
    if (this._map.has(key)) {
      const tex = this._map.get(key);
      tex.lastUsed = Date.now();
      return tex;
    }

    if (this._pending.has(key)) {
      return this._pending.get(key);
    }

    const promise = this._load(bordersPath(index, ma)).then(tex => {
      if (this._pending.get(key) !== promise) {
        tex.dispose();
        return null;
      }
      this._pending.delete(key);
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.lastUsed   = Date.now();
      this._map.set(key, tex);
      this._evict();
      return tex;
    }).catch(err => {
      if (this._pending.get(key) === promise) this._pending.delete(key);
      throw err;
    });

    this._pending.set(key, promise);
    return promise;
  }

  preload(index, ma) {
    const key = `${index}_${ma}`;
    if (this._map.has(key) || this._pending.has(key)) return;
    this.getBorder(index, ma).catch(() => {});
  }

  _load(path) {
    return new Promise((resolve, reject) => {
      this._loader.load(path, resolve, undefined, reject);
    });
  }

  _evict() {
    while (this._map.size > this._maxSize) {
      let oldest = Infinity, oldestKey = null;
      for (const [key, tex] of this._map) {
        if (tex.lastUsed < oldest) {
          oldest = tex.lastUsed;
          oldestKey = key;
        }
      }
      if (!oldestKey) break;
      const tex = this._map.get(oldestKey);
      tex.dispose();
      this._map.delete(oldestKey);
    }
  }

  dispose() {
    for (const tex of this._map.values()) {
      tex.dispose();
    }
    this._map.clear();
    this._pending.clear();
  }
}

// ─── Globe class ────────────────────────────────────────────────────────
export class Globe {
  constructor(container) {
    this._container           = container;
    this._animId              = null;
    this._ticket              = 0;
    this._appliedTicket       = 0;
    this._targetFrame         = null;
    this._selectedMa          = null;
    this._stepYears           = 1e6;
    this._playBatch           = null;
    this._displayedFrame      = null;
    this._displayedMa         = null;
    this._displayedMode       = 'surface';
    this._debounceTimer       = null;

    // Political borders overlay state
    this._showBorders          = false;
    this._showContinents       = false;
    this._idCanvas = document.createElement('canvas');
    this._idCtx = this._idCanvas.getContext('2d', { willReadFrequently: true });
    this._raycaster = new THREE.Raycaster();
    this._hoveredColorStr = null;
    this._targetBordersOpacity = 0.0;

    this._init();
    this._buildStars();
    this._buildGlobe();
    this._buildAtmosphere();
    this._addLights();
    this._setupControls();
    this._setupResize();
    this._animate();
  }

  // ── Scene / renderer ──────────────────────────────────────────────────
  _init() {
    const w = this._container.clientWidth;
    const h = this._container.clientHeight;

    this._scene    = new THREE.Scene();
    this._camera   = new THREE.PerspectiveCamera(40, w / h, 0.1, 1000);
    // Halfway point between close-up (2.8) and max zoom-out (6.0) for comfortable full-globe framing
    this._camera.position.set(0, 0, 4.4);

    this._renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    this._renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this._renderer.setSize(w, h);
    const isSamsung = typeof navigator !== 'undefined' && /SamsungBrowser/i.test(navigator.userAgent);
    this._renderer.outputColorSpace = THREE.SRGBColorSpace;
    this._renderer.toneMapping = THREE.LinearToneMapping;
    this._renderer.toneMappingExposure = isSamsung ? 1.25 : 1.0;
    this._container.appendChild(this._renderer.domElement);

    this._loader       = new THREE.TextureLoader();
    this._cache        = new TextureCache(this._loader, TEXTURE_CACHE_SIZE);
    this._bordersCache = new BorderTextureCache(this._loader, TEXTURE_CACHE_SIZE);
  }

  // ── Stars ─────────────────────────────────────────────────────────────
  _buildStars() {
    const count  = 8000;
    const positions = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      let x, y, z, dist;
      do {
        x = (Math.random() - 0.5) * 400;
        y = (Math.random() - 0.5) * 400;
        z = (Math.random() - 0.5) * 400;
        dist = Math.sqrt(x*x + y*y + z*z);
      } while (dist < 50); // Prevent stars from spawning too close to the Earth/Camera

      positions[i * 3]     = x;
      positions[i * 3 + 1] = y;
      positions[i * 3 + 2] = z;
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    const mat = new THREE.PointsMaterial({
      color: 0xffffff,
      size: 0.3,
      sizeAttenuation: true,
      transparent: true,
      opacity: 0.7,
    });
    this._scene.add(new THREE.Points(geo, mat));
  }

  // ── Globe mesh (Standard Material) ────────────────────────────────────
  _buildGlobe() {
    // 1x1 initial placeholders so Three.js compiles the PBR shader program with all
    // three map channels (map, normalMap, roughnessMap) active immediately at startup.
    const diffusePlaceholder = new THREE.DataTexture(
      new Uint8Array([10, 15, 30, 255]),
      1, 1, THREE.RGBAFormat
    );
    diffusePlaceholder.needsUpdate = true;

    // Flat tangent-space normal (0.5, 0.5, 1.0) -> RGB (128, 128, 255)
    const normalPlaceholder = new THREE.DataTexture(
      new Uint8Array([128, 128, 255, 255]),
      1, 1, THREE.RGBAFormat
    );
    normalPlaceholder.needsUpdate = true;

    // Neutral mid-roughness placeholder (180/255 ≈ 0.70)
    const roughPlaceholder = new THREE.DataTexture(
      new Uint8Array([180, 180, 180, 255]),
      1, 1, THREE.RGBAFormat
    );
    roughPlaceholder.needsUpdate = true;

    // Transparent 1x1 initial placeholder for political borders overlay
    
    const outlinePlaceholder = new THREE.DataTexture(new Uint8Array([0,0,0,0]), 1, 1, THREE.RGBAFormat);
    outlinePlaceholder.needsUpdate = true;
    const idPlaceholder = new THREE.DataTexture(new Uint8Array([0,0,0,0]), 1, 1, THREE.RGBAFormat);
    idPlaceholder.needsUpdate = true;
    const bordersPlaceholder = new THREE.DataTexture(
      new Uint8Array([0, 0, 0, 0]),
      1, 1, THREE.RGBAFormat
    );
    bordersPlaceholder.needsUpdate = true;

    // Uniforms object shared between Three.js shader and Globe controller
    this._customUniforms = {
      reliefGain: { value: 0 },
      bordersMap:     { value: bordersPlaceholder },

      continentOutlineMap: { value: outlinePlaceholder },
      continentIdMap: { value: idPlaceholder },
      continentsOpacity: { value: 0.0 },
      hoveredContinentColor: { value: new THREE.Color(0,0,0) },
      hoveredContinentUiColor: { value: new THREE.Color(0,0,0) },
      hoveredGlowOpacity: { value: 0.0 },

      bordersOpacity: { value: 0.0 },
      bordersColor:   { value: new THREE.Color(GLOBE_BORDERS_COLOR) },
    };

    this._globeMaterial = new THREE.MeshStandardMaterial({
      map:           diffusePlaceholder,
      normalMap:     normalPlaceholder,
      normalMapType: THREE.TangentSpaceNormalMap,
      normalScale:   new THREE.Vector2(NORMAL_MAP_SCALE, NORMAL_MAP_SCALE),
      roughnessMap:  roughPlaceholder,
      roughness:     1.0,
      metalness:     0.0,
    });

    // Shader hook: inject border overlay and shadow softening
    this._globeMaterial.onBeforeCompile = (shader) => {
      // Connect custom uniforms
      shader.uniforms.reliefGain     = this._customUniforms.reliefGain;
      shader.uniforms.bordersMap     = this._customUniforms.bordersMap;
      shader.uniforms.bordersOpacity = this._customUniforms.bordersOpacity;
      shader.uniforms.bordersColor   = this._customUniforms.bordersColor;
      
      shader.uniforms.continentOutlineMap = this._customUniforms.continentOutlineMap;
      shader.uniforms.continentIdMap = this._customUniforms.continentIdMap;
      shader.uniforms.continentsOpacity = this._customUniforms.continentsOpacity;
      shader.uniforms.hoveredContinentColor = this._customUniforms.hoveredContinentColor;
      shader.uniforms.hoveredContinentUiColor = this._customUniforms.hoveredContinentUiColor;
      shader.uniforms.hoveredGlowOpacity = this._customUniforms.hoveredGlowOpacity;

      // Declare uniforms in fragment shader header
      shader.fragmentShader = shader.fragmentShader.replace(
        '#include <map_pars_fragment>',
        /* glsl */`
        #include <map_pars_fragment>
        
        uniform float reliefGain;
        uniform sampler2D bordersMap;
        uniform float bordersOpacity;
        uniform vec3 bordersColor;
        
        uniform sampler2D continentOutlineMap;
        uniform sampler2D continentIdMap;
        uniform float continentsOpacity;
        uniform vec3 hoveredContinentColor;
        uniform vec3 hoveredContinentUiColor;
        uniform float hoveredGlowOpacity;

        `
      );

      // Blend border overlay over diffuseColor
      shader.fragmentShader = shader.fragmentShader.replace(
        '#include <map_fragment>',
        /* glsl */`
        #ifdef USE_MAP
          vec4 sampledDiffuseColor = texture2D( map, vMapUv );
          #ifdef DECODE_VIDEO_TEXTURE
            sampledDiffuseColor = vec4( mix( pow( sampledDiffuseColor.rgb * 0.9478672986 + vec3( 0.0521327014 ), vec3( 2.4 ) ), sampledDiffuseColor.rgb * 0.0773993808, vec3( lessThanEqual( sampledDiffuseColor.rgb, vec3( 0.04045 ) ) ) ), sampledDiffuseColor.w );
          #endif
          if (reliefGain > 0.0) {
            sampledDiffuseColor.rgb *= reliefGain;
          } else {
            #if ${GLOBE_SHADOW_LIFT_GAMMA < 1.0 ? '1' : '0'}
              sampledDiffuseColor.rgb = pow(sampledDiffuseColor.rgb, vec3(${GLOBE_SHADOW_LIFT_GAMMA.toFixed(2)}));
            #endif
          }
          diffuseColor *= sampledDiffuseColor;

          
          // Political border overlay
          if (bordersOpacity > 0.0) {
            vec4 borderSample = texture2D( bordersMap, vMapUv );
            diffuseColor.rgb = mix( diffuseColor.rgb, bordersColor, borderSample.r * bordersOpacity );
          }

          // Continents Outline overlay
          if (continentsOpacity > 0.0) {
            vec4 outlineSample = texture2D( continentOutlineMap, vMapUv );
            // outlineSample has the color in rgb and opacity in a
            diffuseColor.rgb = mix( diffuseColor.rgb, outlineSample.rgb, outlineSample.a * continentsOpacity );
          }

          // Hover Glow
          if (hoveredGlowOpacity > 0.0) {
            vec4 idSample = texture2D( continentIdMap, vMapUv );
            // Match color
            float dist = distance(idSample.rgb, hoveredContinentColor);
            if (dist < 0.05 && idSample.a > 0.1) {
              // Additive glow
              diffuseColor.rgb += hoveredContinentUiColor * hoveredGlowOpacity;
            }
          }

        #endif
        `
      );
    };

    const geo = new THREE.SphereGeometry(1, 128, 64);
    this._globe = new THREE.Mesh(geo, this._globeMaterial);
    this._scene.add(this._globe);
  }

  // ── Atmosphere Rim Glow (Dedicated Additive Layer) ────────────────────
  _buildAtmosphere() {
    const geo = new THREE.SphereGeometry(1.012, 64, 32);
    const mat = new THREE.ShaderMaterial({
      vertexShader:   ATMO_VERT,
      fragmentShader: ATMO_FRAG,
      blending:       THREE.AdditiveBlending,
      transparent:    true,
      depthWrite:     false,
      side:           THREE.FrontSide,
    });
    this._atmoMesh = new THREE.Mesh(geo, mat);
    this._scene.add(this._atmoMesh);
  }

  // ── Lights ────────────────────────────────────────────────────────────
  _addLights() {
    const isSamsung = typeof navigator !== 'undefined' && /SamsungBrowser/i.test(navigator.userAgent);
    // Balanced ambient light so terrain colors, coastlines, and shadowed slopes
    // remain visible, readable, and true to their authored brightness:
    this._ambientLight = new THREE.AmbientLight(0xffffff, isSamsung ? GLOBE_AMBIENT_LIGHT * 1.25 : GLOBE_AMBIENT_LIGHT);
    this._scene.add(this._ambientLight);

    // Directional key light mounted to the camera: provides subtle 3D curvature,
    // gentle relief enhancement, and ocean specular glints without harsh contrast
    this._sunLight = new THREE.DirectionalLight(0xfff8ee, isSamsung ? GLOBE_SUN_LIGHT * 1.20 : GLOBE_SUN_LIGHT);
    this._sunLight.position.set(1.8, 1.8, 2.5);
    this._sunLight.target.position.set(0, 0, 0);

    this._camera.add(this._sunLight);
    this._camera.add(this._sunLight.target);
    this._scene.add(this._camera);
  }

  // ── OrbitControls ─────────────────────────────────────────────────────
  _setupControls() {
    this._controls = new OrbitControls(this._camera, this._renderer.domElement);
    this._controls.enableDamping    = true;
    this._controls.dampingFactor    = 0.08;
    this._controls.enablePan        = false;
    this._controls.minDistance      = 1.4;
    this._controls.maxDistance      = 6.0;
    this._controls.rotateSpeed      = 0.5;
    // Temporarily keep local texture comparisons still, including after a drag.
    this._idleRotation = !['127.0.0.1', 'localhost', '[::1]'].includes(window.location.hostname);
    this._controls.autoRotate = this._idleRotation;
    this._controls.addEventListener('start', () => this.cancelFocus());
    if (!this._idleRotation) return;
    this._controls.autoRotateSpeed  = 0.4;

    // OrbitControls handles mouse and multi-touch as one gesture. Never let
    // a delayed restart move the globe under a reader or the next gesture.
    this._controls.addEventListener('start', () => {
      clearTimeout(this._resumeRotation);
      this._interacting = true;
      this._controls.autoRotate = false;
    });
    this._controls.addEventListener('end', () => {
      clearTimeout(this._resumeRotation);
      this._resumeRotation = setTimeout(() => {
        this._interacting = false;
        this.holdRotation(this._rotationHeld);
      }, 4000);
    });
  }

  holdRotation(held) {
    this._rotationHeld = held;
    this._controls.autoRotate = this._idleRotation && !held && !this._interacting;
  }

  // Only an explicit event-list choice moves the camera. Interpolate the
  // shortest longitude arc so even a jump across the date line stays upright.
  focusRegion({lat, lon, distance}, compact) {
    const camera = this._camera;
    const from = new THREE.Spherical().setFromVector3(camera.position);
    const radians = THREE.MathUtils.degToRad;
    const turn = radians(lon + 90) - from.theta;
    const height = this._container.clientHeight;
    const fit = Math.max(1, 1 / camera.aspect, 290 / height);
    const radius = Math.min(this._controls.maxDistance, 1 + (distance - 1) * fit);
    // Leave room for the collapsed card below the site on small globes.
    const lift = compact ? Math.min(12, (radius - 1) * (height < 310 ? 6.5 : 5)) : 0;
    this._focus = {
      from, radius, turn: Math.atan2(Math.sin(turn), Math.cos(turn)),
      phi: radians(90 - lat + lift), start: performance.now()
    };
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) this.finishFocus();
  }

  cancelFocus() { this._focus = null; }
  finishFocus() { this._advanceFocus(Infinity); }

  _advanceFocus(now) {
    if (!this._focus) return;
    const {from, radius, turn, phi, start} = this._focus;
    const t = THREE.MathUtils.smoothstep(now - start, 0, 750);
    this._camera.position.setFromSphericalCoords(
      THREE.MathUtils.lerp(from.radius, radius, t),
      THREE.MathUtils.lerp(from.phi, phi, t), from.theta + turn * t);
    this._camera.lookAt(0, 0, 0);
    if (t === 1) this.cancelFocus();
  }

  // ── Resize handler ────────────────────────────────────────────────────
  _setupResize() {
    this._resizeObserver = new ResizeObserver(() => {
      const w = this._container.clientWidth;
      const h = this._container.clientHeight;
      this._camera.aspect = w / h;
      this._camera.updateProjectionMatrix();
      this._renderer.setSize(w, h);
    });
    this._resizeObserver.observe(this._container);
  }

  // ── Animation loop ────────────────────────────────────────────────────
  _animate() {
    this._animId = requestAnimationFrame(() => this._animate());

    // Smooth transition for political borders opacity
    if (this._customUniforms && this._customUniforms.bordersOpacity) {
      const cur = this._customUniforms.bordersOpacity.value;
      const tgt = this._targetBordersOpacity;
      if (Math.abs(cur - tgt) > 0.002) {
        this._customUniforms.bordersOpacity.value += (tgt - cur) * 0.18;
      } else if (cur !== tgt) {
        this._customUniforms.bordersOpacity.value = tgt;
      }
    }

    
    // Smooth transition for continent opacity
    if (this._customUniforms && this._customUniforms.continentsOpacity) {
      const curC = this._customUniforms.continentsOpacity.value;
      const tgtC = this._showContinents ? 1.0 : 0.0;
      if (Math.abs(curC - tgtC) > 0.002) {
        this._customUniforms.continentsOpacity.value += (tgtC - curC) * 0.18;
      } else {
        this._customUniforms.continentsOpacity.value = tgtC;
      }
    }

    this._controls.update();
    this._advanceFocus(performance.now());
    this._renderer.render(this._scene, this._camera);
  }

  // ── Public API ────────────────────────────────────────────────────────

  // A date can select different assets at different scales, even at 0 and
  // 21 ka. Keep the requested date for quality changes and map switches.
  setMa(ma, source = 'direct', stepYears = 1e6, direction) {
    const forward = direction ? direction > 0 : this._selectedMa === null || ma >= this._selectedMa;
    const {frame, next} = texturePlan(ma, this.mapMode, stepYears, forward, source === 'play');
    const key = `${frame.index}_${frame.ma}`;
    const scaleChanged = stepYears !== this._stepYears;
    this._selectedMa = ma;
    this._stepYears = stepYears;

    if (!scaleChanged && this._targetFrame === frame && !(this._debounceTimer && source !== 'drag')) {
      return this._playBatch?.done ?? Promise.resolve();
    }
    const initial = !this._targetFrame;
    this._targetFrame = frame;
    this._cancelScrub();
    const job = {frame, key, next: source === 'drag' ? null : next};
    const recent = frame.year != null;

    // During playback skip samples the network can't keep up with. Finish
    // the current frame, then load only the newest requested sample.
    if (source === 'play' && recent && !scaleChanged && this._playBatch) {
      this._playBatch.latest = job;
      return this._playBatch.done;
    }
    if (scaleChanged || this._playBatch || recent || source !== 'play') {
      this._appliedTicket = ++this._ticket;
      this._playBatch = null;
    }
    if (source === 'play' && recent) {
      const batch = this._playBatch = {latest: job};
      batch.done = this._playRecent(batch);
      return batch.done;
    }
    if (source !== 'drag' || initial || frame.scenario || this._cache.has(key) || this._cache.isPending(key)) {
      return this._fetchAndApply(job);
    }
    return new Promise(resolve => {
      this._resolveScrub = resolve;
      this._debounceTimer = setTimeout(() => {
        this._debounceTimer = this._resolveScrub = null;
        resolve(this._fetchAndApply(job));
      }, 90);
    });
  }

  _cancelScrub() {
    clearTimeout(this._debounceTimer);
    this._resolveScrub?.();
    this._debounceTimer = this._resolveScrub = null;
  }

  async _playRecent(batch) {
    while (batch === this._playBatch && batch.latest) {
      const job = batch.latest;
      batch.latest = null;
      await this._fetchAndApply(job);
    }
    if (batch === this._playBatch) this._playBatch = null;
  }

  async _fetchAndApply({frame: sample, key, next}) {
    const ticket = ++this._ticket;
    const {index, ma: snappedMa} = sample;
    const border = this._borderFor(sample);
    const terrain = this._terrainFor(sample);
    const reuseId = this._idIndex === terrain.index;
    const reuseOutline = this._outlineIndex === terrain.index;
    const borders = this._showBorders;
    const continents = this._showContinents;
    try {
      const framePromise = this._cache.getFrame(index, snappedMa);
      const borderPromise = borders ? this._bordersCache.getBorder(border.index, border.ma) : null;
      // Picking stays available with outlines hidden. Reuse the decoded
      // picking canvas if the same asset is selected at a new tier or scale.
      const idPromise = reuseId ? null : new Promise(res => {
        this._loader.load(continentIdPath(terrain.index, terrain.ma), res, undefined, () => res(null));
      });
      const outlinePromise = continents && !reuseOutline ? new Promise(res => {
        this._loader.load(continentOutlinePath(terrain.index, terrain.ma), tex => {
          tex.colorSpace = THREE.SRGBColorSpace;
          res(tex);
        }, undefined, () => res(null));
      }) : null;
      const [frame, borderTex, idTex, outlineTex] = await Promise.all([framePromise, borderPromise, idPromise, outlinePromise]);

      if (!frame || ticket < this._appliedTicket) {
        idTex?.dispose();
        outlineTex?.dispose();
        return;
      }

      this._appliedTicket = ticket;
      this._displayedMa = snappedMa;
      this._displayedFrame = sample;
      this.onFrameChange?.(snappedMa);
      this._cache.setActiveKey(key);

      this._globeMaterial.map          = frame.diffuse;
      this._globeMaterial.normalMap    = frame.normal;
      this._globeMaterial.roughnessMap = frame.roughness;
      // Match the legend near the centre of the globe under the camera light.
      // Lambertian diffuse reflectance includes a 1/pi factor.
      const light = this._ambientLight.intensity + 0.7 * this._sunLight.intensity;
      this._customUniforms.reliefGain.value = frame.mode !== 'surface'
        ? Math.PI / (light * this._renderer.toneMappingExposure) : 0;
      this._displayedMode = frame.mode;
      this.onMapChange?.(this.mapMode, this._displayedMode);
      this.onSurfaceChange?.();
      
      
      if (this._showBorders && !borders) {
        this._loadAndApplyBorder(border.index, border.ma, ticket);
      } else if (borderTex) {
        this._customUniforms.bordersMap.value = borderTex;
      }
      if (this._showContinents && !continents) {
        this.setContinentsEnabled(true);
      } else if (outlineTex) {
        this._outlineIndex = terrain.index;
        this._customUniforms.continentOutlineMap.value.dispose();
        this._customUniforms.continentOutlineMap.value = outlineTex;
      }
      if (idTex) {
        this._idIndex = terrain.index;
        this._customUniforms.continentIdMap.value.dispose();
        this._customUniforms.continentIdMap.value = idTex;
        if (idTex.image) {
            this._idCanvas.width = idTex.image.width;
            this._idCanvas.height = idTex.image.height;
            this._idCtx.drawImage(idTex.image, 0, 0);
        }
      } else if (!reuseId) {
        this._idIndex = null;
        // Clear canvas if no map
        this._idCtx.clearRect(0, 0, this._idCanvas.width, this._idCanvas.height);
      }

      
      this._globeMaterial.needsUpdate  = true;

      if (next && this._targetFrame === sample) {
        this._cache.preload(next.index, next.ma);
        const upcoming = this._borderFor(next);
        if (this._showBorders) this._bordersCache.preload(upcoming.index, upcoming.ma);
      }
    } catch (err) {
      if (ticket < this._appliedTicket) return;
      console.warn(`Globe textures load failed for frame ${index} (${snappedMa} Ma):`, err);
      if (this._targetFrame === sample && this.mapMode !== this._displayedMode) {
        this._appliedTicket = ++this._ticket;
        this._cache.dispose(true);
        this._cache.mode = this._displayedMode;
        this.onMapChange?.(this.mapMode, this._displayedMode, true);
      }
      // Allow retry even when two distinct assets have the same age.
      if (this._targetFrame === sample) this._targetFrame = null;
      this.onSurfaceChange?.();
    }
  }

  _terrainFor(sample) {
    return sample?.terrainMa != null ? getFrameForMa(sample.terrainMa) : sample;
  }

  _borderFor(sample) {
    // Only the Quaternary year-based maps use modern borders.
    return sample.year != null && sample.terrainMa == null ? getFrameForMa(0) : this._terrainFor(sample);
  }

  async _loadAndApplyBorder(index, snappedMa, ticket) {
    try {
      const borderTex = await this._bordersCache.getBorder(index, snappedMa);
      if (!borderTex || ticket < this._appliedTicket) return;
      this._customUniforms.bordersMap.value = borderTex;
    } catch (err) {
      console.warn(`Border texture load failed for frame ${index} (${snappedMa} Ma):`, err);
    }
  }

  toggleContinents() {
    return this.setContinentsEnabled(!this._showContinents);
  }

  setContinentsEnabled(enabled) {
    this._showContinents = !!enabled;
    if (this._showContinents) {
      const { index, ma: snappedMa } = this._terrainFor(this._displayedFrame ?? this._targetFrame ?? getFrameForMa(0));
      if (this._outlineIndex === index) return true;
      this._loader.load(continentOutlinePath(index, snappedMa), tex => {
         tex.colorSpace = THREE.SRGBColorSpace;
         if (!this._showContinents || index !== this._terrainFor(this._displayedFrame)?.index) {
           tex.dispose();
           return;
         }
         this._outlineIndex = index;
         this._customUniforms.continentOutlineMap.value.dispose();
         this._customUniforms.continentOutlineMap.value = tex;
      });
    }
    return this._showContinents;
  }

  setHoveredContinent(colorObj, opacity) {
    if (colorObj) {
        this._customUniforms.hoveredContinentColor.value.setRGB(colorObj.r/255, colorObj.g/255, colorObj.b/255);
        if (colorObj.uiColor) {
            this._customUniforms.hoveredContinentUiColor.value.setRGB(colorObj.uiColor[0], colorObj.uiColor[1], colorObj.uiColor[2]);
        } else {
            this._customUniforms.hoveredContinentUiColor.value.setRGB(colorObj.r/255, colorObj.g/255, colorObj.b/255);
        }
    }
    this._customUniforms.hoveredGlowOpacity.value = opacity;
  }

  get canvas() { return this._renderer.domElement; }
  get requestedFrame() { return this._targetFrame; }
  get displayedMode() { return this._displayedMode; }

  // Avoid picking through the globe or intersecting decorative overlays.
  surfaceUV(ndcX, ndcY) {
    this._raycaster.setFromCamera({x: ndcX, y: ndcY}, this._camera);
    return this._raycaster.intersectObject(this._globe, false)[0]?.uv;
  }

  get currentSurface() {
    return this._targetFrame === this.displayedFrame && this.mapMode === this._displayedMode
      ? this.displayedFrame : null;
  }

  addSurfaceOverlay(material, updatePixelRatio) {
    // Share the sphere and UVs exactly, including its horizon and UV seam.
    const mesh = new THREE.Mesh(this._globe.geometry, material);
    mesh.onBeforeRender = renderer => updatePixelRatio(renderer.getPixelRatio());
    this._globe.add(mesh);
    return () => this._globe.remove(mesh);
  }

  getContinentColorAt(uv) {
    if (this._idCanvas.width === 0 || this._idCanvas.height === 0) return null;
    if (uv) {
        const x = Math.floor(uv.x * this._idCanvas.width);
        const y = Math.floor((1.0 - uv.y) * this._idCanvas.height);
        const data = this._idCtx.getImageData(x, y, 1, 1).data;
        if (data[3] > 0 && !(data[0]===0 && data[1]===0 && data[2]===0) && !(data[0]===255 && data[1]===255 && data[2]===255)) {
            return `${data[0]},${data[1]},${data[2]}`;
        }
    }
    return null;
  }

  toggleBorders() {
    return this.setBordersEnabled(!this._showBorders);
  }

  /**
   * Enable or disable political borders overlay.
   * @param {boolean} enabled
   * @returns {boolean}
   */
  setBordersEnabled(enabled) {
    this._showBorders = !!enabled;
    this._targetBordersOpacity = this._showBorders ? 1.0 : 0.0;

    if (this._showBorders) {
      const { index, ma: snappedMa } = this._borderFor(this._displayedFrame ?? this._targetFrame ?? getFrameForMa(0));
      this._loadAndApplyBorder(index, snappedMa, this._appliedTicket);
    }
    return this._showBorders;
  }

  /**
   * Get current political borders overlay state.
   * @returns {boolean}
   */
  getBordersEnabled() {
    return this._showBorders;
  }

  /**
   * Set color for political borders (default: #ffffff).
   * @param {number|string|THREE.Color} color
   */
  setBorderColor(color) {
    if (this._customUniforms && this._customUniforms.bordersColor) {
      this._customUniforms.bordersColor.value.set(color);
    }
  }

  /**
   * Dynamically adjust normal map strength.
   * @param {number} scale — e.g. 0.10 for 10% strength
   */
  setNormalScale(scale) {
    this._globeMaterial.normalScale.set(scale, scale);
  }

  get displayedMa() {
    return this._displayedMa;
  }

  get displayedFrame() {
    return this._displayedFrame;
  }

  get recentFrame() {
    return this._displayedFrame?.year != null;
  }

  get estimatedFrame() {
    return this._displayedFrame?.estimated === true;
  }

  get mapMode() {
    return this._cache.mode;
  }

  setMapMode(mode) {
    if (!Object.hasOwn(MAP_ROOTS, mode)) throw new RangeError('Unknown base map');
    if (mode === this.mapMode) return;
    this._cache.mode = mode;
    this.onMapChange?.(mode, this._displayedMode);
    return this.reloadTextures(false);
  }

  reloadTextures(qualityChanged = true) {
    // Prevent any previous-tier or previous-mode fetch from applying to the new map.
    this._appliedTicket = ++this._ticket;
    this._cache.dispose(true);
    if (qualityChanged) this._bordersCache.dispose();

    // Re-apply current frame to trigger fresh fetch
    if (this._selectedMa !== null) {
      this._targetFrame = null;
      const job = this.setMa(this._selectedMa, 'direct', this._stepYears);
      this.onSurfaceChange?.();
      return job;
    }
  }

  /** Show/hide the loading overlay */
  setLoading(visible) {
    const el = document.getElementById('globeLoading');
    if (el) el.classList.toggle('hidden', !visible);
  }

  /** Clean up scene and renderer */
  dispose() {
    clearTimeout(this._resumeRotation);
    this._cancelScrub();
    this._playBatch = null;
    this._appliedTicket = ++this._ticket;
    cancelAnimationFrame(this._animId);
    this._resizeObserver.disconnect();
    this._controls.dispose();
    this._cache.dispose();
    this._bordersCache.dispose();
    this._renderer.dispose();
    this._container.removeChild(this._renderer.domElement);
  }
}
