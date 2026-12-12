import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

/* ================= 공통 ================= */
const W = 1920, H = 1080;
const clamp01 = k => Math.max(0, Math.min(1, k));
const lerp = (a, b, k) => a + (b - a) * k;
const E = {
  expo: k => k >= 1 ? 1 : 1 - Math.pow(2, -10 * k),
  p3: k => 1 - Math.pow(1 - k, 3),
  io: k => -(Math.cos(Math.PI * k) - 1) / 2,
  back: (k, s = 1.7) => { const c3 = s + 1; return 1 + c3 * Math.pow(k - 1, 3) + s * Math.pow(k - 1, 2); },
};
const rng = s => () => { s |= 0; s = s + 0x6d2b79f5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
const BAR = 2, OFF = 0.112, tb = n => OFF + BAR * n;
// 장면 시작 시각(마디 단위) — 한 마디 = 2초
const T = { s1: tb(7), s2: tb(11), s3: tb(14), s4: tb(18), s5: tb(22), s6: tb(24), s7: tb(28), s8: tb(32), s9: tb(35), s10: tb(39), s11: tb(43), s12: tb(46), s13: tb(50), s14: tb(53), outro: tb(56), end: tb(60) };
const SLOW = 1.2; // 장면 안 등장 연출 속도

const AUD = await (await fetch('audio.json')).json();
const fr = t => Math.max(0, Math.min(AUD.n - 1, Math.round(t * AUD.fps)));
const band = (t, i) => AUD.bands[fr(t)][Math.max(0, Math.min(AUD.nb - 1, i))];
const rms = t => AUD.rms[fr(t)];
// 박자 펄스: 120bpm 그리드 + 실제 킥 세기
function beat(t) {
  const bt = (t - OFF) / 0.5; const k = bt - Math.floor(bt);
  const idx = Math.floor(bt);
  const kick = AUD.kick[fr(OFF + idx * 0.5)] + AUD.kick[fr(OFF + idx * 0.5 + 1 / 30)];
  const strong = (idx % 4 === 0) ? 1 : .6;
  return Math.exp(-k * 0.5 * 9) * Math.min(1, .35 + kick * .6) * strong * (t > OFF ? 1 : 0);
}
// 음악 구간별 에너지(인트로 조용 → 40초 드롭 최고조)
function energy(t) {
  if (t < tb(4)) return lerp(.25, .5, clamp01(t / 8));
  if (t < tb(16)) return .62; if (t < tb(24)) return .78;
  if (t < tb(32)) return 1.0; if (t < tb(40)) return .82; if (t < tb(48)) return 1.0;
  if (t < tb(52)) return .82; if (t < tb(60)) return 1.0;
  return lerp(1, .3, clamp01((t - tb(60)) / 3.8));
}

/* ================= 렌더러 ================= */
const canvas = document.getElementById('gl');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1); renderer.setSize(W, H, false);
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05;
renderer.outputColorSpace = THREE.SRGBColorSpace;
const scene = new THREE.Scene();
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = .55;
const camera = new THREE.PerspectiveCamera(36, W / H, .3, 2000);
scene.add(camera);
scene.fog = new THREE.Fog(0x03140e, 60, 220);

// 하늘 돔
const sky = new THREE.Mesh(new THREE.SphereGeometry(900, 32, 16), new THREE.ShaderMaterial({
  side: THREE.BackSide, depthWrite: false, fog: false,
  uniforms: { top: { value: new THREE.Color(0x010805) }, mid: { value: new THREE.Color(0x072419) }, bot: { value: new THREE.Color(0x020d08) }, glow: { value: 0 } },
  vertexShader: 'varying vec3 vP; void main(){ vP = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.); }',
  fragmentShader: 'uniform vec3 top,mid,bot; uniform float glow; varying vec3 vP; void main(){ float h = normalize(vP).y; vec3 c = h > 0. ? mix(mid, top, pow(clamp(h*2.2,0.,1.), .6)) : mix(mid, bot, clamp(-h*6.,0.,1.)); c += vec3(.05,.22,.14)*glow*exp(-abs(h)*14.); gl_FragColor = vec4(c,1.); }'
}));
scene.add(sky);

// 조명
const hemi = new THREE.HemisphereLight(0xd8fff0, 0x0b2a1d, .75); scene.add(hemi);
const key = new THREE.DirectionalLight(0xfff4e0, 2.4); key.position.set(60, 120, 80); scene.add(key);
const rimL = new THREE.PointLight(0x5ef2a8, 0, 0, 1.6); rimL.position.set(-30, 20, 30); scene.add(rimL);
// 카메라에 붙은 조명(전경 3D 오브젝트용)
const camKey = new THREE.DirectionalLight(0xffffff, 1.8); camKey.position.set(-6, 10, 4); camera.add(camKey);
camKey.target.position.set(4, 0, -22); camera.add(camKey.target);
const camRim = new THREE.PointLight(0x7dffc6, 60, 0, 1.5); camRim.position.set(14, -4, -14); camera.add(camRim);

const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
const bloom = new UnrealBloomPass(new THREE.Vector2(W / 2, H / 2), .45, .5, .86);
composer.addPass(bloom);
composer.addPass(new OutputPass());

/* ================= 재질 ================= */
const MINT = 0x2fd79b, MINT_L = 0x5ef2b4, GOLD = 0xffbe4d;
const phys = (color, o = {}) => new THREE.MeshPhysicalMaterial(Object.assign({ color, roughness: .32, metalness: .05, clearcoat: .7, clearcoatRoughness: .25 }, o));
const mMint = phys(MINT, { emissive: 0x0d6e4b, emissiveIntensity: .35 });
const mMintL = phys(MINT_L, { emissive: 0x1b8a5f, emissiveIntensity: .45 });
const mGold = phys(GOLD, { metalness: .35, roughness: .25, emissive: 0xb86b10, emissiveIntensity: .55 });
const mWhite = new THREE.MeshStandardMaterial({ color: 0xe8fff4, emissive: 0x9fffd3, emissiveIntensity: .5, roughness: .4 });
const mDark = new THREE.MeshStandardMaterial({ color: 0x0b2a1f, roughness: .6, metalness: .1 });

/* ================= 신경망 공통 ================= */
const nodeGeo = new THREE.IcosahedronGeometry(1, 2);
// pts: Vector3[], edges: [i,j][] → 노드(빛 구) + 연결선 + 신호 펄스
function neuralNet(pts, edges, o = {}) {
  const g = new THREE.Group();
  const nodes = new THREE.InstancedMesh(nodeGeo, new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: o.nodeOpacity ?? 1, depthWrite: o.depthWrite ?? true }), pts.length);
  const c = new THREE.Color(); for (let i = 0; i < pts.length; i++) nodes.setColorAt(i, c.set(o.color ?? 0x9dffd3));
  const lp = new Float32Array(edges.length * 6), lc = new Float32Array(edges.length * 6);
  const lg = new THREE.BufferGeometry(); lg.setAttribute('position', new THREE.BufferAttribute(lp, 3)); lg.setAttribute('color', new THREE.BufferAttribute(lc, 3));
  const lines = new THREE.LineSegments(lg, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 1, blending: THREE.AdditiveBlending, depthWrite: false }));
  const NP = o.pulses ?? Math.min(edges.length, 160), pp = new Float32Array(NP * 3), pr0 = rng(o.seed ?? 3), PU = [];
  for (let k = 0; k < NP; k++) PU.push({ e: Math.floor(pr0() * edges.length), ph: pr0(), sp: .5 + pr0() });
  const pgeo = new THREE.BufferGeometry(); pgeo.setAttribute('position', new THREE.BufferAttribute(pp, 3));
  const pulses = new THREE.Points(pgeo, new THREE.PointsMaterial({ color: o.pulseColor ?? 0xe6fff4, size: o.pulseSize ?? .22, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false }));
  g.add(lines, nodes, pulses);
  const net = { g, nodes, lines, pulses, pts, edges, pos: pts.map(p => p.clone()), scl: new Float32Array(pts.length), col: pts.map(() => new THREE.Color(o.color ?? 0x9dffd3)), ev: new Float32Array(edges.length), ecol: edges.map(() => new THREE.Color(o.edgeColor ?? 0x5ef2b4)), r: o.r ?? .12 };
  net.commit = (t, pulseAmt = 0, pulseSpeed = .6) => {
    for (let i = 0; i < pts.length; i++) { const s = net.scl[i]; dm.position.copy(net.pos[i]); dm.rotation.set(0, 0, 0); dm.scale.setScalar(s > .001 ? s * net.r : .00001); dm.updateMatrix(); nodes.setMatrixAt(i, dm.matrix); nodes.setColorAt(i, net.col[i]); }
    nodes.instanceMatrix.needsUpdate = true; nodes.instanceColor.needsUpdate = true;
    edges.forEach(([i, j], k) => { const v = net.ev[k], A = net.pos[i], B = net.pos[j], cc = net.ecol[k];
      lp[k * 6] = A.x; lp[k * 6 + 1] = A.y; lp[k * 6 + 2] = A.z; lp[k * 6 + 3] = lerp(A.x, B.x, Math.min(1, v * 1.0001)); lp[k * 6 + 4] = lerp(A.y, B.y, Math.min(1, v)); lp[k * 6 + 5] = lerp(A.z, B.z, Math.min(1, v));
      const br = v > 0 ? Math.min(1, v) : 0; lc[k * 6] = lc[k * 6 + 3] = cc.r * br; lc[k * 6 + 1] = lc[k * 6 + 4] = cc.g * br; lc[k * 6 + 2] = lc[k * 6 + 5] = cc.b * br; });
    lg.attributes.position.needsUpdate = true; lg.attributes.color.needsUpdate = true;
    PU.forEach((q, k) => { const [i, j] = edges[q.e]; const f = ((t * pulseSpeed * q.sp + q.ph) % 1); const ok = net.ev[q.e] >= 1; const A = net.pos[i], B = net.pos[j];
      pp[k * 3] = ok ? lerp(A.x, B.x, f) : 0; pp[k * 3 + 1] = ok ? lerp(A.y, B.y, f) : -999; pp[k * 3 + 2] = ok ? lerp(A.z, B.z, f) : 0; });
    pgeo.attributes.position.needsUpdate = true; pulses.material.opacity = pulseAmt;
  };
  return net;
}
// k개 가까운 이웃 연결
function knnEdges(P, k, maxD = 1e9, dist = (a, b) => a.distanceTo(b)) {
  const E = new Set(), out = [];
  for (let i = 0; i < P.length; i++) { const d = []; for (let j = 0; j < P.length; j++) if (j !== i) { const dd = dist(P[i], P[j]); if (dd < maxD) d.push([dd, j]); } d.sort((x, y) => x[0] - y[0]); d.slice(0, k).forEach(([, j]) => { const key = Math.min(i, j) + ',' + Math.max(i, j); if (!E.has(key)) { E.add(key); out.push([Math.min(i, j), Math.max(i, j)]); } }); }
  return out;
}

/* ================= 데이터 밭 (음악 반응 기둥) ================= */
const COLS = 60, ROWS = 44, SP = 3.3;
const colG = new THREE.BoxGeometry(2.5, 1, 2.5); colG.translate(0, .5, 0);
const colM = new THREE.MeshStandardMaterial({ roughness: .5, metalness: .35, envMapIntensity: .25 });
colM.onBeforeCompile = sh => {
  sh.fragmentShader = sh.fragmentShader.replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n#ifdef USE_COLOR\n totalEmissiveRadiance += vColor.rgb * vColor.rgb * 0.9;\n#endif');
};
const cells = [];
for (let r = 0; r < ROWS; r++) for (let c = 0; c < COLS; c++) {
  const x = (c - (COLS - 1) / 2) * SP, z = (r - (ROWS - 1) / 2) * SP;
  const d = Math.hypot(x, z); if (d < 10.5) continue;
  cells.push({ x, z, d, a: Math.atan2(z, x) });
}
const cols = new THREE.InstancedMesh(colG, colM, cells.length);
const r2 = rng(5); cells.forEach(c => c.r = r2());
const cA = new THREE.Color(0x062117), cB = new THREE.Color(0x4fe9aa), cC = new THREE.Color(0xd4f56e), cG = new THREE.Color(0xffc867), tmpC = new THREE.Color();
for (let i = 0; i < cells.length; i++) cols.setColorAt(i, cA);
scene.add(cols);
const floor = new THREE.Mesh(new THREE.PlaneGeometry(1200, 1200), new THREE.MeshStandardMaterial({ color: 0x031510, roughness: .9 }));
floor.rotation.x = -Math.PI / 2; floor.position.y = -.02; scene.add(floor);
const grid = new THREE.GridHelper(600, 180, 0x2fd79b, 0x2fd79b); grid.material.transparent = true; grid.material.opacity = .07; grid.position.y = .01; scene.add(grid);
// 비트 파문 링
const rings = [];
for (let i = 0; i < 4; i++) {
  const m = new THREE.Mesh(new THREE.RingGeometry(.97, 1, 128), new THREE.MeshBasicMaterial({ color: 0x7dffc6, transparent: true, opacity: 0, side: THREE.DoubleSide, depthWrite: false, blending: THREE.AdditiveBlending }));
  m.rotation.x = -Math.PI / 2; m.position.y = .08; scene.add(m); rings.push(m);
}
// 떠오르는 씨앗 입자
const PN = 1600, pBase = [], pr = rng(11);
const pPos = new Float32Array(PN * 3);
for (let i = 0; i < PN; i++) pBase.push({ x: (pr() - .5) * 260, y: pr() * 80, z: (pr() - .5) * 200, v: .6 + pr() * 1.6, p: pr() * 6.28 });
const pGeo = new THREE.BufferGeometry(); pGeo.setAttribute('position', new THREE.BufferAttribute(pPos, 3));
const seeds = new THREE.Points(pGeo, new THREE.PointsMaterial({ color: 0x9dffcf, size: .5, transparent: true, opacity: .7, depthWrite: false, blending: THREE.AdditiveBlending }));
scene.add(seeds);

const dm = new THREE.Object3D();
// 정보 장면에서는 기둥을 낮추고 어둡게(글자·그래프 가독성), 나무 장면에서는 밝게
function fieldDim(t) {
  const segs = [[0, .9], [T.s1 - .5, .2], [T.s5 - .5, .5], [T.s6 - .5, .16], [T.outro - .5, .55]]; // 정보 장면: 블럭을 낮고 어둡게 → 글자·신경망이 묻히지 않게
  let v = segs[0][1];
  for (let i = 1; i < segs.length; i++) { const k = clamp01((t - segs[i][0]) / 1.2); v = lerp(v, segs[i][1], E.io(k)); }
  return v;
}
function updateField(t) {
  const en = energy(t), bp = beat(t), dim = fieldDim(t);
  // 최근 강박 4개로 파문
  const bars = [];
  for (let k = 0; k < 4; k++) { const n = Math.floor((t - OFF) / 1.0) - k; const bt = OFF + n * 1.0; if (bt >= 0 && t >= bt) bars.push({ bt, s: Math.min(1.2, .3 + AUD.kick[fr(bt)] + AUD.kick[fr(bt + 1 / 30)]) }); }
  for (let i = 0; i < cells.length; i++) {
    const c = cells[i];
    const w = Math.sin(c.x * .06 + t * .5) * Math.cos(c.z * .08 - t * .33) + .6 * Math.sin((c.x + c.z) * .04 + t * .22);
    const bi = Math.floor(clamp01((c.d - 10) / 95) * 26 + (Math.sin(c.a * 3 + c.r * 6) * .5 + .5) * 5);
    const b = band(t, bi);
    let h = .25 + Math.max(0, w + 1.1) * .7 * (.5 + c.r * .8);
    h += Math.pow(Math.max(0, b - .4), 1.6) * 11 * en * (.45 + c.r * .9);
    let rip = 0;
    for (const q of bars) { const age = t - q.bt; const front = 10 + age * 52; rip += q.s * Math.exp(-Math.pow(c.d - front, 2) / 40) * Math.exp(-age * 1.6); }
    h += rip * 3.2 * en;
    h *= .55 + .45 * dim;
    dm.position.set(c.x, 0, c.z); dm.scale.set(1, h, 1); dm.updateMatrix(); cols.setMatrixAt(i, dm.matrix);
    const k = clamp01(h / 7.5);
    tmpC.copy(cA).lerp(cB, Math.pow(k, 2.6) * .9);
    if (c.r > .975) tmpC.lerp(cC, .7 * k + .2);
    if (rip > .4) tmpC.lerp(cB, clamp01(rip - .4) * .6);
    tmpC.multiplyScalar(.35 + .65 * dim);
    cols.setColorAt(i, tmpC);
  }
  cols.instanceMatrix.needsUpdate = true; cols.instanceColor.needsUpdate = true;
  bars.forEach((q, j) => { const age = t - q.bt, r = rings[j]; const R = 10 + age * 52; r.scale.set(R, R, 1); r.material.opacity = q.s * .55 * Math.exp(-age * 1.8) * en; });
  for (let j = bars.length; j < rings.length; j++) rings[j].material.opacity = 0;
  for (let i = 0; i < PN; i++) { const p = pBase[i]; pPos[i * 3] = p.x + Math.sin(t * .3 + p.p) * 2; pPos[i * 3 + 1] = (p.y + p.v * t * 1.3) % 80; pPos[i * 3 + 2] = p.z + Math.cos(t * .25 + p.p) * 2; }
  pGeo.attributes.position.needsUpdate = true;
  seeds.material.size = .45 + bp * .35 * en;
  sky.material.uniforms.glow.value = .5 + bp * en * .8;
  // 정보 장면에선 배경 조명도 낮춰 블럭 윗면이 하얗게 뜨지 않게
  const lf = clamp01(dim / .9);
  key.intensity = 2.4 * (.25 + .75 * lf); hemi.intensity = .75 * (.35 + .65 * lf); camKey.intensity = 1.8 * (.4 + .6 * lf);
  scene.environmentIntensity = .55 * (.25 + .75 * lf);
}

/* ================= 나무: 촘촘한 복셀 나무 (기술이전 183건) + 금빛 열매 13개 ================= */
const tree = new THREE.Group(); scene.add(tree);
const U = .5; // 작은 큐브로 촘촘하게
const vox = []; const taken = new Set(); const key3 = (x, y, z) => x + ',' + y + ',' + z;
const addV = (x, y, z, kind, extra = {}) => { const k = key3(x, y, z); if (taken.has(k)) return null; taken.add(k); const v = Object.assign({ x, y, z, kind }, extra); vox.push(v); return v; };
const rT = rng(41);
// 값 노이즈(경계를 울퉁불퉁하게)
const hash3 = (x, y, z) => { const s = Math.sin(x * 127.1 + y * 311.7 + z * 74.7) * 43758.5453; return s - Math.floor(s); };
function vnoise(x, y, z) {
  const xi = Math.floor(x), yi = Math.floor(y), zi = Math.floor(z), xf = x - xi, yf = y - yi, zf = z - zi;
  const sm = k => k * k * (3 - 2 * k); const u = sm(xf), v = sm(yf), w = sm(zf);
  const L = (a, b, k) => a + (b - a) * k; const h = (a, b, c) => hash3(xi + a, yi + b, zi + c);
  return L(L(L(h(0, 0, 0), h(1, 0, 0), u), L(h(0, 1, 0), h(1, 1, 0), u), v), L(L(h(0, 0, 1), h(1, 0, 1), u), L(h(0, 1, 1), h(1, 1, 1), u), v), w);
}
// 줄기: 아래가 굵고 위로 갈수록 가늘게, 살짝 휘어짐
const TRUNK_H = 8;
const bend = y => [Math.sin(y * .35) * .35, Math.sin(y * .28 + 1) * .25];
for (let iy = 0; iy * U < TRUNK_H; iy++) {
  const y = iy * U, R = lerp(1.25, .62, Math.pow(y / TRUNK_H, .7)) + (y < .8 ? (.8 - y) * .9 : 0);
  const [bx, bz] = bend(y);
  for (let ix = -6; ix <= 6; ix++) for (let iz = -6; iz <= 6; iz++) { const x = ix * U, z = iz * U; if (Math.hypot(x - bx, z - bz) <= R) addV(ix, iy, iz, 'trunk', { o: y }); }
}
// 뿌리
for (let k = 0; k < 6; k++) { const a = k / 6 * 6.283 + .3, L = 2.2 + rT() * 1.2; for (let s = 0; s <= 1; s += .06) { const r = 1 + s * L, y = .35 * (1 - s); addV(Math.round(Math.cos(a) * r / U), Math.round(y / U), Math.round(Math.sin(a) * r / U), 'trunk', { o: .1 + s * .4 }); } }
// 수관 덩어리(구름처럼 겹친 구)
const BLOBS = [[0, 11.6, 0, 2.7], [-3.3, 10.1, -.9, 2.1], [3.2, 10.4, 1, 2.2], [-.7, 9.9, 3.2, 1.9], [.9, 10, -3.2, 1.9], [-1.9, 13.1, 1.2, 1.8], [2, 13, -1.2, 1.8], [.2, 14.6, .2, 1.45], [-3.9, 12.3, 2, 1.4], [3.8, 12.5, -2, 1.4], [-2.6, 9.4, -3, 1.3], [2.7, 9.5, 3.1, 1.3]];
// 가지: 줄기 위에서 각 덩어리 중심으로
BLOBS.slice(1, 5).forEach(([cx, cy, cz], bi) => {
  const [bx, bz] = bend(TRUNK_H - 1.2); const p0 = [bx, TRUNK_H - 1.4 - bi * .3, bz], p1 = [cx * .8, cy - 1, cz * .8];
  for (let s = 0; s <= 1; s += .03) { const x = lerp(p0[0], p1[0], s), y = lerp(p0[1], p1[1], s) + Math.sin(s * Math.PI) * .5, z = lerp(p0[2], p1[2], s); const r = lerp(.45, .22, s);
    for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) for (let dz = -1; dz <= 1; dz++) if (Math.hypot(dx, dy, dz) * U <= r + .01) addV(Math.round(x / U) + dx, Math.round(y / U) + dy, Math.round(z / U) + dz, 'trunk', { o: TRUNK_H + s * 2 }); }
});
const field3 = (x, y, z) => { let f = 0; for (const [cx, cy, cz, r] of BLOBS) { const d2 = (x - cx) ** 2 + (y - cy) ** 2 + (z - cz) ** 2; f += (r * r) / (d2 + .001); } return f * (.62 + vnoise(x * .75, y * .75, z * .75) * .7); };
const inC = (ix, iy, iz) => field3(ix * U, iy * U, iz * U) >= 1.15;
for (let ix = -16; ix <= 16; ix++) for (let iy = 12; iy <= 34; iy++) for (let iz = -16; iz <= 16; iz++) {
  if (!inC(ix, iy, iz)) continue;
  // 겉에서 2칸 이내만(속은 보이지 않으므로)
  let edge = false; for (const [a, b, c] of [[2, 0, 0], [-2, 0, 0], [0, 2, 0], [0, -2, 0], [0, 0, 2], [0, 0, -2], [1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]]) if (!inC(ix + a, iy + b, iz + c)) { edge = true; break; }
  if (!edge) continue;
  const surf = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]].filter(([a, b, c]) => !inC(ix + a, iy + b, iz + c)).length;
  addV(ix, iy, iz, 'leaf', { surf });
}
// 열매 13개: 수관 바깥면 중간 높이에서 고르게
const leavesAll = vox.filter(v => v.kind === 'leaf');
const outerC = leavesAll.filter(v => v.surf > 0 && v.y * U > 8.6 && v.y * U < 13.2);
const goldSel = [outerC[Math.floor(outerC.length / 2)]];
while (goldSel.length < 13) { let best = null, bd = -1; for (const c of outerC) { const d = Math.min(...goldSel.map(g => (g.x - c.x) ** 2 + (g.y - c.y) ** 2 * 1.4 + (g.z - c.z) ** 2)); if (d > bd) { bd = d; best = c; } } goldSel.push(best); }
const goldV = goldSel.map(c => { const n = new THREE.Vector3(c.x * U, c.y * U - 11, c.z * U).normalize(); return { x: c.x * U + n.x * .45, y: c.y * U + n.y * .3, z: c.z * U + n.z * .45, kind: 'gold' }; });
// 시공 순서
const trunkV = vox.filter(v => v.kind === 'trunk').sort((a, b) => a.o - b.o);
const leafV = leavesAll.sort((a, b) => { const ka = a.y * U + (Math.atan2(a.z, a.x) + 3.2) * .35 + hash3(a.x, a.y, a.z) * 1.2, kb = b.y * U + (Math.atan2(b.z, b.x) + 3.2) * .35 + hash3(b.x, b.y, b.z) * 1.2; return ka - kb; });
trunkV.forEach((v, i) => { v.t0 = 1.45 + (i / trunkV.length) * 2.25; v.d = .45; v.from = 'drop'; });
leafV.forEach((v, i) => { v.t0 = 3.55 + (i / leafV.length) * 3.55; v.d = .8; v.from = 'fly'; });
goldV.forEach((v, i) => { v.t0 = 7.2 + i * .065; v.d = .6; v.from = 'pop'; });
[...trunkV, ...leafV, ...goldV].forEach(v => { v.dx = rT() - .5; v.dz = rT() - .5; v.ry = rT() * 6; v.ph = rT() * 6.28; v.j = rT(); });
// 메쉬
const cubeG = new THREE.BoxGeometry(U * .93, U * .93, U * .93);
const mTrunk = new THREE.MeshStandardMaterial({ roughness: .6, metalness: .1 });
const mLeaf = new THREE.MeshStandardMaterial({ roughness: .55, metalness: .05, envMapIntensity: .45 });
mLeaf.onBeforeCompile = sh => { sh.fragmentShader = sh.fragmentShader.replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n#ifdef USE_COLOR\n totalEmissiveRadiance += vColor.rgb * 0.035;\n#endif'); };
const trunkIM = new THREE.InstancedMesh(cubeG, mTrunk, trunkV.length);
const leafIM = new THREE.InstancedMesh(cubeG, mLeaf, leafV.length);
const goldIM = new THREE.InstancedMesh(new RoundedBoxGeometry(1, 1, 1, 3, .16), mGold, 13);
const col = new THREE.Color();
const TC = [0x0f4a39, 0x165a45, 0x1d6b52, 0x124f3d];
trunkV.forEach((v, i) => trunkIM.setColorAt(i, col.set(TC[Math.floor(v.j * 4)]).multiplyScalar(.85 + .3 * clamp01(v.y * U / 8))));
const LC = [new THREE.Color(0x0b4a33), new THREE.Color(0x13744f), new THREE.Color(0x1f9e6c), new THREE.Color(0x36c98d), new THREE.Color(0x9fe87a)];
leafV.forEach((v, i) => {
  const h = clamp01((v.y * U - 8) / 7.5), n = vnoise(v.x * .35, v.y * .35, v.z * .35);
  let k = h * .55 + n * .45 + (v.surf ? .12 : -.25); k = clamp01(k);
  const idx = Math.min(3, Math.floor(k * 4)); col.copy(LC[idx]).lerp(LC[Math.min(4, idx + 1)], k * 4 - idx);
  if (v.j > .965) col.lerp(LC[4], .7);
  if (!v.surf) col.multiplyScalar(.55);
  // 덩어리 아래쪽은 그늘
  let bb = BLOBS[0], bd = 1e9; for (const B of BLOBS) { const d = Math.hypot(v.x * U - B[0], v.y * U - B[1], v.z * U - B[2]) - B[3]; if (d < bd) { bd = d; bb = B; } }
  col.multiplyScalar(.5 + .5 * clamp01(((v.y * U - bb[1]) / bb[3]) * .6 + .6));
  leafIM.setColorAt(i, col);
});
tree.add(trunkIM, leafIM, goldIM);
// 기반: 흙 원판 블록
const soilV = []; for (let x = -7; x <= 8; x++) for (let z = -7; z <= 8; z++) { const d = Math.hypot(x - .5, z - .5); if (d <= 7.6) soilV.push({ x: x - .5, z: z - .5, d }); }
const soil = new THREE.InstancedMesh(new RoundedBoxGeometry(.96, .6, .96, 1, .08), new THREE.MeshStandardMaterial({ color: 0x0f3a2b, roughness: .7, metalness: .15, emissive: 0x05301f, emissiveIntensity: .4 }), soilV.length);
tree.add(soil);
const soilEdge = new THREE.Mesh(new THREE.TorusGeometry(8.1, .07, 8, 160), new THREE.MeshBasicMaterial({ color: 0x5ef2b4, transparent: true, opacity: 0 }));
soilEdge.rotation.x = Math.PI / 2; soilEdge.position.set(0, .32, 0); tree.add(soilEdge);
const fruitLight = new THREE.PointLight(0xffc867, 0, 30, 1.4); fruitLight.position.set(0, 11, 0); tree.add(fruitLight);
const BASE = .3;

let builtFrac = 0, goldCount = 0;
function updateTree(t) {
  const bp = beat(t), en = energy(t);
  soilV.forEach((s, i) => {
    const k = clamp01((t - (.3 + s.d * .12)) / .6), e = E.back(k, 1.4);
    dm.position.set(s.x, -.6 + e * .6 + (1 - k) * -1.5, s.z); dm.rotation.set(0, 0, 0); dm.scale.setScalar(k > 0 ? Math.max(.001, e) : .001); dm.updateMatrix(); soil.setMatrixAt(i, dm.matrix);
  });
  soil.instanceMatrix.needsUpdate = true;
  soilEdge.material.opacity = clamp01((t - 1.2) / .6) * (.35 + bp * .5);
  let built = 0;
  const done = t > 8.2;
  // 줄기
  trunkV.forEach((v, i) => {
    const kk = clamp01((t - v.t0) / v.d); if (kk >= .85) built++;
    const y = BASE + v.y * U + U / 2; const e = E.back(kk, 1.2);
    dm.position.set(v.x * U, y + (1 - e) * 5, v.z * U); dm.rotation.set(0, 0, 0); dm.scale.setScalar(kk > 0 ? Math.max(.0001, lerp(.3, 1, E.p3(kk))) : .0001); dm.updateMatrix(); trunkIM.setMatrixAt(i, dm.matrix);
  });
  // 잎
  leafV.forEach((v, i) => {
    const kk = clamp01((t - v.t0) / v.d); if (kk >= .85) built++;
    const e = E.expo(kk); const x = v.x * U, y = BASE + v.y * U + U / 2, z = v.z * U;
    let px = x + v.dx * 12 * (1 - e), py = y + (1 - e) * 8, pz = z + v.dz * 12 * (1 - e), s = kk > 0 ? lerp(.15, 1, e) : .0001;
    if (done && v.surf) { const b = band(t, 3 + Math.floor(clamp01((v.y * U - 8) / 7) * 22)); s *= 1 + Math.max(0, b - .55) * .5 * en; py += Math.sin(t * 1.5 + v.ph) * .04; }
    dm.position.set(px, py, pz); dm.rotation.set(0, (1 - e) * v.ry, 0); dm.scale.setScalar(Math.max(.0001, s)); dm.updateMatrix(); leafIM.setMatrixAt(i, dm.matrix);
  });
  // 열매
  goldCount = 0;
  goldV.forEach((v, i) => {
    const kk = clamp01((t - v.t0) / v.d); if (kk >= .85) goldCount++;
    let s = kk > 0 ? E.back(kk, 2.6) : .0001, ry = (1 - E.p3(kk)) * 3;
    if (done) { s *= 1 + bp * .22; ry = t * .6 + v.ph; }
    dm.position.set(v.x, BASE + v.y + U / 2, v.z); dm.rotation.set(ry * .3, ry, 0); dm.scale.setScalar(Math.max(.0001, s)); dm.updateMatrix(); goldIM.setMatrixAt(i, dm.matrix);
  });
  trunkIM.instanceMatrix.needsUpdate = leafIM.instanceMatrix.needsUpdate = goldIM.instanceMatrix.needsUpdate = true;
  builtFrac = built / (trunkV.length + leafV.length);
  mGold.emissiveIntensity = .5 + bp * .9;
  fruitLight.intensity = clamp01((t - 7.2) / .8) * (30 + bp * 80);
}

/* ================= 카메라 리그 ================= */
const TREE_C = new THREE.Vector3(0, 8, 0);
function rigTree(t, a, r, y, ty, side) {
  const pos = new THREE.Vector3(Math.cos(a) * r, y, Math.sin(a) * r);
  const tgt = TREE_C.clone(); tgt.y = ty;
  // 나무를 화면 오른쪽에 두려면 시선을 왼쪽으로 민다
  const fwd = tgt.clone().sub(pos).normalize(); const right = new THREE.Vector3().crossVectors(fwd, new THREE.Vector3(0, 1, 0)).normalize();
  tgt.addScaledVector(right, -side);
  return { pos, tgt };
}
function rigField(t, t0, dir) {
  // 나무를 등지고 데이터 밭 위를 천천히 전진
  const u = t - t0;
  const a = dir + Math.sin(u * .05) * .25;
  const base = new THREE.Vector3(Math.cos(a), 0, Math.sin(a));
  const pos = base.clone().multiplyScalar(4 + u * .9); pos.y = 25 + Math.sin(u * .2) * 1.2;
  const tgt = base.clone().multiplyScalar(70 + u * .9); tgt.y = 0;
  const side = new THREE.Vector3(-base.z, 0, base.x);
  pos.addScaledVector(side, Math.sin(u * .12) * 4);
  return { pos, tgt };
}
const RIGS = [
  { t0: 0, f: t => rigTree(t, -2.25 + t * .085, lerp(27, 45, E.io(clamp01(t / 13))), lerp(3, 13, E.io(clamp01(t / 13))), lerp(6, 9, clamp01(t / 12)), lerp(5, 9, E.io(clamp01((t - 7) / 3)))) },
  { t0: T.s1, f: t => rigField(t, T.s1, .35) },
  { t0: T.s5, f: t => rigTree(t, 1.1 + (t - T.s5) * .09, 46, 11, 9.5, 9) },
  { t0: T.s6, f: t => rigField(t, T.s6, 2.6) },
  { t0: T.outro, f: t => rigTree(t, 4.2 + (t - T.outro) * .08, lerp(52, 46, E.io(clamp01((t - T.outro) / 6))), 12, 9, 9.5) },
];
const BL = 1.5;
function updateCamera(t) {
  let i = 0; while (i + 1 < RIGS.length && t >= RIGS[i + 1].t0 - .55) i++;
  let { pos, tgt } = RIGS[i].f(t);
  if (i > 0) {
    const k = clamp01((t - (RIGS[i].t0 - .55)) / BL);
    if (k < 1) { const p = RIGS[i - 1].f(t); const e = E.io(k); pos = p.pos.clone().lerp(pos, e); tgt = p.tgt.clone().lerp(tgt, e); pos.y += Math.sin(Math.PI * k) * 8; }
  }
  // 강박에 미세한 카메라 펀치
  const bp = beat(t) * energy(t);
  camera.position.copy(pos); camera.lookAt(tgt);
  camera.fov = 36 - bp * .6; camera.updateProjectionMatrix();
}

/* ================= 전경 3D 오브젝트(카메라 공간) ================= */
const PXU = 540 / (22 * Math.tan(THREE.MathUtils.degToRad(18)));
const sx = px => (px - 960) / PXU, sy = py => (540 - py) / PXU;
const heroes = [];
function hero(id, t0, t1, build) {
  const g = new THREE.Group(); g.position.z = -22; camera.add(g); g.visible = false;
  const h = { id, t0, t1, g, upd: null, anchors: {} };
  build(h); heroes.push(h); return h;
}
const anchors = {}; // DOM 라벨용 3D 기준점
function anchor(h, name, obj) { anchors[name] = obj; }
const sphere = (r, m) => new THREE.Mesh(new THREE.SphereGeometry(r, 48, 32), m);

// 건물 아이콘
function building(m) {
  const g = new THREE.Group();
  const b = new THREE.Mesh(new RoundedBoxGeometry(2.4, 3, 1.4, 3, .18), m); b.position.y = 1.5; g.add(b);
  const win = new THREE.BoxGeometry(.36, .36, .2);
  for (let r = 0; r < 4; r++) for (let c = 0; c < 3; c++) { const w = new THREE.Mesh(win, mDark); w.position.set(-.6 + c * .6, .55 + r * .62, .66); g.add(w); }
  const b2 = new THREE.Mesh(new RoundedBoxGeometry(1.1, 1.4, 1.2, 3, .14), m); b2.position.set(-1.55, .7, 0); g.add(b2);
  return g;
}
function hexPrism(r, depth, m) {
  const s = new THREE.Shape(); for (let i = 0; i < 6; i++) { const a = Math.PI / 6 + i * Math.PI / 3; const p = [Math.cos(a) * r, Math.sin(a) * r]; i ? s.lineTo(...p) : s.moveTo(...p); } s.closePath();
  const g = new THREE.ExtrudeGeometry(s, { depth, bevelEnabled: true, bevelSize: r * .12, bevelThickness: r * .12, bevelSegments: 6, curveSegments: 4 }); g.center();
  return new THREE.Mesh(g, m);
}

// S4 3원 네트워크
hero('s4', T.s4, T.s5, h => {
  const y = sy(560), gap = 4.7;
  const ringM = new THREE.MeshStandardMaterial({ color: 0xe8fff4, emissive: 0xbfffe2, emissiveIntensity: .9 }); ringM.visible = false; // 고리는 신경망 노드가 그림
  const l = new THREE.Mesh(new THREE.TorusGeometry(2.6, .075, 12, 160), ringM); l.position.set(-gap, y, 0); h.g.add(l);
  const r = new THREE.Mesh(new THREE.TorusGeometry(2.6, .075, 12, 160), ringM); r.position.set(gap, y, 0); h.g.add(r);
  const mHub = new THREE.MeshStandardMaterial({ color: 0x138a5e, emissive: 0x0a5a3c, emissiveIntensity: .6, roughness: .45, metalness: .1, envMapIntensity: .35 });
  const m = new THREE.Mesh(new THREE.CylinderGeometry(2.6, 2.6, .7, 96), mHub); m.rotation.x = Math.PI / 2; m.position.set(0, y, 0); h.g.add(m);
  // 고리 안쪽 어두운 막(글자 가독성)
  const fillM = new THREE.MeshBasicMaterial({ color: 0x020d09, transparent: true, opacity: .82, depthWrite: false });
  const fl = new THREE.Mesh(new THREE.CircleGeometry(2.55, 96), fillM); l.add(fl);
  const fr2 = new THREE.Mesh(new THREE.CircleGeometry(2.55, 96), fillM); r.add(fr2);
  const sats = [];
  anchor(h, 'c_l', l); anchor(h, 'c_m', m); anchor(h, 'c_r', r);
  h.upd = (lt, t) => {
    const k = E.expo(clamp01((lt - .4) / 1.2));
    l.position.x = -gap * k; r.position.x = gap * k;
    l.rotation.set(Math.sin(t * .6) * .3, Math.sin(t * .5) * .35, 0); r.rotation.set(Math.sin(t * .6 + 1) * .3, -Math.sin(t * .5) * .35, 0);
    m.rotation.set(Math.PI / 2 + Math.sin(t * .5) * .2, 0, Math.sin(t * .4) * .2);
    m.scale.setScalar(1 + beat(t) * .06);
    sats.forEach((s, i) => { const a = t * 1.2 + i * Math.PI; const c = i ? r : l; s.position.set(c.position.x + Math.cos(a) * 2.6, y + Math.sin(a) * 2.6, 0); });
  };
});

/* ================= 하나로 이어지는 신경망(모든 장면의 상징) =================
   같은 뉴런 240개가 장면마다 모양을 바꾸며 이어짐:
   전주기 경로 → 발굴(스캔) → 시제품(격자 구) → 협의체 3고리 → 건수 막대 → 기술료 막대
   → 대형 13 → 협의체 지구본 → 교류회 화환 → 선정 31 → 우수사례 3단계 → 43배 버스트 */
const NN = 240, EMAX = 900;
const net = (() => {
  const g = new THREE.Group(); g.position.z = -22; camera.add(g);
  const nodes = new THREE.InstancedMesh(nodeGeo, new THREE.MeshBasicMaterial({ color: 0xffffff }), NN);
  const lp = new Float32Array(EMAX * 6), lc = new Float32Array(EMAX * 6);
  const lg = new THREE.BufferGeometry(); lg.setAttribute('position', new THREE.BufferAttribute(lp, 3)); lg.setAttribute('color', new THREE.BufferAttribute(lc, 3));
  const lines = new THREE.LineSegments(lg, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
  const NP = 140, pp = new Float32Array(NP * 3); const pg = new THREE.BufferGeometry(); pg.setAttribute('position', new THREE.BufferAttribute(pp, 3));
  const pulses = new THREE.Points(pg, new THREE.PointsMaterial({ color: 0xffffff, size: .2, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
  // 노드 뒤 은은한 빛
  const halo = new THREE.InstancedMesh(new THREE.PlaneGeometry(1, 1), new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, vertexColors: true,
    vertexShader: 'varying vec2 vU; varying vec3 vC; void main(){ vU = uv; vC = instanceColor; gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position,1.); }',
    fragmentShader: 'varying vec2 vU; varying vec3 vC; void main(){ float d = length(vU-.5)*2.; float a = exp(-d*d*4.)*(1.-smoothstep(.8,1.,d)); gl_FragColor = vec4(vC*a*.55, a); }' }), NN);
  g.add(halo, lines, nodes, pulses);
  return { g, nodes, halo, lines, lg, lp, lc, pulses, pg, pp, NP };
})();
const HOME = []; { const hr = rng(101); for (let i = 0; i < NN; i++) HOME.push(new THREE.Vector3(sx(1400) + (hr() - .5) * 14, sy(540) + (hr() - .5) * 9, -4 - hr() * 6)); }
const CMINT = new THREE.Color(0x9dffd3), CGOLD = new THREE.Color(GOLD), CWHITE = new THREE.Color(0xeafff5), CDIM = new THREE.Color(0x3f9a78);
const V = (x, y, z = 0) => new THREE.Vector3(x, y, z);
const frame = (pos, rot) => { const o = new THREE.Object3D(); o.position.copy(pos); o.rotation.set(...rot); net.g.add(o); return o; };
const sphPts = (n, R, seed) => { const r = rng(seed), out = []; for (let i = 0; i < n; i++) { const u = r() * 6.283, v = Math.acos(2 * r() - 1), rr = R * Math.cbrt(.35 + .65 * r()); out.push(V(Math.sin(v) * Math.cos(u) * rr, Math.cos(v) * rr, Math.sin(v) * Math.sin(u) * rr)); } return out; };
const localKnn = (P, k) => knnEdges(P, k);
const F = []; // 장면별 모양: { t0, t1, node(i, lt, t) → {p, s, c}, edges(lt, t) → [[i, j, v, color]] }
const NUL = { s: 0 };

// --- S1 전주기 경로: 연구(왼쪽 뉴런 덩어리) → 5개 시냅스 → 기업(오른쪽 덩어리)
{
  const y = sy(760), x0 = sx(330), x1 = sx(1600);
  const curve = new THREE.CatmullRomCurve3([V(x0 + 1.8, y), V(lerp(x0, x1, .3), y + .5, .6), V(lerp(x0, x1, .5), y), V(lerp(x0, x1, .7), y + .5, -.6), V(x1 - 2.2, y)]);
  const CH = [0, 1, 2, 3, 4].map(i => curve.getPoint(.1 + i * .2));
  const SRC = sphPts(30, 1.5, 7).map(p => p.add(V(x0, y))), DST = sphPts(30, 1.7, 8).map(p => p.add(V(x1, y)));
  const eS = localKnn(SRC, 2).map(([a, b]) => [5 + a, 5 + b]), eD = localKnn(DST, 2).map(([a, b]) => [35 + a, 35 + b]);
  const chain = [[5, 0], [0, 1], [1, 2], [2, 3], [3, 4], [4, 35]];
  const an = []; for (let i = 0; i < 5; i++) { const o = new THREE.Object3D(); o.position.copy(CH[i]); net.g.add(o); anchors['p_n' + i] = o; }
  const o1 = new THREE.Object3D(); o1.position.set(x0, y, 0); net.g.add(o1); anchors.p_src = o1;
  const o2 = new THREE.Object3D(); o2.position.set(x1, y - 1.5, 0); net.g.add(o2); anchors.p_dst = o2;
  const o3 = new THREE.Object3D(); o3.position.set((x0 + x1) / 2, y, 0); net.g.add(o3); anchors.p_mid = o3;
  const prog = lt => E.io(clamp01((lt - 1.1) / 4.6));
  F.push({ t0: T.s1, t1: T.s2,
    node: (i, lt, t) => {
      if (i < 5) { const hit = clamp01((prog(lt) - (.1 + i * .2) * .98) * 8); return { p: CH[i], s: 1.5 + hit * 1.3 + beat(t) * .3, c: CWHITE.clone().lerp(CGOLD, hit * .6) }; }
      if (i < 35) { const q = SRC[i - 5]; const a = t * .4; return { p: V(x0 + (q.x - x0) * Math.cos(a) - q.z * Math.sin(a), q.y, (q.x - x0) * Math.sin(a) + q.z * Math.cos(a)), s: 1, c: CMINT }; }
      if (i < 65) { const q = DST[i - 35]; const a = -t * .35; const lit = clamp01((prog(lt) - .95) * 20); return { p: V(x1 + (q.x - x1) * Math.cos(a) - q.z * Math.sin(a), q.y, (q.x - x1) * Math.sin(a) + q.z * Math.cos(a)), s: 1 + lit * .4, c: CMINT.clone().lerp(CGOLD, lit) }; }
      return NUL; },
    edges: (lt) => { const p = prog(lt); return [...eS.map(e => [...e, 1]), ...eD.map(e => [...e, 1]), ...chain.map((e, k) => [...e, clamp01((p * 1.08 - k / 6) * 6), 1])]; } });
}
// --- S2 활성화: 뉴런 구름을 훑는 빛(발굴) → 찾아낸 기술은 금빛
{
  const C = V(sx(1440), sy(560)); const P = sphPts(64, 3.6, 12).map(p => p.multiply(V(1.35, .95, .8)).add(C)); const EG = localKnn(P, 3);
  F.push({ t0: T.s2, t1: T.s3,
    node: (i, lt, t) => { if (i >= 64) return NUL; const q = P[i]; const sweep = C.x - 5.5 + ((lt - .6) / 4.2) * 11; const lit = clamp01((sweep - q.x) * .9) * (lt > .6 ? 1 : 0);
      return { p: V(q.x, q.y + Math.sin(t * 1.2 + i) * .1, q.z), s: 1 + lit * .7 + beat(t) * .2 * lit, c: CMINT.clone().lerp(CGOLD, lit * (i % 3 === 0 ? 1 : .35)) }; },
    edges: () => EG.map(e => [...e, 1]) });
}
// --- S3 밀착형 사업화: 흩어진 뉴런이 단단한 격자 구(시제품)로 조립
{
  const C = V(sx(1520), sy(540)); const ico = new THREE.IcosahedronGeometry(3.1, 1); const pa = ico.attributes.position; const SH = [];
  for (let k = 0; k < pa.count; k++) { const v = V(pa.getX(k), pa.getY(k), pa.getZ(k)); if (!SH.some(u => u.distanceTo(v) < .01)) SH.push(v); }
  const IN = sphPts(14, 1.2, 33); const ALL = [...SH, ...IN]; const n = ALL.length; const EG = knnEdges(SH, 4).concat(IN.map((p, k) => { let bj = 0, bd = 1e9; SH.forEach((q, j) => { const d = q.distanceTo(p); if (d < bd) { bd = d; bj = j; } }); return [bj, SH.length + k]; }));
  F.push({ t0: T.s3, t1: T.s4,
    node: (i, lt, t) => { if (i >= n) return NUL; const q = ALL[i].clone().applyEuler(new THREE.Euler(.3 + Math.sin(t * .4) * .2, t * .45, 0)).add(C); return { p: q, s: i < SH.length ? 1.15 : .8, c: i < SH.length ? CMINT : CGOLD }; },
    edges: (lt) => EG.map((e, k) => [...e, clamp01((lt - .9 - (k / EG.length) * 1.2) / .4)]) });
}
// --- S4 협의체: 세 고리(공급·중개·수요)가 다리로 이어짐
{
  const y = sy(560), gap = 4.7, R = 2.75, per = 24; const CEN = [-gap, 0, gap];
  const EG = []; for (let r = 0; r < 3; r++) for (let k = 0; k < per; k++) EG.push([r * per + k, r * per + (k + 1) % per]);
  EG.push([0 * per + 0, 1 * per + 12], [0 * per + 2, 1 * per + 10], [1 * per + 0, 2 * per + 12], [1 * per + 22, 2 * per + 14]);
  F.push({ t0: T.s4, t1: T.s5,
    node: (i, lt, t) => { if (i >= 3 * per) return NUL; const r = Math.floor(i / per), k = i % per; const sp = E.expo(clamp01((lt - .4) / 1.2)); const a = k / per * 6.283 + t * (r === 1 ? -.25 : .25);
      return { p: V(CEN[r] * sp + Math.cos(a) * R, y + Math.sin(a) * R, Math.sin(a * 2 + t) * .2), s: 1 + (k % 6 === 0 ? .6 : 0) + beat(t) * .2, c: r === 1 ? CMINT : CWHITE }; },
    edges: (lt) => EG.map((e, k) => [...e, k >= EG.length - 4 ? clamp01((lt - 1.6) / .6) : 1]) });
}
// --- S5 표지: 신경망이 흩어져 사라짐
F.push({ t0: T.s5, t1: T.s6, node: () => NUL, edges: () => [] });
// --- S6·S7 막대: 해마다 쌓인 뉴런 기둥 + 꼭대기를 잇는 추세선
const DATA1 = [56, 73, 83, 85, 95, 163, 183], DATA2 = [10.2, 10.5, 11.4, 15.7, 21.4, 25.8, 97.1];
const YRS = ["'20", "'21", "'22", "'23", "'24", "'25", "'26"];
const CU = .62, MAXC = 14;
const chart = { vals: [0, 0, 0, 0, 0, 0, 0] };
{
  const fr1 = frame(V(sx(1150), sy(900), -2), [.12, -.42, 0]);
  for (let i = 0; i < 7; i++) { const o = new THREE.Object3D(); fr1.add(o); anchors['bar' + i] = o; const b = new THREE.Object3D(); b.position.set(i * 1.4, -.4, 1.2); fr1.add(b); anchors['yr' + i] = b; }
  const cnt = (t, i) => { const a = clamp01((t - (T.s6 + .55 + i * .3)) / 1.1), b = clamp01((t - (T.s7 + .3 + i * .22)) / 1.2);
    const n1 = DATA1[i] / 183 * MAXC, n2 = DATA2[i] / 97.1 * MAXC; chart.vals[i] = t < T.s7 ? DATA1[i] * E.expo(a) : lerp(DATA1[i], DATA2[i], E.io(b)); return Math.max(0, lerp(n1 * E.expo(a), n2, E.io(b))); };
  const topIdx = (t, i) => i * 15 + Math.max(0, Math.min(14, Math.ceil(cnt(t, i)) - 1));
  F.push({ t0: T.s6, t1: T.s8,
    node: (i, lt, t) => { if (i >= 105) return NUL; const col = Math.floor(i / 15), j = i % 15; const n = cnt(t, col); const f = clamp01(n - j);
      fr1.rotation.y = -.42 + Math.sin(t * .25) * .06; fr1.updateMatrix();
      anchors['bar' + col].position.set(col * 1.4, Math.max(0, n) * CU + .55, 0);
      if (f <= 0) return { p: V(col * 1.4, 0, 0).applyMatrix4(fr1.matrix), s: 0, c: CMINT };
      const p = V(col * 1.4, j * CU + .2 + (1 - E.p3(f)) * 1.5, 0).applyMatrix4(fr1.matrix); const money = t >= T.s7;
      return { p, s: (col === 6 ? 1.7 : 1.3) * E.back(f, 1.6) * (col === 6 ? 1 + beat(t) * .12 : 1), c: col === 6 ? CGOLD : (money ? CMINT.clone().lerp(CGOLD, .35) : CMINT) }; },
    edges: (lt, t) => { const out = []; for (let i = 0; i < 7; i++) { const n = Math.ceil(cnt(t, i)); for (let j = 0; j < Math.min(14, n - 1); j++) out.push([i * 15 + j, i * 15 + j + 1, 1]); }
      for (let i = 0; i < 6; i++) if (cnt(t, i) > .5 && cnt(t, i + 1) > .5) out.push([topIdx(t, i), topIdx(t, i + 1), 1, 1]); return out; } });
}
// --- S8 대형 기술이전: '25 8개(정육면체) → '26 13개(금빛 피라미드)
{
  const fr2 = frame(V(sx(1350), sy(830), -1), [.32, -.6, 0]); fr2.updateMatrix();
  const A = [], B = []; for (let y = 0; y < 2; y++) for (let x = 0; x < 2; x++) for (let z = 0; z < 2; z++) A.push(V(x * 1.3 - 4.6, y * 1.3 + .6, z * 1.3));
  for (let x = 0; x < 3; x++) for (let z = 0; z < 3; z++) B.push(V(x * 1.3 + 1.2, .6, z * 1.3 - 1.2)); for (let x = 0; x < 2; x++) for (let z = 0; z < 2; z++) B.push(V(x * 1.3 + 1.85, 1.9, z * 1.3 - .55));
  const EA = knnEdges(A, 3), EB = knnEdges(B, 4).map(([a, b]) => [8 + a, 8 + b]);
  const a1 = new THREE.Object3D(); a1.position.set(-4, -.6, 1.6); fr2.add(a1); anchors.b_25 = a1;
  const b1 = new THREE.Object3D(); b1.position.set(2.4, -.6, 2.2); fr2.add(b1); anchors.b_26 = b1;
  F.push({ t0: T.s8, t1: T.s9,
    node: (i, lt, t) => { fr2.rotation.y = -.6 + Math.sin(t * .4) * .12; fr2.updateMatrix(); if (i >= 21) return NUL;
      const gold = i >= 8; const k = clamp01((lt - (gold ? .7 + (i - 8) * .09 : .3 + i * .06)) / .5); const q = (gold ? B[i - 8] : A[i]).clone(); q.y += (1 - E.back(k, 1.3)) * 4;
      return { p: q.applyMatrix4(fr2.matrix), s: k > 0 ? (gold ? 2.6 + beat(t) * .4 : 2.0) * E.p3(k) : 0, c: gold ? CGOLD : CMINT }; },
    edges: (lt) => [...EA.map(e => [...e, clamp01((lt - .9) / .5)]), ...EB.map(e => [...e, clamp01((lt - 1.9) / .5), 1]), [7, 8, clamp01((lt - 2.2) / .5), 1]] });
}
// --- S9 우수사례 카드: 신경망은 쉼
F.push({ t0: T.s9, t1: T.s10, node: () => NUL, edges: () => [] });
// --- S10 협의체 지구본: 78곳이 이어지고 새 기관 22곳(금빛) 합류
{
  const C = V(sx(1480), sy(600)); const N = 100, P = []; for (let i = 0; i < N; i++) { const y = 1 - 2 * (i + .5) / N, r = Math.sqrt(1 - y * y), a = i * 2.39996; P.push(V(Math.cos(a) * r, y, Math.sin(a) * r).multiplyScalar(3.4)); }
  const rr = rng(31); const order = P.map((_, i) => i).sort(() => rr() - .5); const rank = []; order.forEach((pi, k) => rank[pi] = k);
  const EG = knnEdges(P, 3); const onAt = i => rank[i] >= 78 ? 1.6 + (rank[i] - 78) * .06 : .3 + rank[i] * .012;
  F.push({ t0: T.s10, t1: T.s11,
    node: (i, lt, t) => { if (i >= N) return NUL; const q = P[i].clone().applyEuler(new THREE.Euler(.35, t * .22, 0)).add(C); const on = clamp01((lt - onAt(i)) / .35); const nw = rank[i] >= 78;
      return { p: q, s: E.back(on, 2) * (nw ? 1.6 + beat(t) * .4 : 1.05), c: nw ? CGOLD : CWHITE }; },
    edges: (lt) => EG.map(([i, j]) => [i, j, clamp01((lt - Math.max(onAt(i), onAt(j)) - .2) / .4), rank[i] >= 78 || rank[j] >= 78 ? 1 : 0]) });
}
// --- S11 교류회: 가운데 허브와 70개 연결(화환)
{
  const C = V(sx(1430), sy(560));
  F.push({ t0: T.s11, t1: T.s12,
    node: (i, lt, t) => { if (i > 70) return NUL; if (i === 70) return { p: C, s: 3 * clamp01((lt - 2.2) / .5) * (1 + beat(t) * .3), c: CGOLD };
      const a = i / 70 * 6.283 + t * .12, R = 3.2 + (i % 2) * .4; const k = clamp01((lt - 1.6 - (i / 70) * 1.2) / .4);
      return { p: V(C.x + Math.cos(a) * R, C.y + Math.sin(a) * R * .92, Math.sin(a * 3 + t) * .3), s: E.back(k, 2) * 1.2, c: i % 7 === 0 ? CGOLD : CMINT }; },
    edges: (lt) => { const out = []; for (let i = 0; i < 70; i++) { out.push([i, (i + 1) % 70, clamp01((lt - 1.8 - i / 70 * 1.2) / .4)]); if (i % 2 === 0) out.push([i, 70, clamp01((lt - 2.6) / .8), i % 7 === 0 ? 1 : 0]); } return out; } });
}
// --- S12 밀착형 성과: 신청 104개 중 선정 31개가 앞으로 나와 빛남
{
  const C = V(sx(1500), sy(360)); const sel = new Set(); { const r = rng(55); while (sel.size < 31) sel.add(Math.floor(r() * 104)); }
  F.push({ t0: T.s12, t1: T.s13,
    node: (i, lt, t) => { if (i >= 104) return NUL; const cx = i % 13, cy = Math.floor(i / 13); const on = clamp01((lt - .2 - (cx + cy) * .03) / .4); const pick = sel.has(i) ? E.back(clamp01((lt - 1.5 - (i % 31) * .02) / .5), 1.6) : 0;
      return { p: V(C.x + (cx - 6) * .62, C.y - (cy - 3.5) * .62, pick * 1.6), s: on * (.75 + pick * .75 + (sel.has(i) ? beat(t) * .2 * pick : 0)), c: sel.has(i) ? CMINT.clone().lerp(CGOLD, pick) : CDIM }; },
    edges: (lt) => { const out = []; const S = [...sel].sort((a, b) => a - b); for (let k = 0; k < S.length - 1; k++) out.push([S[k], S[k + 1], clamp01((lt - 2.1 - k * .03) / .4), 1]); return out; } });
}
// --- S13 우수사례: 세 단계(기술이전 → 후속지원 → 매출) 뉴런 덩어리를 신호가 건너감
{
  const xs = [sx(1300), sx(1520), sx(1740)], y = sy(300); const CL = [0, 1, 2].map(k => sphPts(9, .7 + k * .15, 70 + k).map(p => p.add(V(xs[k], y))));
  const EG = []; CL.forEach((cl, k) => knnEdges(cl, 2).forEach(([a, b]) => EG.push([k * 9 + a, k * 9 + b, 1, k === 2 ? 1 : 0]))); EG.push([4, 13], [13, 22]);
  F.push({ t0: T.s13, t1: T.s14,
    node: (i, lt, t) => { if (i >= 27) return NUL; const k = Math.floor(i / 9); const on = clamp01((lt - .3 - k * 1.1) / .5); const q = CL[k][i % 9].clone(); const a = t * .6;
      return { p: V(xs[k] + (q.x - xs[k]) * Math.cos(a), q.y, (q.x - xs[k]) * Math.sin(a)), s: E.back(on, 2) * (k === 2 ? 1.5 + beat(t) * .3 : 1.1), c: k === 2 ? CGOLD : CMINT }; },
    edges: (lt) => EG.map((e, k) => k >= EG.length - 2 ? [e[0], e[1], clamp01((lt - .9 - (k - EG.length + 2) * 1.1) / .5), 1] : [e[0], e[1], clamp01((lt - .5 - Math.floor(e[0] / 9) * 1.1) / .5), e[3]]) });
}
// --- S14 경제적 성과: 뉴런 1개가 43개로 터져 나감(투자 대비 43배)
{
  const C = V(sx(1560), sy(560)); const P = sphPts(43, 3.2, 91);
  F.push({ t0: T.s14, t1: T.outro,
    node: (i, lt, t) => { if (i > 43) return NUL; if (i === 43) return { p: C, s: 2.6 * (1 + beat(t) * .25), c: CWHITE };
      const k = E.expo(clamp01((lt - .9 - i * .02) / .9)); const q = P[i].clone().applyEuler(new THREE.Euler(0, t * .3, 0)).multiplyScalar(k).add(C); return { p: q, s: k > .01 ? 1.3 : 0, c: CGOLD }; },
    edges: (lt) => P.map((_, i) => [43, i, clamp01((lt - 1.1 - i * .02) / .5), 1]) });
}
F.push({ t0: T.outro, t1: 999, node: () => NUL, edges: () => [] });

const tmpV = new THREE.Vector3();
function evalF(f, i, t) { const r = f.node(i, t - f.t0, t); return { p: r.p ? r.p.clone() : null, s: r.s || 0, c: r.c || CMINT }; }
function updateNet(t) {
  const ci = F.findIndex(f => t >= f.t0 && t < f.t1);
  const cur = F[ci], prev = ci > 0 ? F[ci - 1] : null;
  const MORPH = 1.1;
  for (let i = 0; i < NN; i++) {
    let p, s, c;
    if (!cur || t < T.s1 - .2) { s = 0; p = HOME[i]; c = CMINT; }
    else {
      const a = evalF(cur, i, t);
      const st = (i % 37) / 37 * .35; const k = prev ? E.io(clamp01((t - cur.t0 - st) / MORPH)) : 1;
      let pp = null, ps = 0, pc = CMINT;
      if (prev && k < 1) { const b = evalF(prev, i, Math.min(t, cur.t0)); pp = b.p; ps = b.s; pc = b.c; }
      const ap = a.p || pp || HOME[i]; const bp = pp || (a.p ? a.p.clone().lerp(HOME[i], .6) : HOME[i]);
      p = bp.clone().lerp(ap, k); s = lerp(ps, a.s, k); c = pc.clone().lerp(a.c, k);
      if (k < 1 && ps > 0 && a.s > 0) { const arc = Math.sin(Math.PI * k); p.z += arc * 2.5; }
    }
    net.nodePos = net.nodePos || []; net.nodePos[i] = p;
    dm.position.copy(p); dm.rotation.set(0, 0, 0); dm.scale.setScalar(s > .001 ? s * .12 : .00001); dm.updateMatrix(); net.nodes.setMatrixAt(i, dm.matrix); net.nodes.setColorAt(i, c);
    dm.scale.setScalar(s > .001 ? s * .75 : .00001); dm.quaternion.identity(); dm.updateMatrix(); net.halo.setMatrixAt(i, dm.matrix); net.halo.setColorAt(i, c);
  }
  net.nodes.instanceMatrix.needsUpdate = net.nodes.instanceColor.needsUpdate = true; net.halo.instanceMatrix.needsUpdate = net.halo.instanceColor.needsUpdate = true;
  // 연결선: 이전 장면 선은 사라지고 새 장면 선이 이어짐
  let ne = 0; const act = [];
  const put = (list, w) => { for (const [i, j, v, gold] of list) { if (ne >= EMAX) break; const vv = clamp01(v) * w; if (vv <= .001) continue; const A = net.nodePos[i], B = net.nodePos[j];
    const L = Math.min(1, clamp01(v)); net.lp.set([A.x, A.y, A.z, lerp(A.x, B.x, L), lerp(A.y, B.y, L), lerp(A.z, B.z, L)], ne * 6);
    const cc = gold ? [1, .72, .3] : [.36, .95, .68]; const br = vv * .9; net.lc.set([cc[0] * br, cc[1] * br, cc[2] * br, cc[0] * br, cc[1] * br, cc[2] * br], ne * 6); if (v >= 1) act.push([A, B]); ne++; } };
  if (cur && t >= T.s1 - .2) {
    const k = clamp01((t - cur.t0 - .5) / .6);
    if (prev && t - cur.t0 < .5) put(prev.edges(cur.t0 - prev.t0, cur.t0), 1 - clamp01((t - cur.t0) / .4));
    put(cur.edges(t - cur.t0, t), k);
  }
  net.lg.setDrawRange(0, ne * 2); net.lg.attributes.position.needsUpdate = net.lg.attributes.color.needsUpdate = true;
  for (let q = 0; q < net.NP; q++) { if (!act.length) { net.pp[q * 3 + 1] = -999; continue; } const [A, B] = act[(q * 7) % act.length]; const f = (t * .55 * (.6 + (q % 5) * .2) + q * .137) % 1; net.pp.set([lerp(A.x, B.x, f), lerp(A.y, B.y, f), lerp(A.z, B.z, f)], q * 3); }
  net.pg.attributes.position.needsUpdate = true; net.pulses.material.opacity = .5 + beat(t) * .5;
}
// S11: 잠재 수요기업 350여 개(빛 입자)가 화환으로 빨려 들어감
hero('s11', T.s11, T.s12, h => {
  const C = V(sx(1430), sy(560)); const N = 350, pos = new Float32Array(N * 3), rr = rng(77), P = [];
  for (let i = 0; i < N; i++) { const u = rr() * 6.283, v = Math.acos(2 * rr() - 1), R = 5 + rr() * 3; P.push({ x: Math.sin(v) * Math.cos(u) * R, y: Math.cos(v) * R, z: Math.sin(v) * Math.sin(u) * R, d: rr(), a: i / N * 6.283 }); }
  const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const pts = new THREE.Points(geo, new THREE.PointsMaterial({ color: 0xbfffe0, size: .16, transparent: true, opacity: .9, depthWrite: false, blending: THREE.AdditiveBlending })); h.g.add(pts);
  h.upd = (lt, t) => {
    for (let i = 0; i < N; i++) { const p = P[i]; const k = E.io(clamp01((lt - .6 - p.d * 1.4) / 1.1)); const a = t * .3 + p.d * 6; const x = p.x * Math.cos(a * .2) - p.z * Math.sin(a * .2), z = p.x * Math.sin(a * .2) + p.z * Math.cos(a * .2); const tx = Math.cos(p.a) * 3.3, ty = Math.sin(p.a) * 3.1;
      pos[i * 3] = C.x + lerp(x, tx, k); pos[i * 3 + 1] = C.y + lerp(p.y, ty, k); pos[i * 3 + 2] = lerp(z, 0, k); }
    geo.attributes.position.needsUpdate = true; pts.material.opacity = .9 * (1 - clamp01((lt - 2.6) / .6));
  };
});

function updateHeroes(t) {
  for (const h of heroes) {
    const on = t >= h.t0 - .05 && t < h.t1 + .05; h.g.visible = on; if (!on) continue;
    const lt = t - h.t0;
    const kin = E.back(clamp01((lt - .1) / .7), 1.5), kout = 1 - E.p3(clamp01((t - (h.t1 - .4)) / .4));
    const s = Math.max(.0001, kin * kout); h.g.scale.setScalar(s);
    h.g.position.y = (1 - kin) * -1.2;
    h.upd && h.upd(lt, t);
  }
}

/* ================= DOM 타임라인 ================= */
const scenes = [...document.querySelectorAll('.sc')].map(el => ({ el, t0: +el.dataset.t0, t1: +el.dataset.t1, items: [...el.querySelectorAll('.a')], counts: [...el.querySelectorAll('[data-count]')] }));
const v3 = new THREE.Vector3();
function fmt(v, dec) { return v.toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec }); }
function applyFx(el, lt, SL) {
  const at = +(el.dataset.at || 0) * SL, fx = el.dataset.fx;
  let o = 1, tr = '', f = '';
  const k = (lt - at) / SL;
  if (fx === 'lines') {
    el.querySelectorAll('.ln>span').forEach((s, i) => { const kk = clamp01((k - i * .11) / .95); s.style.transform = `translateY(${(1 - E.expo(kk)) * 118}%)`; });
    o = k > 0 ? 1 : 0;
  } else if (fx === 'up') { const kk = clamp01(k / .65), e = E.p3(kk); o = e; tr = `translateY(${(1 - e) * 26}px)`; }
  else if (fx === 'plate') { const kk = clamp01(k / .9), e = E.expo(kk); o = clamp01(kk * 2.2); tr = `translateY(${(1 - e) * 46}px) scale(${.955 + .045 * e})`; }
  else if (fx === 'pop') { const kk = clamp01(k / .55); o = clamp01(kk * 2); tr = `scale(${.6 + .4 * E.back(kk, 1.8)})`; }
  else if (fx === 'fade') { o = clamp01(k / .6); }
  else if (fx === 'drawx') { const kk = clamp01(k / .8); tr = `scaleX(${E.io(kk)})`; }
  if (el.dataset.out) { const ko = clamp01((lt - +el.dataset.out) / .45); o *= 1 - ko; tr += ` translateY(${-ko * 18}px)`; f = ko > 0 ? `blur(${ko * 8}px)` : ''; }
  if (el.dataset.anchor) {
    const a = anchors[el.dataset.anchor];
    if (a) { a.getWorldPosition(v3); v3.project(camera); const px = (v3.x * .5 + .5) * W, py = (-v3.y * .5 + .5) * H + +(el.dataset.dy || 0); el.style.left = px + 'px'; el.style.top = py + 'px'; }
    if (el.classList.contains('tag')) tr = 'translate(-50%,-50%) ' + tr; else tr = 'translate(-50%,0) ' + tr;
  }
  el.style.opacity = o; el.style.transform = tr; el.style.filter = f;
}
function updateDOM(t) {
  for (const s of scenes) {
    const on = t >= s.t0 && t < s.t1; s.el.style.display = on ? 'block' : 'none'; if (!on) continue;
    const lt = t - s.t0;
    // 장면 퇴장: 마지막 0.42초 흐려지며 위로
    const ko = clamp01((t - (s.t1 - .5)) / .5);
    s.el.style.opacity = 1 - ko; s.el.style.filter = ko > 0 ? `blur(${ko * 10}px)` : ''; s.el.style.transform = `translateY(${-ko * 20}px)`;
    const SL = +(s.el.dataset.slow || SLOW);
    s.items.forEach(el => applyFx(el, lt, SL));
    s.counts.forEach(el => {
      const host = el.closest('.a'); const at = (+(host?.dataset.at || 0) + +(el.dataset.delay || .15)) * SL;
      const k = E.p3(clamp01((lt - at) / (+(el.dataset.dur || 1.2) * 1.3))); const from = +(el.dataset.from || 0), to = +el.dataset.count, dec = +(el.dataset.dec || 0);
      el.textContent = fmt(lerp(from, to, k), dec);
    });
  }
  // 인트로 HUD
  if (t < T.s1 + .1) {
    const pct = Math.round(builtFrac * 100);
    document.getElementById('pct').textContent = pct + '%';
    document.getElementById('c1').textContent = Math.round(183 * Math.pow(builtFrac, 1.0)); document.getElementById('c2').textContent = goldCount;
    const PH = [.3, 1.5, 3.15, 3.75, 7.15, 8.0];
    document.querySelectorAll('#phs>div').forEach((d, i) => { const p = clamp01((t - PH[i]) / (PH[i + 1] - PH[i])); d.style.setProperty('--p', p * 100 + '%'); d.classList.toggle('on', p > 0); });
  }
  // 성과 섹션 챕터 표시
  const chap = document.getElementById('chap');
  const CH = [T.s6, T.s7, T.s8, T.s9, T.s10, T.s11, T.s12, T.s13, T.s14, T.outro];
  if (t >= T.s6 && t < T.outro) {
    const i = CH.findIndex((c, j) => t >= c && t < CH[j + 1]);
    chap.style.opacity = clamp01((t - T.s6 - .3) / .5) * (1 - clamp01((t - T.outro + .4) / .4));
    document.getElementById('chapn').textContent = String(i + 1).padStart(2, '0') + ' / 09';
    chap.querySelector('.bar').style.setProperty('--p', clamp01((t - T.s6) / (T.outro - T.s6)) * 100 + '%');
  } else chap.style.opacity = 0;
  // 차트 라벨
  updateChartLabels(t);
  // 드롭 섬광
  const fl = document.getElementById('flash');
  const dropK = t >= T.s6 ? Math.exp(-(t - T.s6) * 3.2) : 0, introK = t >= tb(4) ? Math.exp(-(t - tb(4)) * 4) * .6 : 0, d2 = (t >= tb(40) ? Math.exp(-(t - tb(40)) * 4) * .4 : 0) + (t >= tb(52) ? Math.exp(-(t - tb(52)) * 4) * .4 : 0);
  fl.style.opacity = Math.min(1, dropK + introK + d2 + beat(t) * energy(t) * .08);
  document.getElementById('veil').style.opacity = (t > T.s5 && t < T.s6) ? .75 : 1;
}
// 막대 위 숫자·연도 라벨
const chartLbl = [], yrLbl = [];
{
  const host = document.getElementById('ui');
  for (let i = 0; i < 7; i++) {
    const a = document.createElement('div'); a.className = 'vlab' + (i === 6 ? ' hi' : ''); host.appendChild(a); chartLbl.push(a);
    const b = document.createElement('div'); b.className = 'ylab' + (i === 6 ? ' hi' : ''); b.textContent = YRS[i]; host.appendChild(b); yrLbl.push(b);
  }
}
function updateChartLabels(t) {
  const on = t >= T.s6 + .2 && t < T.s8;
  const ko = 1 - clamp01((t - (T.s8 - .42)) / .42);
  for (let i = 0; i < 7; i++) {
    const a = chartLbl[i], b = yrLbl[i];
    if (!on) { a.style.opacity = 0; b.style.opacity = 0; continue; }
    const pa = anchors['bar' + i], pb = anchors['yr' + i];
    pa.getWorldPosition(v3); v3.project(camera); a.style.left = (v3.x * .5 + .5) * W + 'px'; a.style.top = (-v3.y * .5 + .5) * H + 'px';
    pb.getWorldPosition(v3); v3.project(camera); b.style.left = (v3.x * .5 + .5) * W + 'px'; b.style.top = (-v3.y * .5 + .5) * H + 'px';
    const v = chart.vals[i];
    a.textContent = t < T.s7 ? fmt(Math.round(v), 0) : fmt(v, 1);
    const kin = clamp01((t - (T.s6 + .65 + i * .3)) / .5);
    a.style.opacity = kin * ko; b.style.opacity = clamp01((t - T.s6 - .4) / .5) * ko;
  }
}

/* ================= 프레임 렌더 ================= */
function renderAt(t) {
  updateField(t); updateTree(t); updateCamera(t); updateHeroes(t); updateNet(t);
  camera.updateMatrixWorld(true); scene.updateMatrixWorld(true);
  updateDOM(t);
  const en = energy(t);
  bloom.strength = .38 + beat(t) * en * .3;
  composer.render();
}
window.renderAt = t => { renderAt(t); return new Promise(r => requestAnimationFrame(() => r(true))); };
await document.fonts.ready;
window.__ready = true;
if (!new URLSearchParams(location.search).has('cap')) {
  const t0 = performance.now(), st = +(new URLSearchParams(location.search).get('t') || 0);
  const loop = () => { renderAt(st + (performance.now() - t0) / 1000); requestAnimationFrame(loop); }; loop();
}
