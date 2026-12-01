// The wild water venue: a mountain river gorge around the course. Plain script, three.js r128 core only.
// createRiverVenue(THREE, course) -> {scene, sun, update(clock, dt, excitement)}
// The river, its near banks and boulders belong to `course`; everything further out is built here.
// Nothing is downloaded and nothing uses Math.random: the same course always gives the same venue.
function createRiverVenue(THREE, course) {
  "use strict";

  // ---------------------------------------------------------------- seeded numbers and noise
  const rnd = (() => {
    let a = 0x51a7e;
    return () => {
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  })();
  const between = (a, b) => a + (b - a) * rnd();
  const pick = list => list[Math.floor(rnd() * list.length) % list.length];
  const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
  const mix = (a, b, t) => a + (b - a) * t;
  const smooth = (a, b, v) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
  const hash = (i, j) => {
    let h = (Math.imul(i, 374761393) + Math.imul(j, 668265263)) | 0;
    h = Math.imul(h ^ (h >>> 13), 1274126177);
    return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
  };
  const noise = (x, z) => {
    const i = Math.floor(x), j = Math.floor(z), u = smooth(0, 1, x - i), v = smooth(0, 1, z - j);
    return mix(mix(hash(i, j), hash(i + 1, j), u), mix(hash(i, j + 1), hash(i + 1, j + 1), u), v);
  };

  // ---------------------------------------------------------------- the river as seen from here
  const frame = s => Object.assign({}, course.frameAt(s, {}));
  let real = [];
  const ext = [];
  const REAL_N = Math.max(60, Math.ceil(course.length * 1.05 / 4));
  for (let i = 0; i <= REAL_N; i++) {
    const f = frame(1.05 * i / REAL_N);
    real.push({x: f.x, y: f.y, z: f.z, hw: f.halfWidth});
  }
  // A course may model water before the start and after the run-out, beyond what frameAt reaches. Follow
  // that channel through groundHeight, so that nothing here is ever planted in it. Where there is none,
  // the trace stops at once.
  function trace(f, dir) {
    const found = [];
    let x = f.x, z = f.z, hx = f.tx * dir, hz = f.tz * dir, level = f.y, hw = f.halfWidth;
    const bed = level - course.groundHeight(x, z);
    if (!(bed > .8 && bed < 6)) return {found, end: f};
    for (let step = 0; step < 34; step++) {
      const px = x + hx * 6, pz = z + hz * 6, floor = course.groundHeight(px, pz);
      if (Math.abs(floor + bed - level) > 3.5) break;
      const wet = u => course.groundHeight(px - hz * u, pz + hx * u) < floor + bed - .1;
      let a = 0, b = 0;
      while (a > -30 && wet(a - .75)) a -= .75;
      while (b < 30 && wet(b + .75)) b += .75;
      const w = (b - a) / 2, shift = clamp((a + b) / 2, -1.1, 1.1);       // rivers bend gently
      if (w < Math.max(8, hw - 2.5) || w > 23 || Math.abs((a + b) / 2) > 4) break;     // an end cap narrows fast
      if (dir * (course.groundHeight(px - hz * shift, pz + hx * shift) + bed - level) > .6) break;   // water never climbs downstream
      const nx = px - hz * shift, nz = pz + hx * shift;
      const m = Math.hypot(nx - x, nz - z) || 1;
      hx = (nx - x) / m; hz = (nz - z) / m; x = nx; z = nz;
      level = course.groundHeight(x, z) + bed; hw = clamp(w, 8, 20);
      found.push({x, y: level, z, hw});
    }
    // the last steps may have felt their way round the end of the model, so they are dropped
    found.length = Math.max(0, found.length - 5);
    if (!found.length) return {found, end: f};
    const q = found[found.length - 1], p = found[found.length - 2] || f, m = Math.hypot(q.x - p.x, q.z - p.z) || 1;
    return {found, end: {x: q.x, y: q.y, z: q.z, tx: (q.x - p.x) / m * dir, tz: (q.z - p.z) / m * dir, halfWidth: q.hw}};
  }
  const lead = trace(frame(0), -1), runout = trace(frame(1.05), 1);
  real = lead.found.reverse().concat(real, runout.found);
  // the valley carries on past both ends of the water, so it never closes into a box
  const tails = [];
  for (const [f, dir] of [[lead.end, -1], [runout.end, 1]]) {
    const line = [];
    for (let k = 0; k <= 46; k++) {
      const d = k * 6, bend = 34 * (1 - Math.cos(d / 85)) * dir;
      line.push({x: f.x + f.tx * d * dir - f.tz * bend, z: f.z + f.tz * d * dir + f.tx * bend,
                 y: f.y - dir * d * 0.03, hw: f.halfWidth});
    }
    tails.push(line);
    for (let k = 1; k < line.length; k++) ext.push(line[k]);
  }
  const all = real.concat(ext);

  // distance to the real course (dr, with its water level and width) and to the course plus its two tails (dv)
  function survey(x, z) {
    let br = 1e18, ri = 0, bv = 1e18, vi = 0, wsum = 0, ysum = 0;
    for (let i = 0; i < all.length; i++) {
      const p = all[i], dx = p.x - x, dz = p.z - z, q = dx * dx + dz * dz;
      if (i < real.length && q < br) { br = q; ri = i; }
      if (q < bv) { bv = q; vi = i; }
      const m = q + 400, w = 1 / (m * m * m);
      wsum += w; ysum += p.y * w;
    }
    return {ri, dr: Math.sqrt(br), near: real[ri], dv: Math.sqrt(bv), nearAll: all[vi], level: ysum / wsum};
  }
  // room between a point and the nearest water edge of the real course (negative means in the river)
  function clearance(x, z) {
    let best = 1e9;
    for (let i = 0; i < real.length; i++) {
      const p = real[i], c = Math.hypot(p.x - x, p.z - z) - p.hw;
      if (c < best) best = c;
    }
    return best;
  }

  // ---------------------------------------------------------------- scene, light and sky
  const scene = new THREE.Scene();
  const HAZE = 0xbcd2df;
  scene.fog = new THREE.Fog(HAZE, 170, 760);
  scene.add(course.group);
  scene.add(new THREE.HemisphereLight(0xd6e9ff, 0x66704f, 0.76));
  const SUN = new THREE.Vector3(-0.42, 0.78, 0.46).normalize();
  const sun = new THREE.DirectionalLight(0xfff0d4, 0.98);
  const f0 = frame(0);
  sun.target.position.set(f0.x, f0.y, f0.z);
  sun.position.set(f0.x + SUN.x * 160, f0.y + SUN.y * 160, f0.z + SUN.z * 160);
  sun.userData.offset = SUN.clone().multiplyScalar(160);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.bias = -0.0006;
  Object.assign(sun.shadow.camera, {left: -70, right: 70, top: 70, bottom: -70, near: 20, far: 340});
  scene.add(sun, sun.target);

  const lo = {x: 1e9, y: 1e9, z: 1e9}, hi = {x: -1e9, y: -1e9, z: -1e9};
  for (const p of real) for (const k of ["x", "y", "z"]) { lo[k] = Math.min(lo[k], p[k]); hi[k] = Math.max(hi[k], p[k]); }
  const mid = {x: (lo.x + hi.x) / 2, z: (lo.z + hi.z) / 2};

  const sky = new THREE.Mesh(new THREE.SphereGeometry(900, 24, 14), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, depthTest: false, fog: false,
    uniforms: {sunDir: {value: SUN.clone()}, haze: {value: new THREE.Color(HAZE)}},
    vertexShader: "varying vec3 vDir; void main(){ vDir = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: [
      "uniform vec3 sunDir; uniform vec3 haze; varying vec3 vDir;",
      "float h(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }",
      "float n(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f);",
      "  return mix(mix(h(i), h(i+vec2(1.0,0.0)), f.x), mix(h(i+vec2(0.0,1.0)), h(i+vec2(1.0,1.0)), f.x), f.y); }",
      "void main(){ vec3 d = normalize(vDir); float up = clamp(d.y, 0.0, 1.0);",
      "  vec3 c = mix(haze, vec3(0.47, 0.69, 0.91), smoothstep(0.0, 0.28, up));",
      "  c = mix(c, vec3(0.24, 0.47, 0.80), smoothstep(0.25, 0.9, up));",
      "  vec2 q = d.xz / (up + 0.22) * 2.1;",
      "  float cl = n(q) * 0.55 + n(q * 2.3 + 7.0) * 0.3 + n(q * 5.1 + 3.0) * 0.15;",
      "  c = mix(c, vec3(0.97, 0.98, 0.99), smoothstep(0.55, 0.8, cl) * smoothstep(0.05, 0.3, up) * 0.85);",
      "  float s = max(dot(d, normalize(sunDir)), 0.0);",
      "  c += vec3(1.0, 0.9, 0.68) * (pow(s, 600.0) * 0.9 + pow(s, 12.0) * 0.12);",
      "  gl_FragColor = vec4(c, 1.0); }"].join("\n"),
  }));
  sky.position.set(mid.x, lo.y, mid.z);
  sky.frustumCulled = false; sky.renderOrder = -10;
  // the dome travels with whichever camera is drawing, so it can never be clipped
  sky.onBeforeRender = (renderer, sc, camera) => { sky.position.setFromMatrixPosition(camera.matrixWorld); sky.updateMatrixWorld(); };
  scene.add(sky);

  // ---------------------------------------------------------------- a small mesh builder: many parts, one draw call
  const tint = new THREE.Color();
  function Builder() {
    const pos = [], col = [];
    function tri(a, b, c, hex, shade = 1) {
      tint.set(hex);
      for (const p of [a, b, c]) { pos.push(p[0], p[1], p[2]); col.push(tint.r * shade, tint.g * shade, tint.b * shade); }
    }
    const quad = (a, b, c, d, hex, shade) => { tri(a, b, c, hex, shade); tri(a, c, d, hex, shade); };
    const FACES = [[1, 3, 7, 5], [0, 4, 6, 2], [2, 6, 7, 3], [0, 1, 5, 4], [4, 5, 7, 6], [0, 2, 3, 1]];
    function hexa(v, hex, shade) { for (const f of FACES) quad(v[f[0]], v[f[1]], v[f[2]], v[f[3]], hex, shade); }
    // box centred on (cx,cy,cz); yaw turns its local x axis the same way as Object3D.rotation.y
    function box(cx, cy, cz, sx, sy, sz, hex, yaw = 0, shade) {
      const c = Math.cos(yaw), s = Math.sin(yaw), v = [];
      for (let i = 0; i < 8; i++) {
        const x = (i & 1 ? .5 : -.5) * sx, y = (i & 2 ? .5 : -.5) * sy, z = (i & 4 ? .5 : -.5) * sz;
        v.push([cx + x * c + z * s, cy + y, cz - x * s + z * c]);
      }
      hexa(v, hex, shade);
    }
    // square bar from p to q
    function beam(p, q, t, hex) {
      let ux = q[0] - p[0], uy = q[1] - p[1], uz = q[2] - p[2];
      const len = Math.hypot(ux, uy, uz) || 1; ux /= len; uy /= len; uz /= len;
      const upright = Math.abs(uy) > .99;           // v is level and square to the bar
      let vx = upright ? 0 : -uz, vz = upright ? 1 : ux;
      const m = Math.hypot(vx, vz) || 1, vy = 0; vx /= m; vz /= m;
      const wx = vy * uz - vz * uy, wy = vz * ux - vx * uz, wz = vx * uy - vy * ux;
      const v = [];
      for (let i = 0; i < 8; i++) {
        const e = i & 1 ? q : p, a = (i & 2 ? .5 : -.5) * t, b = (i & 4 ? .5 : -.5) * t;
        v.push([e[0] + wx * a + vx * b, e[1] + wy * a + vy * b, e[2] + wz * a + vz * b]);
      }
      hexa(v, hex);
    }
    // upright cone or tapered post, radius r0 at y0 and r1 at the top
    function cone(cx, y0, cz, r0, r1, h, seg, hex, turn = 0, shade = 1) {
      for (let i = 0; i < seg; i++) {
        const a = turn + i / seg * Math.PI * 2, b = turn + (i + 1) / seg * Math.PI * 2;
        const p0 = [cx + Math.cos(a) * r0, y0, cz + Math.sin(a) * r0], p1 = [cx + Math.cos(b) * r0, y0, cz + Math.sin(b) * r0];
        const q0 = [cx + Math.cos(a) * r1, y0 + h, cz + Math.sin(a) * r1], q1 = [cx + Math.cos(b) * r1, y0 + h, cz + Math.sin(b) * r1];
        const k = shade * (1 + (i % 2 ? .05 : -.05));
        if (r1 > 0) { tri(p0, q0, q1, hex, k); tri(p0, q1, p1, hex, k); tri([cx, y0 + h, cz], q1, q0, hex, k); }
        else tri(p0, q0, p1, hex, k);
      }
    }
    // a rough lump (20 faces), for crowns, heads and rocks
    function lump(cx, cy, cz, rx, ry, rz, hex, rough = 0, shade = 1) {
      const g = (1 + Math.sqrt(5)) / 2;
      const V = [[-1, g, 0], [1, g, 0], [-1, -g, 0], [1, -g, 0], [0, -1, g], [0, 1, g], [0, -1, -g], [0, 1, -g], [g, 0, -1], [g, 0, 1], [-g, 0, -1], [-g, 0, 1]]
        .map(v => { const k = (1 + (rnd() - .5) * rough) / Math.hypot(1, g); return [cx + v[0] * k * rx, cy + v[1] * k * ry, cz + v[2] * k * rz]; });
      const F = [0, 11, 5, 0, 5, 1, 0, 1, 7, 0, 7, 10, 0, 10, 11, 1, 5, 9, 5, 11, 4, 11, 10, 2, 10, 7, 6, 7, 1, 8,
                 3, 9, 4, 3, 4, 2, 3, 2, 6, 3, 6, 8, 3, 8, 9, 4, 9, 5, 2, 4, 11, 6, 2, 10, 8, 6, 7, 9, 8, 1];
      for (let i = 0; i < F.length; i += 3) tri(V[F[i]], V[F[i + 1]], V[F[i + 2]], hex, shade);
    }
    function geometry() {
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
      g.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
      g.computeVertexNormals();
      g.computeBoundingSphere();
      return g;
    }
    return {tri, quad, box, beam, cone, lump, geometry, empty: () => pos.length === 0};
  }

  const solid = new THREE.MeshLambertMaterial({color: 0xffffff, vertexColors: true});
  function addMesh(geometry, material, cast, receive) {
    const m = new THREE.Mesh(geometry, material);
    m.castShadow = !!cast; m.receiveShadow = !!receive; scene.add(m); return m;
  }
  const dummy = new THREE.Object3D();
  function instanced(geometry, material, list, cast, receive) {
    const m = new THREE.InstancedMesh(geometry, material, Math.max(1, list.length));
    m.count = list.length;
    for (let i = 0; i < list.length; i++) {
      const p = list[i];
      dummy.position.set(p.x, p.y, p.z); dummy.rotation.set(p.rx || 0, p.ry || 0, p.rz || 0);
      dummy.scale.set(p.sx || p.s || 1, p.sy || p.s || 1, p.sz || p.s || 1);
      dummy.updateMatrix(); m.setMatrixAt(i, dummy.matrix);
      if (p.color !== undefined) m.setColorAt(i, tint.set(p.color));
    }
    m.castShadow = !!cast; m.receiveShadow = !!receive; m.frustumCulled = false;
    scene.add(m); return m;
  }

  // ---------------------------------------------------------------- valley sides and gorge walls
  // One height field over the whole area, shaped by distance to the nearest piece of river, so a bend that
  // comes back on itself can never push a wall through its other arm.
  function wallRise(d, x, z) {
    const gorge = smooth(.42, .72, noise(x / 95 + 3.1, z / 95 + 8.7));
    const crag = (3 + 22 * gorge) * smooth(56, 70 + 12 * (1 - gorge), d);
    const slope = Math.min(58, Math.max(0, d - 68) * .4);
    const rough = ((noise(x / 38, z / 38) - .5) * 17 + (noise(x / 15 + 11, z / 15) - .5) * 5) * smooth(58, 90, d);
    return crag + slope + rough;
  }
  function terrainSample(x, z) {
    const s = survey(x, z);
    const beyond = smooth(.5, 22, s.dr - s.dv);          // 0 beside the course, 1 along a tail
    let y = 0;
    if (beyond < 1) {
      // beside the course: just under the course's own ground close in, then always well above it
      const own = course.groundHeight(x, z), under = own - 2.6;
      const over = Math.max(own + 4.4, s.level + 3 + wallRise(s.dr, x, z));
      y = mix(under, over, smooth(46, 64, s.dr)) * (1 - beyond);
    }
    if (beyond > 0) {
      const w = s.nearAll.hw;
      y += (s.level - 3 + 5.5 * smooth(w - 1, w + 10, s.dv) + wallRise(s.dv, x, z)) * beyond;
    }
    if (s.dr - s.near.hw < 13) y = Math.min(y, s.near.y - 3.5);
    return {y, dr: s.dr, dv: s.dv, level: s.level, beyond, atEnd: s.ri < 10 || s.ri > real.length - 11};
  }

  const MARGIN = 210;
  const x0 = lo.x - MARGIN, z0 = lo.z - MARGIN;
  const spanX = hi.x - lo.x + 2 * MARGIN, spanZ = hi.z - lo.z + 2 * MARGIN;
  const CELL = clamp(Math.sqrt(spanX * spanZ / 17000), 7, 10);
  const NX = Math.ceil(spanX / CELL), NZ = Math.ceil(spanZ / CELL);
  const grid = [];
  for (let j = 0; j <= NZ; j++) for (let i = 0; i <= NX; i++) {
    const edge = i === 0 || j === 0 || i === NX || j === NZ;
    const x = x0 + i * CELL + (edge ? 0 : (hash(i, j) - .5) * CELL * .3);
    const z = z0 + j * CELL + (edge ? 0 : (hash(j + 91, i) - .5) * CELL * .3);
    grid.push(Object.assign({x, z}, terrainSample(x, z)));
  }
  const cellUsed = new Uint8Array(NX * NZ);

  const land = Builder();
  const C = {rock: new THREE.Color(0x857d70), rock2: new THREE.Color(0xa29684), moss: new THREE.Color(0x58663f),
             floor: new THREE.Color(0x3f5a30), floor2: new THREE.Color(0x567238), meadow: new THREE.Color(0x71904a),
             scree: new THREE.Color(0x938a79)};
  const faceColor = new THREE.Color();
  function face(a, b, c) {
    // the course covers everything close to the water; only the outer land is drawn here
    const near = p => p.dr < 42 && p.beyond <= 0 && !p.atEnd;
    if (near(a) && near(b) && near(c)) return false;
    if (Math.min(a.dv, b.dv, c.dv) > 235) return false;
    const ux = b.x - a.x, uy = b.y - a.y, uz = b.z - a.z, vx = c.x - a.x, vy = c.y - a.y, vz = c.z - a.z;
    const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
    const flat = Math.abs(ny) / (Math.hypot(nx, ny, nz) || 1);
    const cx = (a.x + b.x + c.x) / 3, cz = (a.z + b.z + c.z) / 3, cy = (a.y + b.y + c.y) / 3;
    const n1 = noise(cx / 26, cz / 26), n2 = hash(Math.round(cx * 3), Math.round(cz * 3));
    faceColor.copy(C.floor).lerp(C.floor2, n1);
    if (a.dr < 58) faceColor.lerp(C.meadow, .6);
    if (flat < .76) {
      const strata = .5 + .5 * Math.sin(cy * .62 + n1 * 4);
      const rock = tint.copy(C.rock).lerp(C.rock2, strata);
      faceColor.lerp(rock, smooth(.76, .6, flat));
    } else if (n1 > .72) faceColor.lerp(C.scree, .35);
    else if (n1 < .25) faceColor.lerp(C.moss, .6);
    const k = .91 + n2 * .18;
    const hex = faceColor.getHex();
    land.tri([a.x, a.y, a.z], [b.x, b.y, b.z], [c.x, c.y, c.z], hex, k);
    return true;
  }
  for (let j = 0; j < NZ; j++) for (let i = 0; i < NX; i++) {
    const k = j * (NX + 1) + i, a = grid[k], b = grid[k + 1], c = grid[k + NX + 1], d = grid[k + NX + 2];
    const one = face(a, c, d), two = face(a, d, b);
    cellUsed[j * NX + i] = (one ? 1 : 0) | (two ? 2 : 0);
  }
  addMesh(land.geometry(), solid, false, true);

  // height of the land drawn here (null where the course's ground is the only ground)
  function landHeight(x, z) {
    const i = Math.floor((x - x0) / CELL), j = Math.floor((z - z0) / CELL);
    for (let dj = 0; dj <= 2; dj++) for (let di = 0; di <= 2; di++) {
      const ci = i + (di === 2 ? -1 : di), cj = j + (dj === 2 ? -1 : dj);
      if (ci < 0 || cj < 0 || ci >= NX || cj >= NZ) continue;
      const k = cj * (NX + 1) + ci, a = grid[k], b = grid[k + 1], c = grid[k + NX + 1], d = grid[k + NX + 2];
      for (const [p, q, r, bit] of [[a, c, d, 1], [a, d, b, 2]]) {
        const den = (q.z - r.z) * (p.x - r.x) + (r.x - q.x) * (p.z - r.z);
        const u = ((q.z - r.z) * (x - r.x) + (r.x - q.x) * (z - r.z)) / den;
        const v = ((r.z - p.z) * (x - r.x) + (p.x - r.x) * (z - r.z)) / den;
        if (u >= -1e-6 && v >= -1e-6 && u + v <= 1 + 1e-6) return (cellUsed[cj * NX + ci] & bit) ? u * p.y + v * q.y + (1 - u - v) * r.y : null;
      }
    }
    return null;
  }
  // the ground you can actually see at a point
  function surface(x, z, dr) {
    const mine = landHeight(x, z);
    if (dr < 60) { const g = course.groundHeight(x, z); return mine === null ? g : Math.max(g, mine); }
    return mine;
  }

  // water in the two tails, kept just below the course's own surface
  const tailWater = Builder();
  for (const line of tails) {
    for (let k = 0; k + 1 < line.length; k++) {
      const a = line[k], b = line[k + 1];
      const len = Math.hypot(b.x - a.x, b.z - a.z) || 1, lx = -(b.z - a.z) / len, lz = (b.x - a.x) / len;
      const edge = (p, side) => [p.x + lx * side * (p.hw + 3), p.y - .7, p.z + lz * side * (p.hw + 3)];
      if (k > 3 && clearance(b.x, b.z) < b.hw + 8) continue;
      let q = [edge(a, -1), edge(a, 1), edge(b, 1), edge(b, -1)];
      const up = (q[1][2] - q[0][2]) * (q[2][0] - q[0][0]) - (q[1][0] - q[0][0]) * (q[2][2] - q[0][2]);
      if (up < 0) q = [q[3], q[2], q[1], q[0]];
      tailWater.quad(q[0], q[1], q[2], q[3], 0x3f7f86, 1 + (k % 3 - 1) * .035);
    }
  }
  addMesh(tailWater.geometry(), solid, false, true);

  // a floor far below, in case any sight line slips past the edge of the land
  const base = Builder(), BY = lo.y - 45;
  base.quad([mid.x - 760, BY, mid.z - 760], [mid.x - 760, BY, mid.z + 760], [mid.x + 760, BY, mid.z + 760], [mid.x + 760, BY, mid.z - 760], 0x3d5634);
  addMesh(base.geometry(), solid, false, false);

  // ---------------------------------------------------------------- distant mountains with snow
  const peaks = Builder();
  const halfDiag = Math.hypot(spanX, spanZ) / 2;
  function range(radius, minH, maxH, haze, seed) {
    const SEG = 110, ROWS = 6, rings = [];
    for (let i = 0; i < SEG; i++) {
      const a = i / SEG * Math.PI * 2, cx = Math.cos(a), cz = Math.sin(a);
      const summit = mix(minH, maxH, Math.pow(clamp(noise(cx * 5 + seed, cz * 5 + seed) * 1.35 - .15, 0, 1), 1.4)) + (hash(i, seed) - .5) * 24;
      const col = [];
      for (let r = 0; r <= ROWS; r++) {
        const t = r / ROWS;
        const rr = radius - 80 + 150 * t + (hash(i * 7 + r, seed + 3) - .5) * 30;
        const y = lo.y - 50 + (summit + 50) * Math.pow(t, 1.25) + (r > 0 && r < ROWS ? (hash(i + 5, r * 13 + seed) - .5) * 26 : 0);
        col.push([mid.x + cx * rr, y, mid.z + cz * rr]);
      }
      rings.push(col);
    }
    const shadeFace = (a, b, c) => {
      const ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2], vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2];
      const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx, m = Math.hypot(nx, ny, nz) || 1;
      const lit = clamp((nx * SUN.x + ny * SUN.y + nz * SUN.z) / m, 0, 1);
      const h = (a[1] + b[1] + c[1]) / 3 - lo.y;
      const snow = h > 150 + noise(a[0] / 60, a[2] / 60) * 70;
      faceColor.set(snow ? 0xf4f7fb : h > 90 ? 0x6d7280 : 0x3f5a4a);
      faceColor.multiplyScalar(snow ? .82 + .2 * lit : .72 + .42 * lit);
      faceColor.lerp(tint.set(HAZE), clamp(haze + .35 * (1 - clamp(h / 150, 0, 1)), 0, .92));
      peaks.tri(a, b, c, faceColor.getHex());
    };
    for (let i = 0; i < SEG; i++) for (let r = 0; r < ROWS; r++) {
      const a = rings[i][r], b = rings[(i + 1) % SEG][r], c = rings[i][r + 1], d = rings[(i + 1) % SEG][r + 1];
      shadeFace(a, b, d); shadeFace(a, d, c);          // faces the valley
    }
  }
  const R = clamp(halfDiag + 40, 560, 680);
  range(R, 120, 250, .22, 17);
  range(R + 110, 180, 330, .45, 53);
  const peakMesh = addMesh(peaks.geometry(), new THREE.MeshBasicMaterial({color: 0xffffff, vertexColors: true, fog: false, side: THREE.DoubleSide}), false, false);
  peakMesh.frustumCulled = false; peakMesh.renderOrder = -9;

  // ---------------------------------------------------------------- shared parts for the built things
  const built = Builder();                       // timber, steel, canvas: one mesh, casts shadows
  const keepOut = [];                            // circles where no tree or crag may stand
  const clearOut = (x, z, r) => keepOut.push({x, z, r});
  const blocked = (x, z, pad = 0) => keepOut.some(k => (k.x - x) ** 2 + (k.z - z) ** 2 < (k.r + pad) ** 2);
  // a spot on the course: `along` units downstream and `across` units to one side of the centre line
  function spot(s, along, across) {
    const f = frame(clamp(s, 0, 1.05));
    return {f, x: f.x + f.tx * along - f.tz * across, z: f.z + f.tz * along + f.tx * across};
  }
  const footing = (x, z, water) => Math.max(course.groundHeight(x, z), water + .25);
  const yawAlong = f => Math.atan2(-f.tz, f.tx);        // local x points downstream, local z across

  function canvasTexture(w, h, draw) {
    const cv = document.createElement("canvas"); cv.width = w; cv.height = h;
    draw(cv.getContext("2d"), w, h);
    const t = new THREE.CanvasTexture(cv); t.anisotropy = 4;
    return t;
  }
  function textTexture(text, w, h, ground, ink, checks) {
    return canvasTexture(w, h, (g) => {
      g.fillStyle = ground; g.fillRect(0, 0, w, h);
      const edge = checks ? h / 2 : 0;
      if (checks) for (let r = 0; r < 4; r++) for (let c = 0; c < 4; c++) {
        g.fillStyle = (r + c) % 2 ? "#111111" : "#ffffff";
        g.fillRect(c * h / 8, r * h / 4, h / 8, h / 4); g.fillRect(w - edge + c * h / 8, r * h / 4, h / 8, h / 4);
      }
      g.strokeStyle = ink; g.lineWidth = Math.max(4, h * .05); g.strokeRect(edge + h * .07, h * .07, w - 2 * edge - h * .14, h * .86);
      let size = Math.floor(h * .6);
      g.font = "bold " + size + "px Arial, sans-serif";
      const room = w - 2 * edge - h * .35, wide = g.measureText(text).width;
      if (wide > room) { size = Math.floor(size * room / wide); g.font = "bold " + size + "px Arial, sans-serif"; }
      g.fillStyle = ink; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(text, w / 2, h * .53);
    });
  }
  // a flat board lettered correctly on both sides, facing up and down the river
  function board(texture, x, y, z, width, height, f) {
    const lx = -f.tz, lz = f.tx, W = width / 2, H = height / 2, pos = [], uv = [];
    for (const side of [1, -1]) {                // 1 faces upstream, -1 faces downstream
      const ox = -f.tx * side * .08, oz = -f.tz * side * .08;
      // seen from upstream the reader's right is +across; from downstream it is the other way
      const at = (u, v) => [x + lx * side * (u * 2 - 1) * W + ox, y + (v * 2 - 1) * H, z + lz * side * (u * 2 - 1) * W + oz];
      for (const [u, v] of [[0, 0], [1, 0], [1, 1], [0, 0], [1, 1], [0, 1]]) { pos.push(...at(u, v)); uv.push(u, v); }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    g.computeVertexNormals(); g.computeBoundingSphere();
    return addMesh(g, new THREE.MeshBasicMaterial({map: texture, color: 0xeeeeee}), false, false);
  }

  const people = [], helmets = [], flags = {check: [], red: [], blue: [], yellow: []};
  const SHIRTS = [0xd9483b, 0x2f6fd0, 0xf2b523, 0x2e9e6b, 0xf0f0ea, 0x7b4fb3, 0xe8782c, 0x27333f, 0x4fb6c9];
  const SKIN = [0xf1c7a3, 0xd9a47c, 0xa97250, 0x7a4d33];
  function person(x, y, z, shirt, face, jump, helmet) {
    people.push({x, y, z, ry: face, s: between(.9, 1.08), color: shirt, skin: pick(SKIN), jump, phase: rnd() * 6.28, rate: between(6, 10)});
    if (helmet !== undefined) helmets.push({x, y: y + 3.02 * people[people.length - 1].s, z, ry: face, sx: .42, sy: .26, sz: .42, color: helmet});
  }
  const facing = (x, z, tx, tz) => Math.atan2(tx - x, tz - z);   // turns local +z towards a target
  function flagPole(kind, x, y, z, height, f) {
    built.beam([x, y - 1.5, z], [x, y + height, z], .22, 0xd8dde2);
    flags[kind].push({x, y: y + height - .95, z, ry: yawAlong(f) + between(-.35, .35), s: 1, phase: rnd() * 6.28});
  }
  function tent(x, y, z, yaw, canvas) {
    const c = Math.cos(yaw), s = Math.sin(yaw);
    for (const [u, v] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
      const px = x + u * 2.3 * c + v * 2.3 * s, pz = z - u * 2.3 * s + v * 2.3 * c;
      built.beam([px, y - 2, pz], [px, y + 3.7, pz], .2, 0xe8e8e4);
    }
    built.cone(x, y + 3.6, z, 3.5, 0, 2.1, 4, canvas, -yaw + Math.PI / 4);
    built.box(x, y + 3.45, z, 4.9, .35, 4.9, canvas, yaw, .82);
    built.box(x, y + 1.35, z, 3, .18, 1.1, 0xb9b2a4, yaw);       // table
    clearOut(x, z, 7);
  }

  // ---------------------------------------------------------------- start: platform, ramp, banner, officials
  {
    const s = 0.006, f = frame(s), yaw = yawAlong(f), hw = f.halfWidth, side = 1;
    let deckY = f.y + 3.2;
    for (const along of [-9, -3, 3]) {
      const q = spot(s, along, side * (hw + 9));
      deckY = Math.max(deckY, course.groundHeight(q.x, q.z) + .1);
    }
    deckY = Math.min(deckY, f.y + 7);
    const P = spot(s, -3, side * (hw + 7));
    built.box(P.x, deckY, P.z, 13, .6, 10, 0x9a7650, yaw);
    for (let i = -2; i <= 2; i++) built.box(P.x + f.tx * i * 2.6, deckY + .34, P.z + f.tz * i * 2.6, .14, .06, 10, 0x6f5236, yaw);
    for (const along of [-9, -3, 3]) for (const across of [hw + 3, hw + 11]) {
      const q = spot(s, along, side * across);
      built.beam([q.x, f.y - 3, q.z], [q.x, deckY, q.z], .6, 0x5f4630);
    }
    // the launch ramp stops at the water's edge, plank by plank so a bend or widening cannot push it in
    for (let i = -2; i <= 2; i++) {
      const edge = (along, off, y) => {
        const sp = clamp(s + along / course.length, 0, 1.05), q = spot(sp, 0, side * (frame(sp).halfWidth + off));
        return [q.x, y, q.z];
      };
      const d = i * 1.15;
      built.beam(edge(d, 2.2, deckY), edge(4.5 + d, .9, f.y + .25), .95, i % 2 ? 0xd7682e : 0xc95c26);
    }
    for (const along of [-9.2, -4, 3.2]) {
      const a = spot(s, along, side * (hw + 11.8));
      built.beam([a.x, deckY, a.z], [a.x, deckY + 2, a.z], .2, 0xe6e6e0);
    }
    const r0 = spot(s, -9.2, side * (hw + 11.8)), r1 = spot(s, 3.2, side * (hw + 11.8));
    built.beam([r0.x, deckY + 2, r0.z], [r1.x, deckY + 2, r1.z], .2, 0xe6e6e0);
    for (const [along, across] of [[-6, hw + 5], [-2, hw + 9], [1.5, hw + 6], [-7, hw + 10]]) {
      const q = spot(s, along, side * across);
      person(q.x, deckY + .3, q.z, rnd() < .5 ? 0xe9531f : 0x1f4f9c, facing(q.x, q.z, f.x + f.tx * 8, f.z + f.tz * 8), 0, 0xf4f4f0);
    }
    clearOut(P.x, P.z, 17);
    // banner on a cable between two masts
    const H = f.y + 16.5, ends = [];
    for (const k of [-1, 1]) {
      const q = spot(s, 4, k * (hw + 4.5)), g = footing(q.x, q.z, f.y), tip = Math.max(H, g + 5);
      built.beam([q.x, g - 2.5, q.z], [q.x, tip + .8, q.z], .65, 0x3a4248);
      ends.push([q.x, H, q.z]); clearOut(q.x, q.z, 7);
      flagPole(k > 0 ? "red" : "blue", q.x + f.tx * 3, footing(q.x + f.tx * 3, q.z + f.tz * 3, f.y), q.z + f.tz * 3, 8, f);
    }
    built.beam(ends[0], ends[1], .2, 0x22282c);
    const c = spot(s, 4, 0), width = Math.min(26, hw * 1.7);
    board(textTexture("WILD WATER START", 1024, 160, "#0f3f6e", "#ffffff"), c.x, H - 2.35, c.z, width, 4.2, f);
    const t = spot(s, -14, side * (hw + 12));
    if (clearance(t.x, t.z) > 4) tent(t.x, footing(t.x, t.z, f.y), t.z, yaw, 0x2d6cb8);
    for (let i = 0; i < 16; i++) {
      const q = spot(s, between(-12, 16), -side * (hw + between(3, 12)));
      if (clearance(q.x, q.z) < 2) continue;
      person(q.x, footing(q.x, q.z, f.y), q.z, pick(SHIRTS), facing(q.x, q.z, c.x, c.z), .7);
      clearOut(q.x, q.z, 5);
    }
  }

  // ---------------------------------------------------------------- finish: gantry, flags, hut, tents, crowd
  {
    const s = 1, f = frame(s), yaw = yawAlong(f), hw = f.halfWidth, H = f.y + 17, legs = [];
    for (const k of [-1, 1]) {
      const posts = [];
      const g = footing(spot(s, 0, k * (hw + 5)).x, spot(s, 0, k * (hw + 5)).z, f.y);
      const tip = Math.max(H + 1, g + 6);
      for (const along of [-1.1, 1.1]) {
        const q = spot(s, along, k * (hw + 5));
        built.beam([q.x, g - 3, q.z], [q.x, tip, q.z], .5, 0xc9d0d6);
        posts.push(q);
      }
      for (let y = g + 1, n = 0; y + 2.2 < tip; y += 2.2, n++) {
        const a = posts[n % 2], b = posts[(n + 1) % 2];
        built.beam([a.x, y, a.z], [b.x, y + 2.2, b.z], .22, 0xaab2b8);
      }
      const m = spot(s, 0, k * (hw + 5));
      legs.push([m.x, H, m.z]); clearOut(m.x, m.z, 8);
      flagPole("check", m.x, tip - .5, m.z, 3.6, f);
    }
    built.beam(legs[0], legs[1], .5, 0xd5dbe0);
    built.beam([legs[0][0], H - 1, legs[0][2]], [legs[1][0], H - 1, legs[1][2]], .22, 0x22282c);
    const c = spot(s, 0, 0), width = Math.min(20, hw * 1.3);
    board(textTexture("FINISH", 1024, 200, "#c9261d", "#ffffff", true), c.x, H - 3.15, c.z, width, 4.1, f);
    // small checkered flags along the cable, well above the paddlers
    for (let u = -.92; u <= .93; u += .115) {
      if (Math.abs(u * (hw + 5)) < width / 2 + 1) continue;
      const q = spot(s, 0, u * (hw + 5));
      flags.check.push({x: q.x, y: H - 1.9, z: q.z, ry: yaw - Math.PI / 2 + between(-.3, .3), s: .62, phase: rnd() * 6.28});
    }
    // timing hut on one bank
    const h = spot(s, 3, -(hw + 12.5)), hy = footing(h.x, h.z, f.y);
    built.box(h.x, hy - 1, h.z, 7.6, 2.4, 6, 0x6d6660, yaw);
    built.box(h.x, hy + 2.4, h.z, 7, 4.6, 5.4, 0xe9dfc8, yaw);
    built.box(h.x, hy + 4.95, h.z, 8.2, .5, 6.6, 0x8c2f27, yaw);
    built.box(h.x - f.tz * 2.75, hy + 3.1, h.z + f.tx * 2.75, 5.4, 1.7, .2, 0x2b4a60, yaw);
    board(textTexture("TIMING", 384, 96, "#1c2730", "#ffd23f"), h.x, hy + 6.2, h.z, 5.2, 1.4, f);
    clearOut(h.x, h.z, 10);
    // tents behind the crowd
    const TENTS = [0xf2f2ec, 0xd9483b, 0x2f6fd0, 0xf2b523, 0x2e9e6b];
    [[-18, 1], [-9, 1], [1, 1], [11, 1], [-14, -1], [14, -1]].forEach(([along, k], i) => {
      const q = spot(s, along, k * (hw + 20));
      if (clearance(q.x, q.z) > 6) tent(q.x, footing(q.x, q.z, f.y), q.z, yaw, TENTS[i % TENTS.length]);
    });
    // barriers, flags and spectators on both banks
    for (const k of [-1, 1]) {
      let last = null;
      for (let along = -34; along <= 20; along += 3) {
        const q = spot(s + along / course.length, 0, 0);
        const p = spot(s + along / course.length, 0, k * (q.f.halfWidth + 2.6));
        if (clearance(p.x, p.z) < 1.8) { last = null; continue; }
        const y = footing(p.x, p.z, p.f.y);
        built.beam([p.x, y - .8, p.z], [p.x, y + 1.4, p.z], .22, 0xeeeeea);
        if (last) built.beam(last, [p.x, y + 1.25, p.z], .18, k > 0 ? 0xe9531f : 0x1f6fc0);
        last = [p.x, y + 1.25, p.z];
      }
      for (let along = -30; along <= 18; along += 12) {
        const q = spot(s + along / course.length, 0, k * (hw + 14));
        if (clearance(q.x, q.z) > 3) flagPole(along % 24 === 6 || along % 24 === -18 ? "yellow" : k > 0 ? "red" : "blue", q.x, footing(q.x, q.z, q.f.y), q.z, 9, q.f);
      }
      for (let i = 0; i < (k > 0 ? 120 : 80); i++) {
        const along = between(-32, 18), at = spot(s + along / course.length, 0, 0);
        const q = spot(s + along / course.length, between(-.8, .8), k * (at.f.halfWidth + between(3.8, 14)));
        if (clearance(q.x, q.z) < 2.8) continue;
        if ((q.x - h.x) ** 2 + (q.z - h.z) ** 2 < 30) continue;
        person(q.x, footing(q.x, q.z, q.f.y), q.z, pick(SHIRTS), facing(q.x, q.z, q.f.x, q.f.z) + between(-.4, .4), 1);
      }
      for (let along = -36; along <= 22; along += 9) {
        const q = spot(s + along / course.length, 0, k * (hw + 10));
        clearOut(q.x, q.z, 14);
      }
    }
  }

  // ---------------------------------------------------------------- footbridge half way down
  {
    const s = 0.5, f = frame(s), yaw = yawAlong(f), hw = f.halfWidth;
    const half = hw + 13, deck = f.y + 11.8;           // underside stays more than 9 above the water
    const c = spot(s, 0, 0), lx = -f.tz, lz = f.tx;
    const at = (across, along, y) => [c.x + lx * across + f.tx * along, y, c.z + lz * across + f.tz * along];
    built.box(c.x, deck, c.z, 4.4, .55, half * 2, 0x8d6c49, yaw);
    for (const e of [-1, 1]) {
      built.beam(at(-half, e * 2.1, deck - .35), at(half, e * 2.1, deck - .35), .45, 0x4a3a2a);
      built.beam(at(-half, e * 2.1, deck + 2), at(half, e * 2.1, deck + 2), .2, 0xd7d2c4);
      for (let a = -half; a <= half + .01; a += half / 7) built.beam(at(a, e * 2.1, deck), at(a, e * 2.1, deck + 2), .18, 0xd7d2c4);
      // two towers a side and the sagging cables above the deck
      const t = hw + 7.5;
      for (const k of [-1, 1]) {
        const p = at(k * t, e * 2.6, 0), g = footing(p[0], p[2], f.y);
        built.beam([p[0], Math.min(g, deck) - 3, p[2]], [p[0], deck + 8, p[2]], .8, 0x9b2f26);
        const anchor = at(k * (half + 6), e * 2.6, 0);
        built.beam([p[0], deck + 8, p[2]], [anchor[0], Math.min(footing(anchor[0], anchor[2], f.y), deck), anchor[2]], .22, 0x2c3236);
      }
      let prev = null;
      for (let i = 0; i <= 14; i++) {
        const u = i / 14 * 2 - 1, y = deck + 2.4 + 5.6 * u * u, p = at(u * t, e * 2.6, y);
        if (prev) built.beam(prev, p, .24, 0x2c3236);
        if (i > 0 && i < 14) built.beam(p, at(u * t, e * 2.1, deck), .1, 0x555d62);
        prev = p;
      }
    }
    for (const k of [-1, 1]) {
      built.beam(at(k * (hw + 7.5), -2.6, deck + 7.7), at(k * (hw + 7.5), 2.6, deck + 7.7), .5, 0x9b2f26);
      // steps down to the bank, entirely outside the channel
      const end = at(k * half, 0, deck), out = at(k * (half + 11), 0, 0);
      const g = footing(out[0], out[2], f.y);
      built.beam(end, [out[0], Math.min(g, deck), out[2]], 1.1, 0x7a5d3f);
      built.box(end[0], (deck + footing(end[0], end[2], f.y)) / 2 - 2, end[2], 4, Math.max(1, deck - footing(end[0], end[2], f.y) + 3), 1.6, 0x8b857b, yaw);
      for (let a = 0; a <= 3; a++) { const q = at(k * (hw + 6 + a * 6), 0, 0); clearOut(q[0], q[2], 9); }
    }
    for (let i = 0; i < 34; i++) {
      const across = between(-half + 2, half - 2), e = rnd() < .65 ? -1.35 : 1.35;
      const p = at(across, e + between(-.2, .2), deck + .28);
      person(p[0], p[1], p[2], pick(SHIRTS), facing(0, 0, f.tx * Math.sign(e), f.tz * Math.sign(e)), .35);
    }
  }

  // ---------------------------------------------------------------- name boards and safety crew at the rapids
  const rapids = course.rapids || [];
  rapids.forEach((r, i) => {
    const s = clamp(r.s0, 0.012, 0.99), f0r = frame(s), hw = f0r.halfWidth;
    for (const side of i % 2 ? [-1, 1] : [1, -1]) {
      const p = spot(s, 0, side * (hw + 6.5));
      if (clearance(p.x, p.z) < 4) continue;
      const y = footing(p.x, p.z, f0r.y), top = y + 6;
      for (const k of [-1, 1]) built.beam([p.x - f0r.tz * k * 2.9, y - 2, p.z + f0r.tx * k * 2.9], [p.x - f0r.tz * k * 2.9, top, p.z + f0r.tx * k * 2.9], .35, 0x5f4630);
      board(textTexture(String(r.name).toUpperCase(), 512, 160, "#f6e9c3", "#4a2a12"), p.x - f0r.tx * .3, top - 1.1, p.z - f0r.tz * .3, 7.6, 2.5, f0r);
      clearOut(p.x, p.z, 8);
      clearOut(p.x - f0r.tx * 9, p.z - f0r.tz * 9, 6);      // keep the view of the board open from upstream
      break;
    }
  });
  const crewAt = rapids.length > 2 ? [rapids[Math.floor(rapids.length / 3)], rapids[rapids.length - 1]] : rapids.slice(0, 2);
  crewAt.forEach((r, i) => {
    const sm = clamp((r.s0 + r.s1) / 2, 0.02, 0.97), first = i % 2 ? 1 : -1;
    [[0, first, 0], [9, -first, 0]].forEach(([along, side]) => {
      const f1 = frame(clamp(sm + along / course.length, 0, 1));
      const p = spot(sm + along / course.length, 0, side * (f1.halfWidth + 2.9));
      if (clearance(p.x, p.z) < 1.6) return;
      const y = Math.max(f1.y + .9, course.groundHeight(p.x, p.z) + .5);
      built.lump(p.x, y - 1.15, p.z, 2.7, 1.9, 2.4, 0x8a8479, .35);
      const face1 = facing(p.x, p.z, p.f.x - p.f.tx * 8, p.f.z - p.f.tz * 8);
      person(p.x, y + .55, p.z, 0xffd400, face1, 0, 0xd6261b);
      const dx = Math.sin(face1), dz = Math.cos(face1);
      const hand = [p.x + dx * .8, y + 2.5, p.z + dz * .8], bag = [p.x + dx * 1.2, y + .85, p.z + dz * 1.2];
      built.box(hand[0], hand[1], hand[2], .5, .7, .5, 0xff6a13, face1);
      built.beam(hand, bag, .12, 0xffe14a);
      built.box(bag[0], bag[1] - .1, bag[2], .8, .35, .8, 0xffe14a, face1);
      clearOut(p.x, p.z, 7);
    });
  });
  if (!built.empty()) addMesh(built.geometry(), solid, true, true);

  // ---------------------------------------------------------------- people
  const body = Builder();
  body.box(0, .68, 0, .62, 1.36, .4, 0x5a5a62);             // legs
  body.box(0, 1.95, 0, .86, 1.22, .5, 0xffffff);            // torso
  for (const k of [-1, 1]) body.beam([k * .52, 2.4, 0], [k * .82, 1.35, .08], .24, 0xd8d8d8);
  const head = Builder();
  head.lump(0, 2.88, 0, .34, .38, .34, 0xffffff);
  const bodies = instanced(body.geometry(), solid, people, true, true);
  const heads = instanced(head.geometry(), solid, people.map(p => Object.assign({}, p, {color: p.skin})), false, false);
  const hat = Builder();
  hat.lump(0, 0, 0, 1, 1, 1, 0xffffff);
  if (helmets.length) instanced(hat.geometry(), solid, helmets, false, false);
  if (bodies.instanceMatrix.setUsage) { bodies.instanceMatrix.setUsage(THREE.DynamicDrawUsage); heads.instanceMatrix.setUsage(THREE.DynamicDrawUsage); }

  // ---------------------------------------------------------------- flags (one waving cloth per colour)
  const cloths = [];
  const FW = 2.8, FH = 1.8, FSEG = 8;
  function cloth(list, material) {
    if (!list.length) return;
    const pos = [], uv = [], index = [];
    for (let i = 0; i <= FSEG; i++) for (let j = 0; j <= 1; j++) { pos.push(i / FSEG * FW, (j - .5) * FH, 0); uv.push(i / FSEG, j); }
    for (let i = 0; i < FSEG; i++) { const a = i * 2; index.push(a, a + 2, a + 3, a, a + 3, a + 1); }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    g.setIndex(index); g.computeVertexNormals(); g.computeBoundingSphere();
    instanced(g, material, list, false, false);
    cloths.push({geometry: g, phase: cloths.length * 1.7});
  }
  const flagMat = options => new THREE.MeshBasicMaterial(Object.assign({side: THREE.DoubleSide}, options));
  const checker = canvasTexture(192, 128, (g) => {
    for (let r = 0; r < 4; r++) for (let c = 0; c < 6; c++) { g.fillStyle = (r + c) % 2 ? "#101010" : "#ffffff"; g.fillRect(c * 32, r * 32, 32, 32); }
  });
  cloth(flags.check, flagMat({map: checker}));
  cloth(flags.red, flagMat({color: 0xe0392b}));
  cloth(flags.blue, flagMat({color: 0x2374cc}));
  cloth(flags.yellow, flagMat({color: 0xf6c514}));

  // ---------------------------------------------------------------- trees and crags
  function pine(simple) {
    const b = Builder();
    if (simple) {
      b.cone(0, .12, 0, .34, 0, .62, 5, 0xffffff, 0, .86);
      b.cone(0, .46, 0, .25, 0, .54, 5, 0xffffff, .6, 1);
    } else {
      b.cone(0, -.05, 0, .045, .03, .3, 3, 0x6a4a30);
      b.cone(0, .16, 0, .31, 0, .42, 7, 0xffffff, 0, .8);
      b.cone(0, .39, 0, .25, 0, .38, 7, 0xffffff, .45, .92);
      b.cone(0, .63, 0, .18, 0, .37, 7, 0xffffff, .9, 1.04);
    }
    return b.geometry();
  }
  function broadleaf() {
    const b = Builder();
    b.cone(0, -.05, 0, .05, .035, .5, 3, 0x735539);
    b.lump(0, .66, 0, .36, .34, .36, 0xffffff, .3);
    b.lump(.17, .52, .1, .24, .22, .24, 0xffffff, .3, .86);
    return b.geometry();
  }
  const nearPines = [], farPines = [], leafy = [], crags = [];
  const PINE = [0x2f5535, 0x38613a, 0x294b34, 0x446b38, 0x31584a];
  const LEAF = [0x6f9440, 0x84a342, 0x5c8a3d, 0x9aa645];
  const WANT_NEAR = 950, WANT_FAR = 4300, WANT_LEAF = 520, WANT_CRAG = 420;
  // scatter evenly along the whole valley: pick a piece of river, then a distance out to one side
  function scatter(minOut, maxOut, bias) {
    const k = Math.floor(rnd() * all.length) % all.length, p = all[k];
    const q = all[k + 1 < all.length && k !== real.length - 1 ? k + 1 : k - 1];
    const dx = q.x - p.x, dz = q.z - p.z, m = Math.hypot(dx, dz) || 1, side = rnd() < .5 ? -1 : 1;
    const out = minOut + (maxOut - minOut) * Math.pow(rnd(), bias);
    return {x: p.x - dz / m * side * out + between(-3, 3), z: p.z + dx / m * side * out + between(-3, 3)};
  }
  // `reach` is how far the thing spreads sideways: its edge must also stay well clear of the water
  function site(x, z, reach) {
    const sv = survey(x, z);
    if (sv.dr - sv.near.hw < 8 + reach) return null;
    if (sv.dv - sv.nearAll.hw < 7 + reach) return null;
    if (blocked(x, z, reach)) return null;
    const y = surface(x, z, sv.dr);
    if (y === null) return null;
    if (sv.dr < 70 && y < sv.near.y + 1) return null;
    const dx = surface(x + 2.5, z, sv.dr), dz = surface(x, z + 2.5, sv.dr);
    const steep = Math.hypot((dx === null ? y : dx) - y, (dz === null ? y : dz) - y) / 2.5;
    return {y, steep, d: sv.dr, dv: sv.dv, edge: sv.dr - sv.near.hw};
  }
  for (let tries = 0; tries < 6000 && nearPines.length < WANT_NEAR; tries++) {
    const p = scatter(20, 78, 1.1), h = between(7, 14), at = site(p.x, p.z, h * .31);
    if (!at || at.d > 80 || at.steep > 1.5) continue;
    if (at.edge < 24 && rnd() < .55) continue;                  // thinner beside the water, so cameras can see in
    const tall = at.edge < 22 ? h * .72 : h;
    nearPines.push({x: p.x, y: at.y - .5, z: p.z, ry: rnd() * 6.28, sx: tall * between(.85, 1.1), sy: tall, sz: tall * between(.85, 1.1), color: pick(PINE)});
  }
  for (let tries = 0; tries < 14000 && farPines.length < WANT_FAR; tries++) {
    const p = scatter(62, 215, 1.15), h = between(9, 18), at = site(p.x, p.z, h * .34);
    if (!at || at.dv < 62 || at.steep > 1.7) continue;
    if (noise(p.x / 55 + 20, p.z / 55) < .27) continue;          // clearings and rock faces show through
    farPines.push({x: p.x, y: at.y - 1, z: p.z, ry: rnd() * 6.28, sx: h * between(.95, 1.25), sy: h, sz: h * between(.95, 1.25), color: pick(PINE)});
  }
  for (let tries = 0; tries < 4000 && leafy.length < WANT_LEAF; tries++) {
    const p = scatter(19, 90, 1.5), h = between(4.5, 9.5), at = site(p.x, p.z, h * .42);
    if (!at || at.steep > 1.2) continue;
    leafy.push({x: p.x, y: at.y - .4, z: p.z, ry: rnd() * 6.28, sx: h, sy: h * between(.85, 1.15), sz: h, color: pick(LEAF)});
  }
  for (let tries = 0; tries < 5000 && crags.length < WANT_CRAG; tries++) {
    const p = scatter(30, 110, 1.2), r = between(1.2, 3) + (rnd() < .14 ? between(2, 4) : 0), at = site(p.x, p.z, r * 1.2);
    if (!at) continue;
    if (at.steep < .55 && rnd() < .8) continue;
    const tall = at.steep > .8 ? between(1, 2) : between(.6, 1);
    crags.push({x: p.x, y: at.y - r * .25, z: p.z, rx: between(-.2, .2), ry: rnd() * 6.28, rz: between(-.2, .2),
                sx: r, sy: r * tall, sz: r * between(.7, 1.1), color: pick([0x8d857a, 0x9c9384, 0x746d63, 0xa89d8a])});
  }
  // near trees go in four stretches of the valley, each with its own bounds, so unseen ones are skipped
  function inStretches(list, make, cast) {
    const alongX = hi.x - lo.x > hi.z - lo.z;
    const sorted = list.slice().sort((a, b) => (alongX ? a.x - b.x : a.z - b.z));
    for (let c = 0; c < 4; c++) {
      const part = sorted.slice(Math.floor(c * sorted.length / 4), Math.floor((c + 1) * sorted.length / 4));
      if (!part.length) continue;
      const m = instanced(make(), solid, part, cast, false);
      let cx = 0, cy = 0, cz = 0, r = 0;
      for (const p of part) { cx += p.x; cy += p.y; cz += p.z; }
      cx /= part.length; cy /= part.length; cz /= part.length;
      for (const p of part) r = Math.max(r, Math.hypot(p.x - cx, p.y - cy, p.z - cz) + p.sy * 1.2);
      m.geometry.boundingSphere = new THREE.Sphere(new THREE.Vector3(cx, cy, cz), r);
      m.frustumCulled = true;
    }
  }
  inStretches(nearPines, () => pine(false), true);
  instanced(pine(true), solid, farPines, false, false);
  instanced(broadleaf(), solid, leafy, true, false);
  const crag = Builder();
  crag.lump(0, 0, 0, 1, 1, 1, 0xffffff, .6);
  instanced(crag.geometry(), solid, crags, false, true);

  // ---------------------------------------------------------------- circling birds
  const wing = Builder();
  wing.tri([0, 0, .35], [-1.7, .45, -.25], [0, 0, -.35], 0xffffff);
  wing.tri([0, 0, .35], [0, 0, -.35], [1.7, .45, -.25], 0xffffff);
  const birds = [];
  [[0.12, 4], [0.5, 3], [0.9, 4]].forEach(([s, n]) => {
    const f = frame(s);
    for (let i = 0; i < n; i++) birds.push({cx: f.x + between(-14, 14), cz: f.z + between(-14, 14), cy: f.y + between(38, 62),
      r: between(16, 34), speed: between(.18, .3) * (s === .5 ? -1 : 1), phase: i * 1.7 + rnd(), flap: between(5, 7.5),
      x: f.x, y: f.y + 45, z: f.z, s: between(.8, 1.15)});
  });
  const flock = instanced(wing.geometry(), new THREE.MeshBasicMaterial({color: 0x2b2a28, side: THREE.DoubleSide}), birds, false, false);

  // ---------------------------------------------------------------- animation
  let time = 0, mood = 0;
  function update(clock, dt, excitement) {
    const step = Number.isFinite(dt) ? clamp(dt, 0, .1) : 0;
    time = Number.isFinite(clock) ? clock : time + step;
    mood += (clamp(excitement || 0, 0, 1) - mood) * Math.min(1, step * 3);
    for (const c of cloths) {
      const p = c.geometry.attributes.position;
      for (let i = 0; i <= FSEG; i++) {
        const u = i / FSEG, w = u * (Math.sin(time * 7 - u * 7 + c.phase) * .34 + Math.sin(time * 3.1 - u * 3) * .18);
        for (let j = 0; j < 2; j++) p.setXYZ(i * 2 + j, u * FW, (j - .5) * FH - u * u * .22 + w * .12, w);
      }
      p.needsUpdate = true;
    }
    for (let i = 0; i < people.length; i++) {
      const p = people[i];
      const hop = p.jump ? Math.max(0, Math.sin(time * p.rate + p.phase)) * (.04 + .75 * mood * mood) * p.jump : 0;
      const sway = p.jump ? Math.sin(time * 1.3 + p.phase) * (.1 + .2 * mood) : 0;
      dummy.position.set(p.x, p.y + hop, p.z); dummy.rotation.set(0, p.ry + sway, 0); dummy.scale.set(p.s, p.s, p.s);
      dummy.updateMatrix(); bodies.setMatrixAt(i, dummy.matrix); heads.setMatrixAt(i, dummy.matrix);
    }
    bodies.instanceMatrix.needsUpdate = true; heads.instanceMatrix.needsUpdate = true;
    for (let i = 0; i < birds.length; i++) {
      const b = birds[i], a = b.phase + time * b.speed, dir = Math.sign(b.speed);
      dummy.position.set(b.cx + Math.cos(a) * b.r, b.cy + Math.sin(time * .4 + b.phase) * 3, b.cz + Math.sin(a) * b.r);
      dummy.rotation.set(0, Math.atan2(-Math.sin(a) * dir, Math.cos(a) * dir), -.2 * dir);
      const glide = smooth(-.2, .5, Math.sin(time * .55 + b.phase * 2));
      dummy.scale.set(b.s, b.s * (.4 + glide * Math.sin(time * b.flap + b.phase) * 1.5), b.s);
      dummy.updateMatrix(); flock.setMatrixAt(i, dummy.matrix);
    }
    flock.instanceMatrix.needsUpdate = true;
  }
  update(0, 0, 0);

  return {scene, sun, update};
}
