import * as THREE from 'three';
import {OrbitControls} from '/vendor/examples/jsm/controls/OrbitControls.js';

const $ = id => document.getElementById(id);
const viewport = $('viewport');
const inputNames = {sugar:'Sugar', water:'Water', loom_left:'Loom · L', loom_right:'Loom · R', touch:'Touch', warm:'Warm', cold:'Cold'};
const outputNames = {feed:'MN9 · feeding', walk:'DNp09 · walk', left:'DNa02 · left', right:'DNa02 · right', escape:'DNp01 · escape'};
const bodyName = {fly:'Fruit fly', humanoid:'Humanoid'};
const colors = [0x9bf8cb, 0xffb779, 0xaaaaff, 0xff879e, 0xc2f28b, 0xf3b5f3];
const format = new Intl.NumberFormat('en');
let live, selected = 0, mode = 'select', obstacle = null, settingsSet = false, rendering = false;
let camera, controls, scene, renderer, sun, hemi, marker;
const meshes = new Map(), resources = new Map(), keys = new Set();
const ray = new THREE.Raycaster();
const plane = new THREE.Plane(new THREE.Vector3(0, 0, 1));

function resetCamera() {
  if (!camera) return;
  const animal = live?.animals?.find(item => item.organism === selected);
  const x = animal?.x ?? 0, y = animal?.y ?? 0;
  controls.target.set(x, y, 0.25);
  camera.position.set(x + 8.7, y - 10.6, 8);
  controls.update();
}

function initScene() {
  renderer = new THREE.WebGLRenderer({antialias:true});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.65));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.32;
  viewport.prepend(renderer.domElement);
  scene = new THREE.Scene();
  scene.background = new THREE.Color(0x18272e);
  scene.fog = new THREE.FogExp2(0x18272e, .032);
  camera = new THREE.PerspectiveCamera(43, 1, .08, 180);
  camera.up.set(0, 0, 1);
  controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.maxPolarAngle = Math.PI * .48;
  controls.minDistance = .9;
  controls.maxDistance = 70;
  resetCamera();
  hemi = new THREE.HemisphereLight(0xc8e7ff, 0x536e60, 2.1);
  sun = new THREE.DirectionalLight(0xffefd2, 2.6);
  sun.position.set(-7, -6, 15);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, {left:-19, right:19, top:19, bottom:-19, far:50});
  sun.shadow.normalBias = .018;
  scene.add(hemi, sun);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(34, 34), new THREE.MeshStandardMaterial({color:0x294249, roughness:1}));
  floor.receiveShadow = true;
  scene.add(floor);
  for (const [divisions, color] of [[64, 0x345059], [16, 0x4b6267]]) {
    const grid = new THREE.GridHelper(32, divisions, color, color);
    grid.rotation.x = Math.PI / 2;
    grid.position.z = divisions === 64 ? .006 : .01;
    scene.add(grid);
  }
  marker = new THREE.Mesh(new THREE.RingGeometry(.83, .87, 72), new THREE.MeshBasicMaterial({color:colors[0], side:THREE.DoubleSide}));
  marker.visible = false;
  scene.add(marker);
  new ResizeObserver(() => {
    camera.aspect = viewport.clientWidth / Math.max(1, viewport.clientHeight);
    camera.updateProjectionMatrix();
    renderer.setSize(viewport.clientWidth, viewport.clientHeight, false);
  }).observe(viewport);
  const clock = new THREE.Clock();
  renderer.setAnimationLoop(() => {
    const delta = Math.min(clock.getDelta(), .05);
    if (!live?.player && keys.size) {
      const direction = movement();
      const slide = new THREE.Vector3(direction.x, direction.y, 0).multiplyScalar(8 * delta);
      camera.position.add(slide);
      controls.target.add(slide);
      const climb = (Number(keys.has('e')) - Number(keys.has('q'))) * 6 * delta;
      camera.position.z = Math.max(.25, camera.position.z + climb);
      controls.target.z += climb;
    }
    controls.update();
    renderer.render(scene, camera);
  });
  let down;
  renderer.domElement.addEventListener('pointerdown', event => { down = [event.clientX, event.clientY]; });
  renderer.domElement.addEventListener('pointerup', event => {
    if (event.button !== 0 || !down || Math.hypot(event.clientX - down[0], event.clientY - down[1]) > 5) return;
    viewport.focus({preventScroll:true});
    clickArena(event);
  });
  rendering = true;
}

function createGeometry(geom) {
  const [a,b,c] = geom.size;
  if (geom.kind === 'box') return new THREE.BoxGeometry(2*a, 2*b, 2*c);
  if (geom.kind === 'capsule') {
    const mesh = new THREE.CapsuleGeometry(a, 2*b, 5, 12);
    mesh.rotateX(Math.PI / 2);
    return mesh;
  }
  return new THREE.SphereGeometry(1, 22, 14).scale(a,b,c);
}

function addMesh(geom) {
  const [r,g,b,a] = geom.rgba;
  const mat = new THREE.MeshStandardMaterial({color:new THREE.Color().setRGB(r,g,b,THREE.SRGBColorSpace), roughness:.74, transparent:a<1, opacity:a});
  const geometry = createGeometry(geom);
  const mesh = new THREE.Mesh(geometry, mat);
  mesh.userData = {owner:geom.owner, name:geom.name};
  mesh.castShadow = a >= 1;
  mesh.receiveShadow = true;
  if (geom.name.startsWith('block-')) {
    const edges = new THREE.LineSegments(new THREE.EdgesGeometry(geometry), new THREE.LineBasicMaterial({color:0x73999c, transparent:true, opacity:.55}));
    mesh.add(edges);
  }
  scene.add(mesh);
  meshes.set(geom.id, mesh);
  return mesh;
}

function dispose(node) {
  scene.remove(node);
  node.traverse(object => {
    object.geometry?.dispose();
    object.material?.dispose();
  });
}

function drawScene(data, animal) {
  if (!rendering) return;
  hemi.intensity = .55 + 1.7 * data.light;
  sun.intensity = .2 + 2.55 * data.light;
  scene.background.set(0x18272e).multiplyScalar(.50 + data.light * .5);
  scene.fog.color.copy(scene.background);
  const active = new Set();
  for (const geom of data.geometries) {
    active.add(geom.id);
    const mesh = meshes.get(geom.id) ?? addMesh(geom);
    const m = geom.matrix;
    mesh.position.fromArray(geom.position);
    mesh.quaternion.setFromRotationMatrix(new THREE.Matrix4().set(m[0],m[1],m[2],0,m[3],m[4],m[5],0,m[6],m[7],m[8],0,0,0,0,1));
    if (geom.name.startsWith('block-')) {
      const chosen = mode === 'move' && obstacle === Number(geom.name.slice(6));
      mesh.material.emissive.setHex(chosen ? 0x416238 : 0x000000);
    }
  }
  for (const [id, mesh] of meshes) {
    if (active.has(id)) continue;
    dispose(mesh);
    meshes.delete(id);
  }
  const activeResources = new Set();
  for (const item of data.resources) {
    if (item.amount <= 0) continue;
    activeResources.add(item.id);
    if (!resources.has(item.id)) {
      const color = item.kind === 'food' ? 0xffa653 : 0x61b8f5;
      const group = new THREE.Group();
      const eye = new THREE.Mesh(new THREE.CylinderGeometry(.40, .49, .08, 36), new THREE.MeshStandardMaterial({color, emissive:color, emissiveIntensity:.31, roughness:.43}));
      eye.rotation.x = Math.PI / 2;
      eye.castShadow = true;
      eye.position.z = .045;
      const halo = new THREE.Mesh(new THREE.RingGeometry(.57, .60, 42), new THREE.MeshBasicMaterial({color, transparent:true, opacity:.72}));
      group.add(eye, halo);
      group.position.set(item.x,item.y,.022);
      resources.set(item.id, group);
      scene.add(group);
    }
    resources.get(item.id).scale.setScalar(.66 + .34 * Math.sqrt(item.amount));
  }
  for (const [id, group] of resources) {
    if (activeResources.has(id)) continue;
    dispose(group);
    resources.delete(id);
  }
  marker.visible = !!animal;
  if (animal) {
    marker.position.set(animal.x, animal.y, .025);
    marker.material.color.setHex(colors[selected]);
  }
}

function clickArena(event) {
  if (!live?.ready) return;
  const rect = renderer.domElement.getBoundingClientRect();
  ray.setFromCamera(new THREE.Vector2((event.clientX - rect.left) / rect.width * 2 - 1, 1 - (event.clientY - rect.top) / rect.height * 2), camera);
  const hit = ray.intersectObjects([...meshes.values()], false)[0]?.object;
  const target = ray.ray.intersectPlane(plane, new THREE.Vector3());
  if (mode === 'select') {
    const match = /^(fly|humanoid)-(\d+)$/.exec(hit?.userData.owner ?? '');
    if (match) select(Number(match[2]));
  } else if (mode === 'move') {
    const match = /^block-(\d+)$/.exec(hit?.userData.name ?? '');
    if (obstacle === null && match) {
      obstacle = Number(match[1]);
      $('tool-hint').textContent = 'Click the destination on the floor.';
    } else if (obstacle !== null && target) {
      send('move', {index:obstacle, x:target.x, y:target.y});
      setMode('move');
    }
  } else if (target) {
    send(mode, {x:target.x, y:target.y});
  }
}

function movement() {
  const forward = camera?.getWorldDirection(new THREE.Vector3()) ?? new THREE.Vector3(1,0,0);
  forward.z = 0;
  forward.normalize();
  const right = new THREE.Vector3(forward.y, -forward.x, 0);
  return forward.multiplyScalar(Number(keys.has('w')) - Number(keys.has('s')))
    .addScaledVector(right, Number(keys.has('d')) - Number(keys.has('a'))).normalize();
}

async function send(action, values = {}, quiet = false) {
  try {
    const result = await fetch('/api/action', {
      method:'POST', headers:{'Content-Type':'application/json','X-Alife-Action':'1'},
      body:JSON.stringify({action,...values}),
    });
    const data = await result.json();
    if (!result.ok) throw new Error(data.error ?? 'Action failed.');
    if (data.message) $('notice').textContent = data.message;
    return data;
  } catch (error) {
    if (!quiet) $('notice').textContent = error.message;
    return null;
  }
}

function buildRows(id, names, max) {
  for (const [name, text] of Object.entries(names)) {
    const row = document.createElement('div');
    row.className = id === 'meters' ? 'meter-row' : 'port-row';
    const label = document.createElement('span');
    label.textContent = text;
    const value = document.createElement('span');
    value.id = 'value-' + name;
    value.textContent = '—';
    const bar = document.createElement('progress');
    bar.id = 'bar-' + name;
    bar.setAttribute('aria-label', text);
    bar.max = max;
    bar.value = 0;
    if (name === 'energy' || id === 'outputs') bar.style.setProperty('--value','#8af1c6');
    if (name === 'hunger') bar.style.setProperty('--value','#ffbf78');
    if (name === 'thirst' || id === 'inputs') bar.style.setProperty('--value','#77c7ec');
    row.append(label,value,bar);
    $(id).append(row);
  }
}

function showValue(name, value, percent = false) {
  $('value-' + name).textContent = value == null ? '—' : percent ? Math.round(value * 100) + '%' : value.toFixed(1);
  $('bar-' + name).value = value ?? 0;
}

function drawRaster(animal) {
  const canvas = $('raster');
  const ratio = Math.min(devicePixelRatio, 2);
  const width = Math.max(1, Math.round(canvas.clientWidth * ratio));
  const height = Math.max(1, Math.round(canvas.clientHeight * ratio));
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0,0,width,height);
  ctx.strokeStyle = '#283b40';
  ctx.beginPath();
  for (let i=1;i<5;i++) {
    ctx.moveTo(i*width/5,0);
    ctx.lineTo(i*width/5,height);
    ctx.moveTo(0,i*height/5);
    ctx.lineTo(width,i*height/5);
  }
  ctx.stroke();
  if (!animal) return;
  ctx.fillStyle = '#99f7d0';
  for (const [tick,root] of animal.raster) {
    const x = width * (1 - (animal.neural_ms - tick * .1) / 500);
    if (x < 0) continue;
    const y = height * (Number(String(root).slice(-7)) % 997) / 997;
    ctx.fillRect(x,y,Math.ceil(ratio)+1,Math.ceil(ratio)+1);
  }
}

function select(slot) {
  selected = slot;
  if (live) update(live);
}

function showAnimal(animal) {
  for (const key of ['energy','hunger','thirst']) showValue(key, animal?.[key], true);
  for (const key of [...Object.keys(inputNames), ...Object.keys(outputNames)]) showValue(key, animal?.[key]);
  for (const [name,unit] of Object.entries({speed:' m/s',distance:' m',food_intake:''})) {
    $('stat-' + name).textContent = animal ? animal[name].toFixed(2) + unit : '—';
  }
  $('spikes').textContent = (animal ? format.format(animal.spikes) : '—') + ' spikes';
  document.querySelectorAll('[data-individual]').forEach(button => {button.disabled = !animal;});
  drawRaster(animal);
}

function update(data) {
  live = data;
  $('version').textContent = 'v' + data.version;
  $('connection').textContent = 'Local';
  $('connection').classList.add('online');
  $('setup').hidden = data.ready;
  if (!data.ready) {
    $('setup-status').textContent = data.message;
    $('install').disabled = data.loading;
    return;
  }
  document.querySelectorAll('[data-live]').forEach(element => {element.disabled = false;});
  $('export').setAttribute('aria-disabled','false');
  $('load').disabled = !data.checkpoint;
  $('step').disabled = data.running;
  $('spawn').disabled = data.animals.length >= 6;
  $('notice').textContent = data.message || $('notice').textContent;
  if (!settingsSet) {
    for (const key of ['speed','temperature','gain']) $(key).value = data[key];
    for (const key of ['day_cycle','plasticity']) $(key).checked = data[key];
    updateLabels();
    settingsSet = true;
  }
  $('run').textContent = data.running ? 'Ⅱ Pause simulation' : '▶ Run simulation';
  $('run-dot').classList.toggle('active',data.running);
  $('run-state').textContent = data.running ? 'RUNNING' : 'PAUSED';
  $('clock').textContent = String(Math.floor(data.time/60)).padStart(2,'0') + ':' + (data.time % 60).toFixed(2).padStart(5,'0');
  $('count').textContent = data.animals.length + ' / 6';
  $('light').textContent = Math.round(data.light * 100) + '% light';
  $('player').textContent = data.player ? 'Player on' : 'Player off';
  $('network-label').textContent = format.format(data.population) + ' neurons · ' + format.format(data.edges) + ' edges';
  $('performance').textContent = data.running ? 'Measured speed ' + data.throughput.toFixed(2) + '×' : 'Simulation paused';
  const animal = data.animals.find(item => item.organism === selected) ?? data.animals[0];
  if (animal) selected = animal.organism;
  const signature = data.animals.map(item => item.organism + item.body).join('/');
  if ($('subject').dataset.signature !== signature) {
    $('subject').replaceChildren(...data.animals.map(item => new Option('#' + (item.organism+1) + ' · ' + bodyName[item.body], item.organism)));
    $('subject').dataset.signature = signature;
  }
  $('subject').disabled = !animal;
  if (animal) $('subject').value = animal.organism;
  showAnimal(animal);
  drawScene(data, animal);
}

function setMode(next) {
  mode = next;
  obstacle = null;
  document.querySelectorAll('[data-tool]').forEach(button => button.setAttribute('aria-pressed',String(button.dataset.tool === mode)));
  $('tool-hint').textContent = {select:'Click an organism to inspect it.', food:'Click the floor to place food.',
    water:'Click the floor to place water.', move:'Click a block, then its destination.'}[next];
}

function updateLabels() {
  $('temperature-label').value = $('temperature').value + ' °C';
  $('gain-label').value = Number($('gain').value).toFixed(1) + '×';
}

function settings() {
  send('settings', {speed:Number($('speed').value),gain:Number($('gain').value),
    temperature:Number($('temperature').value),day_cycle:$('day_cycle').checked,plasticity:$('plasticity').checked});
}

buildRows('meters',{energy:'Energy',hunger:'Hunger',thirst:'Thirst'},1);
buildRows('inputs',inputNames,250);
buildRows('outputs',outputNames,100);
for (const [name,text] of Object.entries({speed:'Speed',distance:'Travel',food_intake:'Food intake'})) {
  const slot = document.createElement('div');
  const label = document.createElement('dt');
  label.textContent = text;
  const definition = document.createElement('dd');
  definition.id = 'stat-' + name;
  definition.textContent = '—';
  slot.append(label,definition);
  $('stats').append(slot);
}
try {
  initScene();
} catch (error) {
  $('notice').textContent = 'The 3D view requires WebGL 2. ' + error.message;
}
$('reset-camera').onclick = resetCamera;
$('install').onclick = () => { $('install').disabled = true; send('setup'); };
$('run').onclick = () => send('run');
$('step').onclick = () => send('step');
$('save').onclick = () => send('save');
$('load').onclick = async () => { if (await send('load')) settingsSet = false; };
$('player').onclick = async () => {
  await send('player',{x:-1.7,y:-2.7});
  viewport.focus();
};
$('spawn').onclick = async () => {
  const n = live.animals.length;
  const x = n ? Math.cos(n * 2.4) * 3.25 : 0;
  const y = n ? Math.sin(n * 2.4) * 3.25 : 0;
  const result = await send('spawn',{kind:$('body').value,x,y});
  if (result?.slot != null) selected = result.slot;
};
$('subject').onchange = () => select(Number($('subject').value));
for (const action of ['touch','loom','taste','remove']) $(action).onclick = () => send(action,{slot:selected});
for (const id of ['speed','temperature','gain','day_cycle','plasticity']) $(id).onchange = settings;
for (const id of ['temperature','gain']) $(id).oninput = updateLabels;
document.querySelectorAll('[data-tool]').forEach(button => button.onclick = () => setMode(button.dataset.tool));
window.addEventListener('keydown', event => {
  if (document.activeElement !== viewport) return;
  const key = event.key.toLowerCase();
  if ('wasdqe'.includes(key) && key.length === 1) {
    keys.add(key);
    event.preventDefault();
  }
});
window.addEventListener('keyup', event => keys.delete(event.key.toLowerCase()));
window.addEventListener('blur', () => keys.clear());
viewport.addEventListener('blur', () => keys.clear());
setInterval(() => {
  if (!live?.player || !keys.size) return;
  const vector = movement();
  send('walk',{x:vector.x,y:vector.y},true);
},85);
async function poll() {
  try {
    const response = await fetch('/api/state',{cache:'no-store'});
    if (!response.ok) throw new Error('Status unavailable');
    update(await response.json());
  } catch {
    $('connection').textContent = 'Disconnected';
    $('connection').classList.remove('online');
  } finally {
    setTimeout(poll,live?.ready ? 100 : 400);
  }
}
poll();
