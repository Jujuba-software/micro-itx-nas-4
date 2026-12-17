// SPDX-FileCopyrightText: 2026 Alexander Sidorenko
// SPDX-License-Identifier: MIT OR Apache-2.0
//
// hwkit's views, in a page of their own or among a page's words (`hwkit page`, `hwkit viewer`, `hwkit compare`):
//
//   data-hw="design"   the design in 3D (parts.json): the whole of it, every part in turn where it goes and alone,
//                      step by step (data-mode="steps" opens there and stays), its own controls (Build.toggle,
//                      section, poses), the parts list
//   data-hw="compare"  options side by side in 3D (compare.py writes the cards), turning together
//   data-hw="board"    a circuit board in 3D from its KiCad file (Build.board): its copper net by net, its two faces
//                      drawn under it, each moved and zoomed on its own
//   data-hw="boards"   the boards of a design in one view (data-hw="board" and its schematic for each), a bar under
//                      the 3D view going from board to board
//   data-hw="svg"      a drawing (a board's schematic, a figure) moved and zoomed in place; what it marks with
//                      data-net="NET" or data-pin="REF.PAD" lights on a tap, on the board's 3D view and faces too
//
// Outside the views: the answers to a page's decisions (Feedback), and the parts' documents (Refs: a PDF shown page by
// page when its fold opens, pdf.js from cdnjs).
//
// The page holds one data block (<script type="application/json" id="hw-data">): every mesh, packed by viewer.py, and
// each view's data by its data-key. One WebGL renderer, off the page, draws every 3D view, so a page can hold any
// number of them (a context each stops working at about sixteen), and copies each into a canvas of the view's own in
// the page: the picture scrolls with the page as any picture does, a scroll draws nothing, and nothing scrolls inside
// it. Every 3D view is moved the same way (OrbitControls: drag
// or one finger turns; the right button, Shift + drag or two fingers move; the wheel or a pinch zooms), draws its axes
// in a corner, says under it how it is used, has a Controls panel listing all of it, hides a part on a right click or a
// finger held on it, and lists what is hidden under it, each name a button that brings it back.
//
// The address: #part=NAME opens the design's part view at that part (NAME as parts.json has it, or its file name),
// #steps (#steps=N) its step by step, #view=X,Y,Z the whole design from that side (from the design toward the eye, z up).
// `hwkit stills` and `hwkit turntable` (film.js) film the first design view through window.hwkit.
'use strict';
(() => {
const HW = window.HWKIT = window.HWKIT || {};
const PALETTE = ['#d9822b', '#3f7fbf', '#5a9e57', '#b5527a', '#8a6fc0', '#c2a335', '#4aa3a3', '#c0603f'];
const KIND_COLOR = { bought: '#9aa3a8', board: '#2f6b3a', sheet: '#9fc0d4' };
const KIND_WORD = { printed: 'print', sheet: 'cut', bought: 'buy', board: 'board' };
const ORDER = { printed: 0, sheet: 1, board: 2, bought: 3 };  // the part view's order: what is made, then bought
const coarse = () => matchMedia('(pointer: coarse)').matches;
const cssv = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const fmt = v => (Math.round(v * 10) / 10).toString();
const esc = t => String(t).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const fileName = n => n.replace(/[^A-Za-z0-9_.-]+/g, '-').replace(/^[-.]+|[-.]+$/g, '') || 'part';

function el(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null) continue;
    if (k === 'text') e.textContent = v;
    else if (k === 'html') e.innerHTML = v;
    else if (k === 'class') e.className = v;
    else e.setAttribute(k, v);
  }
  e.append(...kids.filter(k => k != null));
  return e;
}

// A mesh as viewer.py packed it: one gzip stream holding the vertices, quantised to 16 bits along each axis of the
// mesh's box, then the triangles' vertex numbers (16 or 32 bits).
async function unpack(m) {
  const raw = Uint8Array.from(atob(m.data), c => c.charCodeAt(0));
  const buf = await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  const q = new Uint16Array(buf, 0, m.nv * 3);
  const pos = new Float32Array(m.nv * 3);
  for (let i = 0; i < pos.length; i++) pos[i] = m.min[i % 3] + q[i] * m.step[i % 3];
  const off = Math.ceil(m.nv * 6 / 4) * 4;
  const idx = m.wide ? new Uint32Array(buf, off, m.nt * 3) : new Uint16Array(buf, off, m.nt * 3);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setIndex(new THREE.BufferAttribute(idx, 1));
  g.computeBoundingBox();
  return g;
}

// A part drawn in pieces (parts.json `pieces`: a stand-in's antenna, its connector; a board's copper) as one geometry,
// each piece's triangles in its own color: still one mesh, so lighting it, ghosting it and picking it work as for any
// part, and only the part's own look (a material with vertex colors) shows the colors.
function painted(main, color, pieces, geoms) {
  const all = [[geoms[main], color], ...pieces.map(q => [geoms[q.mesh], q.color || color])];
  let nv = 0, ni = 0;
  for (const [g] of all) { nv += g.attributes.position.count; ni += g.index.count; }
  const pos = new Float32Array(nv * 3), col = new Float32Array(nv * 3), idx = new Uint32Array(ni);
  const c = new THREE.Color();
  let v = 0, i = 0;
  for (const [g, cc] of all) {
    const n = g.attributes.position.count, gi = g.index.array;
    pos.set(g.attributes.position.array, v * 3);
    c.set(cc);
    for (let k = 0; k < n; k++) col.set([c.r, c.g, c.b], (v + k) * 3);
    for (let k = 0; k < gi.length; k++) idx[i + k] = gi[k] + v;
    v += n;
    i += gi.length;
  }
  const out = new THREE.BufferGeometry();
  out.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  out.setAttribute('color', new THREE.BufferAttribute(col, 3));
  out.setIndex(new THREE.BufferAttribute(idx, 1));
  out.computeBoundingBox();
  return out;
}

// Faces pushed back a hair in depth, so that the edges drawn over them win.
const solid = (color, metalness = 0, more = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.82, metalness,
  flatShading: true, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, ...more });
const edgeColor = () => cssv('--hw-edge') || '#2a312c';
const lineMat = (opacity = 0.45) => new THREE.LineBasicMaterial({ color: edgeColor(), transparent: true, opacity });

// ---- the stage: one renderer off the page, drawing each 3D view into the view's own canvas ----------------------
// A view's pixels live in the page, not on a canvas fixed behind it: a canvas behind the page is redrawn after each
// scroll, a frame or more after the browser has moved the page, so every view shook as the page scrolled. The
// renderer draws on an OffscreenCanvas the size of the view it draws and hands the picture over whole
// (transferToImageBitmap), which copies nothing; where a browser has no WebGL off the page, on a canvas of its own,
// and each view copies its corner (drawImage).
const Stage = {
  renderer: null, views: [], queued: false, stopped: false, bg: null, handOver: false,
  init() {
    if (this.renderer) return;
    const make = canvas => new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: true });
    let r = null;
    if (typeof OffscreenCanvas === 'function' && typeof ImageBitmapRenderingContext === 'function') {
      try { r = make(new OffscreenCanvas(1, 1)); this.handOver = true; } catch (e) { r = null; }
    }
    if (!r) r = make(document.createElement('canvas'));
    r.setPixelRatio(1);   // sized in the screen's pixels
    r.autoClear = false;
    this.renderer = r;
    this.theme();
    // a view that changed out of sight is drawn as it comes near
    addEventListener('scroll', () => this.request(), { passive: true });
    addEventListener('resize', () => this.request(true));
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => this.theme());
    new MutationObserver(() => this.theme()).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  },
  // the views' background and their edges take the page's light or dark
  theme() {
    this.bg = new THREE.Color(cssv('--hw-stage') || '#e4e8e1');
    const c = edgeColor();
    for (const v of this.views) {
      v.scene.traverse(x => { if (x.material && x.material.type === 'LineBasicMaterial' && !x.userData.keepColor) x.material.color.set(c); });
      if (v.grid) v.ground(v.groundBox);
      v.dirty = true;
    }
    this.request(true);
  },
  // (full: every view is drawn again, as the screen's pixels may have changed)
  request(full) {
    if (full) for (const v of this.views) v.dirty = true;
    if (this.queued || this.stopped) return;
    this.queued = true;
    requestAnimationFrame(() => this.frame());
  },
  frame() {
    this.queued = false;
    if (this.stopped) return;
    const r = this.renderer, w = innerWidth, h = innerHeight;
    // never past what WebGL draws: a view larger than the largest viewport is drawn at fewer pixels and stretched
    if (!this.maxDims) {
      const gl = r.getContext(), rb = gl.getParameter(gl.MAX_RENDERBUFFER_SIZE), vp = gl.getParameter(gl.MAX_VIEWPORT_DIMS);
      this.maxDims = [Math.min(vp[0], rb), Math.min(vp[1], rb)];
    }
    let more = false;
    for (const v of this.views) if (v.tick()) more = true;
    for (const v of this.views) {
      if (!v.dirty) continue;
      const b = v.host.getBoundingClientRect();
      // out of sight by more than a screen: kept dirty, and drawn when it comes near
      if (b.width < 2 || b.height < 2 || b.bottom < -h || b.top > 2 * h || b.right < 0 || b.left > w) continue;
      // the screen's pixels, two at most a point
      const pr = Math.min(window.devicePixelRatio || 1, 2, this.maxDims[0] / b.width, this.maxDims[1] / b.height);
      v.draw(r, b.width, b.height, pr);
    }
    if (more) this.request();
  },
};

// ---- a 3D view: its camera and controls, its axes, how it is used, and what a tap on it does ------------------------
const V = (x, y, z) => new THREE.Vector3(x, y, z);
// A page with no 3D view (the documents' own) loads no three.js, and the rest of this script still runs in it: what
// three.js makes at load stands empty there, and nothing reads it.
const UP = window.THREE && V(0, 0, 1);
const FOV = 30;
const DIR = window.THREE && V(1.1, -1.6, 1.05);   // the front right, above
const AXIS = window.THREE && [V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)];
const AX_SVG = '<svg class="hw-ax" viewBox="0 0 60 60" aria-hidden="true"><circle cx="30" cy="30" r="1.6" fill="#6f7883"/>'
  + '<line class="axl" x1="30" y1="30" x2="48" y2="30" stroke="#d6453b"/><line class="axl" x1="30" y1="30" x2="30" y2="12" stroke="#3f9a47"/>'
  + '<line class="axl" x1="30" y1="30" x2="30" y2="30" stroke="#2f74c0"/>'
  + '<text class="axt" x="52" y="33" fill="#d6453b">x</text><text class="axt" x="27" y="10" fill="#3f9a47">y</text>'
  + '<text class="axt" x="27" y="33" fill="#2f74c0">z</text></svg>';

// How every 3D view is moved, by mouse and by touch; a view adds its own rows (`more`).
const MOVE = [
  ['Turn', 'Drag', 'One finger'],
  ['Move', 'Right-drag, or Shift + drag', 'Two fingers'],
  ['Zoom', 'Wheel', 'Pinch'],
];
const HIDE = ['Hide a part', 'Right-click it', 'Hold a finger on it',
  'It is listed under the view; tap its name there to bring it back.'];

class View {
  constructor(host, { help = [], hint = '' } = {}) {
    this.host = host;
    host.classList.add('hw-view');
    this.scene = new THREE.Scene();
    const sky = new THREE.HemisphereLight(0xffffff, 0x8d968f, 0.7);
    sky.position.copy(UP);
    const key = new THREE.DirectionalLight(0xffffff, 0.55);
    key.position.set(-60, -40, 120);
    const fill = new THREE.DirectionalLight(0xffffff, 0.35);
    fill.position.set(80, 60, -40);
    this.scene.add(sky, key, fill);
    this.px = el('canvas', { class: 'hw-px', 'aria-hidden': 'true' });   // what the view shows, first under all it holds
    host.prepend(this.px);
    this.ctx = null;   // (taken at the first draw, as the stage hands pictures over or copies them)
    this.camera = new THREE.PerspectiveCamera(FOV, 1, 0.1, 10000);
    this.camera.up.copy(UP);
    this.controls = new THREE.OrbitControls(this.camera, host);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.12;
    this.controls.zoomSpeed = 1.2;
    this.dirty = true;
    this.flight = null;
    this.refit = null;
    this.reach = 0;
    this.seenAt = 0;
    this.clip = [];
    this.turn = new THREE.Quaternion();   // a model turned in its view (a comparison's X / Y / Z): its axes turn too
    this.pickable = [];
    this.onTap = this.onDouble = this.onHold = null;
    this.controls.addEventListener('change', () => { this.dirty = true; Stage.request(); });
    this.controls.addEventListener('start', () => { this.flight = null; });
    host.insertAdjacentHTML('beforeend', AX_SVG);
    this.axl = [...host.querySelectorAll('.hw-ax .axl')];
    this.axt = [...host.querySelectorAll('.hw-ax .axt')];
    if (help.length) this.helpPanel(help, hint);
    this.pointers(host);
    new ResizeObserver(() => { this.dirty = true; Stage.request(); }).observe(host);
    Stage.views.push(this);
  }

  // The Controls button and its panel: every gesture the view takes, by mouse or by touch as the device has it.
  helpPanel(rows, more) {
    const btn = el('button', { type: 'button', class: 'hw-over hw-help-btn', 'aria-expanded': 'false',
      title: 'How to use this view' }, '? Controls');
    const panel = el('div', { class: 'hw-help', hidden: '' });
    const fill = () => {
      const t = coarse() ? 2 : 1;
      panel.innerHTML = '<table>' + rows.map(r => `<tr><td>${esc(r[0])}</td><td>${esc(r[t])}${r[3] ? `<br><span style="color:var(--hw-muted)">${esc(r[3])}</span>` : ''}</td></tr>`).join('')
        + '</table>' + (more ? `<p>${more}</p>` : '');
    };
    btn.addEventListener('click', e => {
      e.stopPropagation();
      const open = panel.hidden;
      if (open) fill();
      panel.hidden = !open;
      btn.setAttribute('aria-expanded', String(open));
    });
    shield(btn, panel);
    this.host.append(btn, panel);
  }

  // Taps, double taps, a right click and a finger held still, told apart from turning and moving the view. A tap is
  // under 6 px and 500 ms; two within 400 ms and 24 px are a double tap; a finger held 550 ms without moving, or a right
  // click that does not drag, is a hold. Two fingers are never a tap.
  pointers(host) {
    const live = new Map();
    let gesture = null, last = null, timer = null;
    const cancel = () => { if (timer) { clearTimeout(timer); timer = null; } };
    host.addEventListener('contextmenu', e => e.preventDefault());
    host.addEventListener('pointerdown', e => {
      if (e.target.closest('button, select, input, label, .hw-help')) return;
      live.set(e.pointerId, e);
      if (live.size > 1) { gesture = null; cancel(); return; }
      gesture = { x: e.clientX, y: e.clientY, t: performance.now(), button: e.button, ctrl: e.ctrlKey,
                  touch: e.pointerType === 'touch', held: false };
      cancel();
      if (gesture.touch) {
        const g = gesture;
        timer = setTimeout(() => {
          timer = null;
          if (gesture !== g) return;
          g.held = true;
          if (navigator.vibrate) navigator.vibrate(15);
          this.fire('hold', g.x, g.y);
        }, 550);
      }
    });
    host.addEventListener('pointermove', e => {
      if (gesture && Math.hypot(e.clientX - gesture.x, e.clientY - gesture.y) > 8) cancel();
    });
    const up = e => {
      live.delete(e.pointerId);
      cancel();
      const g = gesture;
      if (e.type !== 'pointerup' || !g || live.size) { if (!live.size) gesture = null; return; }
      gesture = null;
      const moved = Math.hypot(e.clientX - g.x, e.clientY - g.y), now = performance.now();
      if (g.held || moved >= 6) { last = null; return; }
      if (g.button === 2 || (g.button === 0 && g.ctrl)) { last = null; this.fire('hold', e.clientX, e.clientY); return; }
      if (g.button !== 0 || now - g.t > 500) { last = null; return; }
      const second = last && now - last.t < 400 && Math.hypot(e.clientX - last.x, e.clientY - last.y) < 24;
      last = second ? null : { x: e.clientX, y: e.clientY, t: now };
      this.fire(second ? 'double' : 'tap', e.clientX, e.clientY);
    };
    host.addEventListener('pointerup', up);
    host.addEventListener('pointercancel', up);
  }

  fire(what, x, y) {
    const f = what === 'tap' ? this.onTap : what === 'double' ? this.onDouble : this.onHold;
    if (f) f(this.pick(x, y), x, y);
  }

  // What is under a point of the view: the nearest hit on a pickable mesh that is shown.
  pick(x, y, among = this.pickable) {
    const r = this.host.getBoundingClientRect();
    const ndc = new THREE.Vector2((x - r.left) / r.width * 2 - 1, -(y - r.top) / r.height * 2 + 1);
    const ray = new THREE.Raycaster();
    ray.setFromCamera(ndc, this.camera);
    // (a mesh marked pickHidden is picked while it is not drawn: a board's nets, drawn only when lit)
    const shown = o => { for (let p = o; p; p = p.parent) if (!p.visible && !(p === o && o.userData.pickHidden)) return false; return true; };
    const cut = this.clip.length ? (h => this.clip.every(pl => pl.distanceToPoint(h.point) >= 0)) : () => true;
    return ray.intersectObjects(among, false).filter(h => shown(h.object) && !h.object.userData.unpickable && cut(h));
  }

  tick() {
    let moving = false;
    if (this.flight) {
      const f = this.flight, k = Math.min(1, (performance.now() - f.at) / 450), e = 1 - Math.pow(1 - k, 3);
      this.camera.position.lerpVectors(f.p0, f.p1, e);
      this.controls.target.lerpVectors(f.t0, f.t1, e);
      this.camera.fov = f.f0 + (f.f1 - f.f0) * e;
      this.camera.updateProjectionMatrix();
      if (k >= 1) this.flight = null;
      this.dirty = true;
      moving = true;
    }
    if (this.controls.update()) moving = true;
    // the near and far planes follow the zoom, so nothing is cut away close up or far out
    const dist = this.camera.position.distanceTo(this.controls.target);
    if (Math.abs(dist - this.seenAt) > this.seenAt * 0.02) {
      this.seenAt = dist;
      this.camera.near = dist / 100;
      this.camera.far = dist * 10 + this.reach;
      this.camera.updateProjectionMatrix();
      this.dirty = true;
    }
    return moving;
  }

  // Drawn by the stage's renderer, then handed to the view's own canvas.
  draw(r, w, h, pr) {
    const pw = Math.max(1, Math.round(w * pr)), ph = Math.max(1, Math.round(h * pr));
    const c = r.domElement, whole = Stage.handOver;
    // handed over whole, the canvas is the view's size; copied, it is large enough for any view, drawn at its corner
    if (whole ? c.width !== pw || c.height !== ph : c.width < pw || c.height < ph)
      r.setSize(whole ? pw : Math.max(c.width, pw), whole ? ph : Math.max(c.height, ph), false);
    r.setViewport(0, 0, pw, ph);
    r.setScissor(0, 0, pw, ph);
    r.setScissorTest(true);
    const was = this.camera.aspect, now = w / h;
    if (Math.abs(was - now) > 1e-3) {
      this.camera.aspect = now;
      this.camera.updateProjectionMatrix();
      if (this.refit && Math.abs(was - now) > 0.02 * was) this.refit();
    }
    if (this.beforeDraw) this.beforeDraw();
    r.setClearColor(Stage.bg, 1);
    r.clear(true, true, false);
    r.clippingPlanes = this.clip;
    r.render(this.scene, this.camera);
    r.clippingPlanes = [];
    const px = this.px;
    if (!this.ctx) this.ctx = px.getContext(whole ? 'bitmaprenderer' : '2d');
    if (px.width !== pw || px.height !== ph) { px.width = pw; px.height = ph; }
    if (whole) this.ctx.transferFromImageBitmap(c.transferToImageBitmap());
    // (WebGL counts rows from the bottom: the view is the bottom left of the renderer's canvas)
    else this.ctx.drawImage(c, 0, c.height - ph, pw, ph, 0, 0, pw, ph);
    this.dirty = false;
    this.axes();
  }

  // The axes as they point from here: x east, y north, z up (a model's own when its view turns it), one pointing
  // away from the eye dimmed, not hidden, since which way is which is the question.
  axes() {
    const d = new THREE.Vector3();
    for (let k = 0; k < 3; k++) {
      d.copy(AXIS[k]).applyQuaternion(this.turn).transformDirection(this.camera.matrixWorldInverse);
      const x = 30 + d.x * 19, y = 30 - d.y * 19;
      this.axl[k].setAttribute('x2', x.toFixed(2));
      this.axl[k].setAttribute('y2', y.toFixed(2));
      this.axt[k].setAttribute('x', (30 + d.x * 26 - 3).toFixed(2));
      this.axt[k].setAttribute('y', (30 - d.y * 26 + 3.5).toFixed(2));
      const o = d.z >= -0.05 ? '1' : '0.34';
      this.axl[k].style.opacity = o;
      this.axt[k].style.opacity = o;
    }
  }

  frame(a) {
    this.flight = null;
    this.camera.position.copy(a.position);
    this.controls.target.copy(a.target);
    this.camera.fov = a.fov;
    this.camera.updateProjectionMatrix();
    this.controls.update();
    this.dirty = true;
    Stage.request();
  }
  fly(a) {
    this.flight = { p0: this.camera.position.clone(), t0: this.controls.target.clone(), f0: this.camera.fov,
                    p1: a.position.clone(), t1: a.target.clone(), f1: a.fov, at: performance.now() };
    Stage.request();
  }
  side() { return this.camera.position.clone().sub(this.controls.target).normalize(); }
  // A grid under `box` (what the view shows, where it stands), its lines on whole multiples of its cell from the
  // frame's origin, and the cell's size in the view's corner: every 3D view shows its scale.
  ground(box) {
    if (this.grid) { this.scene.remove(this.grid); this.grid.geometry.dispose(); this.grid = null; }
    this.groundBox = box ? box.clone() : null;
    if (!box || box.isEmpty()) return;
    const s = box.getSize(new THREE.Vector3());
    const cell = gridCell(Math.max(s.x, s.y));
    const span = Math.ceil((Math.max(s.x, s.y) + 4 * cell) / (2 * cell)) * 2 * cell;
    const c = cssv('--hw-grid') || '#a3aca4';
    const g = new THREE.GridHelper(span, span / cell, c, c);
    g.rotation.x = Math.PI / 2;
    g.position.set(Math.round((box.min.x + box.max.x) / 2 / cell) * cell, Math.round((box.min.y + box.max.y) / 2 / cell) * cell,
                   box.min.z - 0.02);
    g.material.transparent = true;
    g.material.opacity = 0.5;
    g.material.depthWrite = false;
    g.userData.keepColor = true;
    this.grid = g;
    this.scene.add(g);
    if (!this.scaleEl) { this.scaleEl = el('span', { class: 'hw-scale' }); this.host.append(this.scaleEl); }
    this.scaleEl.textContent = `grid ${cell} mm`;
    this.dirty = true;
    Stage.request();
  }
  // The framing that shows a box from `dir`, filling the view's narrower angle (`spread` times as far).
  aim(box, dir, spread = 1.05, least = 0) {
    const c = box.getCenter(new THREE.Vector3());
    const r = Math.max(box.getSize(new THREE.Vector3()).length() / 2, least) || 1;
    const half = (FOV * Math.PI) / 360;
    const narrow = Math.min(half, Math.atan(Math.tan(half) * this.camera.aspect));
    const dist = r / Math.sin(narrow) * spread;
    return { target: c, position: c.clone().addScaledVector(dir.clone().normalize(), dist), fov: FOV };
  }
}

// The grid's cell for what spans `big` mm: a few cells across it, in round millimeters.
const gridCell = big => big <= 20 ? 2 : big <= 100 ? 5 : big <= 300 ? 10 : 50;

// Fit `objs` in a camera's view from `dir`: {center, dist}. Tight: their box fills the frame as seen from there.
// Loose: their bounding sphere fits, so that they stay in the frame from any side (the turntable).
function fit(camera, objs, dir, controls, loose = false) {
  const b = new THREE.Box3();
  for (const o of objs) b.expandByObject(o);
  if (b.isEmpty()) b.set(V(-1, -1, -1), V(1, 1, 1));
  const center = b.getCenter(new THREE.Vector3());
  const d = dir.clone().normalize();
  const half = THREE.MathUtils.degToRad(camera.fov / 2);
  const halfW = Math.atan(Math.tan(half) * camera.aspect);
  let dist = Math.max(b.getSize(new THREE.Vector3()).length() / 2, 1) / Math.sin(Math.min(half, halfW)) * (loose ? 1.02 : 0.95);
  const place = () => {
    camera.position.copy(center).addScaledVector(d, dist);
    camera.near = dist / 100;
    camera.far = dist * 20;
    camera.lookAt(center);
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld();
  };
  place();
  if (!loose) {
    const corners = [];
    for (const x of [b.min.x, b.max.x]) for (const y of [b.min.y, b.max.y]) for (const z of [b.min.z, b.max.z]) corners.push(V(x, y, z));
    const right = new THREE.Vector3(), up = new THREE.Vector3();
    for (let k = 0; k < 4; k++) {
      let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
      for (const c of corners) {
        const p = c.clone().project(camera);
        x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y);
      }
      const hh = dist * Math.tan(half), hw = hh * camera.aspect;
      right.setFromMatrixColumn(camera.matrixWorld, 0);
      up.setFromMatrixColumn(camera.matrixWorld, 1);
      center.addScaledVector(right, (x0 + x1) / 2 * hw).addScaledVector(up, (y0 + y1) / 2 * hh);
      dist *= Math.max((x1 - x0) / 2, (y1 - y0) / 2, 0.05) / 0.86;
      place();
    }
  }
  if (controls) { controls.target.copy(center); controls.update(); }
  return { center, dist };
}
// ...as a framing for a view, tight, at the view's own lens
function fitted(view, objs, dir) {
  const cam = view.camera.clone();
  cam.fov = FOV;
  const { center } = fit(cam, objs, dir);
  return { position: cam.position.clone(), target: center, fov: FOV };
}

// A control laid over a view takes its own presses: they do not turn the view under it.
function shield(...els) {
  for (const e of els) for (const ev of ['pointerdown', 'touchstart', 'wheel']) e.addEventListener(ev, x => x.stopPropagation(), { passive: true });
}

// The line under a view that says how it is used, by mouse or by touch.
function hintLine(mouse, touch) {
  const p = el('p', { class: 'hw-hint' });
  const fill = () => { p.innerHTML = coarse() ? touch : mouse; };
  fill();
  matchMedia('(pointer: coarse)').addEventListener('change', fill);
  return p;
}
const HINT_MOUSE = '<b>Drag</b> turns · <b>right-drag</b> moves · <b>wheel</b> zooms';
const HINT_TOUCH = '<b>One finger</b> turns · <b>two</b> move and zoom';

// What is hidden, under a view: a button per part, which brings it back, and one for all of them.
function hiddenList(box, names, show) {
  box.replaceChildren();
  box.hidden = !names.length;
  if (!names.length) return;
  box.append(el('span', { class: 'hw-lbl', text: 'Hidden:' }));
  for (const [key, name] of names) {
    const b = el('button', { type: 'button', title: `Show ${name} again` }, name);
    b.addEventListener('click', () => show(key));
    box.append(b);
  }
  if (names.length > 1) {
    const all = el('button', { type: 'button' }, 'Show all');
    all.addEventListener('click', () => show(null));
    box.append(all);
  }
}

// A row of buttons, one pressed: a toggle's modes, a cut's axis, a pose.
function seg(label, names, start, pick) {
  const box = el('span', { class: 'hw-seg', role: 'group', 'aria-label': label }, el('span', { class: 'hw-lbl', text: label }));
  const buttons = names.map(n => {
    const b = el('button', { type: 'button', 'aria-pressed': String(n === start) }, n);
    b.addEventListener('click', () => {
      buttons.forEach(x => x.setAttribute('aria-pressed', String(x === b)));
      pick(n);
    });
    return b;
  });
  box.append(...buttons);
  return box;
}

// ---- the design ------------------------------------------------------------------------------------------------
// The whole design, each part in its color; the part view, every part in turn (a double tap on a part, a row of the
// list, or "Every part, one by one"): the design with the part lit and the camera flown to it, from outside the design,
// and the part alone, as it lies on the bed, one over the other when narrow and side by side when wide, with the
// part's name, what it is and the buttons to the previous and the next part between them (the arrow keys too); over
// the design the part's copies one at a time, "Mates", which lights what it meets, and "See-through". Step by step
// (Build.step): the parts go on one step at a time, what the step puts on lit, what went on before gray. The design's
// own controls (Build.toggle, section, poses). A single tap picks nothing: it is too easy to make while turning.
function DesignView(root, D, geoms, opts = {}) {
  const stepsOnly = opts.mode === 'steps';
  root.classList.add('hw-root', 'hw-design');
  const DIRV = opts.dir ? V(...opts.dir) : DIR.clone();
  const BED_DIR = V(0.9, -1.4, 1.2);

  // ---- the page round the views
  const meta = el('p', { class: 'hw-meta' });
  const tagW = el('span', { class: 'hw-tag', text: 'Whole design' });
  const xray = el('button', { type: 'button', class: 'hw-over hw-xray', 'aria-pressed': 'true',
    title: 'The rest of the design faint or solid' }, 'See-through');
  const count = el('button', { type: 'button', class: 'hw-over hw-count', 'aria-pressed': 'true' }, 'All');
  const prevCopy = el('button', { type: 'button', class: 'hw-over', 'aria-label': 'Previous copy of this part' }, '‹');
  const nextCopy = el('button', { type: 'button', class: 'hw-over', 'aria-label': 'Next copy of this part' }, '›');
  const matesBox = el('input', { type: 'checkbox' });
  const matesL = el('label', { class: 'hw-over hw-mates', title: 'Light in blue what this part meets' }, matesBox, ' Mates');
  const copiesBar = el('div', { class: 'hw-copies' }, prevCopy, count, nextCopy, matesL);
  const wholeHost = el('div', { class: 'hw-whole' }, tagW, xray, copiesBar);
  const pick = el('select', { 'aria-label': 'Go to a part' });
  const prev = el('button', { type: 'button', class: 'hw-move', 'aria-label': 'Previous part' }, '‹');
  const next = el('button', { type: 'button', class: 'hw-move', 'aria-label': 'Next part' }, '›');
  const close = el('button', { type: 'button', 'aria-label': 'Back to the whole design' }, '✕');
  const pmeta = el('div', { class: 'hw-pmeta' });
  const meets = el('div', { class: 'hw-meets', hidden: '' });
  const notes = el('div', { class: 'hw-notes', role: 'button', tabindex: '0', 'aria-expanded': 'false' });
  const partbar = el('div', { class: 'hw-bar hw-partbar' }, el('div', { class: 'hw-nav' }, prev, pick, next, close), pmeta, meets, notes);
  const tagA = el('span', { class: 'hw-tag', text: 'Alone, as it lies on the bed' });
  const aloneHost = el('div', { class: 'hw-alone' }, tagA);
  const stepPick = el('select', { 'aria-label': 'Go to a step' });
  const stepPrev = el('button', { type: 'button', class: 'hw-move', 'aria-label': 'Previous step' }, '‹');
  const stepNext = el('button', { type: 'button', class: 'hw-move', 'aria-label': 'Next step' }, '›');
  const stepClose = el('button', { type: 'button', 'aria-label': 'Back to the whole design' }, '✕');
  const stext = el('div', { class: 'hw-stext' });
  const stepbar = el('div', { class: 'hw-bar hw-stepbar' }, el('div', { class: 'hw-nav' }, stepPrev, stepPick, stepNext, stepClose), stext);
  const views = el('div', { class: 'hw-views whole' }, wholeHost, partbar, aloneHost, stepbar);
  const hint = hintLine(
    `${HINT_MOUSE} · <b>double-click</b> a part to look at it · <b>right-click</b> a part to hide it`,
    `${HINT_TOUCH} · <b>double-tap</b> a part to look at it · <b>hold</b> a part to hide it`);
  const hiddenBox = el('div', { class: 'hw-hidden', hidden: '' });
  const stepsOpen = el('button', { type: 'button', class: 'hw-open', 'aria-expanded': 'false', hidden: '' }, 'Step by step ▸');
  const open = el('button', { type: 'button', class: 'hw-open', 'aria-expanded': 'false' }, 'Every part, one by one ▸');
  const explodeIn = el('input', { type: 'range', min: '0', max: '100', value: '0', 'aria-label': 'Explode' });
  const explodeL = el('label', {}, 'Explode ', explodeIn);
  const row = el('div', { class: 'hw-row' }, stepsOpen, open, explodeL);
  const dcontrols = el('div', { class: 'hw-row', hidden: '' });
  const tbody = el('tbody');
  const list = el('details', { class: 'hw-list' }, el('summary', {}, 'Every part, in a list'),
    el('table', {}, el('thead', {}, el('tr', {}, ...['Part', 'Count', 'Kind', 'Material', 'Size as printed, mm', 'Notes']
      .map((t, k) => el('th', { class: [1].includes(k) ? 'num' : [2, 4, 5].includes(k) ? 'hide-s' : null, text: t })))), tbody));
  root.append(meta, views, hint, hiddenBox, row, dcontrols, list);
  if (stepsOnly) { row.hidden = true; list.hidden = true; meta.hidden = true; stepClose.hidden = true; }
  meta.textContent = [D.design, D.iteration != null ? `iteration ${D.iteration}` : null, D.rev ? `rev ${D.rev}` : null,
    // (a page says under its title what it is built from; a view on its own says what its parts were built from)
    D.commit && !document.querySelector('.hw-stamp') ? `built from ${D.commit}` : null, `${D.parts.reduce((n, p) => n + p.count, 0)} parts, ${D.parts.length} kinds`]
    .filter(Boolean).join(' · ');

  const help = [...MOVE,
    ['Look at a part', 'Double-click it', 'Double-tap it', 'It is lit where it goes, and shown alone beside; ‹ › go to the next.'],
    HIDE];
  shield(xray, copiesBar);
  const W = new View(wholeHost, { help, hint: '<b>Every part, one by one</b> goes through them; <b>Step by step</b> puts the design together; the arrow keys and Escape work in both.' });
  const A = new View(aloneHost, { help: MOVE });

  // ---- the parts, each copy a group of its mesh and its edges
  const parts = D.parts.map((p, i) => ({ ...p, index: i, copies: [], color: p.color || KIND_COLOR[p.kind] || null }));
  let pi = 0;
  for (const p of parts) if (!p.color) p.color = PALETTE[pi++ % PALETTE.length];
  const edgesOf = new Map();
  for (const p of parts) {
    if (p.mesh == null) continue;
    const g = p.pieces ? painted(p.mesh, p.color, p.pieces, geoms) : geoms[p.mesh];
    const ekey = p.pieces ? `part ${p.index}` : p.mesh;
    if (!edgesOf.has(ekey)) edgesOf.set(ekey, new THREE.EdgesGeometry(g, 25));
    p.geom = g;
    p.edges = edgesOf.get(ekey);
    p.own = p.pieces ? solid('#ffffff', p.kind === 'bought' ? 0.3 : 0, { vertexColors: true })
      : solid(p.color, p.kind === 'bought' ? 0.3 : 0);
    p.places.forEach((m, k) => {
      const grp = new THREE.Group();
      const mesh = new THREE.Mesh(g, p.own);
      mesh.userData = { part: p.index, copy: k };
      const lines = new THREE.LineSegments(p.edges, lineMat());
      grp.add(mesh, lines);
      grp.userData.mesh = mesh;
      grp.userData.lines = lines;
      new THREE.Matrix4().set(...m).decompose(grp.position, grp.quaternion, grp.scale);
      grp.userData.rest = grp.position.clone();
      W.scene.add(grp);
      W.pickable.push(mesh);
      p.copies.push(grp);
    });
  }
  const shown = parts.filter(p => p.copies.length);
  const all = shown.flatMap(p => p.copies);
  const seq = shown.map((p, k) => [p, k]).sort((a, b) => (ORDER[a[0].kind] ?? 4) - (ORDER[b[0].kind] ?? 4) || a[1] - b[1])
    .map(([p]) => p);
  const at = new Map(seq.flatMap((p, k) => [[p.name, k], [fileName(p.name), k]]));

  // The whole design's sphere, a little larger: the camera stays out of it when it looks at a part, and the far plane
  // reaches past it. Taken again as the design comes apart.
  let outside = null;
  function measure() {
    const b = new THREE.Box3();
    for (const o of all) b.expandByObject(o);
    const r = b.getSize(new THREE.Vector3()).length() / 2 || 1;
    outside = { c: b.getCenter(new THREE.Vector3()), r: r * 1.08 };
    W.reach = r * 4;
    W.ground(b);
  }
  // Explode: every copy moves away from the middle of the whole design, along the line from that middle to its own.
  const whole = new THREE.Box3();
  for (const o of all) whole.expandByObject(o);
  const mid = whole.getCenter(new THREE.Vector3());
  for (const o of all) {
    const c = new THREE.Box3().setFromObject(o).getCenter(new THREE.Vector3());
    o.userData.away = c.sub(mid).multiplyScalar(1.2);
  }
  let exploded = 0;
  function explode(t) {
    exploded = t;
    for (const o of all) o.position.copy(o.userData.rest).addScaledVector(o.userData.away, t);
    measure();
    W.dirty = true;
    Stage.request();
  }
  measure();

  // `copy`: 0, every copy of the part lit and the view on all of them; k, the k-th alone. `mates`: what the lit copies
  // meet lit too, in blue. `seeThrough`: the rest of the design faint, the lit part drawn over it; or solid.
  const sel = { part: null, copy: 0, mates: false, seeThrough: true, step: 0 };
  const look = new Map();      // the design's toggles: a part's look, solid, see-through or hidden
  const hidden = new Set();    // the parts hidden by hand
  const ghosts = new Map();
  const ghost = q => {
    if (!ghosts.has(q.index)) ghosts.set(q.index, solid(q.color, 0, { transparent: true, opacity: 0.22, depthWrite: false }));
    return ghosts.get(q.index);
  };
  const steps = D.steps || [];
  const stepOf = new Map();
  steps.forEach((st, k) => st.parts.forEach(i => { if (!stepOf.has(i)) stepOf.set(i, k + 1); }));
  if (!shown.some(p => p.meets)) matesL.hidden = true;

  const LIT = cssv('--hw-lit') || '#e8590c', MATE = cssv('--hw-mate') || '#1971c2';
  const litOver = solid(LIT, 0, { transparent: true, opacity: 1 }), litSolid = solid(LIT);
  const mateOver = solid(MATE, 0, { transparent: true, opacity: 0.62, depthWrite: false }), mateSolid = solid(MATE);
  const mateSheet = solid(MATE, 0, { transparent: true, opacity: 0.28, depthWrite: false });
  const restMats = new Map();
  const doneMat = solid('#b8c0c8'), doneSheet = solid(KIND_COLOR.sheet, 0, { transparent: true, opacity: 0.32, depthWrite: false });
  function rest(p) {
    const own = p.kind === 'bought' || p.kind === 'board';
    const tone = own ? p.color : p.kind === 'sheet' ? KIND_COLOR.sheet : sel.seeThrough ? '#7d8994' : '#b8c0c8';
    const key = `${p.kind}${tone}${sel.seeThrough}`;
    if (!restMats.has(key)) {
      restMats.set(key, sel.seeThrough
        ? solid(tone, 0, { transparent: true, opacity: p.kind === 'sheet' ? 0.07 : own ? 0.13 : 0.16, depthWrite: false })
        : solid(tone, own ? 0.3 : 0, p.kind === 'sheet' ? { transparent: true, opacity: 0.32, depthWrite: false } : {}));
    }
    return restMats.get(key);
  }
  const lit = () => sel.part ? sel.part.copies.filter((o, k) => !sel.copy || k + 1 === sel.copy) : [];
  function metBy() {
    const p = sel.part, out = new Set();
    (p.meets || []).forEach((lst, k) => {
      if (sel.copy && k + 1 !== sel.copy) return;
      for (const [j, l] of lst) if (!(j === p.index && (!sel.copy || l + 1 === sel.copy))) out.add(`${j}:${l}`);
    });
    return out;
  }

  function paint() {
    const p = sel.part, met = p && sel.mates ? metBy() : new Set();
    for (const q of shown) q.copies.forEach((o, k) => {
      const { mesh, lines } = o.userData;
      const mode = hidden.has(q.index) ? 'hidden' : look.get(q.index) || 'solid';
      if (sel.step) {
        const s = stepOf.get(q.index) || 0, now = s === sel.step;
        o.visible = s > 0 && s <= sel.step && mode !== 'hidden';
        mesh.material = now ? litSolid : mode === 'see-through' ? ghost(q)
          : q.kind === 'bought' || q.kind === 'board' ? q.own : q.kind === 'sheet' ? doneSheet : doneMat;
        mesh.renderOrder = q.kind === 'sheet' ? 2 : 0;
        lines.visible = true;
        lines.material.opacity = now ? 0.8 : 0.3;
        lines.renderOrder = 0;
        return;
      }
      if (!p) {
        o.visible = mode !== 'hidden';
        mesh.material = mode === 'see-through' ? ghost(q) : q.own;
        mesh.renderOrder = mode === 'see-through' ? 5 : 0;
        lines.visible = true;
        lines.material.opacity = mode === 'see-through' ? 0.15 : 0.45;
        lines.renderOrder = 0;
        return;
      }
      const on = q === p && (!sel.copy || k + 1 === sel.copy);
      const mate = !on && met.has(`${q.index}:${k}`);
      o.visible = mode !== 'hidden' || q === p;   // (a hidden part still shows when it is the one looked at)
      mesh.material = on ? (sel.seeThrough ? litOver : litSolid)
        : mate ? (q.kind === 'sheet' ? mateSheet : sel.seeThrough ? mateOver : mateSolid) : rest(q);
      mesh.renderOrder = on ? 10 : mate ? (q.kind === 'sheet' ? 3 : 9) : (q.kind === 'sheet' ? 2 : 1);
      lines.visible = on;
      lines.material.opacity = 0.8;
      lines.renderOrder = 11;
    });
    hiddenList(hiddenBox, [...hidden].map(i => [i, parts[i].name]), i => {
      if (i == null) hidden.clear(); else hidden.delete(i);
      paint();
    });
    W.dirty = true;
    Stage.request();
  }

  // The camera onto the lit copies, with room round them to see what they meet, from outside the design.
  function aimAt(flying, dir) {
    const box = new THREE.Box3();
    lit().forEach(o => box.expandByObject(o));
    if (box.isEmpty()) return;
    const R = outside.r, r = box.getSize(new THREE.Vector3()).length() / 2;
    const spread = 1.1 + 0.4 * Math.min(1, Math.max(0, (0.6 * R - r) / (0.36 * R)));
    const c = box.getCenter(new THREE.Vector3());
    const rr = Math.max(r, 0.15 * R) || 1;
    const half = (FOV * Math.PI) / 360;
    const narrow = Math.min(half, Math.atan(Math.tan(half) * W.camera.aspect));
    const just = rr / Math.sin(narrow) * spread;
    const d = (dir || W.side()).clone().normalize();
    let dist = just;
    const o = c.clone().sub(outside.c), bq = o.dot(d), q = o.lengthSq() - outside.r * outside.r;
    if (bq * bq - q > 0) dist = Math.max(just, -bq + Math.sqrt(bq * bq - q));
    const fov = (Math.atan(Math.tan(half) * just / dist) * 360) / Math.PI;
    const a = { target: c, position: c.clone().addScaledVector(d, dist), fov };
    if (flying) W.fly(a); else W.frame(a);
    W.refit = () => aimAt(false);
  }

  // The part alone, on a grid as on the bed.
  const aloneGroup = new THREE.Group();
  A.scene.add(aloneGroup);
  function setAlone(p) {
    aloneGroup.clear();
    const mesh = new THREE.Mesh(p.geom, p.pieces ? p.own : solid(p.color));
    aloneGroup.add(mesh, new THREE.LineSegments(p.edges, lineMat()));
    const b = p.geom.boundingBox, s = b.getSize(new THREE.Vector3());
    tagA.textContent = p.kind === 'printed' ? 'Alone, as it lies on the bed' : 'Alone';
    A.ground(b);
    A.reach = s.length() * 4;
    A.dirty = true;
    return mesh;
  }
  function showAlone(p) {
    const mesh = setAlone(p);
    A.frame(fitted(A, [mesh], BED_DIR));
    A.refit = () => A.frame(fitted(A, [mesh], A.side()));
  }

  {
    let group = null, og = null;
    const label = { printed: 'Printed', sheet: 'Cut', board: 'Boards', bought: 'Bought' };
    seq.forEach((p, k) => {
      if (p.kind !== group) { group = p.kind; og = el('optgroup', { label: label[p.kind] || p.kind }); pick.append(og); }
      og.append(el('option', { value: String(k), text: `${k + 1}. ${p.name}` }));
    });
  }
  function words() {
    const p = sel.part;
    pick.value = String(seq.indexOf(p));
    const s = p.geom.boundingBox.getSize(new THREE.Vector3());
    const kind = KIND_WORD[p.kind] || p.kind;
    pmeta.innerHTML = `<span class="hw-pill ${esc(kind)}">${esc(kind)}</span> <strong>${p.count} ×</strong> · `
      + `${fmt(s.x)} × ${fmt(s.y)} × ${fmt(s.z)} mm${p.kind === 'printed' ? ' as printed' : ''}`
      + (p.material ? ` · ${esc(p.material)}` : '');
    notes.textContent = p.notes || '';
    notes.hidden = !p.notes;
    notes.classList.remove('open');
    notes.setAttribute('aria-expanded', 'false');
    copies();
  }
  function copies() {
    const n = sel.part.copies.length;
    for (const b of [prevCopy, nextCopy, count]) b.hidden = n < 2;
    count.textContent = sel.copy ? `${sel.copy} of ${n}` : `All ${n}`;
    count.setAttribute('aria-pressed', String(!sel.copy));
    count.title = sel.copy ? `This copy alone; tap to light all ${n} again` : 'Every copy lit: ‹ › to go through them one at a time';
    listMeets();
  }
  function listMeets() {
    meets.hidden = !sel.mates;
    if (!sel.mates) return;
    const tally = new Map();
    for (const key of metBy()) {
      const name = parts[+key.split(':')[0]].name;
      tally.set(name, (tally.get(name) || 0) + 1);
    }
    const items = [...tally.keys()].sort((a, b) => a.localeCompare(b)).map(t => esc(t) + (tally.get(t) > 1 ? ` ×${tally.get(t)}` : ''));
    const whose = sel.copy ? 'This copy meets' : sel.part.copies.length > 1 ? 'Its copies meet' : 'It meets';
    meets.innerHTML = `<strong>${whose}:</strong> ${items.length ? items.join(' · ') : 'nothing drawn'}`;
  }
  function wide() { views.classList.toggle('wide', views.clientWidth >= 560); }
  function pickCopy(k, flying) {
    const n = sel.part.copies.length;
    sel.copy = n < 2 ? 0 : ((k % (n + 1)) + n + 1) % (n + 1);
    copies();
    paint();
    aimAt(flying);
  }
  const scrollTo = () => { try { views.scrollIntoView({ block: 'start', behavior: 'smooth' }); } catch (e) { /* where it is */ } };
  function go(k, flying = true, quiet = false) {
    const opening = !sel.part;
    sel.part = seq[(k + seq.length) % seq.length];
    sel.copy = 0;
    sel.step = 0;
    if (opening) {
      W.refit = null;
      stepsOpen.setAttribute('aria-expanded', 'false');
      views.className = 'hw-views part';
      wide();
      tagW.textContent = 'In the design';
      open.setAttribute('aria-expanded', 'true');
    }
    words();
    showAlone(sel.part);
    paint();
    aimAt(flying);
    tbody.querySelectorAll('tr.sel').forEach(r => r.classList.remove('sel'));
    tbody.querySelector(`tr[data-part="${sel.part.index}"]`)?.classList.add('sel');
    if (opening && !quiet) scrollTo();
  }
  const select = (p, flying) => go(seq.indexOf(p), flying);
  steps.forEach((st, k) => stepPick.append(el('option', { value: String(k + 1), text: `${k + 1}. ${st.title}` })));
  if (steps.length && !stepsOnly) stepsOpen.hidden = false;
  function stepTo(k, quiet = false) {
    if (!steps.length) return;
    const opening = !sel.step;
    sel.step = Math.max(1, Math.min(steps.length, k));
    if (opening) {
      sel.part = null;
      W.refit = null;
      views.className = 'hw-views steps';
      wide();
      tagW.textContent = 'Putting it together';
      stepsOpen.setAttribute('aria-expanded', 'true');
      open.setAttribute('aria-expanded', 'false');
      tbody.querySelectorAll('tr.sel').forEach(r => r.classList.remove('sel'));
      W.frame(fitted(W, all, stepsOnly ? DIRV : W.side()));
      W.refit = () => W.frame(fitted(W, all, W.side()));
      if (!quiet) scrollTo();
    }
    const st = steps[sel.step - 1];
    stepPick.value = String(sel.step);
    stext.innerHTML = `<strong>${sel.step} of ${steps.length}. ${esc(st.title)}</strong>${esc(st.text || '')}`;
    paint();
  }
  const move = d => go(seq.indexOf(sel.part) + d);
  function wholeView(flying = false) {
    if (stepsOnly) return stepTo(sel.step || 1, true);
    sel.part = null;
    sel.step = 0;
    stepsOpen.setAttribute('aria-expanded', 'false');
    views.className = 'hw-views whole';
    tagW.textContent = 'Whole design';
    open.setAttribute('aria-expanded', 'false');
    tbody.querySelectorAll('tr.sel').forEach(r => r.classList.remove('sel'));
    paint();
    const a = fitted(W, all, flying ? W.side() : DIRV);
    if (flying) W.fly(a); else W.frame(a);
    W.refit = () => W.frame(fitted(W, all, W.side()));
  }

  pick.addEventListener('change', () => go(+pick.value));
  prev.addEventListener('click', () => move(-1));
  next.addEventListener('click', () => move(1));
  prevCopy.addEventListener('click', () => pickCopy(sel.copy - 1, true));
  nextCopy.addEventListener('click', () => pickCopy(sel.copy + 1, true));
  count.addEventListener('click', () => { if (sel.copy) pickCopy(0, true); });
  close.addEventListener('click', () => wholeView(true));
  open.addEventListener('click', () => sel.part ? wholeView(true) : go(0));
  stepsOpen.addEventListener('click', () => sel.step ? wholeView(true) : stepTo(1));
  stepClose.addEventListener('click', () => wholeView(true));
  stepPick.addEventListener('change', () => stepTo(+stepPick.value));
  stepPrev.addEventListener('click', () => stepTo(sel.step - 1));
  stepNext.addEventListener('click', () => stepTo(sel.step + 1));
  matesBox.addEventListener('change', () => { sel.mates = matesBox.checked; listMeets(); paint(); });
  xray.addEventListener('click', () => {
    sel.seeThrough = !sel.seeThrough;
    xray.setAttribute('aria-pressed', String(sel.seeThrough));
    paint();
  });
  notes.addEventListener('click', () => {
    const o = notes.classList.toggle('open');
    notes.setAttribute('aria-expanded', String(o));
  });
  explodeIn.addEventListener('input', () => {
    explode(explodeIn.value / 100);
    if (sel.part) aimAt(false);
  });
  // the arrow keys and Escape, for the view the pointer was last in
  let mine = false;
  root.addEventListener('pointerenter', () => { mine = true; });
  root.addEventListener('pointerleave', () => { mine = false; });
  document.addEventListener('keydown', e => {
    if (!mine || (!sel.part && !sel.step) || e.altKey || e.ctrlKey || e.metaKey || /^(SELECT|INPUT|TEXTAREA)$/.test(e.target.tagName)) return;
    if (sel.step) {
      if (e.key === 'ArrowRight') stepTo(sel.step + 1);
      else if (e.key === 'ArrowLeft') stepTo(sel.step - 1);
      else if (e.key === 'Escape' && !stepsOnly) wholeView(true);
      else return;
      e.preventDefault();
      return;
    }
    if (e.key === 'ArrowRight') move(1);
    else if (e.key === 'ArrowLeft') move(-1);
    else if (e.key === 'ArrowDown') pickCopy(sel.copy + 1, true);
    else if (e.key === 'ArrowUp') pickCopy(sel.copy - 1, true);
    else if (e.key === 'Escape') wholeView(true);
    else return;
    e.preventDefault();
  });

  // A double tap on a part goes to it: the nearest solid part under the finger, a sheet only if nothing solid is there.
  // On the lit part, with every copy lit, it picks the copy tapped.
  W.onDouble = hits => {
    if (stepsOnly) return;
    const p = sel.part;
    if (p) {
      const onLit = hits.find(h => h.object.userData.part === p.index && (!sel.copy || h.object.userData.copy + 1 === sel.copy));
      if (onLit) { if (!sel.copy && p.copies.length > 1) pickCopy(onLit.object.userData.copy + 1, true); return; }
    }
    const hit = hits.find(h => parts[h.object.userData.part].kind !== 'sheet') || hits[0];
    if (!hit) return;
    const q = parts[hit.object.userData.part];
    if (q === p) pickCopy(hit.object.userData.copy + 1, true);
    else select(q);
  };
  // A right click or a finger held on a part hides it (not the one the part view is on).
  W.onHold = hits => {
    const hit = hits.find(h => parts[h.object.userData.part].kind !== 'sheet' && h.object.userData.part !== sel.part?.index)
      || hits.find(h => h.object.userData.part !== sel.part?.index);
    if (!hit) return;
    hidden.add(hit.object.userData.part);
    paint();
  };

  for (const p of parts) {
    const s = p.geom ? p.geom.boundingBox.getSize(new THREE.Vector3()) : null;
    const sw = el('span', { class: 'hw-sw' });
    sw.style.background = p.color;
    const tr = el('tr', { 'data-part': p.index },
      el('td', {}, sw, p.name), el('td', { class: 'num', text: String(p.count) }), el('td', { class: 'hide-s', text: p.kind }),
      el('td', { text: p.material || '' }),
      el('td', { class: 'num hide-s', text: s && (p.kind === 'printed' || p.kind === 'sheet') ? `${fmt(s.x)} × ${fmt(s.y)} × ${fmt(s.z)}` : '' }),
      el('td', { class: 'hide-s', text: p.notes || '' }));
    if (p.copies.length) {
      tr.dataset.mesh = '1';
      tr.addEventListener('click', () => { if (sel.part === p) scrollTo(); else select(p, !!sel.part); });
    }
    tbody.append(tr);
  }

  // ---- the design's own controls (Build.toggle, section, poses)
  const plane = new THREE.Plane(V(-1, 0, 0), 0);
  const cut = { axis: null, at: 0.5 };
  function cutNow() {
    if (!cut.axis) { W.clip = []; W.dirty = true; Stage.request(); return; }
    const k = 'xyz'.indexOf(cut.axis);
    const b = new THREE.Box3();
    for (const o of all) b.expandByObject(o);
    const lo = b.min.getComponent(k), hi = b.max.getComponent(k);
    plane.normal.set(0, 0, 0).setComponent(k, -1);
    plane.constant = lo + (hi - lo) * cut.at;
    W.clip = [plane];
    W.dirty = true;
    Stage.request();
  }
  for (const o of all) o.userData.home = { p: o.userData.rest.clone(), q: o.quaternion.clone() };
  function pose(st) {
    for (const q of shown) q.copies.forEach((o, k) => {
      const m = (st.places[String(q.index)] || [])[k];
      if (m) new THREE.Matrix4().set(...m).decompose(o.userData.rest, o.quaternion, new THREE.Vector3());
      else { o.userData.rest.copy(o.userData.home.p); o.quaternion.copy(o.userData.home.q); }
    });
    explode(exploded);
    if (sel.part) aimAt(false);
    if (cut.axis) cutNow();
  }
  for (const c of D.controls || []) {
    if (c.type === 'toggle') {
      c.parts.forEach(i => look.set(i, c.start));
      dcontrols.append(seg(c.label, c.modes, c.start, m => { c.parts.forEach(i => look.set(i, m)); paint(); }));
    } else if (c.type === 'section' && c.axes.length) {
      const slider = el('input', { type: 'range', min: '0', max: '100', value: '50', 'aria-label': `${c.label}: where` });
      slider.disabled = true;
      slider.addEventListener('input', () => { cut.at = slider.value / 100; cutNow(); });
      const box = seg(c.label, ['off', ...c.axes], 'off', a => { cut.axis = a === 'off' ? null : a; slider.disabled = !cut.axis; cutNow(); });
      box.append(slider);
      dcontrols.append(box);
    } else if (c.type === 'poses' && c.states.length) {
      dcontrols.append(seg(c.label, c.states.map(st => st.name), c.states[0].name, n => pose(c.states.find(st => st.name === n))));
      pose(c.states[0]);
    } else continue;
    dcontrols.hidden = false;
  }
  new ResizeObserver(() => { if (sel.part || sel.step) wide(); }).observe(root);
  if (D.laid_out) explodeL.hidden = true;
  wholeView();
  if (stepsOnly) stepTo(1, true);

  return {
    root, W, A, parts, shown, all, steps, explode, select, wholeView, stepTo, stepsOnly,
    go: (name, quiet) => { if (at.has(name)) { go(at.get(name), !quiet, quiet); return true; } return false; },
    view: d => { if (sel.part || sel.step) wholeView(false); W.fly(fitted(W, all, d)); },
    scrollTo,
    // `hwkit stills` and `hwkit turntable` film the design through this (film.js)
    film: () => ({
      THREE, renderer: Stage.renderer, scene: W.scene, camera: W.camera, controls: W.controls, explode,
      frame: (objs, dir) => fit(W.camera, objs, dir || DIRV, W.controls), fit,
      parts: shown, all, dir: DIRV, bedDir: BED_DIR, up: UP, design: D,
      alone: p => ({ scene: A.scene, objects: [setAlone(p)] }),
      select, wholeView, steps, stepTo, stop: () => { Stage.stopped = true; },
    }),
  };
}

// ---- options side by side --------------------------------------------------------------------------------------
// A card per option (compare.py writes them), each its own view: a mesh, or an assembly standing as its design placed
// it. "Lock rotation", on at first, turns, moves and zooms every card with the one dragged, so the only thing moving
// differently is the difference; X / Y / Z turn one card's model 90° about its own axes. The designs' toggles, a cut
// and what is hidden by hand go for every card at once, by name.
function CompareView(root, C, geoms) {
  root.classList.add('hw-root', 'hw-compare');
  const lock = root.querySelector('.hw-lock');
  const bar = root.querySelector('.hw-lockbar');
  const hiddenBox = el('div', { class: 'hw-hidden', hidden: '' });
  bar.after(hint(), hiddenBox);
  function hint() {
    return hintLine(`${HINT_MOUSE} · <b>double-click</b> a part to look at it · <b>right-click</b> a part to hide it, in every card`,
      `${HINT_TOUCH} · <b>double-tap</b> a part to look at it · <b>hold</b> a part to hide it, in every card`);
  }
  const help = [...MOVE,
    ['Look at a part', 'Double-click it', 'Double-tap it', 'The card flies to it.'],
    ['Hide a part', 'Right-click it', 'Hold a finger on it', 'In every card that has it; listed above the cards, where tapping its name brings it back.'],
    ['All together', 'Lock rotation', 'Lock rotation', 'On: every card turns, moves and zooms with the one you drag.'],
    ['Turn a model', 'X, Y, Z under a card', 'X, Y, Z under a card', '90° about its own axes, which its corner draws.']];
  const hidden = new Set();   // part names
  const cards = [];
  const byId = {};
  for (const c of C.cards) {
    const host = root.querySelector(`#${CSS.escape(c.id)}`);
    if (!host) continue;
    const v = new View(host, { help });
    const turner = new THREE.Group(), pivot = new THREE.Group();
    const objs = [];
    const edges = new Map();
    for (const p of c.pieces) {
      const g = geoms[p.mesh];
      if (!edges.has(p.mesh)) edges.set(p.mesh, new THREE.EdgesGeometry(g, 25));
      const mesh = new THREE.Mesh(g, solid(p.color, 0));
      const lines = new THREE.LineSegments(edges.get(p.mesh), lineMat(0.4));
      const piece = new THREE.Group();
      piece.add(mesh, lines);
      new THREE.Matrix4().set(...p.m).decompose(piece.position, piece.quaternion, piece.scale);
      pivot.add(piece);
      mesh.userData = { part: p.part, piece: objs.length };
      v.pickable.push(mesh);
      objs.push({ piece, mesh, lines, part: p.part });
    }
    const box = new THREE.Box3().setFromObject(pivot);
    const mid = box.getCenter(new THREE.Vector3());
    pivot.position.copy(mid).negate();
    turner.add(pivot);
    v.scene.add(turner);
    const R = c.rot || [1, 0, 0, 0, 1, 0, 0, 0, 1];
    const q0 = new THREE.Quaternion().setFromRotationMatrix(
      new THREE.Matrix4().set(R[0], R[1], R[2], 0, R[3], R[4], R[5], 0, R[6], R[7], R[8], 0, 0, 0, 0, 1));
    const r = c.r || box.getSize(new THREE.Vector3()).length() / 2 || 1;
    const card = { id: c.id, v, turner, pivot, mid, objs, r, q0, toggles: c.toggles || [], spec: c.view || null, home: null };
    turner.quaternion.copy(q0);
    v.turn = turner.quaternion;
    v.reach = r * 4;
    // where it is first seen from: the front right, above, its middle; or the card's own view (at, from, span)
    card.homeFraming = () => {
      const s = card.spec || {};
      const at = s.at ? V(...s.at).sub(mid).applyQuaternion(turner.quaternion) : V(0, 0, 0);
      const span = s.span ? s.span / 2 : r;
      const b = new THREE.Box3().setFromCenterAndSize(at, V(1, 1, 1).multiplyScalar(span * 2 / Math.sqrt(3)));
      return v.aim(b, s.from ? V(...s.from) : DIR, 1.08);
    };
    card.home = card.homeFraming().target.clone();
    card.ground = () => { card.turner.updateMatrixWorld(true); v.ground(new THREE.Box3().setFromObject(card.turner)); };
    card.ground();
    v.refit = () => { if (!card.moved) v.frame(card.homeFraming()); };
    v.frame(card.homeFraming());
    if (card.spec && card.spec.cut) {
      const k = 'xyz'.indexOf(card.spec.cut.axis);
      const keepBelow = card.spec.cut.keep !== 'above';
      card.ownCut = { k, at: card.spec.cut.at, keepBelow };
    }
    cards.push(card);
    byId[c.id] = card;
  }

  // the clipping plane of a card: its own (the manifest's "cut"), or the page's Cut, through its model as it is turned
  const cut = { axis: null, at: 0.5 };
  function clipOf(card) {
    let k, value, keepBelow = true;
    if (cut.axis) {
      k = 'xyz'.indexOf(cut.axis);
      const b = new THREE.Box3().setFromObject(card.pivot);  // (where it stands, before the card's turn)
      card.turner.updateMatrixWorld(true);
      const inv = new THREE.Matrix4().copy(card.turner.matrixWorld).invert();
      b.applyMatrix4(inv);
      value = b.min.getComponent(k) + (b.max.getComponent(k) - b.min.getComponent(k)) * cut.at;
    } else if (card.ownCut) {
      ({ k, keepBelow } = card.ownCut);
      value = card.ownCut.at - card.mid.getComponent(k);
    } else return [];
    const n = V(0, 0, 0).setComponent(k, keepBelow ? -1 : 1);
    const pl = new THREE.Plane(n, keepBelow ? value : -value);
    card.turner.updateMatrixWorld(true);
    return [pl.applyMatrix4(card.turner.matrixWorld)];
  }
  for (const card of cards) card.v.beforeDraw = () => { card.v.clip = clipOf(card); };

  // Lock rotation: the card dragged leads, the rest follow its side, its distance and how far it moved, each at its
  // own scale.
  let leader = null, syncing = false;
  for (const card of cards) {
    card.v.controls.addEventListener('start', () => { leader = card; card.moved = true; });
    card.v.controls.addEventListener('change', () => {
      if (syncing || !lock.checked || leader !== card) return;
      syncing = true;
      const off = card.v.camera.position.clone().sub(card.v.controls.target).divideScalar(card.r);
      const moved = card.v.controls.target.clone().sub(card.home).divideScalar(card.r);
      for (const o of cards) {
        if (o === card) continue;
        o.moved = true;
        o.v.flight = null;
        o.v.controls.target.copy(o.home).addScaledVector(moved, o.r);
        o.v.camera.position.copy(o.v.controls.target).addScaledVector(off, o.r);
        o.v.camera.fov = card.v.camera.fov;
        o.v.camera.updateProjectionMatrix();
        o.v.controls.update();
        o.v.dirty = true;
      }
      syncing = false;
      Stage.request();
    });
    card.v.onDouble = hits => {
      const hit = hits[0];
      if (!hit) return;
      const b = new THREE.Box3();
      for (const o of card.objs) if (o.part === hit.object.userData.part) b.expandByObject(o.piece);
      leader = card;
      card.moved = true;
      card.v.fly(card.v.aim(b, card.v.side(), 1.4));
    };
    card.v.onHold = hits => {
      const hit = hits[0];
      if (!hit) return;
      hidden.add(hit.object.userData.part);
      paint();
    };
  }

  root.addEventListener('click', e => {
    const b = e.target.closest('.hw-turn button');
    const card = b && byId[b.dataset.v];
    if (!card) return;
    if (b.dataset.a === 'r') card.turner.quaternion.copy(card.q0);
    else card.turner.quaternion.multiply(new THREE.Quaternion().setFromAxisAngle(AXIS['xyz'.indexOf(b.dataset.a)], Math.PI / 2));
    card.ground();
    card.v.dirty = true;
    Stage.request();
  });

  const looks = new Map();   // a toggle's label: its mode
  function paint() {
    for (const card of cards) {
      card.objs.forEach((o, k) => {
        let mode = 'solid';
        for (const t of card.toggles) if (t.pieces.includes(k)) mode = looks.get(t.label) || mode;
        if (hidden.has(o.part)) mode = 'hidden';
        o.piece.visible = mode !== 'hidden';
        const see = mode === 'see-through';
        o.mesh.material.transparent = see;
        o.mesh.material.opacity = see ? 0.2 : 1;
        o.mesh.material.depthWrite = !see;
        o.mesh.material.needsUpdate = true;
        o.mesh.renderOrder = o.lines.renderOrder = see ? 5 : 0;
        o.lines.material.opacity = see ? 0.15 : 0.4;
      });
      card.v.dirty = true;
    }
    hiddenList(hiddenBox, [...hidden].map(n => [n, n]), n => {
      if (n == null) hidden.clear(); else hidden.delete(n);
      paint();
    });
    Stage.request();
  }
  const togglesBox = root.querySelector('.hw-toggles');
  for (const t of C.toggles || []) {
    looks.set(t.label, t.start);
    togglesBox.append(seg(t.label, t.modes, t.start, m => { looks.set(t.label, m); paint(); }));
  }
  if (C.cut) {
    const slider = el('input', { type: 'range', min: '0', max: '100', value: '50', 'aria-label': 'Cut: where' });
    slider.disabled = true;
    slider.addEventListener('input', () => { cut.at = slider.value / 100; cards.forEach(c => { c.v.dirty = true; }); Stage.request(); });
    const box = seg('Cut', ['off', 'x', 'y', 'z'], 'off', a => {
      cut.axis = a === 'off' ? null : a;
      slider.disabled = !cut.axis;
      cards.forEach(c => { c.v.dirty = true; });
      Stage.request();
    });
    box.append(slider);
    togglesBox.append(box);
  }
  for (const n of C.hide || []) hidden.add(n);
  paint();
  return { root, cards };
}

// ---- a circuit board ---------------------------------------------------------------------------------------------
// The board as KiCad draws it (export.py, Build.board(pcb=...)): its body, its copper, its silkscreen, and the parts the
// design puts on it, solid in their colors (see-through or hidden on the row under it); under it its two faces,
// drawn flat from the same meshes (kicad.py face_svg). A tap on copper or a pad, in 3D or on a face, lights its net,
// here, on the faces and in its schematic; a pad wired to nothing is named as such; the net picker does the same.
// Small tracks are hard to hit, so a tap takes what is within about 10 px of it. Top and Bottom turn the 3D view to a
// face.
const BUS = new Set();   // what listens for a lit net: {board, net, pin, from}
function light(msg) { for (const f of BUS) f(msg); }
const REACH = 10;        // px round a tap that it still takes

function BoardView(root, B, geoms, design) {
  root.classList.add('hw-root', 'hw-board');
  const facesHere = root.querySelector('.hw-faces');
  const tag = el('span', { class: 'hw-tag', text: B.name });
  const host = el('div', { class: 'hw-whole' }, tag);
  const views = el('div', { class: 'hw-views' }, host);
  const netPick = el('select', { 'aria-label': 'Light a net' }, el('option', { value: '', text: 'none' }),
    ...B.nets.map((n, k) => el('option', { value: String(k), text: n.name })));
  const topB = el('button', { type: 'button' }, 'Top');
  const botB = el('button', { type: 'button' }, 'Bottom');
  const hiddenBox = el('div', { class: 'hw-hidden', hidden: '' });
  const info = el('p', { class: 'hw-netinfo' });
  const row = el('div', { class: 'hw-row' }, el('label', {}, 'Net ', netPick), el('span', { class: 'hw-seg' }, el('span', { class: 'hw-lbl', text: 'Look at' }), topB, botB));
  const hint = hintLine(`${HINT_MOUSE} · <b>click</b> copper or a pad, here or on a face below, to light its net · <b>right-click</b> a part to hide it`,
    `${HINT_TOUCH} · <b>tap</b> copper or a pad, here or on a face below, to light its net · <b>hold</b> a part to hide it`);
  root.append(views, hint, info, row, hiddenBox);
  if (facesHere) root.append(facesHere);
  const help = [...MOVE,
    ['Light a net', 'Click its copper or a pad', 'Tap its copper or a pad', 'Here, on the faces below and in the schematic; a pad names its pin, or says it is wired to nothing. A tap takes what is within about 10 px of it. Click the bare board to clear it, or pick a net in the list.'],
    ['Look at a part', 'Double-click it', 'Double-tap it'],
    HIDE];
  const v = new View(host, { help });
  const T = B.thickness;
  const body = new THREE.Mesh(geoms[B.body], solid(B.colors.body));
  const copper = new THREE.Mesh(B.copper != null ? geoms[B.copper] : new THREE.BufferGeometry(), solid(B.colors.copper, 0.6));
  const dim = solid(B.colors.dim, 0.4);
  const silk = B.silk != null ? new THREE.Mesh(geoms[B.silk], solid(B.colors.silk, 0, { polygonOffsetFactor: -1, polygonOffsetUnits: -1 })) : null;
  body.userData = { board: true };
  copper.userData = { board: true, own: copper.material };
  if (silk) silk.userData.unpickable = true;
  v.scene.add(body, copper, ...(silk ? [silk] : []));
  const NET = cssv('--hw-net') || '#ff7a1a';
  const litMat = solid(NET, 0.2, { emissive: new THREE.Color(NET), emissiveIntensity: 0.55, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
  const nets = B.nets.map((n, k) => {
    if (n.mesh == null) return null;   // (a net with no copper: its pins only)
    const m = new THREE.Mesh(geoms[n.mesh], litMat);
    m.visible = false;   // drawn when lit; picked always
    m.userData = { net: k, pickHidden: true };
    v.scene.add(m);
    return m;
  });
  // the parts on it, where the design puts them, in the board's frame
  const parts = [];
  const look = { mode: 'solid' };
  const hidden = new Set();
  for (const on of B.parts || []) {
    const p = design.parts[on.part];
    if (!p || p.mesh == null) continue;
    const color = p.color || KIND_COLOR[p.kind] || '#9aa3a8';
    const g = p.pieces ? painted(p.mesh, color, p.pieces, geoms) : geoms[p.mesh];
    const own = p.pieces ? solid('#ffffff', 0.3, { vertexColors: true }) : solid(color, 0.3);
    const see = solid(color, 0, { transparent: true, opacity: 0.18, depthWrite: false });
    const grp = new THREE.Group();
    const mesh = new THREE.Mesh(g, own);
    mesh.userData = { part: on.part };
    const lines = new THREE.LineSegments(new THREE.EdgesGeometry(g, 25), lineMat(0.35));
    grp.add(mesh, lines);
    new THREE.Matrix4().set(...on.m).decompose(grp.position, grp.quaternion, grp.scale);
    v.scene.add(grp);
    v.pickable.push(mesh);
    parts.push({ grp, mesh, lines, own, see, index: on.part, name: p.name });
  }
  v.pickable.push(body, copper, ...nets.filter(Boolean));
  function paint() {
    for (const q of parts) {
      const mode = hidden.has(q.index) ? 'hidden' : look.mode;
      q.grp.visible = mode !== 'hidden';
      q.mesh.material = mode === 'see-through' ? q.see : q.own;
      q.mesh.renderOrder = q.lines.renderOrder = mode === 'see-through' ? 5 : 0;
      q.lines.material.opacity = mode === 'see-through' ? 0.2 : 0.35;
    }
    hiddenList(hiddenBox, [...hidden].map(i => [i, design.parts[i].name]), i => {
      if (i == null) hidden.clear(); else hidden.delete(i);
      paint();
    });
    v.dirty = true;
    Stage.request();
  }
  if (parts.length) row.append(seg('Parts on it', ['solid', 'see-through', 'hidden'], look.mode, m => { look.mode = m; paint(); }));

  // Each net's copper on each face, flat: the faces of its mesh that look straight up from the top or straight down
  // from the bottom, as triangles in the board's plan; what the pictures light, and what a tap on a picture finds.
  const flat = new Map();   // `${k}:${side}`: [[x0, y0, x1, y1, x2, y2], ...]
  function flatOf(k, side) {
    const key = `${k}:${side}`;
    if (flat.has(key)) return flat.get(key);
    const out = [];
    if (nets[k]) {
      const g = nets[k].geometry, P = g.attributes.position.array, I = g.index ? g.index.array : null;
      const n = I ? I.length : P.length / 3;
      for (let t = 0; t < n; t += 3) {
        const a = (I ? I[t] : t) * 3, b = (I ? I[t + 1] : t + 1) * 3, c = (I ? I[t + 2] : t + 2) * 3;
        const nz = (P[b] - P[a]) * (P[c + 1] - P[a + 1]) - (P[b + 1] - P[a + 1]) * (P[c] - P[a]);
        const zs = [P[a + 2], P[b + 2], P[c + 2]];
        if (side === 'top' ? nz > 1e-9 && Math.min(...zs) > T - 0.1 : nz < -1e-9 && Math.max(...zs) < 0.1)
          out.push([P[a], P[a + 1], P[b], P[b + 1], P[c], P[c + 1]]);
      }
    }
    flat.set(key, out);
    return out;
  }
  // What stands at a point of a face (board frame, mm), `tol` mm round it: the nearest of the pads (a net's or one
  // wired to nothing) and the nets' copper; a pad where both are under the point, as it names its pin.
  // {k: net index or -1, pin: "REF.PAD" or null}
  function at(x, y, side, tol) {
    let pad = null, dp = Infinity;
    for (const p of B.pads) {
      if (!p.pad || (p.side !== 'both' && p.side !== side)) continue;   // (a hole with no pad number is no pin)
      const d = Math.max(Math.abs(x - p.x) - p.w / 2, Math.abs(y - p.y) - p.h / 2, 0);
      if (d <= tol && d < dp) { dp = d; pad = p; }
    }
    let found = -1, dn = Infinity;
    B.nets.forEach((n, k) => {
      if (dn === 0) return;
      for (const t of flatOf(k, side)) {
        const d = triGap(x, y, t);
        if (d <= tol && d < dn) { dn = d; found = k; if (d === 0) break; }
      }
    });
    if (pad && dp <= dn) return { k: pad.net ? B.nets.findIndex(n => n.name === pad.net) : -1, pin: `${pad.ref}.${pad.pad}` };
    return { k: found, pin: null };
  }

  // the pin marker: a ring round the pad, on its face
  const ring = new THREE.Mesh(new THREE.RingGeometry(0.75, 1, 40), new THREE.MeshBasicMaterial({ color: NET,
    side: THREE.DoubleSide, depthTest: false, transparent: true }));
  ring.renderOrder = 20;
  ring.visible = false;
  v.scene.add(ring);
  let lit = { k: -1, pin: null };
  function show(k, pin) {
    lit = { k, pin };
    nets.forEach((m, j) => { if (m) m.visible = j === k; });
    copper.material = k >= 0 ? dim : copper.userData.own;
    netPick.value = k >= 0 ? String(k) : '';
    ring.visible = false;
    const pad = pin ? B.pads.find(p => `${p.ref}.${p.pad}` === pin) : null;
    if (k < 0 && !pad) info.textContent = '';
    else if (k < 0) info.innerHTML = `<b>${esc(pad.ref)} pad ${esc(pad.pad)}</b> · wired to nothing`;
    else {
      const n = B.nets[k];
      const pins = n.pins.map(p => p.replace('.', ' ')).join(', ');
      info.innerHTML = (pad ? `<b>${esc(pad.ref)} pad ${esc(pad.pad)}</b> on <b>${esc(n.name)}</b>` : `<b>${esc(n.name)}</b>`)
        + ` · ${n.pins.length} pin${n.pins.length === 1 ? '' : 's'}: ${esc(pins)}`;
    }
    if (pad) {
      const s = Math.max(pad.w, pad.h) / 2 + 0.35;
      ring.scale.set(s, s, 1);
      ring.position.set(pad.x, pad.y, pad.side === 'bottom' ? -0.03 : T + 0.03);
      ring.visible = true;
    }
    for (const f of faces) f.draw();
    v.dirty = true;
    Stage.request();
  }
  BUS.add(m => { if (m.board === B.name && m.from !== root) show(m.net == null ? -1 : B.nets.findIndex(n => n.name === m.net), m.pin); });
  const say = (k, pin) => light({ board: B.name, net: k >= 0 ? B.nets[k].name : null, pin, from: root });
  netPick.addEventListener('change', () => { const k = netPick.value === '' ? -1 : +netPick.value; show(k); say(k); });
  // A tap in 3D: where it meets the board (through the parts on it unless they are solid), or, near its edge or a
  // thin track, where a ray within REACH px of it does; what stands there, REACH px round it.
  v.onTap = (hits0, x, y) => {
    const through = hs => hs.find(h => h.object.userData.part == null || look.mode === 'solid');
    let hit = through(hits0);
    if (hit && hit.object.userData.part != null) return;   // a solid part: nothing to light
    const r = host.getBoundingClientRect();
    let netHit = hit && hit.object.userData.net != null ? hit : null;
    for (const rad of [4, 7, REACH]) {
      if (hit && netHit) break;
      for (let a = 0; a < 8; a++) {
        const h = through(v.pick(x + rad * Math.cos(a * Math.PI / 4), y + rad * Math.sin(a * Math.PI / 4)));
        if (!h || h.object.userData.part != null) continue;
        if (!hit) hit = h;
        if (!netHit && h.object.userData.net != null) netHit = h;
      }
    }
    if (!hit) { show(-1); say(-1); return; }
    const dist = v.camera.position.distanceTo(hit.point);
    const mmPerPx = 2 * dist * Math.tan(THREE.MathUtils.degToRad(v.camera.fov / 2)) / r.height;
    const side = hit.point.z > T / 2 ? 'top' : 'bottom';
    let got = at(hit.point.x, hit.point.y, side, REACH * mmPerPx);
    if (got.k < 0 && !got.pin && netHit) got = { k: netHit.object.userData.net, pin: null };
    show(got.k, got.pin);
    say(got.k, got.pin);
  };
  v.onDouble = hits => {
    const hit = hits.find(h => h.object.userData.part != null);
    if (!hit) return;
    const b = new THREE.Box3().setFromObject(hit.object);
    v.fly(v.aim(b, v.side(), 1.5));
  };
  v.onHold = hits => {
    const hit = hits.find(h => h.object.userData.part != null);
    if (!hit) return;
    hidden.add(hit.object.userData.part);
    paint();
  };

  // Its two faces, drawn (kicad.py face_svg): each a drawing of its own, zoomed and moved on its own; the lit net's
  // copper drawn over it and the pin ringed; a tap on one finds what is there, REACH px round it.
  const FACE_CSS = `
.nets path { fill: var(--hw-net, #ff7a1a); opacity: 0.92; }
.nets path.lit { visibility: visible; }
circle.pin { fill: none; stroke: var(--hw-net, #ff7a1a); stroke-width: 3px; vector-effect: non-scaling-stroke; }
.scale { fill: var(--hw-muted, #5b655f); font-family: system-ui, sans-serif; }
svg { cursor: crosshair; }`;
  const framed = [body, ...parts.map(q => q.grp)];
  const allBox = new THREE.Box3();
  for (const o of framed) allBox.expandByObject(o);
  const allSize = allBox.getSize(new THREE.Vector3());
  const faces = [];
  const facesBox = root.querySelector('.hw-faces');
  for (const fig of facesBox ? facesBox.querySelectorAll('figure[data-side]') : []) {
    const side = fig.dataset.side;
    const tpl = fig.querySelector('template');
    const content = tpl.content.cloneNode(true);
    const s = content.querySelector('svg');
    if (!s) continue;
    const mirror = s.dataset.mirror === '1';
    // a scale bar under the board, in the drawing's millimeters, so it stays true as it zooms; the 3D view's grid cell
    const [vx, vy, vw, vh] = s.getAttribute('viewBox').split(/[\s,]+/).map(Number);
    const cell = gridCell(Math.max(allSize.x, allSize.y)), fs = Math.max(vw, vh) * 0.035;
    s.setAttribute('viewBox', `${vx} ${vy} ${vw} ${vh + fs * 2}`);
    s.insertAdjacentHTML('beforeend', `<g class="scale"><rect x="${vx + fs}" y="${vy + vh + fs * 0.55}" width="${cell}" height="${fs * 0.3}"/>`
      + `<text x="${vx + fs * 1.6 + cell}" y="${vy + vh + fs * 1.05}" font-size="${fs}">${cell} mm</text></g>`);
    const ringEl = document.createElementNS(SVGNS, 'circle');
    ringEl.setAttribute('class', 'pin');
    ringEl.setAttribute('visibility', 'hidden');
    s.append(ringEl);
    const d = Drawing(content, { css: FACE_CSS, label: `The ${side} face of ${B.name}`, onTap: p => {
      const got = at(mirror ? -p.x : p.x, -p.y, side, REACH / d.pxPer());
      show(got.k, got.pin);
      say(got.k, got.pin);
    } });
    if (!d) continue;
    tpl.replaceWith(d.box);
    const f = {
      draw() {
        for (const q of d.shadow.querySelectorAll('.nets path')) q.classList.toggle('lit', +q.dataset.k === lit.k);
        const pad = lit.pin ? B.pads.find(p => `${p.ref}.${p.pad}` === lit.pin) : null;
        const here = pad && (pad.side === 'both' || pad.side === side);
        ringEl.setAttribute('visibility', here ? 'visible' : 'hidden');
        if (here) {
          ringEl.setAttribute('cx', String(mirror ? -pad.x : pad.x));
          ringEl.setAttribute('cy', String(-pad.y));
          ringEl.setAttribute('r', String(Math.max(pad.w, pad.h) / 2 + 0.35));
        }
      },
    };
    faces.push(f);
  }
  if (faces.length) facesBox.after(hintLine(`<b>Click</b> copper or a pad on a face to light its net · ${DRAW_MOUSE}`,
    `<b>Tap</b> copper or a pad on a face to light its net · ${DRAW_TOUCH}`));

  const boardBox = new THREE.Box3().setFromObject(body);
  v.reach = allBox.getSize(new THREE.Vector3()).length() * 4;
  v.ground(allBox);
  // framed tight round the board and what is on it, as the design's view frames the design
  v.frame(fitted(v, framed, V(0.35, -0.9, 1.6)));
  v.refit = () => v.frame(fitted(v, framed, v.side()));
  topB.addEventListener('click', () => v.fly(v.aim(boardBox, V(0, -0.02, 1), 0.95)));
  botB.addEventListener('click', () => v.fly(v.aim(boardBox, V(0, -0.02, -1), 0.95)));
  paint();
  return { root, v, name: B.name };
}

// How far a point stands from a triangle in the plan, mm: 0 inside it.
function triGap(x, y, t) {
  const [x0, y0, x1, y1, x2, y2] = t;
  const d0 = (x1 - x0) * (y - y0) - (y1 - y0) * (x - x0);
  const d1 = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1);
  const d2 = (x0 - x2) * (y - y2) - (y0 - y2) * (x - x2);
  if ((d0 >= 0 && d1 >= 0 && d2 >= 0) || (d0 <= 0 && d1 <= 0 && d2 <= 0)) return 0;
  const seg = (ax, ay, bx, by) => {
    const dx = bx - ax, dy = by - ay, l = dx * dx + dy * dy;
    const u = l ? Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / l)) : 0;
    return Math.hypot(x - ax - u * dx, y - ay - u * dy);
  };
  return Math.min(seg(x0, y0, x1, y1), seg(x1, y1, x2, y2), seg(x2, y2, x0, y0));
}

// ---- a drawing -------------------------------------------------------------------------------------------------
// An SVG held in a <template> beside its view, shown in a shadow root so its own styles stay inside it. In the page it
// stands at the page's width (at most `natural` times its own, for a drawing in pixels), in its own proportions, and
// scrolls with the page; it zooms in place by Ctrl + the wheel (a laptop's pinch), a pinch, or − and + above it,
// moves by a drag (one finger) once zoomed in, and fits again by a double click or Fit; ⤢ Full screen opens it
// over the whole window, where the wheel and a drag work on it alone. A tap, a click that did not drag, goes to `onTap(point in the drawing's
// own units, the elements under it)`.
const SVGNS = 'http://www.w3.org/2000/svg';
const DRAW_MOUSE = '<b>Ctrl + wheel</b> zooms · <b>drag</b> moves it once zoomed · <b>double-click</b> fits';
const DRAW_TOUCH = '<b>Pinch</b> zooms · <b>one finger</b> moves it once zoomed · <b>double-tap</b> fits';
const DRAW_HELP = '⤢ Full screen opens it over the whole window.';
function Drawing(content, { css = '', natural = 0, onTap = null, label = 'The drawing' } = {}) {
  const frame = el('div', { class: 'hw-dframe' });
  const stage = el('div', { class: 'hw-svghost' });
  frame.append(stage);
  const shadow = stage.attachShadow({ mode: 'open' });
  shadow.append(el('style', { text: 'svg { display: block; width: 100%; height: 100%; }' + css }), content);
  const svg = shadow.querySelector('svg');
  if (!svg) return null;
  const vb = svg.viewBox && svg.viewBox.baseVal;
  const base = vb && vb.width ? { x: vb.x, y: vb.y, w: vb.width, h: vb.height }
    : { x: 0, y: 0, w: parseFloat(svg.getAttribute('width')) || 100, h: parseFloat(svg.getAttribute('height')) || 100 };
  svg.removeAttribute('width');
  svg.removeAttribute('height');
  svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
  frame.style.aspectRatio = `${base.w} / ${base.h}`;
  const zout = el('button', { type: 'button', 'aria-label': 'Zoom out', title: 'Zoom out' }, '−');
  const zin = el('button', { type: 'button', 'aria-label': 'Zoom in', title: 'Zoom in' }, '+');
  const zfit = el('button', { type: 'button', title: 'Fit it again' }, 'Fit');
  const fullB = el('button', { type: 'button', class: 'hw-fullbtn', title: 'Open it over the whole window' }, '⤢ Full screen');
  const tools = el('span', { class: 'hw-dtools' }, zout, zin, zfit, fullB);
  const box = el('div', { class: 'hw-dbox' }, el('div', { class: 'hw-dstrip' }, tools), frame);   // its buttons above it
  if (natural) box.style.maxWidth = `${Math.round(base.w * natural)}px`;
  let cur = { ...base }, full = false;
  const zoomed = () => cur.w < base.w * 0.999;
  function set() {
    svg.setAttribute('viewBox', `${cur.x} ${cur.y} ${cur.w} ${cur.h}`);
    // at its fit, a finger scrolls the page past it; zoomed in, or full screen, it moves the drawing
    stage.style.touchAction = full || zoomed() ? 'none' : 'pan-y';
    stage.classList.toggle('hw-zoomed', full || zoomed());
    zfit.disabled = !zoomed();
  }
  const pxPer = () => { const m = svg.getScreenCTM(); return m ? Math.hypot(m.a, m.b) || 1 : 1; };
  function toUser(cx, cy) {
    const m = svg.getScreenCTM();
    return m ? new DOMPoint(cx, cy).matrixTransform(m.inverse()) : { x: 0, y: 0 };
  }
  // its middle stays in sight: it cannot be moved away
  function clamp() {
    if (!full && !zoomed()) { cur = { ...base }; return; }
    cur.x = Math.min(Math.max(cur.x, base.x - cur.w / 2), base.x + base.w - cur.w / 2);
    cur.y = Math.min(Math.max(cur.y, base.y - cur.h / 2), base.y + base.h - cur.h / 2);
  }
  function zoom(f, cx, cy) {
    const r = stage.getBoundingClientRect();
    if (cx == null) { cx = r.left + r.width / 2; cy = r.top + r.height / 2; }
    const p = toUser(cx, cy);
    const w = Math.max(base.w / 60, Math.min(base.w * (full ? 1.5 : 1), cur.w / f));
    const k = w / cur.w;
    cur = { x: p.x - (p.x - cur.x) * k, y: p.y - (p.y - cur.y) * k, w, h: cur.h * k };
    clamp();
    set();
  }
  function pan(dx, dy) {
    const s = pxPer();
    cur.x -= dx / s;
    cur.y -= dy / s;
    clamp();
    set();
  }
  const fit = () => { cur = { ...base }; set(); };
  zin.addEventListener('click', () => zoom(1.5));
  zout.addEventListener('click', () => zoom(1 / 1.5));
  zfit.addEventListener('click', fit);
  stage.addEventListener('wheel', e => {
    if (!full && !(e.ctrlKey || e.metaKey)) return;   // the page scrolls
    e.preventDefault();
    zoom(Math.exp(-e.deltaY * (Math.abs(e.deltaY) < 40 ? 0.012 : 0.002)), e.clientX, e.clientY);
  }, { passive: false });
  const live = new Map();
  let moved = 0;
  stage.addEventListener('pointerdown', e => {
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    live.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (live.size === 1) moved = 0;
  });
  stage.addEventListener('pointermove', e => {
    const p = live.get(e.pointerId);
    if (!p) return;
    const dx = e.clientX - p.x, dy = e.clientY - p.y;
    if (live.size === 1) {
      if (full || zoomed()) pan(dx, dy);
    } else if (live.size === 2) {
      const other = [...live.entries()].find(([id]) => id !== e.pointerId)[1];
      const d0 = Math.hypot(p.x - other.x, p.y - other.y), d1 = Math.hypot(e.clientX - other.x, e.clientY - other.y);
      const mx = (e.clientX + other.x) / 2, my = (e.clientY + other.y) / 2;
      if (d0 > 0) zoom(d1 / d0, mx, my);
      pan(dx / 2, dy / 2);
    }
    moved += Math.hypot(dx, dy);
    p.x = e.clientX;
    p.y = e.clientY;
  });
  const up = e => live.delete(e.pointerId);
  stage.addEventListener('pointerup', up);
  stage.addEventListener('pointercancel', up);
  stage.addEventListener('click', e => { if (moved <= 6 && onTap) onTap(toUser(e.clientX, e.clientY), e.composedPath()); });
  stage.addEventListener('dblclick', e => { e.preventDefault(); fit(); });

  // ---- full screen: over the whole window
  const fsTools = el('span', { class: 'hw-dtools' });
  const shut = el('button', { type: 'button', 'aria-label': 'Close full screen' }, '✕ Close');
  const fsInfo = el('span', { class: 'hw-netinfo' });
  const fsStage = el('div', { class: 'hw-fsstage' });
  const overlay = el('div', { class: 'hw-root hw-fs', role: 'dialog', 'aria-label': `${label}, full screen`, hidden: '' },
    el('div', { class: 'hw-fsbar' }, fsTools, fsInfo, el('span', { style: 'flex:1' }), shut), fsStage);
  document.body.append(overlay);
  function openFull() {
    full = true;
    overlay.hidden = false;
    fsStage.append(stage);
    fsTools.append(zout, zin, zfit);
    document.documentElement.style.overflow = 'hidden';
    fit();
    shut.focus();
  }
  function closeFull() {
    full = false;
    overlay.hidden = true;
    frame.append(stage);
    tools.prepend(zout, zin, zfit);
    document.documentElement.style.overflow = '';
    fit();
    fullB.focus();
  }
  fullB.addEventListener('click', openFull);
  shut.addEventListener('click', closeFull);
  addEventListener('keydown', e => { if (full && e.key === 'Escape') closeFull(); });
  set();
  return { box, svg, shadow, fsInfo, pxPer, base };
}

// A drawing on its own (a board's schematic, a figure): what it marks with data-net="NET" (a wire, a label) or
// data-pin="REF.PAD" (a pin, its number; pads of a group in one, a space between) lights on a tap, everything on that
// net, and the board's 3D view and faces light it too (data-board on the view names the board).
const SVG_LIT = `
[data-net], [data-pin] { cursor: pointer; }
.hw-on [data-net]:not(.hw-lit):not(.hw-pinlit) { opacity: 0.3; }
.hw-lit, .hw-lit * { stroke: var(--hw-net, #ff7a1a) !important; }
text.hw-lit, .hw-lit text, text.hw-pinlit, .hw-pinlit text { fill: var(--hw-net, #ff7a1a) !important; stroke: none !important; font-weight: 700; }
.hw-pinlit, .hw-pinlit * { stroke: var(--hw-net, #ff7a1a) !important; stroke-width: 3 !important; }`;
function SvgView(root) {
  root.classList.add('hw-root', 'hw-figure');
  const tpl = root.querySelector('template');
  const content = tpl.content.cloneNode(true);
  const board = root.dataset.board || null;
  const marks = content.querySelector('[data-net], [data-pin]') != null;
  let shadow = null, svg = null;
  // (a crop of a document is drawn in its points, `data-natural` px each at most; a drawing made in pixels, 1.25)
  const natural = +root.dataset.natural || 1.25;
  const label = root.dataset.label || (board ? `The schematic of ${board}` : 'The drawing');
  const d = Drawing(content, { css: SVG_LIT, natural, label,
    onTap: (p, path) => {
      if (!marks) return;
      let net = null, pin = null;
      for (const n of path) {
        if (!(n instanceof Element)) continue;
        if (!pin && n.dataset && n.dataset.pin) pin = n.dataset.pin;
        if (!net && n.dataset && n.dataset.net) net = n.dataset.net;
        if (n === svg) break;
      }
      pin = pin ? pin.split(/\s+/)[0] : null;   // (a group of pads, "J1.A4 J1.B9": the first stands for it)
      if (!net && pin) { const q = shadow.querySelector(`[data-pin~="${CSS.escape(pin)}"][data-net]`); if (q) net = q.dataset.net; }
      show(net, pin);
      light({ board, net, pin, from: root });
    } });
  if (!d) return null;
  ({ shadow, svg } = d);
  const tapWords = marks ? '<b>%</b> a wire, a label or a pin to light its net' + (board ? ', on the board too' : '') + ' · ' : '';
  const hint = hintLine(tapWords.replace('%', 'Click') + DRAW_MOUSE, tapWords.replace('%', 'Tap') + DRAW_TOUCH);
  hint.style.margin = '0';
  const info = marks ? el('p', { class: 'hw-netinfo' }) : null;
  tpl.after(el('div', { class: 'hw-svgpage' }, d.box), hint, ...(info ? [info] : []));
  function show(net, pin) {
    for (const q of shadow.querySelectorAll('.hw-lit, .hw-pinlit')) q.classList.remove('hw-lit', 'hw-pinlit');
    svg.classList.toggle('hw-on', !!(net || pin));
    if (net) for (const q of shadow.querySelectorAll(`[data-net="${CSS.escape(net)}"]`)) q.classList.add('hw-lit');
    if (pin) for (const q of shadow.querySelectorAll(`[data-pin~="${CSS.escape(pin)}"]`)) q.classList.add('hw-pinlit');
    const words = net ? (pin ? `<b>${esc(pin.replace('.', ' pin '))}</b> on <b>${esc(net)}</b>` : `<b>${esc(net)}</b>`)
      : pin ? `<b>${esc(pin.replace('.', ' pin '))}</b> · wired to nothing` : '';
    if (info) info.innerHTML = words;
    d.fsInfo.innerHTML = words;
  }
  if (marks) BUS.add(m => { if (m.from !== root && (!board || m.board === board)) show(m.net, m.pin); });
  return { root };
}

// ---- every board in one view -----------------------------------------------------------------------------------
// A design with more than one board shows them one at a time (hwkit:boards): a bar under the 3D view, ‹ › and a picker
// of every board, switches the 3D view, the faces and the schematic to that board, as the part view goes from part to
// part. Each board keeps where it was turned and what was lit.
function BoardsView(root, design) {
  const sets = [...root.querySelectorAll(':scope > .hw-boardset')];
  if (sets.length < 2) return null;
  const pick = el('select', { 'aria-label': 'Go to a board' }, ...sets.map((s, i) => el('option', { value: String(i), text: s.dataset.key })));
  const prev = el('button', { type: 'button', class: 'hw-move', 'aria-label': 'Previous board' }, '‹');
  const next = el('button', { type: 'button', class: 'hw-move', 'aria-label': 'Next board' }, '›');
  const about = el('div', { class: 'hw-pmeta' });
  const bar = el('div', { class: 'hw-bar hw-boardbar' }, el('div', { class: 'hw-nav hw-nav3' }, prev, pick, next), about);
  let at = 0;
  function go(i) {
    at = (i + sets.length) % sets.length;
    sets.forEach((s, j) => { s.hidden = j !== at; });
    pick.value = String(at);
    const views = sets[at].querySelector('.hw-board .hw-views');
    if (views) views.after(bar);
    const name = sets[at].dataset.key;
    const p = design && design.parts.find(q => q.name === name && q.kind === 'board');
    about.innerHTML = `<strong>${esc(name)}</strong> · board ${at + 1} of ${sets.length}${p && p.notes ? ` · ${esc(p.notes)}` : ''}`;
    Stage.request(true);
  }
  pick.addEventListener('change', () => go(+pick.value));
  prev.addEventListener('click', () => go(at - 1));
  next.addEventListener('click', () => go(at + 1));
  go(0);
  return { root, go };
}

// ---- the documents --------------------------------------------------------------------------------------------
// The parts' documents (refs.py), each folded: a PDF kept beside the page (refs/) is shown page by page in a box that
// scrolls, the first time its fold opens: pdf.js from cdnjs, loaded then, and run in the page itself (its worker's
// script loaded as a plain one, so no worker has to start from another site). Page, − and + to zoom, Fit, and a link
// that opens it in a tab of its own, where the browser's viewer has the rest. A link to #ref-NAME opens that fold.
const PDFJS = ['https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js',
               'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js'];
// what a document may need besides (an Asian font's character maps, the standard fonts), which cdnjs does not serve
const PDFJS_DATA = 'https://cdn.jsdelivr.net/npm/pdfjs-dist@3.11.174/';
let pdfjsLoad = null;
function pdfjs() {
  if (!pdfjsLoad) {
    pdfjsLoad = PDFJS.reduce((p, src) => p.then(() => new Promise((ok, no) => {
      const s = el('script', { src });
      s.onload = ok;
      s.onerror = () => no(new Error(`pdf.js did not load from ${new URL(src).host}`));
      document.head.append(s);
    })), Promise.resolve()).then(() => {
      window.pdfjsLib.GlobalWorkerOptions.workerSrc = PDFJS[1];
      return window.pdfjsLib;
    });
    pdfjsLoad.catch(() => { pdfjsLoad = null; });   // (tried again on the next fold opened)
  }
  return pdfjsLoad;
}

function PdfView(box) {
  const src = box.dataset.src;
  const num = el('input', { type: 'number', min: '1', value: '1', 'aria-label': 'Page', inputmode: 'numeric' });
  const of = el('span', { class: 'hw-dim' });
  const zout = el('button', { type: 'button', 'aria-label': 'Zoom out' }, '−');
  const zin = el('button', { type: 'button', 'aria-label': 'Zoom in' }, '+');
  const zfit = el('button', { type: 'button' }, 'Fit');
  const open = el('a', { href: src, target: '_blank', rel: 'noopener', class: 'hw-btnlink' }, 'Open in a new tab');
  const scroller = el('div', { class: 'hw-pdfpages', tabindex: '0' });
  const said = el('p', { class: 'hw-dim', text: 'Loading the document…' });
  box.append(el('div', { class: 'hw-pdfbar' }, el('label', {}, 'Page ', num, of), zout, zin, zfit, open), scroller, said);
  let doc = null, zoom = 1;
  const pages = [];
  const seen = new Set();
  const width = () => Math.max(120, (scroller.clientWidth - 16) * zoom);
  function place(p) {
    const w = width();
    p.slot.style.width = `${w}px`;
    p.slot.style.height = `${w * p.aspect}px`;
  }
  async function draw(p) {
    const w = width();
    if (p.drawn === w) return;
    p.drawn = w;
    if (p.task) p.task.cancel();
    try {
      const page = await doc.getPage(p.n);
      const one = page.getViewport({ scale: 1 });
      p.aspect = one.height / one.width;
      place(p);
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const scale = Math.min(w * dpr, 4096) / one.width;
      const vp = page.getViewport({ scale });
      const c = p.canvas;
      c.width = Math.round(vp.width);
      c.height = Math.round(vp.height);
      p.task = page.render({ canvasContext: c.getContext('2d'), viewport: vp });
      await p.task.promise;
    } catch (e) {
      if (!e || e.name !== 'RenderingCancelledException') console.error(e);
    }
  }
  function rezoom(f) {
    const top = scroller.scrollTop / Math.max(1, scroller.scrollHeight);
    zoom = f == null ? 1 : Math.max(0.5, Math.min(4, zoom * f));
    for (const p of pages) { place(p); p.drawn = 0; }
    scroller.scrollTop = top * scroller.scrollHeight;
    for (const p of pages) if (seen.has(p)) draw(p);
  }
  zin.addEventListener('click', () => rezoom(1.25));
  zout.addEventListener('click', () => rezoom(0.8));
  zfit.addEventListener('click', () => rezoom(null));
  num.addEventListener('change', () => {
    const p = pages[Math.max(1, Math.min(pages.length, +num.value || 1)) - 1];
    if (p) scroller.scrollTop = p.slot.offsetTop - scroller.offsetTop;
  });
  scroller.addEventListener('scroll', () => {
    const y = scroller.scrollTop + scroller.clientHeight / 3;
    const p = pages.find(q => q.slot.offsetTop - scroller.offsetTop + q.slot.offsetHeight > y);
    if (p && document.activeElement !== num) num.value = String(p.n);
  }, { passive: true });
  pdfjs().then(lib => lib.getDocument({ url: src, isEvalSupported: false, cMapUrl: `${PDFJS_DATA}cmaps/`, cMapPacked: true,
    standardFontDataUrl: `${PDFJS_DATA}standard_fonts/` }).promise).then(async d => {
    doc = d;
    of.textContent = ` of ${d.numPages}`;
    num.max = String(d.numPages);
    const first = (await d.getPage(1)).getViewport({ scale: 1 });
    const watch = new IntersectionObserver(es => {
      for (const e of es) {
        const p = pages[+e.target.dataset.i];
        if (e.isIntersecting) { seen.add(p); draw(p); } else seen.delete(p);
      }
    }, { root: scroller, rootMargin: '400px 0px' });
    for (let n = 1; n <= d.numPages; n++) {
      const p = { n, aspect: first.height / first.width, canvas: el('canvas'), drawn: 0, task: null };
      p.slot = el('div', { class: 'hw-pdfslot', 'data-i': String(n - 1) }, p.canvas);
      pages.push(p);
      scroller.append(p.slot);
      place(p);
      watch.observe(p.slot);
    }
    new ResizeObserver(() => { if (zoom === 1) rezoom(null); }).observe(scroller);
    said.remove();
  }).catch(e => {
    said.textContent = `It could not be shown here (${e && e.message ? e.message : e}): open it in a new tab.`;
  });
}

function Refs() {
  // a PDF is loaded the first time its fold opens
  for (const box of document.querySelectorAll('.hw-pdf[data-src]')) {
    const fold = box.closest('details');
    const start = () => { if (!box.dataset.on) { box.dataset.on = '1'; PdfView(box); } };
    if (!fold || fold.open) start();
    else fold.addEventListener('toggle', () => { if (fold.open) start(); });
  }
  // #ref-NAME: that part's documents, unfolded
  function follow() {
    const id = decodeURIComponent(location.hash.slice(1));
    if (!/^ref-/.test(id)) return;
    const t = document.getElementById(id);
    if (!t) return;
    for (let e = t; e; e = e.parentElement) if (e.tagName === 'DETAILS') e.open = true;
    t.scrollIntoView({ block: 'start' });
  }
  follow();
  addEventListener('hashchange', follow);
}

// A drawing inside a fold that is shut starts when the fold first opens: what it shows (a crop of a document, a
// picture) is fetched only then.
function whenOpen(r, start) {
  const shut = [];
  for (let e = r.parentElement; e; e = e.parentElement) if (e.tagName === 'DETAILS' && !e.open) shut.push(e);
  if (!shut.length) return start();
  let done = false;
  const go = () => { if (!done && shut.every(e => e.open)) { done = true; start(); } };
  for (const e of shut) e.addEventListener('toggle', go);
}

// ---- the copy to read offline ----------------------------------------------------------------------------------
// The button under the title packs the pages that open from disk, and the documents they show, as a .zip, and hands it
// to the reader. The page names each file of it (data-files: [its path in the .zip, where it is beside the page]) and
// fetches them; a host that keeps its pages from downloading (claude.ai's artifacts) takes the .zip through its own
// save (its `downloads` capability, declared when the page is published), anywhere else the browser downloads it. A
// page opened from disk cannot fetch: the link there is the .zip built beside it.
const CRC32 = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; }
  return t;
})();
function crc32(b) {
  let c = 0xffffffff;
  for (let i = 0; i < b.length; i++) c = CRC32[(c ^ b[i]) & 255] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}
async function deflated(b) {   // (raw deflate where the browser has it; else the file goes in as it is)
  try {
    return new Uint8Array(await new Response(new Blob([b]).stream().pipeThrough(new CompressionStream('deflate-raw'))).arrayBuffer());
  } catch (e) { return null; }
}
async function zipOf(files) {   // [[path, Uint8Array]] -> a .zip Blob
  const enc = new TextEncoder(), body = [], central = [];
  const now = new Date();
  const time = (now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1);
  const date = ((now.getFullYear() - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate();
  let at = 0;
  for (const [path, data] of files) {
    const name = enc.encode(path), crc = crc32(data);
    let packed = await deflated(data), method = 8;
    if (!packed || packed.length >= data.length) { packed = data; method = 0; }
    const head = new DataView(new ArrayBuffer(30));
    head.setUint32(0, 0x04034b50, true); head.setUint16(4, 20, true); head.setUint16(6, 0x0800, true);
    head.setUint16(8, method, true); head.setUint16(10, time, true); head.setUint16(12, date, true);
    head.setUint32(14, crc, true); head.setUint32(18, packed.length, true); head.setUint32(22, data.length, true);
    head.setUint16(26, name.length, true);
    body.push(head, name, packed);
    const c = new DataView(new ArrayBuffer(46));
    c.setUint32(0, 0x02014b50, true); c.setUint16(4, 20, true); c.setUint16(6, 20, true); c.setUint16(8, 0x0800, true);
    c.setUint16(10, method, true); c.setUint16(12, time, true); c.setUint16(14, date, true); c.setUint32(16, crc, true);
    c.setUint32(20, packed.length, true); c.setUint32(24, data.length, true); c.setUint16(28, name.length, true);
    c.setUint32(42, at, true);
    central.push(c, name);
    at += 30 + name.length + packed.length;
  }
  const size = central.reduce((n, x) => n + x.byteLength, 0);
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, files.length, true); end.setUint16(10, files.length, true);
  end.setUint32(12, size, true); end.setUint32(16, at, true);
  return new Blob([...body, ...central, end], { type: 'application/zip' });
}
async function packOffline(a) {   // the .zip the button names, packed from what stands beside the page
  const files = JSON.parse(a.dataset.files || '[]');
  const got = [];
  for (const [path, url] of files) {
    const r = await fetch(url);
    if (!r.ok) throw new Error(`${url}: ${r.status}`);
    got.push([path, new Uint8Array(await r.arrayBuffer())]);
  }
  return zipOf(got);
}
function Offline() {
  const a = document.querySelector('a.hw-offline');
  if (!a) return;
  const host = window.claude && typeof window.claude.use === 'function' ? window.claude : null;
  let saver = null;   // a promise of the host's save, or of null where it offers none
  if (host) { try { saver = Promise.resolve(host.use('downloads')).catch(() => null); } catch (e) { saver = null; } }
  const said = el('span', { class: 'hw-said' });
  a.after(said);
  const say = t => { said.textContent = t ? ' ' + t : ''; };
  a.addEventListener('click', async ev => {
    if (location.protocol === 'file:' || !a.dataset.files) return;   // (the .zip beside the page, by the link)
    ev.preventDefault();
    say('Packing it...');
    let blob;
    try { blob = await packOffline(a); }
    catch (e) {
      if (!host) { say(''); location.href = a.href; return; }   // (a host that serves the .zip beside the page)
      say(`It could not be packed here (${e.message}).`);
      return;
    }
    const d = saver && await Promise.race([saver, new Promise(r => setTimeout(() => r(null), 5000))]);
    if (d) {
      try {
        await d.save({ filename: a.getAttribute('download'), data: blob });
        say('Saved: unpack it, and open the guide in the folder.');
      } catch (e) { say(e && e.code === 'declined' ? '' : `It could not be saved here (${(e && (e.code || e.message)) || e}).`); }
      return;
    }
    if (host) { say('This view offers no download: open the page in a browser to save it.'); return; }
    const u = URL.createObjectURL(blob);
    const t = el('a', { href: u, download: a.getAttribute('download') });
    document.body.append(t);
    t.click();
    t.remove();
    setTimeout(() => URL.revokeObjectURL(u), 60000);
    say('');
  });
}
HW.packOffline = packOffline;   // (the tests unpack what it makes)

// ---- answers to the decisions ----------------------------------------------------------------------------------
// Under each decision a page offers (hwkit page), a choice among its options and a note; at the page's end anything
// else, and all of it as text, copied in one go, to paste into a message. What is chosen and written stays in this
// browser only, kept while the reader comes and goes (a draft: nothing is sent anywhere).
function Feedback() {
  const forms = [...document.querySelectorAll('fieldset.hw-choose')];
  const end = document.querySelector('.hw-feedback');
  if (!forms.length || !end) return;
  const key = `hwkit-answers:${location.pathname}:${document.title}`;
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(key) || '{}') || {}; } catch (e) { saved = {}; }
  const general = end.querySelector('textarea');
  const out = end.querySelector('pre');
  const said = end.querySelector('.hw-said');
  for (const f of forms) {
    const s = saved[f.dataset.q] || {};
    for (const r of f.querySelectorAll('input[type=radio]')) r.checked = r.value === s.choice;
    f.querySelector('textarea').value = s.note || '';
  }
  general.value = saved.general || '';
  function state() {
    const st = { general: general.value };
    for (const f of forms) {
      const r = f.querySelector('input[type=radio]:checked');
      st[f.dataset.q] = { choice: r ? r.value : '', note: f.querySelector('textarea').value };
    }
    return st;
  }
  function text() {
    const st = state();
    const lines = [`My answers on "${document.title}":`, ''];
    for (const f of forms) {
      const a = st[f.dataset.q];
      lines.push(`${f.dataset.q}. ${f.dataset.title}`);
      lines.push(`   Choice: ${a.choice || '(none yet)'}`);
      if (a.note.trim()) lines.push(...a.note.trim().split('\n').map((l, i) => (i ? '         ' : '   Note: ') + l));
    }
    if (st.general.trim()) lines.push('', 'Anything else:', st.general.trim());
    return lines.join('\n');
  }
  function update() {
    out.textContent = text();
    try { localStorage.setItem(key, JSON.stringify(state())); } catch (e) { /* kept for this visit only */ }
  }
  document.addEventListener('input', e => { if (e.target.closest('.hw-choose, .hw-feedback')) update(); });
  document.addEventListener('change', e => { if (e.target.closest('.hw-choose, .hw-feedback')) update(); });
  end.querySelector('.hw-copy').addEventListener('click', async () => {
    update();
    const t = text();
    try {
      await navigator.clipboard.writeText(t);
      said.textContent = 'Copied: paste it into a message.';
    } catch (e) {
      // where the clipboard is not offered, the text selected for a copy by hand
      const r = document.createRange();
      r.selectNodeContents(out);
      const sel = getSelection();
      sel.removeAllRanges();
      sel.addRange(r);
      let ok = false;
      try { ok = document.execCommand('copy'); } catch (e2) { ok = false; }
      said.textContent = ok ? 'Copied: paste it into a message.' : 'Selected below: copy it (Ctrl+C, or Copy on a phone).';
      out.closest('details').open = true;
    }
  });
  end.querySelector('.hw-clear').addEventListener('click', () => {
    for (const f of forms) {
      for (const r of f.querySelectorAll('input[type=radio]')) r.checked = false;
      f.querySelector('textarea').value = '';
    }
    general.value = '';
    said.textContent = 'Cleared.';
    update();
  });
  update();
}

// ---- the page ----------------------------------------------------------------------------------------------------
function fail(roots, text) {
  for (const r of roots) r.prepend(el('p', { class: 'hw-err', text }));
  document.documentElement.dataset.hwkitError = text;
  dispatchEvent(new CustomEvent('hwkit-error', { detail: text }));
}

async function boot() {
  try { Feedback(); } catch (e) { console.error(e); }   // (needs nothing loaded)
  try { Refs(); } catch (e) { console.error(e); }
  try { Offline(); } catch (e) { console.error(e); }
  const roots = [...document.querySelectorAll('[data-hw]')];
  if (!roots.length) return;
  for (const r of roots) if (r.dataset.hw === 'svg') whenOpen(r, () => SvgView(r));   // (needs nothing loaded)
  const three = roots.filter(r => r.dataset.hw !== 'svg');
  const sets = three.filter(r => r.dataset.hw === 'boards');
  if (!three.length) return;
  if (!window.THREE || !THREE.OrbitControls)
    return fail(three, 'three.js did not load from cdnjs.cloudflare.com and cdn.jsdelivr.net: this page needs the network for its 3D views.');
  if (!window.DecompressionStream)
    return fail(three, 'This browser cannot unpack the page\'s models (no DecompressionStream): open it in a current browser.');
  let D;
  try { D = JSON.parse(document.getElementById('hw-data').textContent); }
  catch (e) { return fail(three, 'This page holds no models: it is a template. Build it with hwkit page, viewer or compare.'); }
  const geoms = await Promise.all(D.meshes.map(unpack));
  Stage.init();
  const made = { design: [], board: [], compare: [] };
  for (const r of three) {
    const kind = r.dataset.hw;
    try {
      if (kind === 'design') made.design.push(DesignView(r, D.design, geoms, { mode: r.dataset.mode, dir: r.dataset.dir ? r.dataset.dir.split(',').map(Number) : null }));
      else if (kind === 'compare') made.compare.push(CompareView(r, D.compares[r.dataset.key], geoms));
      else if (kind === 'board') made.board.push(BoardView(r, D.boards[r.dataset.key], geoms, D.design));
      else continue;   // (a set of boards: below, once each board stands)
    } catch (e) {
      fail([r], `This view could not start: ${e.message}`);
      console.error(e);
    }
  }
  made.boards = sets.map(r => BoardsView(r, D.design)).filter(Boolean);
  HW.made = made;
  // the address: #part=NAME, #steps(=N), #view=X,Y,Z; again whenever it changes
  const main = made.design.find(d => !d.stepsOnly), stepsView = made.design.find(d => d.stepsOnly) || main;
  function follow(first) {
    const h = new URLSearchParams(location.hash.slice(1));
    const name = h.get('part');
    if (name && main && main.go(name, first)) { if (first) main.scrollTo(); return; }
    if (h.has('steps') && stepsView) { stepsView.stepTo(+h.get('steps') || 1, true); stepsView.scrollTo(); return; }
    if (h.has('view') && main) {
      const d = h.get('view').split(',').map(Number);
      if (d.length === 3 && d.every(Number.isFinite) && Math.hypot(d[0], d[1]) > 1e-3) { main.view(V(...d)); main.scrollTo(); }
    }
  }
  follow(true);
  addEventListener('hashchange', () => follow(false));
  Stage.request(true);
  if (main || made.design[0]) window.hwkit = (main || made.design[0]).film();
  dispatchEvent(new Event('hwkit'));
}

HW.boot = boot;
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => boot().catch(e => fail([...document.querySelectorAll('[data-hw]')], `The page could not start: ${e.message}`)));
else boot().catch(e => fail([...document.querySelectorAll('[data-hw]')], `The page could not start: ${e.message}`));
})();
