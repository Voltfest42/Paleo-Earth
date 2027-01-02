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
for (const name of ['frames','summaries','wiki','climate','keyframes','topography','climate-maps']) JSON.parse(read(path.join(js,'../data',name+'.json')));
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
      if (url === missing || !fs.existsSync(path.join(site,url))) return fail(new Error(url));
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
deps['./timeline.js']=await evaluate(read(path.join(js,'timeline.js')));
// Link the shipped module graph as well as running the isolated components.
// Catch a stale import or missing export in any of the entry point's dependencies.
const graph = new Map();
function sourceModule(filename) {
  if (!graph.has(filename)) {
    const source = read(path.join(js,filename));
    graph.set(filename, new vm.SourceTextModule(source,{context:ctx, identifier:filename}));
  }
  return graph.get(filename);
}
await sourceModule('app.js').link(spec => {
  if (!spec.startsWith('./')) return deps[spec];
  return sourceModule(spec.slice(2).split('?')[0]);
});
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
const data = name => JSON.parse(read(path.join(js,'../data',name+'.json')));
const frames = data('frames');
c.configureFrames(frames);
// A missing optional manifest still leaves the original timeline functional.
assert.equal(c.texturePlan(.0209,'surface',100,true).frame.index,1);
const recent = data('recent-frames');
assert(app.includes("new URL('../data/recent-frames.json', import.meta.url)"));
assert.throws(()=>c.configureRecentFrames({...recent,yearsBP:[0,21000,1000,2580000]}));
assert.throws(()=>c.configureRecentFrames({...recent,yearsBP:recent.yearsBP.filter(y=>y!==64000)}));
assert.throws(()=>c.configureRecentFrames({...recent,coarseBP:recent.coarseBP.filter(y=>y!==500000)}));
assert.throws(()=>c.configureRecentFrames({...recent,coarseBP:recent.coarseBP.map(y=>y===140000?135000:y)}));
assert.throws(()=>c.configureRecentFrames({...recent,coarseBP:recent.coarseBP.slice(0,-1)}));
assert.throws(()=>c.configureRecentFrames({...recent,topographyBP:undefined}));
for(const bad of [[2580000],[2600001],[2800000,2700000],[5500000]]) {
  assert.throws(()=>c.configureRecentFrames({...recent,plioceneBP:bad}));
}
assert.throws(()=>c.configureRecentFrames({...recent,climateBP:recent.climateBP.filter(y=>y!==21000)}));
assert.throws(()=>c.configureRecentFrames({...recent,topographyBP:[0,333,...recent.topographyBP.slice(1)]}));
c.configureRecentFrames(recent);
assert.equal(recent.yearsBP.length,230);
assert.equal(recent.topographyBP.length,196);
assert.equal(recent.climateBP.length,181);
const schedules = new Map([
  [10000,recent.coarseBP],
  [1000,recent.yearsBP.filter(y=>y<=500000 && y%1000===0)],
  [100,recent.yearsBP.filter(y=>y<=100000)]
]);
assert.deepEqual([...schedules.values()].map(s=>s.length),[93,121,111]);
assert.deepEqual(recent.coarseBP.slice(0,11),[0,10000,21000,30000,40000,50000,60000,70000,80000,90000,100000]);
assert.deepEqual(schedules.get(1000).filter(y=>y>120000 && y%10000!==0),[125000,245000,275000,335000,415000,425000]);
const mapSchedules = new Map([['surface',schedules]]);
for (const mode of modes) {
  const dates = mode==='topography' ? recent.topographyBP : recent.climateBP;
  const subset = new Map([...schedules].map(([step,years])=>[step,years.filter(y=>dates.includes(y))]));
  assert.deepEqual([...subset.values()].map(s=>s.length),mode==='topography'?[93,121,77]:[93,116,62]);
  assert.deepEqual([...new Set([...subset.values()].flat())].sort((a,b)=>a-b),dates);
  mapSchedules.set(mode,subset);
}
for (const [mode,series] of mapSchedules) for (const [step,years] of series) {
  for (const [i,year] of years.entries()) {
    const ma=year/1e6;
    for (const forward of [false,true]) {
      const {frame,next}=c.texturePlan(ma,mode,step,forward);
      assert.equal(frame.year,year);
      assert.equal(frame.estimated,year>120000);
      const entersPliocene=step===10000 && forward && year===2580000 && mode!=='topography';
      assert.equal(next?.year,entersPliocene ? recent.plioceneBP[0] : years[i+(forward?1:-1)]);
    }
    if (i) {
      const mid=(year+years[i-1])/2;
      assert.equal(c.texturePlan((mid-1)/1e6,mode,step,true).frame.year,years[i-1]);
      assert.equal(c.texturePlan(mid/1e6,mode,step,true).frame.year,year);
    }
  }
  assert.equal(c.texturePlan(.026001,mode,step,true).frame.year,step===10000 ? 30000 : 26000);
  assert.equal(c.texturePlan(.1,mode,step,true).frame.index,'100000bp');
  assert.equal(c.texturePlan(.1,mode,step,true).next?.year,years[years.indexOf(100000)+1]);
  const beyond=(years.at(-1)+1)/1e6;
  const first = step===10000 && mode!=='topography' ? recent.plioceneBP[0]+'bp' : c.getFrameForMa(beyond).index;
  assert.equal(c.texturePlan(beyond,mode,step,true).frame.index,first);
}
for (const mode of mapSchedules.keys()) for (const year of recent.yearsBP) {
  const {frame,next}=c.texturePlan(year/1e6,mode,1e6,true);
  assert.equal(frame.index,c.getFrameForMa(year/1e6).index);
  assert.equal(frame.year,undefined);
  assert.equal(next?.year,undefined);
}
assert.equal(c.texturePlan(.125,'surface',1000,true).frame.year,125000);
assert.equal(c.texturePlan(.125,'surface',10000,true).frame.year,120000);
assert.equal(c.texturePlan(.13,'surface',10000,true).frame.year,140000);
assert.equal(c.texturePlan(2.59,'surface',10000,false).frame.ma,2.6);
assert.equal(c.texturePlan(2.59,'surface',10000,false).next.ma,2.58);
assert.equal(c.texturePlan(2.57,'surface',10000,true).next.ma,2.6);
for (let y=0;y<=100000;y+=100) {
  const {frame}=c.texturePlan(y/1e6,'surface',100,true);
  assert(Math.abs(frame.year-y)<=1000, 'Gap in the Last 100 ka timeline at '+y);
}
assert.equal(c.texturePlan(.0265,'surface',100,true).frame.year,27000);
assert.equal(c.texturePlan(.033,'surface',100,false).frame.year,34000);
assert.equal(c.texturePlan(.1,'surface',1e6,false).frame.index,1);
const count = frames.length;
// Expected routes are independent of the loader. Deep time and recent maps
// at 0 and 21 ka are different, but the 5, 5.5 and 6 Ma maps are shared.
function expectedMap(age) {
  if ([5.16,5.33,5.34,5.44,5.56,5.59,5.8].includes(age))
    return ['recent', Math.round(age*1e6)+'bp'];
  return ['deep_time', age===.021 ? '000.021ma' : age===5.5 ? '005.5ma' : String(age).padStart(3,'0')+'ma'];
}
assert.throws(()=>c.textureKey(999999),/Unknown texture frame/);
for(const {index,ma} of frames) assert.equal(c.textureKey(index),expectedMap(ma)[1]);
// Exercise all the files, including snapshots between Deep time key presses.
const stops = [...new Set([...c.TIMELINE_STOPS,...frames.map(f=>f.ma)])].sort((a,b)=>a-b);
assert.equal(c.getFrameForMa(.021).index,110);
assert.equal(c.getFrameForMa(.022).index,1);
assert.equal(c.adjacentFrame(0,true).ma,.021);
assert.equal(c.adjacentFrame(5,false).ma,.021);
assert.equal(c.adjacentFrame(.021,true).ma,5);
assert.equal(c.adjacentFrame(.021,false).ma,0);
assert.throws(()=>c.configureFrames(frames.map(f=>f.ma===5.5 ? {...f,exactOnly:'false'} : f)));
for(const mode of mapSchedules.keys()) {
  const plan=(age,forward=true)=>c.texturePlan(age,mode,10000,forward);
  const series = frames.filter(f=>f.ma>=5 && f.ma<=6);
  for(const [i,frame] of series.entries()){
    assert.equal(plan(frame.ma).frame,frame);
    assert.equal(plan(frame.ma).next,series[i+1]);
    if(i) assert.equal(plan(frame.ma,false).next,series[i-1]);
  }
  for(const [age,index] of [[5,2],[5.333,123],[5.333001,124],[5.4,125],[5.44,125],
      [5.49,115],[5.5,115],[5.51,115],[5.55,126],[5.59,127],[5.6,127],[5.600001,128],[5.99,116],[6,116]]) {
    assert.equal(plan(age).frame.index,index);
  }
  for(let tick=500;tick<=600;tick++){
    const frame=plan(tick/100).frame;
    assert.equal(frame.scenario==='messinian',tick>=534 && tick<=560);
    assert.equal(plan(tick/100,false).frame,frame);
    if(tick>500) assert(frame.ma>=plan((tick-1)/100).frame.ma);
  }
  assert.equal(plan(3.2).frame.ma,mode==='topography'?5:3.2);
  if(mode==='topography')continue;
  for(const [i,y] of recent.plioceneBP.entries()){
    const b=recent.plioceneBP[i+1]??5000000, mid=(y+b)/2;
    assert.equal(plan(y/1e6).frame.index,y+'bp');
    assert.equal(plan((mid-1)/1e6).frame.ma,y/1e6);
    assert.equal(plan(mid/1e6).frame.ma,b/1e6);
    assert.equal(plan(y/1e6).next.ma,b/1e6);
    assert.equal(plan(y/1e6,false).next.ma,(recent.plioceneBP[i-1]??2580000)/1e6);
  }
}
assert.equal(c.texturePlan(5,'surface',1e6,true).next.ma,5.5);
assert.equal(c.texturePlan(6,'surface',1e6,false).next.ma,5.5);
assert.equal(c.texturePlan(7,'surface',1e6,true,true).next.ma,10);
assert.equal(c.texturePlan(7,'surface',1e6,false,true).next.ma,6);
assert.equal(c.texturePlan(5,'surface',1e6,true,true).next.ma,6);
assert.equal(c.texturePlan(6,'surface',1e6,false,true).next.ma,5);
for (const [ma,id] of [[5,2],[5.49,2],[5.5,115],[5.51,2],[5.99,2],[6,116],[6.01,2],[7,2],[7.5,3]]) {
  assert.equal(c.getFrameForMa(ma).index,id,'Map at '+ma+' Ma');
}
for (const frame of frames.filter(f=>f.exactOnly)) {
  assert.equal(c.getFrameForMa(frame.ma),frame);
  for (const delta of [-.000001,.000001]) assert(!c.getFrameForMa(frame.ma+delta).exactOnly);
}
for (const frame of frames.filter(f=>f.event)) {
  const kf = data('keyframes').find(k=>k.id===frame.event);
  assert(kf && kf.ma===frame.ma && kf.snapRadius===0);
  assert.deepEqual(kf.climateData,data('climate')[String(frame.ma)]);
  assert(data('summaries')[frame.event]?.body && data('wiki')[frame.event]?.sections.length);
}
for (let ma=0; ma<=540; ma++) {
  const exact = frames.find(f=>f.exactOnly && f.ma===ma);
  assert.equal(c.getFrameForMa(ma).index,exact?.index ?? Math.round(ma/5)+1);
}
assert(!app.includes('setNormalScale('));
const expectedPaths=new Set();
assert(globe.setBordersEnabled(true));
assert(globe.toggleContinents());
for (const [q,s,r] of [['high',4,2],['medium',2,1],['low',1,1]]) {
  c.setTextureQuality(q);
  await globe.reloadTextures();
  for(const ma of stops) {
    await globe.setMa(ma,'direct');
    const {ma:ageShown}=c.getFrameForMa(ma);
    const [period,key]=expectedMap(ageShown);
    assert.equal(globe._displayedMa, ageShown);
    for(const [tex,ch,k] of [[mat.map,'diffuse',s],[mat.normalMap,'normal',s],[mat.roughnessMap,'roughness',r]]) {
      const expected=`textures/surface/${period}/${q}/earth_${ch}_${k}k_${key}.jpg`;
      assert.equal(tex.url,expected);
      assert(!tex.disposed);
      assert.equal(tex.colorSpace,ch==='diffuse'?api.SRGBColorSpace:api.NoColorSpace);
      expectedPaths.add(expected);
    }
    const overlays = {
      bordersMap: `textures/borders/${period}/${q}/earth_borders_${s}k_${key}.png`,
      continentIdMap: `textures/continents_color_id/${period}/medium/earth_continent_id_2k_${key}.png`,
      continentOutlineMap: `textures/continents_outlines/${period}/medium/earth_continent_outline_2k_${key}.png`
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
assert.equal(expectedPaths.size,count*14);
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
assert.equal(globe._customUniforms.bordersMap.value.url,'textures/borders/deep_time/medium/earth_borders_2k_065ma.png');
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
    for (const ma of [...stops].reverse()) {
      await globe.setMa(ma,'play');
      const {index:i,ma:ageShown}=c.getFrameForMa(ma);
      assert.equal(globe._displayedMa,ageShown);
      const [period,key]=expectedMap(ageShown);
      assert.equal(mat.map.url,`textures/${mode}/${period}/${q}/earth_diffuse_${s}k_${key}.jpg`);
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
  assert.equal(images.length,count*3);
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
missing='textures/topography/deep_time/low/earth_diffuse_1k_000ma.jpg';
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
    replaceChildren(...items) { this.children = []; this.append(...items); }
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
// The lowstand key follows the displayed map during loading, including a failed swap.
await globe.setMapMode('topography');
const mapScales = () => parts['.map-scales'].children;
const basinKey = () => mapScales().some(el=>el.textContent==='Exposed basin floor');
await globe.setMa(5.5,'drag'); // Leave 6 Ma uncached for the failure test.
await flush();
assert(basinKey());
const reliefRamps = mapScales().filter(el=>el.className==='map-ramp');
assert.equal(reliefRamps.length,3);
assert.deepEqual(reliefRamps[1].children.map(el=>el.textContent),data('topography').depression.map(([n])=>String(n)));
assert(!mapScales()[0].textContent.includes('grounded ice'));
missing = c.baseMapPaths('topography',116)[0];
await globe.setMa(6);
assert.equal(warnings.length,2);
assert.equal(globe.displayedMa,5.5);
assert(basinKey());
missing = null;
await globe.setMa(6);
await flush();
assert(!basinKey());
for (const mode of ['temperature','rainfall']) {
  await globe.setMapMode(mode);
  await globe.setMa(5.5);
  await flush();
  assert(mapScales()[0].textContent.includes('lowstand'));
  assert(!basinKey());
  await globe.setMa(5.51);
  await flush();
  assert(!mapScales()[0].textContent.includes('lowstand'));
}
await globe.setMa(0);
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
gauges.updateGauges(undefined);
gauges.setVisible('co2',false);
gauges.setVisible('co2',true);
assert.equal(gauges._gauges.co2.valueEl.textContent,'—');
gauges.updateGauges(data('climate')['0.021']);
assert.equal(gauges._gauges.co2.barValueEl.textContent,'190 ppm');

// Exercise keyboard, direct age entry, drag and playback with real slider handlers.
{
const sliderElement = () => ({
  ...element(), style: {setProperty(k,v){this[k]=v}},
  appendChild(item) {
    item.remove=()=>this.children.splice(this.children.indexOf(item),1);
    this.children.push(item);
  },
  querySelectorAll(){ return [...this.children]; }, querySelector(){return element();},
  dispatchEvent(){}, showModal(){this.open=true;}, close(){this.open=false;}, select(){}, focus(){}
});
const timelineControls = ['timeScale','timelineOut','timelineIn','timelineOverview','timeStep',
  'sliderAxis','geologicTimeBar','ageDialog','ageAmount','ageUnit','ageError','ageForm',
  'ageCancel','sliderPresentBtn','sliderPlayBtn'];
const ui = {};
for (const id of timelineControls) {
  assert(html.includes('id="' + id + '"'),id);
  ui[id] = sliderElement();
}
ctx.document.getElementById = id=>ui[id];
ctx.Event = Event;
ctx.document.createElement = sliderElement;
ctx.CustomEvent = class {constructor(type,options) { this.type=type; this.detail=options.detail; }};
let tick;
ctx.requestAnimationFrame = fn => {tick=fn; return 1;};
const {Slider, nearestStop} = (await evaluate(read(path.join(js,'slider.js')))).namespace;
assert.equal(nearestStop(.25),0);
assert.equal(nearestStop(.021),.021);
const input = sliderElement(), maLabel = sliderElement(), controlsRow = sliderElement();
maLabel.parentElement = controlsRow;
const changes = [];
const track=sliderElement(), period=sliderElement();
const timelineHost={...element(),dispatchEvent(e){ changes.push(e); this[e.type]?.(e); }};
const slider = new Slider(timelineHost, input, track,
                          maLabel, period, sliderElement(), data('keyframes'),ui.sliderPlayBtn);
slider.setMa(0);
const noFrameShortcut = () => assert(!controlsRow.children.some(el=>el.className==='frame-shortcut'));
noFrameShortcut();
maLabel.click();
ui.ageAmount.value='21 ka';
ui.ageForm.submit({preventDefault(){}});
assert.equal(slider.currentMa,.021);
assert.equal(slider.activeKeyframe.id,'last_glacial_maximum');
assert.equal(input.value,'0.021');
assert.equal(maLabel.textContent,'21 ka');
assert.equal(changes.at(-1).type,'keyframesettle');
noFrameShortcut();
slider.reset();
assert.equal(slider.activeKeyframe.id,'holocene');
const arrow = key => input.keydown({key, preventDefault(){}});
arrow('ArrowLeft');
assert.equal(slider.currentMa,.021);
arrow('ArrowLeft');
assert.equal(slider.currentMa,1);
assert.equal(slider.activeKeyframe.id,'early_quaternary');
arrow('ArrowRight');
assert.equal(slider.currentMa,.021);
input.value='2.9';
input.input();
input.change();
assert.equal(slider.currentMa,3);
assert.equal(changes.at(-1).detail.ma,3);
const {ageFromText, timeWindow, SCALES, bindTimelineData, recentContext, gaugeLookup} = deps['./timeline.js'].namespace;
slider.setMa(5,1);
maLabel.click();
ui.ageAmount.value='5.5 Ma';
ui.ageForm.submit({preventDefault(){}});
assert.equal(slider.scaleIndex,1);
assert.equal(slider.currentMa,5.5);
assert.equal(slider.activeKeyframe.id,'late_neogene');
assert.equal(period.textContent,'Miocene');
assert.equal(maLabel.textContent,'5.5 Ma');
assert(!slider._markers.some(({kf})=>kf.ma===5.5 || kf.ma===6));
for(const width of [320,850]){
  input.clientWidth=width;
  for(const age of [5.33,5.34,5.44,5.49,5.5,5.51,5.56,5.59]){
    input.value=String(age);
    input.input();
    input.change();
    assert.equal(slider.currentMa,age);
  }
}
slider.setMa(5.5);
arrow('ArrowRight');
assert.equal(slider.currentMa,5.49);
arrow('ArrowLeft');
arrow('ArrowLeft');
assert.equal(slider.currentMa,5.51);
slider.setMa(5.5,0);
for (const [key,age] of [['ArrowLeft',6],['ArrowRight',5.5],['ArrowRight',5],['ArrowLeft',5.5]]) {
  arrow(key);
  assert.equal(slider.currentMa,age);
}
assert(!timeWindow(SCALES[0]).grid.includes(5.5));
slider.reset();
// Exercise the optional pause using a test-only schedule.
const withHold = frames.map(f => f.ma === .021 ? {...f, holdMs:1800} : f);
slider._range = timeWindow(SCALES[0], withHold);
slider.play();
const startTime = slider._lastPlayTimestamp;
tick(startTime+50);
assert.equal(slider.currentMa,.021);
tick(startTime+1250);
assert.equal(slider.currentMa,.021);
// First animation tick after the hold must not briefly return to Today.
tick(startTime+1856);
assert.equal(slider.currentMa,.021);
assert.equal(slider.activeKeyframe.id,'last_glacial_maximum');
tick(startTime+1900);
assert.equal(slider.currentMa,1);
slider.pause();
slider._range = timeWindow(SCALES[0]);
slider.setMa(540);
slider.play();
tick(slider._lastPlayTimestamp+500);
assert.equal(slider.currentMa,11);
slider.pause();
// The catalogue must not introduce a hold in either direction. On a
// recent scale, land exactly on each pilot and continue through it.
for (const [index,age] of [[1,5.5],[3,.021]]) for (const dir of [-1,1]) {
  const delta = dir * SCALES[index].stepYears / 1e6;
  slider.setMa(age - delta,index);
  slider.play(dir);
  const start = slider._lastPlayTimestamp;
  const dt = Math.abs(delta) / slider._range.span * slider._playDurationSec * 1000;
  tick(start + dt);
  assert.equal(slider.currentMa,age);
  tick(start + 2 * dt);
  assert(Math.abs(slider.currentMa - age - delta)<1e-8);
  slider.pause();
}
slider.reset();
for (const [age, context] of [[.0117,'holocene'],[.0118,'late_pleistocene'],[.129,'late_pleistocene'],
                              [.13,'mid_pleistocene'],[.774,'mid_pleistocene'],[1,'early_quaternary']]) {
  assert.equal(recentContext(age),context);
  assert(data('summaries')[context]?.body && data('wiki')[context]?.sections.length);
}
assert.equal(data('climate')['1'].co2Ppm,220);
assert(!data('keyframes').find(k=>k.id==='mid_pleistocene').climateData);
const recentGauges = data('recent-gauges');
assert(app.includes("new URL('../data/recent-gauges.json', import.meta.url)"));
assert.deepEqual(recentGauges.tempC.map(([year])=>year), recent.climateBP);
for (const samples of Object.values(recentGauges)) {
  assert(samples.every(([year,val],i)=>Number.isInteger(year) && Number.isFinite(val)
    && (!i || samples[i-1][0]<year)));
}
const climate = data('climate');
const lookup = gaugeLookup(data('keyframes'),climate,recentGauges);
for (const [ma,values] of Object.entries(climate)) {
  assert.equal(lookup(+ma).values,values);
  assert.equal(lookup(+ma).estimated,false);
}
for (const scale of SCALES.slice(1)) {
  for (const ma of timeWindow(scale).stops) {
    const {values,estimated} = lookup(ma);
    if(ma>5 && ma<6) {
      assert.equal(values,undefined);
      assert.equal(estimated,false);
      continue;
    }
    assert.equal(estimated,!Object.hasOwn(climate,String(ma)));
    assert(values.o2Percent>20 && values.o2Percent<23, 'O2 at '+ma);
    assert(values.co2Ppm>150 && values.co2Ppm<=420, 'CO2 at '+ma);
    assert(values.tempC>8 && values.tempC<17, 'Temperature at '+ma);
  }
}
assert.equal(Math.round(lookup(.0001).values.co2Ppm),284);
assert.equal(lookup(.045).values.tempC.toFixed(2),'11.49');
assert.equal(lookup(.5).values.co2Ppm,230.7);
assert.equal(lookup(.9).values.co2Ppm,209.8);
assert.equal(lookup(2.58).values.tempC,14.44);
assert.equal(lookup(3.5).values.tempC,(climate[3].tempC+climate[4].tempC)/2);
assert.equal(lookup(5.001).values,undefined);
assert.equal(gaugeLookup([],climate,null)(.045).values,undefined);
assert.equal(gaugeLookup(data('keyframes'),null,recentGauges)(.021).values.co2Ppm,190);
assert.equal(ageFromText('14,500','years'),.0145);
assert.equal(ageFromText('14,5','ka'),.0145);
assert.equal(ageFromText('0.021 Ma','ka'),.021);
assert.equal(ageFromText('8.2 ka','Ma'),.0082);
assert.equal(ageFromText('100 years','ka'),.0001);
for(const bad of ['','-1','a','0.0000001','540.000001','1 2','Infinity','1e3','1..5','100ka Ma']) {
  assert.equal(ageFromText(bad,'Ma'), null, bad);
}
assert.equal(ui.timeScale.children.length,4);
assert.equal(ui.geologicTimeBar.children.length,12);
slider.setMa(127);
ui.timelineIn.click();
assert.equal(slider.currentMa,6);
assert.equal(ui.timelineOverview.hidden,false);
assert.equal(ui.geologicTimeBar.children.length,4);
assert.equal(input.max,'6');
assert.equal(ui.sliderAxis.children[0].textContent,'6 Ma');
assert.equal(ui.sliderAxis.children.length,7);
ui.timelineIn.click();
assert.equal(slider.currentMa,.5);
assert.equal(period.textContent,'Middle Pleistocene');
assert.equal(track.children.length,4);
assert.equal(ui.sliderAxis.children[0].textContent,'500 ka');
input.value='0.02083';
input.input();
input.change();
assert.equal(slider.currentMa,.021);
assert.equal(slider.activeKeyframe.id,'last_glacial_maximum');
ui.timelineIn.click();
assert.equal(slider.currentMa,.021);
assert.equal(ui.timelineIn.disabled,true);
assert.equal(ui.geologicTimeBar.children.length,4);
assert.equal(track.children.length,2);
assert.equal(ui.timeStep.textContent,'Step · 100 years');
arrow('ArrowRight');
assert.equal(slider.currentMa,.0209);
assert.equal(slider.activeKeyframe.id,'late_pleistocene');
assert.equal(c.getFrameForMa(slider.currentMa).ma,0);
arrow('ArrowLeft');
assert.equal(slider.currentMa,.021);
arrow('ArrowLeft');
assert.equal(slider.currentMa,.0211);
ui.timelineOverview.click();
assert.equal(slider.currentMa,.0211);
assert.equal(slider.scaleIndex,0);
assert.equal(ui.timelineOut.disabled,true);
arrow('ArrowRight');
assert.equal(slider.currentMa,.021);
maLabel.click();
assert.equal(ui.ageDialog.open,true);
ui.ageAmount.value='541 Ma';
ui.ageForm.submit({preventDefault(){}});
assert(ui.ageError.textContent && ui.ageDialog.open);
ui.ageAmount.value='14.5 ka';
ui.ageForm.submit({preventDefault(){}});
assert.equal(slider.scaleIndex,3);
assert.equal(ui.ageDialog.open,false);
assert.equal(slider.currentMa,.0145);
assert.equal(changes.at(-1).detail.ma,.0145);
assert.equal(slider.activeKeyframe.id,'late_pleistocene');
ui.geologicTimeBar.children[0].click();
assert.equal(slider.activeKeyframe.id,'holocene');
assert.equal(period.textContent,'Meghalayan');
track.children.find(x=>x.title.includes('Maximum')).click();
assert.equal(slider.currentMa,.021);
ui.timelineOut.click();
assert.equal(slider.scaleIndex,2);
ui.timeScale.value='1';
ui.timeScale.change();
assert.equal(slider.currentMa,.021);
ui.sliderPresentBtn.click();
assert(slider._isPlaying);
ui.timelineIn.click();
assert(!slider._isPlaying);
for (const [i, scale] of SCALES.entries()) {
  const w=timeWindow(scale);
  // The 6 Ma view also retains the off-grid 21 ka event between 20 and 30 ka.
  const extra = recent.yearsBP.filter(y => y%100 !== 0).length;
  assert.equal(w.grid.length,[541,602,501,1001+extra][i]);
  for (const y of schedules.get(scale.stepYears) ?? []) assert(w.grid.includes(y/1e6));
  assert.equal(w.holds.length,0);
  assert(w.stops.includes(.021));
  slider.setMa(.021,i);
  noFrameShortcut();
  assert.equal(slider.activeKeyframe.id,'last_glacial_maximum');
  assert(w.bands.every(b=> b.start>=w.min && b.end<=w.max && b.end>b.start));
  for (const age of w.stops) {
    assert.equal(nearestStop(age,w),age);
    assert(c.getFrameForMa(age));
  }
  for(const direction of [1,-1]) {
    const end=direction===1 ? w.max : w.min;
    slider.setMa(end,i);
    const button=direction===1 ? ui.sliderPlayBtn : ui.sliderPresentBtn;
    button.click();
    assert.equal(slider.currentMa,direction===1 ? w.min : w.max);
    const t=slider._lastPlayTimestamp;
    // Both directions cross 21 ka on the normal 24-second schedule.
    tick(t+12000);
    assert.equal(slider.currentMa,nearestStop((w.min+w.max)/2,w));
    tick(t+24001);
    assert.equal(slider.currentMa,end);
    assert.equal(slider._isPlaying,false);
    assert.equal(changes.at(-1).type,'keyframesettle');
  }
}

// Exercise the real bindings, including the case where the globe is still
// showing the preceding reconstruction while a new texture loads.
const gaugeOption = {...element(), value:'co2'};
const sources = element(), chat = {setSelectedAge(ma) { this.age=ma; }};
for (const key of gaugeKeys) gauges.setVisible(key,false);
await globe.setMa(0);
bindTimelineData({slider,globe,gauges,chat,keyframes:data('keyframes'),climateTimeline:climate,recentGauges,
  container:timelineHost,sources,gaugeContainer:container,gaugeOptions:[gaugeOption]});
slider.setMa(.045,3);
assert.equal(chat.age,.045);
assert.equal(sources.textContent,'Globe · Today');
await flush();
assert.equal(globe.displayedMa,.046);
assert.equal(sources.textContent,'Globe · 46 ka');
gaugeOption.checked = true;
gaugeOption.change();
assert(sources.textContent.includes('Gauge estimates'));
assert.equal(gauges._gauges.co2.valueEl.textContent,'211');
assert.equal(gauges._gauges.co2.barValueEl.textContent,'211 ppm');
for (const key of ['o2','temp']) gauges.setVisible(key,true);
assert.equal(gauges._gauges.o2.valueEl.textContent,'20.9');
assert.equal(gauges._gauges.temp.barValueEl.textContent,'11.5°C');
slider.setMa(.021);
assert(sources.textContent.includes('Globe · 46 ka'));
await new Promise(r=>setImmediate(r));
assert.equal(globe.displayedMa,.021);
assert.equal(sources.textContent,'');
assert.equal(gauges._gauges.co2.barValueEl.textContent,'190 ppm');
slider.setMa(.0211);
await new Promise(r=>setImmediate(r));
assert.equal(globe.displayedMa,.021);
assert(sources.textContent.includes('Globe · 21 ka'));
assert(mat.map.url.endsWith('_21000bp.jpg'));
assert.equal(chat.age,.0211);
assert.equal(gauges._gauges.co2.valueEl.textContent,'189');
assert(sources.textContent.includes('Gauge estimates'));
slider.setScale(0);
await flush();
assert.equal(slider.currentMa,.0211);
assert.equal(globe.displayedMa,0);
assert.equal(mat.map.url,c.diffusePath(1,0));
assert.equal(gauges._gauges.co2.valueEl.textContent,'189');
slider.setMa(ageFromText('21,123','years'),3);
assert.equal(gauges._gauges.co2.target,lookup(.021123).values.co2Ppm);
slider.setMa(0,3);
await flush();
assert.equal(gauges._gauges.co2.barValueEl.textContent,'420 ppm');
assert(mat.map.url.endsWith('_00000bp.jpg'));
slider.setMa(.00125);
await flush();
assert.equal(globe.displayedMa,.00125);
slider.setScale(2);
await flush();
assert.equal(slider.currentMa,.00125);
assert.equal(globe.displayedMa,.001);
slider.setScale(3);
await flush();
assert.equal(globe.displayedMa,.00125);
slider.setMa(.1,3);
await flush();
assert.equal(globe.displayedMa,.1);
assert(mat.map.url.endsWith('_100000bp.jpg'));
slider.setScale(2);
await flush();
assert.equal(globe.displayedMa,.1);
assert.equal(slider.currentMa,.1);
slider.setMa(.101,2);
await flush();
assert.equal(globe.displayedMa,.102);
assert.equal(globe.estimatedFrame,false);
slider.setMa(.125,2);
await flush();
assert.equal(globe.displayedMa,.125);
assert(sources.textContent.includes('Estimated globe · 125 ka'));
assert(sources.title.includes('120 ka'));
slider.setScale(1);
await flush();
assert.equal(slider.currentMa,.125);
assert.equal(globe.displayedMa,.12);
assert(!sources.textContent.includes('Estimated'));
slider.setMa(.5,2);
await flush();
assert.equal(globe.displayedMa,.5);
slider.setMa(2.58,1);
await flush();
assert(mat.map.url.endsWith('_2580000bp.jpg'));
assert(sources.textContent.includes('Estimated globe · 2.58 Ma'));
await globe.setMapMode('temperature');
assert.equal(globe.displayedMa,2.58);
assert(sources.textContent.includes('Estimated'));
assert(parts['.map-scales'].children[0].textContent.includes('younger'));
slider.setMa(.021,1);
await flush();
assert(parts['.map-scales'].children[0].textContent.includes('Beyer'));
slider.setMa(2.58,1);
await flush();
await globe.setMapMode('surface');
assert.equal(globe.displayedMa,2.58);
slider.setMa(2.59,1);
await flush();
assert.equal(globe.displayedMa,2.6);
assert(sources.textContent.includes('Estimated globe · 2.6 Ma'));
assert(sources.title.includes('5 Ma geography'));
await globe.setMapMode('temperature');
await flush();
assert(parts['.map-scales'].children[0].textContent.includes('Pliocene'));
await globe.setMapMode('topography');
assert.equal(globe.displayedMa,5);
assert(sources.textContent.includes('Globe · 5 Ma'));
await globe.setMapMode('surface');
assert.equal(globe.displayedMa,2.6);
slider.setMa(1,1);
assert.equal(gauges._gauges.co2.barValueEl.textContent,'220 ppm');
slider.setMa(5.001,0);
assert(sources.textContent.includes('No gauge data'));
for (const key of gaugeKeys) assert.equal(gauges._gauges[key].valueEl.textContent,'—');
slider.setMa(5.49,1);
await flush();
assert.equal(globe.displayedFrame.index,115);
assert(sources.textContent.includes('Messinian lowstand · 5.5 Ma'));
slider.setMa(5.5,1);
await flush();
assert.equal(globe.displayedFrame.index,115);
assert.equal(chat.age,5.5);
assert.equal(sources.textContent,'Messinian lowstand  /  No gauge data');
for (const key of gaugeKeys) assert.equal(gauges._gauges[key].valueEl.textContent,'—');
slider.setMa(5.51,1);
await flush();
assert.equal(globe.displayedFrame.index,115);
for(const [age,shown] of [[5.59,5.59],[5.44,5.44],[5.34,5.34],[5.33,5.33]]){
  slider.setMa(age,1);
  await flush();
  assert.equal(globe.displayedMa,shown);
  assert.equal(chat.age,age);
  assert.equal(sources.textContent.includes('Messinian'),age>5.33);
}
slider.setMa(6,1);
await flush();
assert.equal(globe.displayedFrame.index,116);
assert.equal(sources.textContent,'Estimated globe · 6 Ma');
assert.equal(gauges._gauges.co2.target,climate[6].co2Ppm);
// A younger basin must never be shown on the pre-impact step.
for (const mode of ['surface', ...modes]) {
  for (const [ma,expected] of [[68,70],[67,67],[66,66],[65,65],[64,65]]) {
    const {frame} = c.texturePlan(ma,mode,1e6,false,true);
    assert.equal(frame.ma,expected);
    assert.equal(c.textureKey(frame.index), '0'+expected+'ma');
  }
  assert.equal(c.texturePlan(68,mode,1e6,false,true).next.ma,67);
  assert.equal(c.texturePlan(67,mode,1e6,false,true).next.ma,66);
  assert.equal(c.texturePlan(65,mode,1e6,true,true).next.ma,66);
  assert.equal(c.texturePlan(66,mode,1e6,true,true).next.ma,67);
}
for(const age of [67,66,65]) {
  slider.setMa(age,0);
  await flush();
  assert.equal(globe.displayedMa,age);
  assert.equal(slider.activeKeyframe.id,'kpg_extinction');
  assert.equal(slider.activeKeyframe.ma,66);
  assert.equal(sources.title.includes('65 and 70 Ma'),age===67);
  assert.equal(sources.textContent.includes('Impact winter'),age===66);
  assert.equal(gauges._gauges.temp.target,climate[age].tempC);
  if(age===66) assert.equal(climate[age].tempC,8.09);
  else assert(climate[age].tempC>20);
  assert.equal(chat.age,age);
}
for(const age of [255,252,251,250]) {
  slider.setMa(age,0);
  await flush();
  assert.equal(slider.activeKeyframe.id,'permian_triassic_extinction');
  assert.equal(globe.displayedMa,age);
  assert.equal(sources.title.includes('250 and 255 Ma'),age===252 || age===251);
  if(age===252) assert.equal(gauges._gauges.co2.target,climate[252].co2Ppm);
}
slider.setMa(.045,3);
await flush();
assert.equal(gauges._gauges.co2.barValueEl.textContent,'211 ppm');
for (const key of ['o2','temp']) gauges.setVisible(key,false);
gaugeOption.checked = false;
gaugeOption.change();
assert(!sources.textContent.includes('Gauge estimates'));
}
await flush();
const recentLoads = () => [...requested].filter(x=>x.includes('/recent/'));
const diffuseAges = () => recentLoads().filter(x=>x.includes('earth_diffuse_')).map(x=>Number(x.match(/_(\d+)bp\.jpg$/)[1]));

// Drag debouncing must not strand cancelled promises or defer a settled age.
requested.clear();
const skipped=[.003,.00325,.0035,.00375].map(ma=>globe.setMa(ma,'drag',100));
assert.deepEqual(recentLoads(),[]);
const released=globe.setMa(.00375,'settle',100);
assert(diffuseAges().includes(3750));
await Promise.all([...skipped,released]);
assert.equal(globe.displayedMa,.00375);
assert.deepEqual(diffuseAges(),[3750,4000]);

// Hold one frame in flight, then send a burst of playback ticks. Only the
// final target should follow it. Reverse playback should prefetch younger.
await globe.reloadTextures();
requested.clear();
defer=true;
const burst=[.002,.00175,.0015,.00125,.001].map(ma=>globe.setMa(ma,'play',100,-1));
assert.equal(pending.length,3);
assert.deepEqual(diffuseAges(),[2000]);
defer=false;
for (const resolve of pending.splice(0)) resolve();
await Promise.all(burst);
assert.equal(globe.displayedMa,.001);
assert.deepEqual(diffuseAges(),[2000,1000,750]);

// A zoom change at exactly the same age must invalidate the slow surface
// load and the queued sample, even if a newer deep-time frame isn't ready.
defer=true;
const slow=globe.setMa(.003,'play',100);
const queued=globe.setMa(.00325,'play',100);
assert.equal(pending.length,3);
const oldJobs=pending.splice(0);
requested.clear();
const deep=globe.setMa(.00325,'direct',1e6);
for (const resolve of oldJobs) resolve();
await Promise.all([slow,queued]);
assert.equal(globe.displayedMa,.001);
defer=false;
for (const resolve of pending.splice(0)) resolve();
await deep;
assert.equal(globe.displayedMa,0);
assert.deepEqual(recentLoads(),[]);
for (const ma of [0,.021]) {
  await globe.setMa(ma,'direct',100);
  assert(mat.map.url.endsWith('bp.jpg'));
  requested.clear();
  await globe.setMa(ma,'direct',1e6);
  assert.equal(mat.map.url,c.diffusePath(ma?110:1,ma));
  assert.deepEqual(recentLoads(),[]);
}

// Keep the actual date while a thematic mode displays a coarser reference.
await globe.setMa(.0024,'direct',100);
for (const mode of modes) {
  requested.clear();
  await globe.setMapMode(mode);
  assert.equal(globe.displayedMa,.002);
  assert.equal(globe._selectedMa,.0024);
  assert(parts['.map-scales'].children[0].textContent.includes(mode==='topography'?'grounded ice':'Beyer'));
  await globe.setMa(.021,'direct',100);
  assert.equal(globe.displayedMa,.021);
  assert(mat.map.url.endsWith('_21000bp.jpg'));
  await globe.setMa(.0024,'direct',100);
  assert(!recentLoads().some(url=>url.includes('/surface/')));
  await globe.setMa(.0024,'direct',1e6);
  assert.equal(globe.displayedMa,0);
  assert(mat.map.url.endsWith('_000ma.jpg'));
  assert.equal(parts['.map-scales'].children.length,mode==='topography'?4:5);
  await globe.setMa(.0024,'direct',100);
  await globe.setMapMode('surface');
  assert.equal(globe.displayedMa,.0025);
}
globe.setContinentsEnabled(false);
globe.setBordersEnabled(false);
await globe.setMa(.00275,'direct',100);
globe.setContinentsEnabled(true);
globe.setBordersEnabled(true);
await flush();
assert(globe._customUniforms.continentOutlineMap.value.url.endsWith('_02750bp.png'));
assert.equal(globe._customUniforms.bordersMap.value.url,c.bordersPath(1,0));

// A failed recent channel must leave the entire previous surface on screen.
const visible=mat.map;
missing=c.normalPath('06000bp');
await globe.setMa(.006,'direct',100);
assert.equal(mat.map,visible);
assert(!visible.disposed);
missing=null;
await globe.setMa(.006,'direct',100);
assert.equal(globe.displayedMa,.006);
assert.equal(warnings.length,3);

// A late lowstand must not replace the ordinary map after dragging through.
// Reverse and release on 5.5 to reuse that load, then leave on the other side.
await globe.setMa(3.2,'direct',10000);
await globe.reloadTextures();
await flush();
defer=true;
const arriving=globe.setMa(5.5,'drag',10000);
assert(pending.length>=3);
defer=false;
await globe.setMa(5.8,'settle',10000);
assert.equal(globe.displayedFrame.index,128);
for (const resolve of pending.splice(0)) resolve();
await arriving;
assert.equal(globe.displayedFrame.index,128);
await globe.setMa(5.5,'drag',10000);
await globe.setMa(5.5,'settle',10000);
assert.equal(globe.displayedFrame.index,115);
await globe.setMa(5.49,'play',10000,-1);
assert.equal(globe.displayedFrame.index,115);
for(const a of [5.44,5.34,5.33,5.34,5.59,5.8,6,5.8,5.59,5.56,5.5,5.44,5.34,5.33,5.16,5]){
  await globe.setMa(a,'play',10000,Math.sign(a-globe.displayedMa));
  assert.equal(globe.displayedMa,a);
  assert.equal(globe._idIndex,globe.displayedFrame.index);
}
for (const age of [4.5,3.8,3.31,2.6,2.58,2.6]) {
  await globe.setMa(age,'play',10000,Math.sign(age-globe.displayedMa));
  assert.equal(globe.displayedMa,age);
  assert.equal(globe._idIndex,age===2.58?'2580000bp':2);
}

// Walk each schedule with an empty recent cache, including lookahead.
// Check the selected file against the deployed folder and suffix, independent
// of the path builder used by the app.
for (const [q,s,r] of [['low',1,1],['medium',2,1],['high',4,2]]) {
  c.setTextureQuality(q);
  for (const [mode,series] of mapSchedules) for (const [step,years] of series) {
    await globe.setMa(0,'direct',1e6);
    await globe.setMapMode(mode);
    await globe.reloadTextures();
    requested.clear();
    for (const year of years) {
      const age=year/1e6, suffix=String(year).padStart(5,'0')+'bp';
      await globe.setMa(age,'play',step,1);
      assert.equal(globe.displayedMa,age);
      for (const [texture,name,k] of [[mat.map,'diffuse',s],[mat.normalMap,'normal',s],[mat.roughnessMap,'roughness',r]]) {
        if (mode!=='surface' && name!=='diffuse') {
          assert.equal(texture,null);
          continue;
        }
        assert.equal(texture.url,`textures/${mode}/recent/${q}/earth_${name}_${k}k_${suffix}.jpg`);
        assert(!texture.disposed);
      }
      const u=globe._customUniforms;
      assert.equal(u.continentOutlineMap.value.url,`textures/continents_outlines/recent/medium/earth_continent_outline_2k_${suffix}.png`);
      assert.equal(u.continentIdMap.value.url,`textures/continents_color_id/recent/medium/earth_continent_id_2k_${suffix}.png`);
      assert.equal(u.bordersMap.value.url,c.bordersPath(1,0));
      assert(globe._cache._map.size<=c.TEXTURE_CACHE_SIZE);
    }
    if(step===10000 && mode!=='topography'){
      for (const year of recent.plioceneBP) {
        await globe.setMa(year/1e6,'play',step,1);
        assert.equal(globe.displayedMa,year/1e6);
        assert.equal(mat.map.url,`textures/${mode}/recent/${q}/earth_diffuse_${s}k_${year}bp.jpg`);
        if(mode==='surface'){
          assert.equal(mat.normalMap.url,c.normalPath(year+'bp'));
          assert.equal(mat.roughnessMap.url,c.roughnessPath(year+'bp'));
        }
        const u=globe._customUniforms;
        assert.equal(u.continentOutlineMap.value.url,c.continentOutlinePath(2,5));
        assert.equal(u.continentIdMap.value.url,c.continentIdPath(2,5));
        assert.equal(u.bordersMap.value.url,c.bordersPath(2,5));
      }
      assert.deepEqual(diffuseAges(),[...years,...recent.plioceneBP]);
      assert.equal(recentLoads().length,(mode==='surface'?5:3)*years.length+
        (mode==='surface'?3:1)*recent.plioceneBP.length);
    }else{
      assert.deepEqual(diffuseAges(),years);
      assert.equal(recentLoads().length,(mode==='surface'?5:3)*years.length);
    }
  }
}
assert.equal(warnings.length,3);
// Run the optional regional layer against the real catalogue and globe loader.
// Use the same entry-relative paths on the local site and the release package.
{
  const module = new vm.SourceTextModule(read(path.join(js,'regions.js')), {
    context:ctx, initializeImportMeta(meta) { meta.url = pathToFileURL(path.join(js,'regions.js')).href; }
  });
  await module.link(link);
  await module.evaluate();
  const {loadSites, maskFor, initRegions} = module.namespace;
  const {SCALES} = deps['./timeline.js'].namespace;
  const load = url => JSON.parse(read(fileURLToPath(url)));
  // Verify packaged PNGs. Simulate a central hit here, and test the actual
  // pixels in test_messinian.py, test_bering.py, test_basalt.py and test_kpg.py.
  const loadMask = url => {
    const png = fs.readFileSync(path.resolve(site,url));
    assert.equal(png.toString('ascii',1,4),'PNG');
    const width = png.readUInt32BE(16), height = png.readUInt32BE(20);
    const bering = url.includes('/bering/');
    const siberia = url.includes('/siberian-traps/');
    const kpg = url.includes('/deccan-traps/') ? 896 : url.includes('/chicxulub/') ? 448 : 0;
    const size = kpg || (siberia ? 832 : bering ? 1280 : 1152);
    assert.deepEqual([width,height,png[24],png[25]],[size,size/2,8,0]);
    const pixels = new Uint8Array(width*height).fill(127);
    if (kpg) {
      for(let y=height/2-12;y<height/2+12;y++) pixels.fill(255,y*width+width/2-12,y*width+width/2+12);
    } else if (siberia) {
      for(let y=210;y<268;y++) pixels.fill(255,y*width+380,y*width+526);
    } else if (bering) {
      for(let y=290;y<328;y++) pixels.fill(255,y*width+386,y*width+648);
    } else for(let y=325;y<334;y++) pixels.fill(255,y*width+584,y*width+593);
    return {width,height,pixels};
  };
  const sites = await loadSites(load);
  for (const {event,view} of sites) {
    for (const spec of view.masks) loadMask('textures/events/'+event.id+'/'+spec.file);
  }
  const basin = sites.find(s => s.event.id === 'messinian');
  const bridge = sites.find(s => s.event.id === 'bering');
  const traps = sites.find(s => s.event.id === 'siberian-traps');
  const deccan = sites.find(s => s.event.id === 'deccan-traps');
  const impact = sites.find(s => s.event.id === 'chicxulub');
  const kpg = data('keyframes').find(k=>k.id===impact.event.chapter);
  assert.equal(kpg.id,deccan.event.chapter);
  assert.equal(kpg.ma,66);
  assert(data('wiki')[kpg.id]?.sections.length && data('summaries')[kpg.id]?.body);
  for (const mode of ['surface',...modes]) for (const ma of [68,67,66,65,64]) {
    const {frame}=c.texturePlan(ma,mode,1e6,false,true);
    assert.equal(maskFor(deccan,ma,frame,mode)?.file,ma>=65 && ma<=67 ? 'basalt_0'+ma+'ma.png' : undefined);
    assert.equal(maskFor(impact,ma,frame,mode)?.file,ma>=65 && ma<=66 ? 'crater_0'+ma+'ma.png' : undefined);
  }
  const extinction = data('keyframes').find(k=>k.id===traps.event.chapter);
  assert.equal(extinction.ma,252);
  assert(data('wiki')[extinction.id]?.sections.length && data('summaries')[extinction.id]?.body);
  assert.deepEqual(traps.view.comparisons.map(stop=>stop.ma),[255,252,251,250]);
  for (const mode of ['surface',...modes]) {
    for (const [ma,index] of [[255,52],[254,52],[253,52],[252,120],[251,129],[250,51],[249,51],[248,51]]) {
      const {frame}=c.texturePlan(ma,mode,1e6,false,true);
      assert.equal(frame.index,index);
      const mask=maskFor(traps,ma,frame,mode);
      assert.equal(mask?.file,ma>=250 && ma<=252 ? 'basalt_'+ma+'ma.png' : undefined);
    }
    assert.equal(c.texturePlan(253,mode,1e6,false,true).next.index,120);
    assert.equal(c.texturePlan(252,mode,1e6,false,true).next.index,129);
    assert.equal(c.texturePlan(250,mode,1e6,true,true).next.index,129);
  }
  const lgm = data('keyframes').find(k=>k.id===bridge.event.chapter);
  assert.equal(lgm.ma,.021);
  assert(data('wiki')[lgm.id]);
  assert(data('summaries')[lgm.id]);
  assert.notEqual(bridge.byFrame.get('000.021ma'),bridge.byFrame.get('21000bp'));
  for (const mode of ['surface',...modes]) for (const scale of SCALES) {
    const {frame} = c.texturePlan(.021,mode,scale.stepYears,false);
    assert.equal(frame.index,scale.stepYears===1e6 ? 110 : '21000bp');
    assert(maskFor(bridge,.021,frame,mode));
    assert(!maskFor(bridge,.0211,frame,mode));
    assert(!maskFor(bridge,.0099,frame,mode));
    assert(!maskFor(bridge,.021,c.getFrameForMa(0),mode));
    for (const ma of deps['./timeline.js'].namespace.timeWindow(scale).stops) {
      if (ma < .009 || ma > .022) continue;
      const sample = c.texturePlan(ma,mode,scale.stepYears,false).frame;
      const spec = maskFor(bridge,ma,sample,mode);
      assert.equal(!!spec, ma>=.01 && ma<=.021, mode+' '+ma+' Ma, '+scale.label);
      if (!spec) continue;
      assert.equal(spec.file,'shelf_'+(sample.index===110?'000.021ma':sample.index)+'.png');
      assert(bridge.view.observations[spec.observation] || bridge.view.comparisons.some(s=>s.ma===sample.ma));
    }
  }
  assert.deepEqual(basin.view.comparisons.map(stop=>stop.ma),[6,5.5,5]);
  assert(basin.event.sources.every(source=>new URL(source.url).protocol === 'https:'));
  await assert.rejects(loadSites(()=>[{views:[{masks:[{frames:[1,1]}]}]}]), /Duplicate regional mask/);
  const low = c.getFrameForMa(5.5);
  for (const mode of ['surface',...modes]) {
    for (const step of [10000,1e6]) {
      for (let tick=500; tick<=600; tick++) {
        const ma = tick/100;
        const {frame} = c.texturePlan(ma,mode,step,false);
        const mask = maskFor(basin,ma,frame,mode);
        assert.equal(!!mask,tick>=533 && tick<=560,mode+' '+ma+' Ma, step '+step);
        if (!mask) continue;
        assert(frame.index === 115 || basin.view.observations[expectedMap(frame.ma)[1]]);
        if (step === 10000) assert.equal(mask,basin.byFrame.get('005.5ma'));
      }
    }
    assert(!maskFor(basin,5.329999,low,mode));
    assert(!maskFor(basin,5.600001,low,mode));
    assert(!maskFor(basin,5.5,{...low,index:'5500000bp'},mode));
    assert(!maskFor(basin,5.5,null,mode));
  }
  assert(!maskFor(basin,5.5,low,'unsupported'));
  assert.notEqual(basin.byFrame.get('005.5ma'),basin.byFrame.get('005ma'));

  // The actual raycast should give the UV at the centre, not the far side.
  ctx.document.createElement = () => ({getContext:()=>({clearRect(){}})});
  const g = new TestGlobe({clientWidth:800,clientHeight:600,appendChild(){}});
  const camera = g._camera;
  camera.position.setFromSphericalCoords(2,54*Math.PI/180,106*Math.PI/180);
  camera.lookAt(0,0,0);
  camera.updateMatrixWorld();
  const uv = g.surfaceUV(0,0);
  assert(Math.abs(uv.x - 196/360) < .001 && Math.abs(uv.y - 126/180) < .001);
  assert.equal(g.surfaceUV(2,2),undefined);
  const pose = camera.position.clone();
  let selected, pauses = 0;
  const part = () => ({
    ...element(), focus(){ selected=this; this.onFocus?.(); }, getClientRects(){return [1];},
    addEventListener(name, fn) { this[name==='focus' ? 'onFocus' : name]=fn; },
    getBoundingClientRect(){return {width:800,height:600,left:0,top:0};},
    append(...items) {
      for (const item of items) if(typeof item==='object') item.remove=()=>this.children.splice(this.children.indexOf(item),1);
      this.children.push(...items);
    }
  });
  const controls = {};
  ctx.document = {...part(), querySelector:()=>null, createElement:part, getElementById(id) {
    assert(html.includes('id="'+id+'"'),id);
    return controls[id] ??= {...part(),id,hidden:true};
  }};
  ctx.ResizeObserver = class {observe(){}};
  g._renderer.domElement = part();
  g._controls = {maxDistance:6};
  g._idleRotation = true;
  ctx.window.matchMedia = () => ({matches:true});
  let jumps=0, articleVisits=0;
  const slider = {currentMa:5.5,scaleIndex:1,pause(){pauses++;},setMa(ma,index=this.scaleIndex) {
    this.currentMa = ma;
    this.scaleIndex = index;
    this.activeKeyframe = ma === .021 ? lgm : [extinction,kpg].find(k=>Math.abs(ma-k.ma)<=(k.snapRadius ?? c.EVENT_SNAP_RADIUS));
    jumps++;
    const job = g.setMa(ma,'direct',SCALES[index].stepYears);
    controls.appContainer.machange();
    return this.last = job;
  }};
  await g.setMa(5.5,'direct',10000);
  const texture = g._globeMaterial.map;
  let offline = true;
  const maskLoads = [];
  let delayedMask;
  const layer = initRegions({globe:g,slider,keyframes:data('keyframes'),loadMask(url) {
    maskLoads.push(url);
    if (offline) return Promise.reject(Error('Missing mask'));
    if(url.endsWith('shelf_14250bp.png')) return new Promise(resolve=>{delayedMask=()=>resolve(loadMask(url));});
    return loadMask(url);
  },clearContinent(){},openChapter(){articleVisits++;},loadJSON(url) {
    if (offline) throw Error('Offline');
    return load(url);
  }});
  const {showRegions:toggle,regionalCard:card,regionalSites:buttons,regionalDock:dock} = controls;
  const enable = on => {toggle.checked=on;return toggle.change();};
  await enable(true);
  assert(controls.regionStatus.textContent.includes('unavailable'));
  assert.equal(g._globe.children.length,0);
  assert.equal(g._globeMaterial.map,texture);
  offline = false;
  await enable(false);
  const loading = enable(true);
  await enable(false);
  await loading;
  assert.equal(g._globe.children.length,0);
  await enable(true);
  assert.equal(g._globe.children.length,1);
  assert.deepEqual(maskLoads,['textures/events/messinian/basin_005.5ma.png']);
  assert.equal(buttons.children.length,1);
  assert.equal(pauses,0);
  const shader = g._globe.children[0].material;
  assert(shader.isShaderMaterial);
  assert(!layer.hover({x:uv.x+.01,y:uv.y},{})); // outer glow
  assert(layer.hover(uv,{clientX:400,clientY:300,pointerType:'mouse'}));
  assert.equal(shader.uniforms.emphasis.value,1);
  assert.equal(controls.regionTooltip.hidden,false);
  assert(!layer.hover(null,{}));
  assert.equal(shader.uniforms.emphasis.value,0);
  assert.equal(controls.regionTooltip.hidden,true);
  const tap = {pointerType:'touch',pointerId:1,button:0,clientX:400,clientY:300};
  const other = {...tap,pointerId:2};
  const canvas = g.canvas;
  canvas.pointerdown(tap);canvas.pointermove({...tap,clientX:411});canvas.pointerup(tap);
  canvas.pointerdown(tap);canvas.pointerdown(other);canvas.pointerup(other);canvas.pointerup(tap);
  canvas.pointerdown(tap);canvas.pointercancel(tap);canvas.pointerup(tap);
  assert.equal(pauses,0);
  assert(card.hidden);
  canvas.pointerdown(tap);canvas.pointerup(tap);
  assert.equal(pauses,1);
  assert(!card.hidden);
  assert.equal(g._controls.autoRotate,false);
  assert.equal(selected,controls.regionClose);
  controls.regionExpand.click();
  assert(controls.regionDetails.hidden);
  await controls.regionComparisons.children[0].click();
  assert.equal(g.displayedMa,6);
  assert.equal(g._globe.children.length,0);
  assert(!card.hidden && !dock.hidden);
  await controls.regionComparisons.children[1].click();
  assert.equal(g._globe.children.length,1);
  assert(pose.equals(camera.position));
  defer = true;
  const change = g.setMapMode('rainfall');
  assert.equal(g._globe.children.length,0);
  assert(!card.hidden);
  await enable(false);
  defer = false;
  for(const resolve of pending.splice(0))resolve();
  await change;
  assert(dock.hidden && card.hidden && g._controls.autoRotate);
  assert.equal(g._globe.children.length,0);
  await enable(true);
  buttons.children[0].click();
  controls.regionClose.click();
  assert.equal(selected,buttons.children[0]);
  assert(card.hidden);
  buttons.children[0].click();
  const outline = g._globe.children[0];
  defer = true;
  const changing = slider.setMa(5.44);
  assert.equal(g._globe.children[0],outline);
  defer = false;
  for(const resolve of pending.splice(0))resolve();
  await changing;
  assert.equal(controls.regionObservation.textContent,basin.view.observations['5440000bp']);
  for (let tick=560;tick>=533;tick--) {
    await slider.setMa(tick/100);
    assert(!dock.hidden && !card.hidden);
    assert.equal(g._globe.children[0],outline);
    assert(controls.regionObservation.textContent);
    assert.equal(controls.regionComparisons.children[1]['aria-pressed'],String(g.displayedFrame.index===115));
  }
  assert.equal(controls.regionObservation.textContent,basin.view.observations['5330000bp']);
  await slider.setMa(5.32);
  assert(dock.hidden && card.hidden);
  assert.equal(g._globe.children.length,0);
  await slider.setMa(5.55,0);
  buttons.children[0].click();
  assert.equal(controls.regionObservation.textContent,basin.view.observations['005ma']);
  await slider.setMa(5.61);
  assert(dock.hidden && card.hidden);
  assert.equal(g._globe.children.length,0);
  const {browseRegions:browse,regionHere:here,regionAll:all,regionChapter:chapter}=controls;
  function choose(site) {
    browse.click();
    assert(!controls.regionBrowser.hidden);
    assert.equal(all.children.length,sites.length);
    const rows = Array.from(all.children);
    const atBoundary = rows.filter(row => row.children[1]?.textContent === '66 Ma');
    assert.deepEqual(atBoundary.map(row => row.children[0].textContent),[impact.event.title,deccan.event.title]);
    rows.find(row => row.children[0].textContent === site.event.title).click();
    controls.layerOptions.menuclose();
    assert(controls.regionBrowser.hidden);
    return slider.last;
  }
  assert(!browse.hidden);
  controls.globeContainer.clientWidth=390;
  controls.globeContainer.clientHeight=380;
  controls.mapLegend.open=true;
  for (const from of [2,3]) {
    await slider.setMa(0,from);
    await choose(basin);
    assert.equal(here.children[0].textContent,'No events at this date.');
    assert.equal(slider.scaleIndex,1);
    assert.equal(g.displayedMa,5.5);
    assert(!card.hidden && chapter.hidden);
    assert(!controls.mapLegend.open && controls.regionDetails.hidden);
    assert.equal(g.mapMode,'rainfall');
    controls.regionClose.click();
    assert(controls.mapLegend.open);
  }
  controls.globeContainer.clientWidth=1180;
  controls.globeContainer.clientHeight=800;
  await slider.setMa(5.44);
  browse.click();
  const before = jumps;
  here.children[0].click();
  assert.equal(jumps,before);
  assert.equal(slider.currentMa,5.44);
  await choose(bridge);
  assert.equal(slider.scaleIndex,3);
  assert.equal(g.displayedFrame.index,'21000bp');
  assert(!card.hidden && !chapter.hidden);
  chapter.click();
  assert.equal(articleVisits,1);
  camera.updateMatrixWorld();
  const beringUV = g.surfaceUV(0,0);
  assert(Math.abs(beringUV.x-11/360)<.001 && Math.abs(beringUV.y-155/180)<.001);
  for (const x of [.0001,.9999,beringUV.x]) assert(layer.hover({x,y:beringUV.y},{}));
  const atBridge = camera.position.clone();
  await controls.regionComparisons.children[1].click();
  assert.equal(g.displayedMa,.011);
  assert(chapter.hidden && !card.hidden && g._globe.children.length===1);
  assert.equal(controls.regionPlace.textContent,'Beringia · 11 ka');
  await controls.regionComparisons.children[2].click();
  assert.equal(g.displayedMa,0);
  assert(chapter.hidden && !card.hidden && !g._globe.children.length);
  await controls.regionComparisons.children[0].click();
  assert(atBridge.equals(camera.position));
  await slider.setMa(.021,0);
  const atSameDate=jumps;
  await choose(bridge);
  assert.equal(jumps,atSameDate);
  assert.equal(g.displayedFrame.index,110);
  assert.equal(g._globe.children.length,1);
  const refocused = camera.position.clone();
  assert(atBridge.distanceTo(refocused)<1e-10);
  await controls.regionComparisons.children[1].click();
  assert.equal(slider.scaleIndex,3);
  assert.equal(g.displayedFrame.index,'11000bp');
  // At 11.5 ka rainfall uses the older 12 ka coast. Surface already
  // shows the strait. Keep both the note and the mask on the map's date.
  await slider.setMa(.0115);
  assert.equal(g.displayedFrame.index,'12000bp');
  assert.equal(controls.regionObservation.textContent,bridge.view.observations.retreat);
  await g.setMapMode('surface');
  assert.equal(g.displayedFrame.index,'11500bp');
  assert.equal(controls.regionObservation.textContent,bridge.view.observations.split);
  await slider.setMa(.01425);
  assert(!card.hidden && !g._globe.children.length);
  await slider.setMa(.01175);
  assert.equal(controls.regionObservation.textContent,bridge.view.observations.last);
  const narrowing = g._globe.children[0];
  assert(narrowing);
  delayedMask();
  await Promise.resolve();
  assert.equal(g._globe.children[0],narrowing);
  defer = true;
  const split = slider.setMa(.0115);
  assert.equal(g._globe.children[0],narrowing);
  defer = false;
  for(const resolve of pending.splice(0))resolve();
  await split;
  assert.equal(g._globe.children.length,1);
  assert.equal(controls.regionObservation.textContent,bridge.view.observations.split);
  for (const ma of [.01125,.011,.01075,.0105,.01025,.01]) {
    await slider.setMa(ma);
    assert(!card.hidden && !dock.hidden && chapter.hidden);
    assert.equal(g._globe.children.length,1);
    assert(controls.regionObservation.textContent);
  }
  assert(refocused.equals(camera.position));
  await slider.setMa(.0099);
  assert(card.hidden && dock.hidden && !g._globe.children.length);
  offline = true;
  await slider.setMa(.015);
  assert(controls.regionStatus.textContent.includes('Outline unavailable'));
  assert(!g._globe.children.length && !browse.hidden);
  offline = false;
  await enable(false);
  await enable(true);
  assert.equal(g._globe.children.length,1);
  assert.equal(g.displayedFrame.index,'15000bp');
  await g.setMapMode('rainfall');
  await choose(traps);
  assert.equal(slider.scaleIndex,0);
  assert.equal(g.displayedMa,252);
  assert(!card.hidden && !chapter.hidden);
  chapter.click();
  assert.equal(articleVisits,2);
  assert.equal(controls.regionObservation.textContent,traps.view.comparisons[1].mapNote);
  await g.setMapMode('surface');
  const siberianView = camera.position.clone();
  for (const [i,stop] of traps.view.comparisons.entries()) {
    await controls.regionComparisons.children[i].click();
    assert.equal(g.displayedMa,stop.ma);
    assert(!card.hidden && !chapter.hidden);
    assert.equal(controls.regionObservation.textContent,stop.note);
    assert.equal(controls.regionComparisons.children[i]['aria-pressed'],'true');
    assert.equal(g._globe.children.length,Number(stop.ma<=252));
    assert(siberianView.equals(camera.position));
  }
  await slider.setMa(249);
  assert(card.hidden && dock.hidden && !g._globe.children.length);
  await choose(impact);
  const swap = controls.regionSwitch;
  assert.equal(controls.regionTitle.textContent,impact.event.title);
  for (const [i,age] of [67,66,65].entries()) {
    await controls.regionComparisons.children[i].click();
    assert.equal(g.displayedMa,age);
    assert.equal(g._globe.children.length,age===67 ? 1 : 2);
    assert(!chapter.hidden && !swap.hidden);
    const surface = g._globeMaterial.map, before = jumps, pose = camera.position.clone();
    swap.click();
    assert.equal(controls.regionTitle.textContent,deccan.event.title);
    assert.equal(swap.hidden,age===67);
    assert(!pose.equals(camera.position));
    if (age!==67) {
      swap.click();
      assert.equal(controls.regionTitle.textContent,impact.event.title);
      assert(pose.equals(camera.position));
    }
    assert.equal(g._globeMaterial.map,surface);
    assert.equal(jumps,before);
    if (age===67) await choose(impact);
  }
  await slider.setMa(64);
  assert(card.hidden && dock.hidden && !g._globe.children.length);
  await choose(deccan);
  assert.equal(g.displayedMa,66);
  assert.equal(controls.regionTitle.textContent,deccan.event.title);
  await slider.setMa(68);
  assert(card.hidden && dock.hidden && !g._globe.children.length);
  ctx.window.matchMedia = () => ({matches:false});
  await choose(basin);
  assert(g._focus);
  g._advanceFocus(g._focus.start+375);
  assert(!atBridge.equals(camera.position));
  await enable(false);
  assert(!g._focus && card.hidden && browse.hidden);
  const untouched = camera.position.clone();
  const pauseCount = pauses;
  await enable(true);
  for (const dir of [-1,1]) {
    const crossing = [.0099,.01,.0115,.01175,.012,.021,.0211];
    for (const ma of dir===1 ? crossing : crossing.reverse()) {
      slider.currentMa=ma;
      const applied=g.setMa(ma,'play',100,dir);
      controls.appContainer.machange();
      await applied;
      assert(!g._focus && card.hidden);
      assert.equal(g._globe.children.length,Number(ma>=.01 && ma<=.021));
    }
    for (const ma of dir===1 ? [0,.021,.022,5.5,6] : [6,5.5,.022,.021,0]) {
      slider.currentMa=ma;
      const applied=g.setMa(ma,'play',10000,dir);
      controls.appContainer.machange();
      await applied;
      assert(!g._focus && card.hidden);
    }
  }
  assert.equal(pauses,pauseCount);
  assert(untouched.equals(camera.position));
  assert.equal(warnings.length,5); // includes offline catalogue and mask requests
}
console.log('Verified',count,'main frames and recent maps across four map types, three tiers, four time scales, playback, layers, regional events and gauges.');
