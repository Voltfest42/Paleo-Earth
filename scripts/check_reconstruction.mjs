// Check the generated offline viewer's actual module graph and texture routing without a GPU.
// node --no-warnings --experimental-vm-modules scripts/check_reconstruction.mjs <candidate folder or series HTML>
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import {createHash} from 'node:crypto';

const input = process.argv[2];
const series = fs.statSync(input).isFile();
const directory = series ? path.dirname(input) : input;
const html = fs.readFileSync(series ? input : path.join(input,'review.html'), 'utf8');
const imports = JSON.parse(html.match(/<script type="importmap">(.*?)<\/script>/s)[1]).imports;
const moduleText = html.match(/<script type="module">(.*?)<\/script>/s)[1];
const data = name => JSON.parse(moduleText.match(new RegExp('const '+name+' = (.*);\\r?\\n'))[1]);
const ages = data('ages');
const pliocene = moduleText.includes('const pliocene = true;');
const events = moduleText.includes('const events = ') ? data('events') : {};
const links = series ? data('reviews') : {};
const candidates = series ? Object.entries(links) : [[data('initial'),'review.html']];
const hashes = {};
const scheduled = JSON.parse(fs.readFileSync(new URL('../data/frames.json',import.meta.url)));
// Old embedded viewers and private bake hashes can still use source IDs.
const rows = new Map(scheduled.map(row=>[row.index,row]));
function publicPath(file) {
  const match = file.match(/_(\d+)\.(jpg|png)$/);
  if (!match) return file;
  const {ma,detailOnly} = rows.get(Number(match[1]));
  const key = detailOnly ? Math.round(ma*1e6)+'bp' : String(ma).replace(/^\d+/,n=>n.padStart(3,'0'))+'ma';
  const period = detailOnly ? 'recent' : 'deep_time';
  const folder = file.split('/')[1];
  const tier = folder.startsWith('continents_') ? 'medium' : file.split('/').at(-2);
  return `textures/${folder}/${period}/${tier}/${path.basename(file).replace(match[0], '_'+key+'.'+match[2])}`;
}
const references = new Set(scheduled.map(f=>f.ma));
const legacyKey = html.includes('id="basinKey"');
for (const [ma,link] of candidates) {
  const viewer = path.join(directory,decodeURIComponent(link));
  assert(fs.existsSync(viewer),viewer);
  const meta = JSON.parse(fs.readFileSync(path.join(path.dirname(viewer),'bake.json')));
  assert.equal(meta.ma,Number(ma));
  assert.deepEqual(events[ma],meta.event);
  if (meta.event) {
    assert(html.includes('Exposed basin floor'));
    if (!series) assert(html.includes('https://doi.org/'+meta.event.doi));
  }
  assert(ages.includes(meta.ma) && meta.anchors.every(a => ages.includes(a)));
  if (references.has(meta.ma)) {
    assert(scheduled.some(f=>f.source==='gplates' && f.ma===meta.ma && f.index===meta.index));
    references.delete(meta.ma);
  }
  if (!rows.has(meta.index)) rows.set(meta.index,meta);
  for (const [file,hash] of Object.entries(meta.output_sha256)) hashes[publicPath(file)]=hash;
}
assert.equal(ages.length,new Set(ages).size);
assert(ages.every((age,i)=> i===0 || age > ages[i-1]));
if (pliocene) {
  const {plioceneBP} = JSON.parse(fs.readFileSync(new URL('../data/recent-frames.json',import.meta.url)));
  assert.deepEqual(ages,[2.58,...plioceneBP.map(y=>y/1e6),5,5.5,6]);
} else assert.equal(ages.filter(age=>!references.has(age)).length,candidates.length);
const source = name => Buffer.from(imports[name].split(',')[1], 'base64').toString('utf8');
const names = new Map();
const maps = JSON.parse(moduleText.match(/const maps = (.*);\r?\n/)[1]);
assert.equal(Object.keys(maps).length,pliocene ? 4*9+(ages.length-4)*5 : 9*ages.length);
for (const [file,url] of Object.entries(maps)) {
  const bytes = Buffer.from(url.split(',')[1], 'base64');
  const hash = createHash('sha256').update(bytes).digest('hex');
  const installed = publicPath(file);
  const expected = hashes[installed] ??
    createHash('sha256').update(fs.readFileSync(new URL('../'+installed,import.meta.url))).digest('hex');
  assert.equal(hash,expected,file);
  names.set(url,file);
}
function element(){
  return {style:{}, dataset:{}, clientWidth:1280, clientHeight:720, classList:{toggle(){}},
    getContext(){return {clearRect(){}}}, setAttribute(k,v){this[k]=v}, getAttribute(k){return this[k]},
    children:[],appendChild(){},append(...nodes){this.children.push(...nodes)},add(){},
    replaceChildren(){this.children=[]},querySelector:element,
    addEventListener(type,fn){this[type]=fn}};
}
const elements = new Map();
const scales = element();
function get(id){
  if (!elements.has(id)) elements.set(id,element());
  if (id==='mapLegend') elements.get(id).querySelector = q=>q==='.map-scales' ? scales : element();
  return elements.get(id);
}
const radios = ['surface','rainfall','temperature','topography'].map(value=>
  ({...element(),value,labels:[{textContent:value}]}));
const document = {...element(),createElement:element,getElementById:get,
  querySelectorAll:selector=>selector.includes('mapType') ? radios : []};
const context = vm.createContext({document,window:{innerWidth:1280,devicePixelRatio:1},
  navigator:{userAgent:'test'},Option:class{},console,setTimeout,clearTimeout,performance,TextEncoder,TextDecoder});
const deps = {};
const link = spec => deps[spec];
async function evaluate(code){
  const mod = new vm.SourceTextModule(code,{context,importModuleDynamically:link});
  await mod.link(link);
  await mod.evaluate();
  return mod;
}
const requested = new Set();
class Loader {
  load(url,ok) {
    const file = names.get(url);
    assert(file,'Viewer requested an external texture');
    requested.add(file);
    ok({file,dispose(){}});
  }
}
class Renderer {setSize(){} setPixelRatio(){}}
const api = {...(await evaluate(source('three'))).namespace, TextureLoader:Loader, WebGLRenderer:Renderer};
deps.three = new vm.SyntheticModule(Object.keys(api),function(){
  for (const [key,value] of Object.entries(api)) this.setExport(key,value);
},{context});
await deps.three.link(link);
await deps.three.evaluate();
deps['three/addons/controls/OrbitControls.js'] = await evaluate('export class OrbitControls {}');
deps['review-config'] = await evaluate(source('review-config'));
deps['review-globe'] = await evaluate(source('review-globe'));
const {Globe} = deps['review-globe'].namespace;
for(const name of ['_buildStars','_buildAtmosphere','_setupResize','_animate']) Globe.prototype[name]=()=>{};
Globe.prototype._setupControls = function(){this._controls={update(){}}};
const {globe,webgl} = (await evaluate(moduleText+'\nexport {globe,webgl};')).namespace;
assert(webgl);
assert.equal(globe._displayedMa,data('initial'));
get('borders').onclick();
get('continents').onclick();
const settle = () => new Promise(resolve=>setImmediate(resolve));
if(series && !pliocene){
  const selected = ages.filter(a => links[a]);
  assert.equal(get('referenceToggle').hidden,false);
  for (const age of selected) {
    assert.equal(globe._displayedMa,age);
    assert.equal(get('reviewLink').href,links[age]);
    get('next').onclick();
    await settle();
  }
  assert.equal(globe._displayedMa,selected[0]);
  get('showReferences').checked = true;
  get('showReferences').onchange();
  get('prev').onclick();
  await settle();
  assert.equal(globe._displayedMa,ages[ages.indexOf(selected[0])-1]);
  assert.equal(get('reviewLink').hidden,true);
}
for(const age of ages){
  if (pliocene) {
    radios[0].change();
    await settle();
  }
  get('ages').value=String(age);
  get('ages').onchange();
  await settle();
  assert.equal(globe._displayedMa,age);
  for(const radio of radios){
    radio.change();
    await settle();
    assert.equal(globe._displayedMode,radio.value);
    const shared = pliocene && age > 2.58 && age < 5 && radio.value==='topography';
    assert.equal(globe._displayedMa,shared ? 5 : age);
    if (Object.keys(events).length) {
      const basin = legacyKey ? !get('basinKey').hidden :
        scales.children.some(el=>el.textContent==='Exposed basin floor') && !get('mapLegend').hidden;
      assert.equal(basin,!!events[age] && radio.value==='topography');
      if (events[age]) assert(get('viewStatus').textContent.includes(events[age].name));
    }
    if (globe.displayedFrame?.scenario === 'impact-winter' && radio.value !== 'surface') {
      const label = {temperature:'brief impact winter',rainfall:'background rainfall',topography:'flooded Chicxulub'};
      assert(scales.children.some(el=>el.textContent?.includes(label[radio.value])));
    }
    get('view').value='Flat map';
    get('view').onchange();
    assert.equal(names.get(get('flat').src),globe._globeMaterial.map.file);
    get('view').value='Globe';
    get('view').onchange();
  }
}
assert.equal(requested.size,names.size);
console.log('Verified',Object.keys(maps).length,'embedded textures,',ages.length,'ages, four map types, flat view and both globe overlays.');
