// Whitewater race course for three.js r128 (core only, global THREE). Plain script, no downloads.
//
// createRiverCourse(THREE) -> course. Everything is deterministic (own seeded PRNG).
// Frame: the river runs generally toward +X. lateral = +1 is the paddler's right (+Z when heading +X).
// yaw/pitch are meant for an object with rotation.order = 'YZX': rotation.set(0, yaw, pitch, 'YZX').
// The group must stay at the origin, untransformed (pointAt/groundHeight are in its coordinates).
// Call course.update(clock, dt) with the same clock (seconds) that you pass to pointAt.
function createRiverCourse(THREE) {
  'use strict';

  const L = 650;                 // centreline length, s = 0..1
  const S_MAX = 1.05;            // run-out pool
  const A0 = -130, A1 = 810;     // modelled arc range (scenic lead-in and run-out)
  const DROP_TOTAL = 42;         // height lost between s = 0 and s = 1
  const TAU = Math.PI * 2;

  const clamp = (v, a, b) => v < a ? a : (v > b ? b : v);
  const mix = (a, b, t) => a + (b - a) * t;
  const smooth = (a, b, v) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };

  function makeRng(seed) {
    let n = seed >>> 0;
    return function () {
      n = (n + 0x6D2B79F5) >>> 0;
      let t = n;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  const rng = makeRng(0x51EEA7);

  // ---------------------------------------------------------------- noise
  function hash2(ix, iz) {
    let h = (Math.imul(ix | 0, 374761393) + Math.imul(iz | 0, 668265263)) | 0;
    h = Math.imul(h ^ (h >>> 13), 1274126177);
    return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
  }
  function vnoise(x, z, period) {          // value noise 0..1, optionally tileable
    const ix = Math.floor(x), iz = Math.floor(z);
    let fx = x - ix, fz = z - iz;
    fx = fx * fx * (3 - 2 * fx); fz = fz * fz * (3 - 2 * fz);
    const w = i => period ? ((i % period) + period) % period : i;
    return mix(mix(hash2(w(ix), w(iz)), hash2(w(ix + 1), w(iz)), fx),
               mix(hash2(w(ix), w(iz + 1)), hash2(w(ix + 1), w(iz + 1)), fx), fz);
  }

  // ---------------------------------------------------------------- rapids
  const rapidDefs = [
    { name: 'Gatekeeper',      s0: 0.07, s1: 0.15,  power: 0.72, drops: [[0.50, 1.4]] },
    { name: 'The Staircase',   s0: 0.22, s1: 0.34,  power: 0.85, drops: [[0.18, 1.1], [0.40, 1.1], [0.62, 1.2], [0.84, 1.2]] },
    { name: "Otter's Elbow",   s0: 0.41, s1: 0.48,  power: 0.78, drops: [[0.52, 2.0]] },
    { name: 'Millstone Garden', s0: 0.55, s1: 0.66, power: 0.80, drops: [[0.30, 0.9], [0.72, 1.0]] },
    { name: 'The Throat',      s0: 0.72, s1: 0.80,  power: 0.92, drops: [[0.35, 1.5], [0.70, 1.5]] },
    { name: 'Last Laugh',      s0: 0.87, s1: 0.945, power: 1.00, drops: [[0.55, 2.5]] }
  ];
  const drops = [];
  rapidDefs.forEach(r => r.drops.forEach(d => drops.push({ a: (r.s0 + (r.s1 - r.s0) * d[0]) * L, h: d[1] })));

  function rapidEnv(a) {           // 0..1 how rapid-like the river is at arc distance a
    let e = 0;
    for (let i = 0; i < rapidDefs.length; i++) {
      const r = rapidDefs[i], a0 = r.s0 * L, a1 = r.s1 * L;
      e = Math.max(e, r.power * smooth(a0 - 9, a0 + 9, a) * (1 - smooth(a1 - 7, a1 + 13, a)));
    }
    return e;
  }

  // ---------------------------------------------------------------- centreline tables (1 unit steps)
  const N = A1 - A0 + 1;
  const cx = new Float64Array(N), cz = new Float64Array(N), hd = new Float64Array(N);
  const wy = new Float64Array(N), hwT = new Float64Array(N), ampT = new Float64Array(N), envT = new Float64Array(N);

  const headingAt = a => 0.55 * Math.sin(TAU * a / 262 + 0.7) + 0.27 * Math.sin(TAU * a / 147 + 2.1);
  {
    let x = 0, z = 0;
    for (let i = 0; i < N; i++) {
      const a = A0 + i;
      hd[i] = headingAt(a);
      if (i > 0) { const m = headingAt(a - 0.5); x += Math.cos(m); z += Math.sin(m); }
      cx[i] = x; cz[i] = z;
    }
    const ox = cx[-A0], oz = cz[-A0];
    for (let i = 0; i < N; i++) { cx[i] -= ox; cz[i] -= oz; }
  }
  {
    // water level: gentle in pools, steeper in rapids, plus short sharp drops
    const base = new Float64Array(N);
    for (let i = 1; i < N; i++) {
      const a = A0 + i - 0.5;
      let g = 0.018 + 0.062 * rapidEnv(a);
      if (a > L - 4) g = mix(g, 0.004, smooth(L - 4, L + 12, a));
      base[i] = base[i - 1] - g;
    }
    const dropAt = a => drops.reduce((s, d) => s + d.h * smooth(d.a - 2.6, d.a + 2.6, a), 0);
    const baseDrop = base[-A0] - base[L - A0];
    const dsum = dropAt(L) - dropAt(0);
    const k = (DROP_TOTAL - dsum) / baseDrop;     // scale the slopes so the total is exact
    const y0 = base[-A0] * k - dropAt(0);
    for (let i = 0; i < N; i++) wy[i] = (base[i] * k - dropAt(A0 + i)) - y0 + DROP_TOTAL;
  }
  for (let i = 0; i < N; i++) {
    const a = A0 + i, e = rapidEnv(a);
    envT[i] = e;
    hwT[i] = clamp(16.4 + 1.3 * Math.sin(a * 0.033 + 1.0) + 0.5 * Math.sin(a * 0.087) - 6.4 * e, 10.2, 18);
    let amp = 0.05 + 0.46 * e;
    drops.forEach(d => { const q = (a - d.a - 7) / 6.5; amp += 0.17 * d.h * Math.exp(-q * q); });
    ampT[i] = Math.min(amp, 0.92);
  }

  function look(arr, a) {
    const f = clamp(a - A0, 0, N - 1.000001), i = f | 0;
    return arr[i] + (arr[i + 1] - arr[i]) * (f - i);
  }
  function centre(a) {
    const h = look(hd, a), tx = Math.cos(h), tz = Math.sin(h);
    return { x: look(cx, a), z: look(cz, a), tx: tx, tz: tz, nx: -tz, nz: tx };
  }

  // ---------------------------------------------------------------- wave formula (GLSL twin below)
  function edgeFade(lat) { return 1 - 0.75 * smooth(0.7, 1.1, Math.abs(lat)); }
  function waveHeight(a, u, lat, amp, t) {
    const wob = 1 + 0.16 * Math.sin(t * 4.3 + a * 0.71 + u * 0.47);
    const cross = 0.72 + 0.28 * Math.cos(u * 0.36 + a * 0.083);
    const stand = Math.sin(a * 0.76 + 1.15 * Math.sin(u * 0.23 + a * 0.047) + 0.22 * Math.sin(t * 2.1 + u * 0.31));
    const chop = Math.sin(a * 0.93 + u * 0.71 - t * 5.2) * Math.sin(a * 0.41 - u * 0.97 - t * 2.6);
    const ripple = Math.sin(a * 0.88 - u * 0.52 - t * 6.1);
    return edgeFade(lat) * (amp * (stand * cross * wob + 0.22 * chop) + 0.035 * ripple);
  }
  const WAVE_GLSL = [
    'float waveH(float a, float u, float lat, float amp, float t) {',
    '  float fade = 1.0 - 0.75 * smoothstep(0.7, 1.1, abs(lat));',
    '  float wob = 1.0 + 0.16 * sin(t * 4.3 + a * 0.71 + u * 0.47);',
    '  float crs = 0.72 + 0.28 * cos(u * 0.36 + a * 0.083);',
    '  float stand = sin(a * 0.76 + 1.15 * sin(u * 0.23 + a * 0.047) + 0.22 * sin(t * 2.1 + u * 0.31));',
    '  float chop = sin(a * 0.93 + u * 0.71 - t * 5.2) * sin(a * 0.41 - u * 0.97 - t * 2.6);',
    '  float ripple = sin(a * 0.88 - u * 0.52 - t * 6.1);',
    '  return fade * (amp * (stand * crs * wob + 0.22 * chop) + 0.035 * ripple);',
    '}'
  ].join('\n');

  // ---------------------------------------------------------------- racing line
  function lineAtArc(a) {
    const e = look(envT, a);
    return clamp(0.43 * Math.sin(a * 0.061 + 0.4) * (0.45 + 0.6 * e) + 0.15 * Math.sin(a * 0.023 + 2.0), -0.6, 0.6);
  }

  // ---------------------------------------------------------------- terrain function
  const COARSE = 6;
  function nearest(x, z) {
    let best = 0, bd = Infinity;
    for (let i = 0; i < N; i += COARSE) {
      const dx = x - cx[i], dz = z - cz[i], d = dx * dx + dz * dz;
      if (d < bd) { bd = d; best = i; }
    }
    const lo = Math.max(0, best - COARSE), hi = Math.min(N - 2, best + COARSE);
    let rd = Infinity, ra = 0;
    for (let i = lo; i <= hi; i++) {
      const sx = cx[i + 1] - cx[i], sz = cz[i + 1] - cz[i];
      const t = clamp(((x - cx[i]) * sx + (z - cz[i]) * sz) / (sx * sx + sz * sz), 0, 1);
      const dx = x - cx[i] - sx * t, dz = z - cz[i] - sz * t, d = dx * dx + dz * dz;
      if (d < rd) { rd = d; ra = A0 + i + t; }
    }
    return { a: ra, d: Math.sqrt(rd) };
  }
  function broadLevel(x, z) {     // smooth valley floor level, no creases between bends
    let sw = 0, sy = 0;
    for (let i = 0; i < N; i += 10) {
      const dx = x - cx[i], dz = z - cz[i], q = dx * dx + dz * dz + 60;
      const w = 1 / (q * q * q);
      sw += w; sy += w * wy[i];
    }
    return sy / sw;
  }
  // e = distance outside the navigable edge. Below water inside, shingle, then valley side.
  const PROFILE = [[-30, -2.6], [-7, -2.2], [-3, -1.25], [-1, -0.55], [0, -0.15], [0.7, 0.36], [1.5, 0.8], [3.4, 1.35], [5.8, 2.3]];
  function bankProfile(e) {
    if (e >= 5.8) return 2.3 + 46 * (1 - Math.exp(-(e - 5.8) / 105));
    for (let i = 1; i < PROFILE.length; i++) {
      if (e <= PROFILE[i][0]) {
        const p = PROFILE[i - 1], q = PROFILE[i];
        return mix(p[1], q[1], clamp((e - p[0]) / (q[0] - p[0]), 0, 1));
      }
    }
    return 2.3;
  }
  function terrainInfo(x, z) {
    const n = nearest(x, z);
    const e = n.d - look(hwT, n.a);
    let level = look(wy, n.a);
    const far = smooth(5, 30, e);
    if (far > 0) level = mix(level, broadLevel(x, z), far);
    let y = level + bankProfile(e);
    y += (vnoise(x * 0.31, z * 0.31) - 0.5) * 0.3 * smooth(1.6, 4, e);
    y += (vnoise(x * 0.083 + 11, z * 0.083 + 5) - 0.42) * 3.2 * smooth(5, 18, e);
    y += (vnoise(x * 0.027 + 31, z * 0.027 + 17) - 0.45) * 15 * smooth(14, 65, e);
    return { y: y, e: e, a: n.a };
  }
  const groundHeight = (x, z) => terrainInfo(x, z).y;

  // ---------------------------------------------------------------- tileable noise texture
  function makeNoiseTexture() {
    const S = 256, data = new Uint8Array(S * S * 4);
    const octaves = (u, v, base, off) => {
      let s = 0, amp = 0.5, per = base, tot = 0;
      for (let o = 0; o < 4; o++) {
        s += amp * vnoise(u * per + off, v * per + off, per);
        tot += amp; amp *= 0.55; per *= 2;
      }
      return s / tot;
    };
    for (let j = 0; j < S; j++) {
      for (let i = 0; i < S; i++) {
        const u = i / S, v = j / S, k = (j * S + i) * 4;
        data[k] = clamp((octaves(u, v, 8, 0) - 0.5) * 1.7 + 0.5, 0, 1) * 255;
        data[k + 1] = clamp((octaves(u, v, 16, 3) - 0.5) * 1.8 + 0.5, 0, 1) * 255;
        data[k + 2] = clamp((octaves(u, v, 4, 5) - 0.5) * 1.7 + 0.5, 0, 1) * 255;
        data[k + 3] = 255;
      }
    }
    const tex = new THREE.DataTexture(data, S, S, THREE.RGBAFormat);
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.magFilter = THREE.LinearFilter;
    tex.minFilter = THREE.LinearMipmapLinearFilter;
    tex.generateMipmaps = true;
    tex.anisotropy = 4;
    tex.needsUpdate = true;
    return tex;
  }
  const noiseTex = makeNoiseTexture();

  // grey grain for the ground, kept near white so vertex colours stay true
  function makeGrainTexture() {
    const S = 256, data = new Uint8Array(S * S * 4);
    for (let j = 0; j < S; j++) {
      for (let i = 0; i < S; i++) {
        const k = (j * S + i) * 4;
        const v = 0.45 * vnoise(i / 16, j / 16, 16) + 0.3 * vnoise(i / 4, j / 4, 64) + 0.25 * hash2(i, j);
        const g = clamp(0.9 + (v - 0.5) * 0.75, 0, 1) * 255;
        data[k] = data[k + 1] = data[k + 2] = g; data[k + 3] = 255;
      }
    }
    const tex = new THREE.DataTexture(data, S, S, THREE.RGBAFormat);
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.magFilter = THREE.LinearFilter;
    tex.minFilter = THREE.LinearMipmapLinearFilter;
    tex.generateMipmaps = true;
    tex.needsUpdate = true;
    return tex;
  }

  const group = new THREE.Group();
  group.name = 'riverCourse';

  // split a (cols x rows) grid into a few meshes so the off-screen parts get culled
  function addGrid(name, cols, rows, attrs, material, chunks, receive) {
    const out = [];
    const per = Math.ceil((cols - 1) / chunks);
    for (let c = 0; c < chunks; c++) {
      const i0 = c * per, i1 = Math.min(cols - 1, i0 + per);
      if (i1 <= i0) break;
      const w = i1 - i0 + 1, geo = new THREE.BufferGeometry();
      Object.keys(attrs).forEach(key => {
        const at = attrs[key];
        geo.setAttribute(key, new THREE.BufferAttribute(
          at.data.slice(i0 * rows * at.size, (i1 + 1) * rows * at.size), at.size));
      });
      const idx = new Uint16Array((w - 1) * (rows - 1) * 6);
      let p = 0;
      for (let i = 0; i < w - 1; i++) {
        for (let j = 0; j < rows - 1; j++) {
          const a = i * rows + j, b = a + rows, d = a + 1, e = b + 1;
          idx[p++] = a; idx[p++] = d; idx[p++] = b;
          idx[p++] = b; idx[p++] = d; idx[p++] = e;
        }
      }
      geo.setIndex(new THREE.BufferAttribute(idx, 1));
      geo.computeBoundingSphere();
      const mesh = new THREE.Mesh(geo, material);
      mesh.name = name + c;
      mesh.receiveShadow = receive;
      group.add(mesh);
      out.push(mesh);
    }
    return out;
  }

  // ---------------------------------------------------------------- terrain mesh
  {
    const STEP = 2.5;
    const cols = Math.floor((A1 - A0) / STEP) + 1;
    const OUT = [0, 0.7, 1.5, 3.4, 5.8, 9, 13, 18, 24, 31, 39, 48, 58, 70, 84, 100, 125, 185];
    const BED = [-0.75, -0.4, 0, 0.4, 0.75];
    const lanes = [];
    for (let j = OUT.length - 1; j >= 0; j--) lanes.push({ side: -1, e: OUT[j] });
    BED.forEach(f => lanes.push({ f: f }));
    for (let j = 0; j < OUT.length; j++) lanes.push({ side: 1, e: OUT[j] });
    const rows = lanes.length;
    const pos = new Float32Array(cols * rows * 3), nor = new Float32Array(cols * rows * 3);
    const col = new Float32Array(cols * rows * 3), uv = new Float32Array(cols * rows * 2);
    const info = new Array(cols * rows);

    for (let i = 0; i < cols; i++) {
      const a = A0 + i * STEP, c = centre(a), hw = look(hwT, a);
      for (let j = 0; j < rows; j++) {
        const ln = lanes[j];
        let x, z;
        if (ln.f !== undefined) {
          x = c.x + c.nx * hw * ln.f; z = c.z + c.nz * hw * ln.f;
        } else {
          // perpendicular near the water; further out the extra distance goes straight along +/-Z,
          // so rows never fold over on the inside of a bend
          const off = hw + ln.e, g = off <= 18 ? off : 18 + 8 * (1 - Math.exp(-(off - 18) / 8));
          x = c.x + ln.side * c.nx * g;
          z = c.z + ln.side * (c.nz * g + off - g);
        }
        const t = terrainInfo(x, z), v = i * rows + j;
        info[v] = t;
        pos[v * 3] = x; pos[v * 3 + 1] = t.y; pos[v * 3 + 2] = z;
        uv[v * 2] = x / 11; uv[v * 2 + 1] = z / 11;
      }
    }
    for (let i = 0; i < cols; i++) {
      for (let j = 0; j < rows; j++) {
        const v = i * rows + j;
        const p = (ii, jj) => (clamp(ii, 0, cols - 1) * rows + clamp(jj, 0, rows - 1)) * 3;
        const a0 = p(i - 1, j), a1 = p(i + 1, j), b0 = p(i, j - 1), b1 = p(i, j + 1);
        const ux = pos[a1] - pos[a0], uy = pos[a1 + 1] - pos[a0 + 1], uz = pos[a1 + 2] - pos[a0 + 2];
        const vx = pos[b1] - pos[b0], vy = pos[b1 + 1] - pos[b0 + 1], vz = pos[b1 + 2] - pos[b0 + 2];
        let nx = vy * uz - vz * uy, ny = vz * ux - vx * uz, nz = vx * uy - vy * ux;
        const len = Math.hypot(nx, ny, nz) || 1;
        nx /= len; ny /= len; nz /= len;
        nor[v * 3] = nx; nor[v * 3 + 1] = ny; nor[v * 3 + 2] = nz;

        const x = pos[v * 3], z = pos[v * 3 + 2], e = info[v].e;
        const n1 = vnoise(x * 0.12 + 3, z * 0.12 + 9), n2 = vnoise(x * 0.43, z * 0.43), n3 = vnoise(x * 0.035 + 7, z * 0.035);
        let r, g, b;
        const set = (R, G, B, t) => { r = mix(r, R, t); g = mix(g, G, t); b = mix(b, B, t); };
        r = 0.13; g = 0.14; b = 0.10;                                            // river bed
        set(0.25, 0.23, 0.19, smooth(-0.4, 0.3, e));                             // wet stones
        set(0.54 + 0.12 * (n2 - 0.5), 0.50 + 0.12 * (n2 - 0.5), 0.43 + 0.1 * (n2 - 0.5), smooth(0.8, 1.8, e)); // dry shingle
        const veg = smooth(2.8, 6.2, e + (n1 - 0.5) * 4.5);
        set(mix(0.22, 0.38, n3), mix(0.36, 0.43, n3), mix(0.12, 0.17, n3), veg);  // grass
        set(0.18, 0.29, 0.11, veg * smooth(0.5, 0.75, n1));                       // darker growth
        set(0.37, 0.27, 0.16, veg * smooth(0.62, 0.8, n2 * 0.55 + n3 * 0.45));    // bare earth
        set(0.42, 0.40, 0.37, smooth(3, 8, e) * smooth(0.18, 0.36, 1 - ny));      // rock outcrops
        const sh = 0.92 + 0.16 * n2;
        col[v * 3] = r * sh; col[v * 3 + 1] = g * sh; col[v * 3 + 2] = b * sh;
      }
    }
    const mat = new THREE.MeshStandardMaterial({ vertexColors: true, map: makeGrainTexture(), roughness: 0.97, metalness: 0 });
    addGrid('riverTerrain', cols, rows, {
      position: { data: pos, size: 3 }, normal: { data: nor, size: 3 },
      color: { data: col, size: 3 }, uv: { data: uv, size: 2 }
    }, mat, 5, true);
  }

  // ---------------------------------------------------------------- boulders (placement)
  function rockGeometry(detail, seed, jag) {
    const t = (1 + Math.sqrt(5)) / 2;
    const V = [[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t],
               [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]];
    const F = [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2],
               [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5],
               [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]];
    const unit = p => { const l = Math.hypot(p[0], p[1], p[2]); return [p[0] / l, p[1] / l, p[2] / l]; };
    let tris = F.map(f => f.map(i => unit(V[i])));
    for (let d = 0; d < detail; d++) {
      const next = [];
      tris.forEach(f => {
        const m = [0, 1, 2].map(k => unit([0, 1, 2].map(c => f[k][c] + f[(k + 1) % 3][c])));
        next.push([f[0], m[0], m[2]], [m[0], f[1], m[1]], [m[2], m[1], f[2]], [m[0], m[1], m[2]]);
      });
      tris = next;
    }
    const pos = new Float32Array(tris.length * 9);
    let k = 0, maxXZ = 0;
    tris.forEach(f => f.forEach(p => {
      // displacement depends only on the direction, so shared corners stay welded
      const n = vnoise(p[0] * 1.7 + seed, p[1] * 1.7 + p[2] * 2.3) - 0.5;
      const m = vnoise(p[2] * 3.4 + seed * 2, p[0] * 3.1 - p[1] * 2.7) - 0.5;
      let r = 1 + jag * (n * 1.2 + m * 0.55);
      const x = p[0] * r, y = clamp(p[1] * r, -0.8, 0.78), z = p[2] * r;
      pos[k++] = x; pos[k++] = y; pos[k++] = z;
      maxXZ = Math.max(maxXZ, Math.hypot(x, z));
    }));
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    geo.computeVertexNormals();           // non-indexed: faceted
    geo.computeBoundingSphere();
    geo.userData = { maxXZ: maxXZ };
    return geo;
  }
  const rockGeos = [rockGeometry(2, 1.3, 0.55), rockGeometry(2, 7.9, 0.68), rockGeometry(2, 15.2, 0.48)];

  // racing line sampled in world space for the clearance test
  const linePts = [];
  for (let a = A0; a <= A1; a += 0.5) {
    const c = centre(a), u = lineAtArc(a) * look(hwT, a);
    linePts.push({ a: a, x: c.x + c.nx * u, z: c.z + c.nz * u });
  }
  function lineClearance(x, z, a) {
    let m = Infinity;
    const i0 = Math.max(0, Math.floor((a - 30 - A0) * 2)), i1 = Math.min(linePts.length - 1, Math.ceil((a + 30 - A0) * 2));
    for (let i = i0; i <= i1; i++) m = Math.min(m, Math.hypot(x - linePts[i].x, z - linePts[i].z));
    return m;
  }

  const boulders = [];                    // {x, y, z, r (horizontal reach), a, u}
  const bankGeos = [rockGeometry(1, 1.3, 0.55), rockGeometry(1, 7.9, 0.68), rockGeometry(1, 15.2, 0.48)];
  const rockInst = [[], [], []], bankInst = [[], [], []];
  function tryRock(a, u, size, gap, inWater) {
    const v = (rng() * 3) | 0, c = centre(a);
    const sx = size * (0.85 + rng() * 0.35), sz = size * (0.8 + rng() * 0.3), sy = size * (0.62 + rng() * 0.35);
    const reach = rockGeos[v].userData.maxXZ * Math.max(sx, sz);
    const x = c.x + c.nx * u, z = c.z + c.nz * u;
    if (lineClearance(x, z, a) - reach < 3.8) return false;
    for (let i = 0; i < boulders.length; i++) {
      if (Math.hypot(x - boulders[i].x, z - boulders[i].z) < (reach + boulders[i].r) * gap) return false;
    }
    const y = inWater ? look(wy, a) - sy * (0.12 + rng() * 0.16) : groundHeight(x, z) + sy * 0.12;
    const b = { x: x, y: y, z: z, r: reach, a: a, u: u };
    boulders.push(b);
    (inWater ? rockInst : bankInst)[v].push({ x: x, y: y, z: z, sx: sx, sy: sy, sz: sz, ry: rng() * TAU,
      water: look(wy, a) + (inWater ? 0 : -0.15), tint: 0.82 + rng() * 0.3, warm: rng() });
    return inWater ? b : true;
  }

  const waterRocks = [];
  rapidDefs.forEach(r => {
    const a0 = r.s0 * L, a1 = r.s1 * L, want = Math.round((a1 - a0) / 5.2);
    let have = 0;
    for (let k = 0; k < 600 && have < want; k++) {
      const a = mix(a0 - 4, a1 + 4, rng()), hw = look(hwT, a), line = lineAtArc(a);
      // most rocks sit on the side the line is avoiding
      let u = (rng() * 2 - 1) * hw * 0.98;
      if (rng() < 0.65) u = -Math.sign(line || 1) * hw * (0.08 + rng() * 0.88);
      const b = tryRock(a, u, 0.75 + Math.pow(rng(), 1.6) * 1.9, 1.15, true);
      if (b) { waterRocks.push(b); have++; }
    }
  });
  { // a few lone rocks in the pools
    let have = 0;
    for (let k = 0; k < 400 && have < 14; k++) {
      const a = mix(-30, L + 30, rng());
      if (look(envT, a) > 0.2) continue;
      const u = (rng() < 0.5 ? -1 : 1) * look(hwT, a) * (0.62 + rng() * 0.36);
      const b = tryRock(a, u, 0.7 + rng() * 1.2, 1.4, true);
      if (b) { waterRocks.push(b); have++; }
    }
  }
  { // big blocks along the banks, denser beside rapids
    let have = 0;
    for (let k = 0; k < 900 && have < 130; k++) {
      const a = mix(-70, L + 80, rng());
      if (rng() > 0.4 + look(envT, a)) continue;
      const size = 0.7 + Math.pow(rng(), 2) * 2.3;
      const u = (rng() < 0.5 ? -1 : 1) * (look(hwT, a) + size * 0.9 + rng() * 4.5);
      if (tryRock(a, u, size, 0.75, false)) have++;
    }
  }

  // MeshStandardMaterial that goes dark and glossy close to the water line
  const rockMat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.93, metalness: 0, flatShading: true });
  rockMat.onBeforeCompile = shader => {
    shader.vertexShader = 'attribute float aWater;\nvarying float vAbove;\n' + shader.vertexShader.replace(
      '#include <begin_vertex>',
      ['#include <begin_vertex>',
       'vec4 rockW = vec4(transformed, 1.0);',
       '#ifdef USE_INSTANCING',
       'rockW = instanceMatrix * rockW;',
       '#endif',
       'rockW = modelMatrix * rockW;',
       'vAbove = rockW.y - aWater;'].join('\n'));
    shader.fragmentShader = 'varying float vAbove;\n' + shader.fragmentShader
      .replace('#include <color_fragment>',
        '#include <color_fragment>\nfloat dryness = smoothstep(0.25, 0.85, vAbove);\ndiffuseColor.rgb *= mix(vec3(0.36, 0.38, 0.36), vec3(1.0), dryness);')
      .replace('#include <roughnessmap_fragment>',
        '#include <roughnessmap_fragment>\nroughnessFactor = mix(0.32, roughnessFactor, dryness);');
  };

  const dummy = new THREE.Object3D(), tmpColor = new THREE.Color();
  function addInstances(name, geo, list, base, shadows) {
    const g = geo.clone();                // each InstancedMesh needs its own instanced attribute
    const water = new Float32Array(list.length);
    const mesh = new THREE.InstancedMesh(g, rockMat, list.length);
    list.forEach((it, i) => {
      dummy.position.set(it.x, it.y, it.z);
      dummy.rotation.set(0, it.ry, 0);
      dummy.scale.set(it.sx, it.sy, it.sz);
      dummy.updateMatrix();
      mesh.setMatrixAt(i, dummy.matrix);
      tmpColor.setRGB(base[0] * it.tint * (0.96 + 0.1 * it.warm), base[1] * it.tint, base[2] * it.tint * (1.05 - 0.1 * it.warm));
      mesh.setColorAt(i, tmpColor);
      water[i] = it.water;
    });
    g.setAttribute('aWater', new THREE.InstancedBufferAttribute(water, 1));
    mesh.instanceMatrix.needsUpdate = true;
    mesh.name = name;
    mesh.castShadow = shadows;
    mesh.receiveShadow = true;
    mesh.frustumCulled = false;           // r128 culls instances by the base geometry only
    group.add(mesh);
  }
  rockInst.forEach((list, v) => { if (list.length) addInstances('riverBoulders' + v, rockGeos[v], list, [0.47, 0.46, 0.43], true); });
  bankInst.forEach((list, v) => { if (list.length) addInstances('riverBankRocks' + v, bankGeos[v], list, [0.47, 0.46, 0.43], true); });

  { // loose shingle stones along both water edges
    const list = [];
    for (let k = 0; k < 1500; k++) {
      const a = mix(-60, L + 70, rng()), c = centre(a);
      const side = rng() < 0.5 ? -1 : 1;
      const size = 0.16 + Math.pow(rng(), 2.2) * 0.55;
      const u = side * (look(hwT, a) + 0.35 + Math.pow(rng(), 1.5) * 4.2);
      const x = c.x + c.nx * u, z = c.z + c.nz * u;
      list.push({ x: x, z: z, y: groundHeight(x, z) + size * 0.12, sx: size, sy: size * (0.5 + rng() * 0.3),
        sz: size * (0.7 + rng() * 0.5), ry: rng() * TAU, water: look(wy, a), tint: 0.8 + rng() * 0.45, warm: rng() });
    }
    addInstances('riverShingle', rockGeometry(0, 4.4, 0.5), list, [0.55, 0.52, 0.45], false);
  }

  // ---------------------------------------------------------------- water surface
  const W_STEP = 1.15;
  const W_COLS = Math.floor((A1 - A0 - 4) / W_STEP) + 1;
  const W_LAT = [-1.17, -1.08, -1.0, -0.92];
  for (let i = 1; i < 22; i++) W_LAT.push(-0.92 + 1.84 * i / 22);
  W_LAT.push(0.92, 1.0, 1.08, 1.17);
  const W_ROWS = W_LAT.length;
  const foam = new Float32Array(W_COLS * W_ROWS);
  {
    for (let i = 0; i < W_COLS; i++) {
      const a = A0 + 2 + i * W_STEP, hw = look(hwT, a), env = look(envT, a);
      for (let j = 0; j < W_ROWS; j++) {
        const lat = W_LAT[j], u = lat * hw;
        let f = env * env * 0.42;
        drops.forEach(d => {
          const da = a - d.a - 1.2 * Math.sin(u * 0.45 + d.a);
          if (da < -3 || da > 22) return;
          // white hole just below the lip, then a thinning tail
          const hole = Math.exp(-Math.pow((da - 3.4) / 2.8, 2));
          const tail = 0.55 * smooth(1, 5, da) * Math.exp(-Math.max(0, da - 5) / 8);
          const k = Math.min(1, 0.55 + 0.3 * d.h) * (1 - 0.45 * smooth(0.65, 1.0, Math.abs(lat)));
          f = Math.max(f, (hole + (1 - hole) * tail) * k);
        });
        f = Math.max(f, 0.28 * env * smooth(0.78, 1.02, Math.abs(lat)));
        foam[i * W_ROWS + j] = f;
      }
    }
    // pillows and wakes around the in-river rocks
    waterRocks.forEach(rk => {
      const strength = 0.45 + 0.55 * look(envT, rk.a), reach = rk.r * 0.85;
      const i0 = Math.max(0, Math.floor((rk.a - 6 - A0 - 2) / W_STEP));
      const i1 = Math.min(W_COLS - 1, Math.ceil((rk.a + 24 - A0 - 2) / W_STEP));
      for (let i = i0; i <= i1; i++) {
        const a = A0 + 2 + i * W_STEP, da = a - rk.a, hw = look(hwT, a);
        for (let j = 0; j < W_ROWS; j++) {
          const du = Math.abs(W_LAT[j] * hw - rk.u);
          const collar = 1 - smooth(reach + 0.1, reach + 1.6, Math.hypot((da + 0.4) * 0.85, du));
          let wake = 0;
          if (da > 0) {
            const spread = reach * 0.75 + da * 0.17;
            const arms = Math.exp(-Math.pow((du - spread) / 0.9, 2));
            const core = 0.75 * Math.exp(-Math.pow(du / (reach * 0.8 + 0.3), 2)) * Math.exp(-da / 6);
            wake = Math.max(arms * Math.exp(-da / (7 + 2 * rk.r)), core);
          }
          const v = i * W_ROWS + j;
          foam[v] = Math.max(foam[v], Math.max(collar, wake) * strength);
        }
      }
    });
    for (let v = 0; v < foam.length; v++) foam[v] = clamp(foam[v], 0, 1);
  }
  function foamAt(a, lat) {
    const f = clamp((a - A0 - 2) / W_STEP, 0, W_COLS - 1.000001), i = f | 0, fi = f - i;
    let j = 0;
    while (j < W_ROWS - 2 && W_LAT[j + 1] < lat) j++;
    const fj = clamp((lat - W_LAT[j]) / (W_LAT[j + 1] - W_LAT[j]), 0, 1);
    const g = (ii, jj) => foam[ii * W_ROWS + jj];
    return mix(mix(g(i, j), g(i, j + 1), fj), mix(g(i + 1, j), g(i + 1, j + 1), fj), fi);
  }

  const waterUniforms = THREE.UniformsUtils.merge([THREE.UniformsLib.fog, {
    uTime: { value: 0 },
    uSunDir: { value: new THREE.Vector3(0.45, 0.78, 0.42).normalize() },
    uDeep: { value: new THREE.Color(0.025, 0.145, 0.135) },
    uShallow: { value: new THREE.Color(0.16, 0.30, 0.22) },
    uSky: { value: new THREE.Color(0.62, 0.75, 0.86) },
    uBankTint: { value: new THREE.Color(0.12, 0.2, 0.12) },
    uFoamCol: { value: new THREE.Color(0.93, 0.96, 0.95) }
  }]);
  waterUniforms.uNoise = { value: noiseTex };     // assigned after merge, which would clone it

  const waterMat = new THREE.ShaderMaterial({
    uniforms: waterUniforms,
    fog: true,
    vertexShader: [
      'uniform float uTime;',
      'attribute vec3 aRiver;',   // arc distance, lateral offset, lateral fraction
      'attribute vec3 aData;',    // wave amplitude, foam, bed slope dy/da
      'attribute vec2 aTan;',
      'varying vec3 vRiver;',
      'varying float vFoam;',
      'varying float vCrest;',
      'varying float vSlope;',
      'varying vec3 vNormalW;',
      'varying vec3 vWorld;',
      'varying vec2 vTan;',
      '#include <fog_pars_vertex>',
      WAVE_GLSL,
      'void main() {',
      '  float a = aRiver.x, u = aRiver.y, lat = aRiver.z, amp = aData.x;',
      '  float h = waveH(a, u, lat, amp, uTime);',
      '  float dha = (waveH(a + 0.35, u, lat, amp, uTime) - h) / 0.35 + aData.z;',
      '  float dhu = (waveH(a, u + 0.35, lat, amp, uTime) - h) / 0.35;',
      '  vec2 nrm = vec2(-aTan.y, aTan.x);',
      '  vec2 grad = dha * aTan + dhu * nrm;',
      '  vNormalW = normalize(vec3(-grad.x, 1.0, -grad.y));',
      '  vec3 p = position; p.y += h;',
      '  vec4 world = modelMatrix * vec4(p, 1.0);',
      '  vWorld = world.xyz; vRiver = aRiver; vTan = aTan;',
      '  vFoam = aData.y; vSlope = -aData.z; vCrest = h / (amp + 0.12);',
      '  vec4 mvPosition = viewMatrix * world;',
      '  gl_Position = projectionMatrix * mvPosition;',
      '  #include <fog_vertex>',
      '}'
    ].join('\n'),
    fragmentShader: [
      'uniform float uTime;',
      'uniform sampler2D uNoise;',
      'uniform vec3 uSunDir, uDeep, uShallow, uSky, uBankTint, uFoamCol;',
      'varying vec3 vRiver;',
      'varying float vFoam;',
      'varying float vCrest;',
      'varying float vSlope;',
      'varying vec3 vNormalW;',
      'varying vec3 vWorld;',
      'varying vec2 vTan;',
      '#include <fog_pars_fragment>',
      'void main() {',
      '  float a = vRiver.x, u = vRiver.y, edge = abs(vRiver.z);',
      // two scrolling detail layers; each moves at a fixed speed so nothing shears over time
      '  vec2 p1 = vec2((a - uTime * 7.5) / 19.0, u / 9.0);',
      '  vec2 p2 = vec2((a - uTime * 4.6) / 8.0, u / 6.3 + 0.37);',
      '  vec4 n1 = texture2D(uNoise, p1);',
      '  vec4 n2 = texture2D(uNoise, p2);',
      '  float streak = texture2D(uNoise, vec2((a - uTime * 11.0) / 46.0, u / 7.5)).g;',
      // ripple normal from texture differences, in river space then rotated to world
      '  float ex = texture2D(uNoise, p2 + vec2(0.012, 0.0)).r - n2.r;',
      '  float ez = texture2D(uNoise, p2 + vec2(0.0, 0.012)).r - n2.r;',
      '  float fx = texture2D(uNoise, p1 + vec2(0.01, 0.0)).g - n1.g;',
      '  float fz = texture2D(uNoise, p1 + vec2(0.0, 0.01)).g - n1.g;',
      '  float chop = 0.55 + 1.5 * vFoam;',
      '  vec2 g = vec2(ex * 1.5 + fx * 0.8, ez * 1.5 + fz * 0.8) * chop;',
      '  vec2 gw = g.x * vTan + g.y * vec2(-vTan.y, vTan.x);',
      '  vec3 N = normalize(vNormalW + vec3(-gw.x, 0.0, -gw.y));',
      '  vec3 V = normalize(cameraPosition - vWorld);',
      '  float ndv = clamp(dot(N, V), 0.0, 1.0);',
      '  float fres = 0.025 + 0.975 * pow(1.0 - ndv, 5.0);',
      '  vec3 body = mix(uDeep, uShallow, smoothstep(0.55, 1.08, edge));',
      '  body *= 0.82 + 0.36 * n1.b;',
      '  body += vec3(0.02, 0.09, 0.065) * smoothstep(0.1, 0.9, vCrest);',          // light through wave crests
      '  body += vec3(0.05, 0.11, 0.08) * smoothstep(0.12, 0.4, vSlope);',          // glassy tongue on drops
      '  vec3 R = reflect(-V, N);',
      '  vec3 refl = mix(uBankTint, uSky, smoothstep(0.02, 0.34, R.y - 0.14 * smoothstep(0.55, 1.1, edge)));',
      '  vec3 col = mix(body, refl, clamp(fres * 1.15, 0.0, 0.85));',
      '  float lines = smoothstep(0.62, 0.86, streak);',
      '  col += vec3(0.075, 0.12, 0.11) * lines * (0.35 + 0.65 * smoothstep(0.02, 0.2, vSlope));',
      '  float spec = pow(max(dot(R, uSunDir), 0.0), 190.0);',
      '  col += vec3(1.0, 0.95, 0.82) * spec * 1.2;',
      // broken foam: coverage rises with vFoam, shape comes from advected noise
      '  float tex = n2.r * 0.5 + n1.g * 0.3 + streak * 0.2;',
      '  float cover = vFoam + 0.16 * smoothstep(0.35, 0.95, vCrest) * smoothstep(0.12, 0.5, vFoam);',
      '  float lap = smoothstep(0.9, 1.05, edge) * smoothstep(0.55, 0.75, n2.g);',
      '  cover = max(cover, lap * 0.45);',
      '  float white = smoothstep(0.0, 0.24, cover * 1.12 - (1.0 - tex) * 0.92 - 0.02);',
      '  float lace = smoothstep(0.58, 0.8, n2.g) * smoothstep(0.08, 0.45, cover) * 0.45;',
      '  white = clamp(max(white, lace), 0.0, 1.0);',
      '  float lit = 0.76 + 0.24 * max(dot(N, uSunDir), 0.0);',
      '  vec3 froth = uFoamCol * lit * (0.82 + 0.3 * n2.g);',
      '  col = mix(col, vec3(0.25, 0.46, 0.41), smoothstep(0.1, 0.7, cover) * 0.35);',   // aerated green
      '  col = mix(col, froth, white);',
      '  gl_FragColor = vec4(col, 1.0);',
      '  #include <fog_fragment>',
      '}'
    ].join('\n')
  });
  {
    const pos = new Float32Array(W_COLS * W_ROWS * 3), riv = new Float32Array(W_COLS * W_ROWS * 3);
    const dat = new Float32Array(W_COLS * W_ROWS * 3), tan = new Float32Array(W_COLS * W_ROWS * 2);
    for (let i = 0; i < W_COLS; i++) {
      const a = A0 + 2 + i * W_STEP, c = centre(a), hw = look(hwT, a), y = look(wy, a);
      const amp = look(ampT, a), slope = (look(wy, a + 0.8) - look(wy, a - 0.8)) / 1.6;
      for (let j = 0; j < W_ROWS; j++) {
        const v = i * W_ROWS + j, lat = W_LAT[j], u = lat * hw;
        pos[v * 3] = c.x + c.nx * u; pos[v * 3 + 1] = y; pos[v * 3 + 2] = c.z + c.nz * u;
        riv[v * 3] = a; riv[v * 3 + 1] = u; riv[v * 3 + 2] = lat;
        dat[v * 3] = amp; dat[v * 3 + 1] = foam[v]; dat[v * 3 + 2] = slope;
        tan[v * 2] = c.tx; tan[v * 2 + 1] = c.tz;
      }
    }
    addGrid('riverWater', W_COLS, W_ROWS, {
      position: { data: pos, size: 3 }, aRiver: { data: riv, size: 3 },
      aData: { data: dat, size: 3 }, aTan: { data: tan, size: 2 }
    }, waterMat, 6, false);
  }

  // ---------------------------------------------------------------- spray
  const SPRAY = 800;
  const emitters = [];
  drops.forEach(d => {
    const n = Math.round(4 + d.h * 3);
    for (let k = 0; k < n; k++) {
      const a = d.a + 2.4 + rng() * 2.4, lat = (rng() * 2 - 1) * 0.78;
      emitters.push({ a: a, u: lat * look(hwT, a), lat: lat, power: 0.65 + 0.25 * d.h, spread: 1.1 });
    }
  });
  waterRocks.forEach(rk => {
    if (look(envT, rk.a) > 0.35) {
      const a = rk.a - rk.r * 0.7;
      emitters.push({ a: a, u: rk.u, lat: rk.u / look(hwT, a), power: 0.75, spread: rk.r * 0.7 });
    }
  });
  const sprayPos = new Float32Array(SPRAY * 3);
  const parts = [];
  for (let i = 0; i < SPRAY; i++) {
    const em = emitters[(i * 7) % emitters.length], c = centre(em.a);
    const off = (rng() - 0.5) * 2 * em.spread, u = em.u + off;
    const fwd = (rng() * 3.4 - 0.4) * em.power, side = (rng() - 0.5) * 2.2;
    const up = (2.2 + rng() * 3.6) * em.power;
    parts.push({
      x: c.x + c.nx * u, z: c.z + c.nz * u,
      y: look(wy, em.a) + waveHeight(em.a, u, em.lat, look(ampT, em.a), 0) * 0.5,
      vx: c.tx * fwd + c.nx * side, vz: c.tz * fwd + c.nz * side, vy: up,
      life: 2 * up / 14, phase: rng(), rest: 0.9 + rng() * 0.7
    });
  }
  function updateSpray(clock) {
    for (let i = 0; i < SPRAY; i++) {
      const p = parts[i], cycle = p.life * p.rest;
      let t = (clock / cycle + p.phase) % 1;
      if (t < 0) t += 1;
      t *= cycle;
      const k = i * 3;
      if (t > p.life) {                    // resting: hide under the surface
        sprayPos[k] = p.x; sprayPos[k + 1] = p.y - 3; sprayPos[k + 2] = p.z;
      } else {
        sprayPos[k] = p.x + p.vx * t;
        sprayPos[k + 1] = p.y + p.vy * t - 7 * t * t;
        sprayPos[k + 2] = p.z + p.vz * t;
      }
    }
  }
  updateSpray(0);
  const sprayGeo = new THREE.BufferGeometry();
  const sprayAttr = new THREE.BufferAttribute(sprayPos, 3);
  sprayAttr.setUsage(THREE.DynamicDrawUsage);
  sprayGeo.setAttribute('position', sprayAttr);
  let sprayTex;
  {
    const S = 32, data = new Uint8Array(S * S * 4);
    for (let j = 0; j < S; j++) {
      for (let i = 0; i < S; i++) {
        const k = (j * S + i) * 4, d = Math.hypot(i - 15.5, j - 15.5) / 15.5;
        const alpha = clamp(1 - d, 0, 1) * (0.55 + 0.45 * vnoise(i / 3, j / 3));
        data[k] = data[k + 1] = data[k + 2] = 255; data[k + 3] = clamp(alpha * 1.5, 0, 1) * 255;
      }
    }
    sprayTex = new THREE.DataTexture(data, S, S, THREE.RGBAFormat);
    sprayTex.magFilter = THREE.LinearFilter; sprayTex.minFilter = THREE.LinearFilter;
    sprayTex.needsUpdate = true;
  }
  const spray = new THREE.Points(sprayGeo, new THREE.PointsMaterial({
    color: 0xf2f8f7, map: sprayTex, size: 0.62, sizeAttenuation: true,
    transparent: true, opacity: 0.72, depthWrite: false, fog: true
  }));
  spray.name = 'riverSpray';
  spray.frustumCulled = false;
  group.add(spray);

  // ---------------------------------------------------------------- public API
  const arcOf = s => clamp(+s || 0, 0, S_MAX) * L;

  function surfaceY(a, lat, clock) {
    return look(wy, a) + waveHeight(a, lat * look(hwT, a), lat, look(ampT, a), clock);
  }

  function pointAt(s, lateral, clock, out) {
    out = out || {};
    const a = arcOf(s), lat = clamp(+lateral || 0, -1, 1), t = +clock || 0;
    const c = centre(a), u = lat * look(hwT, a);
    out.x = c.x + c.nx * u;
    out.z = c.z + c.nz * u;
    out.y = surfaceY(a, lat, t);
    // heading follows the centreline; pitch is the surface slope over most of a hull length
    out.yaw = -look(hd, a);
    out.pitch = Math.atan2(surfaceY(a + 3, lat, t) - surfaceY(a - 3, lat, t), 6);
    out.rough = clamp(Math.max(foamAt(a, lat), look(envT, a) * 0.75), 0, 1);
    return out;
  }

  function frameAt(s, out) {
    out = out || {};
    const a = arcOf(s), c = centre(a);
    out.x = c.x; out.y = look(wy, a); out.z = c.z;
    out.tx = c.tx; out.tz = c.tz; out.nx = c.nx; out.nz = c.nz;
    out.halfWidth = look(hwT, a);
    return out;
  }

  function update(clock, dt) {
    const t = +clock || 0;
    waterUniforms.uTime.value = t;
    updateSpray(t);
    sprayAttr.needsUpdate = true;
  }

  return {
    group: group,
    length: L,
    pointAt: pointAt,
    racingLine: s => lineAtArc(arcOf(s)),
    frameAt: frameAt,
    groundHeight: groundHeight,
    rapids: rapidDefs.map(r => ({ name: r.name, s0: r.s0, s1: r.s1 })),
    boulders: boulders.map(b => ({ x: b.x, y: b.y, z: b.z, r: b.r })),
    waterUniforms: waterUniforms,
    update: update
  };
}
