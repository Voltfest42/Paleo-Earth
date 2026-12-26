// Run the actual settings, frame lookup, material and loader code without a GPU.
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import {fileURLToPath, pathToFileURL} from 'node:url';
const root = fileURLToPath(new URL('../', import.meta.url));
const site = process.argv[2] ?? root;
const read = p => fs.readFileSync(p, 'utf8');
const html = read(path.join(site, 'index.html'));
const entry = html.match(/src="([^"]*js\/app\.js)(?:\?[^"]*)?"/)[1];
const styles = html.match(/href="([^"]*style\.css)(?:\?[^"]*)?"/)[1];
assert(read(path.join(site,styles)).includes('.map-key'));
const modes = ['topography','temperature','rainfall'];
assert(html.includes('id="mapLegend"'));
for (const mode of ['surface', ...modes]) assert(html.includes(`name="mapType" value="${mode}"`));
const previews = html.match(/src="([^"]*images\/map-types.jpg)"/)[1];
assert(fs.existsSync(path.join(site,previews)));
assert(!html.includes('id="tourGuideBtn"') && html.includes('id="settingsRestartTourBtn"'));
const js = path.dirname(path.join(site,entry));
const app = read(path.join(js,'app.js'));
assert(app.includes('new Globe(globeContainer)') && !app.includes('legacyNormals'));
for (const name of ['climate','keyframes','topography','climate-maps']) JSON.parse(read(path.join(js,'../data',name+'.json')));
const ctx = vm.createContext({window:{location:{hostname:'dev.paleo-earth.com'},innerWidth:1920,devicePixelRatio:1},
  navigator:{userAgent:'desktop'},document:{createElement:()=>({getContext:()=>({clearRect(){}})})},
  console,setTimeout,clearTimeout,performance,URL,TextDecoder,TextEncoder});
const deps = {};
const link = spec => deps[spec];
async function evaluate(code) {
  const mod = new vm.SourceTextModule(code,{context:ctx});
  await mod.link(link);
  await mod.evaluate();
  return mod;
}
const vendor = path.join(root,'texture_generator/vendor/three-r168');
const three = await evaluate(read(path.join(vendor,'three.module.min.js')));
const pending=[];
const requested=new Set();
let defer=false;
let missing=null;
class Loader {
  load(url,ok,progress,fail) {
    requested.add(url);
    const reply=()=>{
      // The staging patch reuses only the existing continent overlays.
      const base=url.startsWith('textures/continents_') ? root : site;
      if (url === missing || !fs.existsSync(path.join(base,url))) return fail(new Error(url));
      ok({url,dispose(){this.disposed=true}});
    };
    if (defer && !url.startsWith('textures/continents_')) pending.push(reply);
    else reply();
  }
}
class Renderer {setSize(){} setPixelRatio(){}}
const api = {...three.namespace, WebGLRenderer:Renderer, TextureLoader:Loader};
deps.three = new vm.SyntheticModule(Object.keys(api),function(){
  for(const [k,v] of Object.entries(api))this.setExport(k,v);
},{context:ctx});
await deps.three.link(link);
await deps.three.evaluate();
deps['three/addons/controls/OrbitControls.js']=await evaluate('export class OrbitControls {}');
deps['./config.js']=await evaluate(read(path.join(js,'config.js')));
const c=deps['./config.js'].namespace;
assert(c.API_BASE.endsWith('/staging'));
assert.equal(c.DEV_MODE,false);
assert.equal(c.getTextureQuality(),'high');
const {Globe}=(await evaluate(read(path.join(js,'globe.js')))).namespace;
class TestGlobe extends Globe {
  _buildStars(){} _buildAtmosphere(){} _setupControls(){} _setupResize(){} _animate(){}
}
const globe=new TestGlobe({clientWidth:1024,clientHeight:768,appendChild(){}});
const mat=globe._globeMaterial;
assert.equal(mat.normalScale.x,2);
assert.equal(mat.normalScale.y,2);
assert.equal(c.TEXTURE_FRAMES.length,109);
assert(!app.includes('setNormalScale('));
const expectedPaths=new Set();
assert(globe.setBordersEnabled(true));
assert(globe.toggleContinents());
for (const [q,s,r] of [['high',4,2],['medium',2,1],['low',1,1]]) {
  c.setTextureQuality(q);
  await globe.reloadTextures();
  for(let ma=0;ma<=540;ma++) {
    await globe.setMa(ma,'direct');
    const i=Math.round(ma/5)+1;
    assert.equal(globe._displayedMa, (i-1)*5);
    for(const [tex,ch,k] of [[mat.map,'diffuse',s],[mat.normalMap,'normal',s],[mat.roughnessMap,'roughness',r]]) {
      const expected=`textures/surface/${q}/earth_${ch}_${k}k_${i}.jpg`;
      assert.equal(tex.url,expected);
      assert(!tex.disposed);
      assert.equal(tex.colorSpace,ch==='diffuse'?api.SRGBColorSpace:api.NoColorSpace);
      expectedPaths.add(expected);
    }
    const overlays = {
      bordersMap: `textures/borders/${q}/earth_borders_${s}k_${i}.png`,
      continentIdMap: `textures/continents_color_id/earth_continent_id_2k_${i}.png`,
      continentOutlineMap: `textures/continents_outlines/earth_continent_outline_2k_${i}.png`
    };
    for (const [uniform,expected] of Object.entries(overlays)) {
      const tex=globe._customUniforms[uniform].value;
      assert.equal(tex.url,expected);
      assert(!tex.disposed);
      expectedPaths.add(expected);
    }
    assert(globe._cache._map.size<=c.TEXTURE_CACHE_SIZE);
  }
}
assert.equal(expectedPaths.size,981+327+218);
assert.deepEqual(requested,expectedPaths);
c.setTextureQuality('high');
await globe.reloadTextures();
defer=true;
const old=globe.setMa(65);
assert.equal(pending.length,4);
defer=false;
c.setTextureQuality('medium');
await globe.reloadTextures();
for (const resolve of pending.splice(0)) resolve();
await old;
assert.equal(mat.normalMap.url,c.normalPath(14,65));
assert.equal(globe._customUniforms.bordersMap.value.url,'textures/borders/medium/earth_borders_2k_14.png');
assert.equal((await globe._cache.getFrame(14,65)).normal, mat.normalMap);
assert.equal(globe._displayedMa,65);

// Changing the base map must not queue even a lookahead surface request.
for (const mode of modes) {
  requested.clear();
  const previous = mat.map;
  const age = globe._displayedMa;
  await globe.setMapMode(mode);
  assert.equal(globe._displayedMa,age);
  assert(previous.disposed);
  for (const [q,s] of [['medium',2],['high',4],['low',1]]) {
    c.setTextureQuality(q);
    await globe.reloadTextures();
    for (let ma=540;ma>=0;ma--) {
      await globe.setMa(ma,'play');
      const i=Math.round(ma/5)+1;
      assert.equal(globe._displayedMa,(i-1)*5);
      assert.equal(mat.map.url,`textures/${mode}/${q}/earth_diffuse_${s}k_${i}.jpg`);
      assert.equal(mat.map.colorSpace,api.SRGBColorSpace);
      assert.equal(mat.normalMap,null);
      assert.equal(mat.roughnessMap,null);
      assert(!mat.map.disposed);
      const u=globe._customUniforms;
      assert(u.reliefGain.value>1);
      assert.equal(u.bordersMap.value.url,c.bordersPath(i,ma));
      assert.equal(u.continentOutlineMap.value.url,c.continentOutlinePath(i,ma));
      assert.equal(u.continentIdMap.value.url,c.continentIdPath(i,ma));
      assert(globe._cache._map.size<=c.TEXTURE_CACHE_SIZE);
    }
  }
  const images=[...requested].filter(x=>x.endsWith('.jpg'));
  assert.equal(images.length,327);
  assert(images.every(x=>x.startsWith(`textures/${mode}/`) && x.includes('/earth_diffuse_')));
}
// A late temperature texture must never replace a more recently selected map.
defer=true;
const stale=globe.setMapMode('temperature');
assert.equal(pending.length,1);
defer=false;
await globe.setMapMode('topography');
for (const resolve of pending.splice(0)) resolve();
await stale;
assert.equal(globe._displayedMode,'topography');
assert.equal(mat.normalMap,null);
defer=true;
const late=globe.setMapMode('surface');
assert.equal(pending.length,3);
defer=false;
await globe.setMapMode('topography');
for (const resolve of pending.splice(0)) resolve();
await late;
assert.equal(mat.roughnessMap,null);
assert.equal(globe._displayedMode,'topography');
await globe.setMapMode('surface');
assert.equal(mat.roughnessMap.url,c.roughnessPath(1,0));
assert.equal(mat.normalScale.x,2);
assert.equal(globe._customUniforms.reliefGain.value,0);
const good=mat.map;
missing='textures/topography/low/earth_diffuse_1k_1.jpg';
const warnings=[];
ctx.console={warn:msg=>warnings.push(msg)};
await globe.setMapMode('topography');
assert.equal(warnings.length,1);
assert.equal(globe.mapMode,'surface');
assert.equal(mat.map,good);
assert(!good.disposed);
missing=null;
await globe.setMapMode('topography');
assert(good.disposed);
assert.equal(globe.mapMode,'topography');

// Exercise the real map controls and key using the palette files from this release.
function element() {
  return {
    children: [], style: {}, dataset: {}, classList: {toggle() {}},
    setAttribute(name, value) { this[name] = value; },
    getAttribute(name) { return this[name]; },
    addEventListener(name, callback) { this[name] = callback; },
    append(...items) { this.children.push(...items); },
    replaceChildren() { this.children = []; }
  };
}
const buttons = [...modes, 'surface'].map(value => ({...element(), value, labels:[{textContent:value}]}));
const trigger = {...element(), querySelector: () => element()};
const parts = {'.map-scales':element(), 'summary strong':element(), 'summary span':element()};
const legend = {hidden:true, querySelector: selector => parts[selector]};
const notice = {hidden:true};
ctx.document = {
  querySelectorAll: selector => selector === 'input[name="mapType"]' ? buttons : [],
  getElementById: id => ({mapLegend:legend, mapNotice:notice, mapTypeBtn:trigger})[id],
  createElement: element
};
ctx.fetch = async url => ({ok:true, json:() => JSON.parse(read(fileURLToPath(url)))});
const controls = app.slice(app.indexOf('async function loadJSON('), app.indexOf('function initFullscreen('));
const ui = new vm.SourceTextModule(controls + '\nexport {initBaseMaps};', {
  context:ctx, initializeImportMeta(meta) { meta.url = pathToFileURL(path.join(js,'app.js')).href; }
});
await ui.link(link);
await ui.evaluate();
await globe.setMapMode('surface');
ui.namespace.initBaseMaps(globe);
const flush = () => new Promise(resolve => setImmediate(resolve));
for (const [i, units] of ['Metres', '\u00b0C', 'mm/day'].entries()) {
  const button = buttons[i];
  button.change();
  assert.equal(trigger['aria-busy'], 'true');
  await flush();
  assert.equal(globe._displayedMode, modes[i]);
  assert.equal(trigger['aria-busy'], 'false');
  assert.equal(trigger.dataset.selected, modes[i]);
  assert(button.checked);
  assert(!legend.hidden && notice.hidden);
  assert.equal(parts['summary span'].textContent, units);
  const ramps = parts['.map-scales'].children.filter(el=>el.className==='map-ramp');
  assert.equal(ramps.length,2);
  assert.notEqual(ramps[0].style.backgroundImage,ramps[1].style.backgroundImage);
  for (const ramp of ramps) assert.equal(ramp.children.length, i === 0 ? 6 : 8);
}
buttons[3].change();
await flush();
assert(legend.hidden && globe.mapMode==='surface');
assert.equal(mat.normalMap.url,c.normalPath(1,0));
assert.equal(mat.roughnessMap.url,c.roughnessPath(1,0));

// Hidden instruments track the latest target without doing any animation work.
const gaugeKeys = [...html.matchAll(/type="checkbox" value="([^"]+)"/g)].map(m=>m[1]);
assert.deepEqual(gaugeKeys, ['o2','co2','temp']);
const gaugeElement = () => ({
  ...element(), appendChild(item) { this.children.push(item); },
  querySelector: element, getElementById: element
});
ctx.document.createElement = ctx.document.createElementNS = gaugeElement;
ctx.cancelAnimationFrame = () => {};
let animations=0;
ctx.requestAnimationFrame = () => ++animations;
const {GaugeSet} = (await evaluate(read(path.join(js,'gauges.js')))).namespace;
const container = gaugeElement();
const gauges = new GaugeSet(container);
gauges.updateGauges({o2Percent:21, co2Ppm:405, tempC:15});
assert.equal(animations,0);
for (let mask=0;mask<8;mask++) {
  for (const [i,key] of gaugeKeys.entries()) gauges.setVisible(key, Boolean(mask & (1 << i)));
  assert.equal(container.hidden,mask===0);
  const visible = container.children.filter(wrap=>!wrap.hidden);
  animations=0;
  gauges.updateGauges({o2Percent:21, co2Ppm:405, tempC:15});
  assert.equal(animations,visible.length);
  for (const [i,key] of gaugeKeys.entries()) {
    const gauge=gauges._gauges[key];
    assert.equal(gauge.wrap.hidden,!(mask & (1 << i)));
    if (!gauge.wrap.hidden) assert.equal(gauge.barValueEl.textContent,['21.0%','405 ppm','15.0\u00b0C'][i]);
  }
}
gauges.setVisible('co2',false);
gauges.updateGauges({co2Ppm:711});
gauges.setVisible('co2',true);
assert.equal(gauges._gauges.co2.barValueEl.textContent,'711 ppm');

console.log('Verified 981 surfaces, 981 diffuse-only maps, 327 borders and 218 continent overlays. All four modes passed 541 ages per tier, in-flight switches and failed-load recovery. All eight gauge combinations passed.');
