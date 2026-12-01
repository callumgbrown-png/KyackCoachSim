// Water effects for the whitewater venue: wakes, paddle splashes, spray and swimmers. Plain script, three.js r128 core only.
// createRiverEffects(THREE, scene) -> {track(dt, clock, items), clear()}
// Everything lives in fixed pools drawn in four calls (foam, spray, swimmers, loose paddles); nothing is allocated per frame.
function createRiverEffects(THREE, scene) {
  "use strict";
  const BOATS = 9, TRAIL = 720, SPRAY = 900, RING = 12, ATTACHED = BOATS * (3 + RING), QUADS = TRAIL + ATTACHED;
  const BOW = 4.15, STERN = -4.2, GRAVITY = 16.7, TAU = Math.PI * 2, LIFT = 0.08;

  let seed = 90217;
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const spread = a => (rnd() * 2 - 1) * a;
  const unit = v => v > 0 ? (v < 1 ? v : 1) : 0;                          // NaN becomes 0

  // ---------------------------------------------------------------- textures
  function canvasTexture(w, h, draw) {
    const c = document.createElement("canvas"); c.width = w; c.height = h;
    draw(c.getContext("2d"));
    return new THREE.CanvasTexture(c);
  }
  function dot(x, cx, cy, r, alpha) {
    x.fillStyle = "rgba(255,255,255," + alpha.toFixed(3) + ")"; x.beginPath(); x.arc(cx, cy, r, 0, TAU); x.fill();
  }
  // left half: a round patch of foam; right half: a streak, thick and bright at its right-hand end
  const foamMap = canvasTexture(256, 128, x => {
    for (let i = 0; i < 300; i++) {
      const a = rnd() * TAU, r = Math.pow(rnd(), 0.75) * 52;
      dot(x, 64 + Math.cos(a) * r, 64 + Math.sin(a) * r, 1.5 + rnd() * 5.5, 0.12 + 0.45 * (1 - r / 56));
    }
    for (let i = 0; i < 420; i++) {
      const t = Math.pow(rnd(), 0.7), fade = Math.min(1, (1 - t) * 8);    // t: 0 tail, 1 head
      dot(x, 136 + t * 112, 64 + spread(1) * (34 - t * 20), 1 + rnd() * (2 + t * 3), (0.08 + 0.6 * t) * (0.35 + 0.65 * fade));
    }
  });
  // a clump of droplets
  const sprayMap = canvasTexture(64, 64, x => {
    const g = x.createRadialGradient(32, 32, 0, 32, 32, 26);
    g.addColorStop(0, "rgba(255,255,255,0.75)"); g.addColorStop(1, "rgba(255,255,255,0)");
    x.fillStyle = g; x.fillRect(0, 0, 64, 64);
    for (let i = 0; i < 26; i++) {
      const a = rnd() * TAU, r = rnd() * 25;
      dot(x, 32 + Math.cos(a) * r, 32 + Math.sin(a) * r, 1 + rnd() * 3.2, 0.45 + rnd() * 0.5);
    }
  });

  function material(map, color, vertex, extra) {
    const uniforms = THREE.UniformsUtils.merge([THREE.UniformsLib.fog, {tint: {value: new THREE.Color(color)}, scale: {value: 600}}]);
    uniforms.map = {value: map};
    return new THREE.ShaderMaterial(Object.assign({
      uniforms, vertexShader: vertex, transparent: true, depthWrite: false, fog: true,
      fragmentShader: [
        "uniform sampler2D map; uniform vec3 tint; varying float vAlpha;",
        extra.points ? "" : "varying vec2 vUv;",
        "#include <fog_pars_fragment>",
        "void main() {",
        "  float a = texture2D(map, " + (extra.points ? "gl_PointCoord" : "vUv") + ").a * vAlpha;",
        "  if (a < 0.015) discard;",
        "  gl_FragColor = vec4(tint, a);",
        "  #include <fog_fragment>",
        "}"].join("\n"),
    }, extra.side === undefined ? {} : {side: extra.side}));
  }
  function dynamic(geometry, name, array, size) {
    const a = new THREE.BufferAttribute(array, size); a.setUsage(THREE.DynamicDrawUsage); geometry.setAttribute(name, a); return a;
  }
  // upload only the part in use
  function send(attribute, count) { attribute.updateRange.offset = 0; attribute.updateRange.count = count * attribute.itemSize; attribute.needsUpdate = true; }

  // ---------------------------------------------------------------- foam lying on the water
  const quadPos = new Float32Array(QUADS * 12), quadUv = new Float32Array(QUADS * 8), quadAlpha = new Float32Array(QUADS * 4);
  const index = new Uint16Array(QUADS * 6);
  for (let i = 0; i < QUADS; i++) index.set([i * 4, i * 4 + 2, i * 4 + 1, i * 4, i * 4 + 3, i * 4 + 2], i * 6);
  const foamGeo = new THREE.BufferGeometry();
  const foamAttr = [dynamic(foamGeo, "position", quadPos, 3), dynamic(foamGeo, "uv", quadUv, 2), dynamic(foamGeo, "alpha", quadAlpha, 1)];
  foamGeo.setIndex(new THREE.BufferAttribute(index, 1));
  const foamMat = material(foamMap, 0xf1f8fa, [
    "attribute float alpha; varying float vAlpha; varying vec2 vUv;",
    "#include <fog_pars_vertex>",
    "void main() {",
    "  vAlpha = alpha; vUv = uv;",
    "  vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);",
    "  gl_Position = projectionMatrix * mvPosition;",
    "  #include <fog_vertex>",
    "}"].join("\n"), {side: THREE.DoubleSide});
  const foam = new THREE.Mesh(foamGeo, foamMat);
  let quads = 0;
  const CORNER_U = [0, 1, 1, 0], CORNER_V = [0, 0, 1, 1];
  // (ax, az) is the unit direction of the texture's u axis; tile 0 is the patch, 1 the streak
  function quad(x, y, z, ax, az, len, wid, alpha, tile) {
    if (quads >= QUADS || !(alpha > 0.01)) return;
    for (let k = 0; k < 4; k++) {
      const u = CORNER_U[k], v = CORNER_V[k], a = (u - 0.5) * len, b = (v - 0.5) * wid, p = quads * 12 + k * 3, t = quads * 8 + k * 2;
      quadPos[p] = x + ax * a - az * b; quadPos[p + 1] = y; quadPos[p + 2] = z + az * a + ax * b;
      quadUv[t] = (tile + 0.01 + u * 0.98) * 0.5; quadUv[t + 1] = v;
      quadAlpha[quads * 4 + k] = alpha;
    }
    quads++;
  }
  const trail = [];
  for (let i = 0; i < TRAIL; i++) trail.push({x: 0, y: 0, z: 0, vx: 0, vz: 0, ax: 1, az: 0, len: 1, wid: 1, grow: 0, age: 0, life: 0, alpha: 0});
  let trailNext = 0;
  function puff(x, y, z, vx, vz, len, wid, grow, life, alpha) {
    const f = trail[trailNext]; trailNext = (trailNext + 1) % TRAIL;         // the oldest is reused when full
    const a = rnd() * TAU;
    f.x = x; f.y = y; f.z = z; f.vx = vx; f.vz = vz; f.ax = Math.cos(a); f.az = Math.sin(a);
    f.len = len; f.wid = wid; f.grow = grow; f.age = 0; f.life = life; f.alpha = alpha;
  }

  // ---------------------------------------------------------------- airborne spray
  const dropPos = new Float32Array(SPRAY * 3), dropSize = new Float32Array(SPRAY), dropAlpha = new Float32Array(SPRAY);
  const sprayGeo = new THREE.BufferGeometry();
  const sprayAttr = [dynamic(sprayGeo, "position", dropPos, 3), dynamic(sprayGeo, "size", dropSize, 1), dynamic(sprayGeo, "alpha", dropAlpha, 1)];
  const sprayMat = material(sprayMap, 0xf6fbff, [
    "attribute float size; attribute float alpha; uniform float scale; varying float vAlpha;",
    "#include <fog_pars_vertex>",
    "void main() {",
    "  vAlpha = alpha;",
    "  vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);",
    "  gl_Position = projectionMatrix * mvPosition;",
    "  gl_PointSize = min(96.0, size * scale / max(1.0, -mvPosition.z));",
    "  #include <fog_vertex>",
    "}"].join("\n"), {points: true});
  const spray = new THREE.Points(sprayGeo, sprayMat);
  const bufferSize = new THREE.Vector2();
  // droplets are sized in world units, whatever the resolution and lens
  spray.onBeforeRender = (renderer, _scene, camera) => {
    renderer.getDrawingBufferSize(bufferSize);
    const target = renderer.getRenderTarget && renderer.getRenderTarget();
    const height = target ? target.height : bufferSize.y;
    sprayMat.uniforms.scale.value = height * 0.5 * camera.projectionMatrix.elements[5];
    sprayMat.uniformsNeedUpdate = true;
  };
  const drops = [];
  for (let i = 0; i < SPRAY; i++) drops.push({x: 0, y: 0, z: 0, vx: 0, vy: 0, vz: 0, floor: 0, age: 0, life: 0, size: 0, alpha: 0});
  let dropNext = 0;
  function drop(x, water, z, vx, vy, vz, size, life, alpha) {
    const d = drops[dropNext]; dropNext = (dropNext + 1) % SPRAY;
    d.x = x; d.y = water + 0.15; d.z = z; d.vx = vx; d.vy = vy; d.vz = vz; d.floor = water - 0.05;
    d.age = 0; d.life = life; d.size = size; d.alpha = alpha;
  }
  // n droplets thrown from around (x, z): "wide" scatters the start, "out" the sideways speed, "up" is the launch speed
  function burst(n, x, water, z, vx, vz, wide, out, up, size) {
    for (let i = 0; i < n; i++) {
      drop(x + spread(wide), water, z + spread(wide), vx + spread(out), up * (0.45 + rnd() * 0.75), vz + spread(out),
        size * (0.55 + rnd() * 0.9), 0.35 + rnd() * 0.5, 0.5 + rnd() * 0.4);
    }
  }

  // ---------------------------------------------------------------- swimmer and loose paddle
  // one merged, vertex-coloured shape each, so every swimmer on the river costs one draw call
  function builder() {
    const pos = [], nor = [], col = [], c = new THREE.Color();
    // an ellipsoid, or the part of one between two latitudes, optionally tipped about X
    function blob(cx, cy, cz, rx, ry, rz, color, tip = 0, from = -Math.PI / 2, to = Math.PI / 2) {
      const W = 10, H = 6, ct = Math.cos(tip), st = Math.sin(tip);
      c.set(color);
      const vert = (i, j) => {
        const lon = i / W * TAU, lat = from + (to - from) * j / H;
        const ux = Math.cos(lat) * Math.cos(lon), uy = Math.sin(lat), uz = Math.cos(lat) * Math.sin(lon);
        const y = uy * ry, z = uz * rz, ny = uy / ry, nz = uz / rz, nx = ux / rx, l = Math.hypot(nx, ny, nz) || 1;
        pos.push(cx + ux * rx, cy + y * ct - z * st, cz + y * st + z * ct);
        nor.push(nx / l, (ny * ct - nz * st) / l, (ny * st + nz * ct) / l);
        col.push(c.r, c.g, c.b);
      };
      for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) {
        vert(i, j); vert(i, j + 1); vert(i + 1, j + 1);
        vert(i, j); vert(i + 1, j + 1); vert(i + 1, j);
      }
    }
    function build() {
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(pos), 3));
      g.setAttribute("normal", new THREE.BufferAttribute(new Float32Array(nor), 3));
      g.setAttribute("color", new THREE.BufferAttribute(new Float32Array(col), 3));
      return g;
    }
    return {blob, build};
  }
  function instanced(geometry) {
    const m = new THREE.InstancedMesh(geometry, new THREE.MeshLambertMaterial({vertexColors: true, side: THREE.DoubleSide}), BOATS);
    m.instanceMatrix.setUsage(THREE.DynamicDrawUsage); m.count = 0; return m;
  }
  const person = builder();                                                  // faces +X, waterline at y = 0
  person.blob(0, 0.02, 0, 0.34, 0.34, 0.46, 0xe4471d);                       // buoyancy aid
  person.blob(0, 0.2, 0, 0.36, 0.07, 0.42, 0x22262c);                        // its dark trim
  person.blob(0.03, 0.55, 0, 0.21, 0.25, 0.2, 0xc68c68);                     // head
  person.blob(0.01, 0.61, 0, 0.28, 0.25, 0.26, 0xf4d21f, 0, 0.05, Math.PI / 2);   // helmet
  person.blob(0.215, 0.57, 0.075, 0.025, 0.025, 0.03, 0x1c1a19);             // eyes
  person.blob(0.215, 0.57, -0.075, 0.025, 0.025, 0.03, 0x1c1a19);
  for (const side of [-1, 1]) {
    person.blob(0.2, 0.05, side * 0.62, 0.13, 0.12, 0.36, 0x1d4f8f, side * -0.12);   // arms held out
    person.blob(0.24, 0.07, side * 0.98, 0.11, 0.08, 0.11, 0xc68c68);                // hands
  }
  const paddle = builder();                                                  // lies along X, 2.1 m long
  paddle.blob(0, 0, 0, 1.55, 0.055, 0.055, 0x1b1d21);
  paddle.blob(1.5, 0, 0, 0.4, 0.035, 0.19, 0xf2f4f5);
  paddle.blob(-1.5, 0, 0, 0.4, 0.035, 0.19, 0xf2f4f5, 0.18);
  paddle.blob(1.74, 0.004, 0, 0.15, 0.04, 0.15, 0xd8262c);
  paddle.blob(-1.74, 0.004, 0, 0.15, 0.04, 0.15, 0xd8262c, 0.18);
  const swimmers = instanced(person.build()), paddles = instanced(paddle.build());
  const dummy = new THREE.Object3D(); dummy.rotation.order = "YZX";
  let swimming = 0;
  function place(mesh, i, x, y, z, yaw, pitch, roll) {
    dummy.position.set(x, y, z); dummy.rotation.set(roll, yaw, pitch, "YZX"); dummy.updateMatrix(); mesh.setMatrixAt(i, dummy.matrix);
  }

  for (const m of [foam, spray, swimmers, paddles]) { m.frustumCulled = false; m.visible = false; scene.add(m); }
  foam.renderOrder = 2; spray.renderOrder = 3;

  // ---------------------------------------------------------------- one record per boat
  const state = [];
  for (let i = 0; i < BOATS; i++) state.push({frame: -9, x: 0, z: 0, vx: 0, vz: 0, phase: 0, half: 0, base: 0, cool: 0, wake: 0, churn: 0, froth: 0, swim: false, since: 0});
  let frame = 0;

  function boat(s, it, dt, clock) {
    const x = +it.x, y = +it.y, z = +it.z, yaw = Number.isFinite(+it.yaw) ? +it.yaw : 0;
    const speed = unit(+it.speed), rough = unit(+it.rough), swim = !!it.swimming;
    const c = Math.cos(yaw), n = Math.sin(yaw);
    const fx = c, fz = -n, rx = n, rz = c;                                   // forward and right (+Z of the model)
    const jumped = Math.hypot(x - s.x, z - s.z) > 8;
    if (s.frame !== frame - 1 || jumped) {                                   // newly on the water: no history to compare with
      s.vx = s.vz = 0; s.base = rough; s.cool = 0; s.wake = 0; s.churn = 0; s.froth = 0; s.swim = swim; s.since = swim ? 1 : 0;
      s.phase = rnd() * TAU; s.half = Math.floor(s.phase / Math.PI);
    } else if (dt > 0) {
      const k = Math.min(1, dt * 8);
      s.vx += ((x - s.x) / dt - s.vx) * k; s.vz += ((z - s.z) / dt - s.vz) * k;
    }
    s.frame = frame; s.x = x; s.z = z;
    const pace = Math.min(30, Math.hypot(s.vx, s.vz));
    const wx = lz => x + fx * lz, wz = lz => z + fz * lz;                    // a point on the centre line
    const water = y, slope = Math.tan(+it.pitch || 0);

    if (swim && !s.swim) {                                                   // over she goes
      s.since = 0;
      burst(46, x, water, z, s.vx * 0.3, s.vz * 0.3, 1.3, 3.8, 7.5, 0.75);
    }
    s.swim = swim; if (swim) s.since += dt;

    // a sharp rise in roughness means the bow has dropped into a wave
    s.cool -= dt;
    const rise = rough - s.base;
    if (rise > 0.18 && rough > 0.35 && s.cool <= 0) {
      const big = unit(rise * 1.8);
      for (const side of [-1, 1]) burst(Math.round(10 + big * 18), wx(3.2) + rx * side * 0.8, water, wz(3.2) + rz * side * 0.8,
        s.vx * 0.55 + rx * side * 2.6, s.vz * 0.55 + rz * side * 2.6, 0.5, 1.6, 4.5 + big * 4, 0.7);
      puff(wx(3.4), water + LIFT, wz(3.4), s.vx * 0.2, s.vz * 0.2, 2.6, 2.6, 2.4, 0.9, 0.75);
      s.cool = 0.55;
    }
    s.base += (rough - s.base) * Math.min(1, dt * (rough > s.base ? 3 : 8));

    // continuous spray and loose foam in heavy water
    s.froth += dt * Math.max(0, rough - 0.4) * 55;
    while (s.froth >= 1) {
      s.froth -= 1;
      const lz = rnd() < 0.7 ? 2.4 + rnd() * 2 : spread(4), side = rnd() < 0.5 ? -1 : 1;
      drop(wx(lz) + rx * side * 0.6, water, wz(lz) + rz * side * 0.6,
        s.vx * 0.6 + rx * side * (0.8 + rnd() * 2), 2 + rnd() * 4.5 * rough, s.vz * 0.6 + rz * side * (0.8 + rnd() * 2),
        0.28 + rnd() * 0.45, 0.3 + rnd() * 0.4, 0.45 + rnd() * 0.4);
      if (rnd() < 0.22) puff(wx(spread(4.5)) + rx * spread(1.6), water + LIFT, wz(spread(4.5)) + rz * spread(1.6), 0, 0, 1 + rnd(), 0.8 + rnd(), 1.1, 0.7, 0.5);
    }

    if (!swim) {
      // V wake: foam shed at the shoulders drifts outward while the boat runs on; churned water trails the stern
      s.wake += dt * (speed > 0.05 ? 7 + speed * 7 : 0);
      if (s.wake >= 1) {
        s.wake = Math.min(s.wake - 1, 1);
        const out = Math.max(0.7, pace * 0.3), strength = 0.2 + 0.5 * speed;
        for (const side of [-1, 1]) puff(wx(2.2) + rx * side * 0.55, water + slope * 2.2 + LIFT, wz(2.2) + rz * side * 0.55,
          rx * side * out, rz * side * out, 1.1, 0.55, 0.55, 1.3, strength);
        puff(wx(STERN - 0.2) + spread(0.25), water + slope * (STERN - 0.2) + LIFT, wz(STERN - 0.2) + spread(0.25), 0, 0, 1.2, 0.9, 1.25, 1.6, strength * 0.85);
      }
      // bow wave, fixed to the hull
      const pulse = 1 + Math.sin(clock * 17 + s.phase) * 0.07 + rough * 0.15;
      const power = unit(speed * 1.25 + rough * 0.25);
      quad(wx(BOW - 0.15), y + slope * (BOW - 0.15) + LIFT + 0.03, wz(BOW - 0.15), fx, fz, (1 + speed * 0.9) * pulse, (1 + speed * 0.5) * pulse, power * 0.95, 0);
      const length = (2.5 + speed * 4.5) * pulse, angle = 0.36;
      for (const side of [-1, 1]) {
        const dx = fx * Math.cos(angle) - rx * side * Math.sin(angle), dz = fz * Math.cos(angle) - rz * side * Math.sin(angle);
        quad(wx(BOW) - dx * length * 0.46, y + LIFT + 0.015, wz(BOW) - dz * length * 0.46, dx, dz, length, 0.75 + speed * 0.45, power * 0.8, 1);
      }
      if (speed > 0.45 && rnd() < (speed - 0.45) * dt * 22) {
        const side = rnd() < 0.5 ? -1 : 1;
        drop(wx(BOW - 0.3) + rx * side * 0.3, water, wz(BOW - 0.3) + rz * side * 0.3, s.vx * 0.7 + rx * side * 1.6, 1.2 + rnd() * 2,
          s.vz * 0.7 + rz * side * 1.6, 0.22 + rnd() * 0.2, 0.3, 0.6);
      }
    }

    // paddle blades: one catches every half cycle, right (+Z) then left
    if (it.paddling && !swim) {
      s.phase += dt * TAU * (0.65 + speed * 0.65);
      const half = Math.floor(s.phase / Math.PI);
      if (half !== s.half) {
        s.half = half;
        const side = half % 2 ? -1 : 1;
        const px = wx(1.7) + rx * side * 1.55, pz = wz(1.7) + rz * side * 1.55;
        burst(7 + Math.round(speed * 6), px, water, pz, s.vx * 0.45 + rx * side * 0.7, s.vz * 0.45 + rz * side * 0.7, 0.22, 1, 3.2 + speed * 1.6, 0.4);
        puff(px, water + LIFT, pz, 0, 0, 0.9, 0.75, 1.5, 0.75, 0.8);
        const ex = wx(-0.5) - rx * side * 1.5, ez = wz(-0.5) - rz * side * 1.5;   // the other blade lifting out
        burst(3, ex, water, ez, s.vx * 0.5, s.vz * 0.5, 0.2, 0.5, 2.2, 0.26);
      }
      if (s.phase > 1e4) { s.phase %= TAU; s.half = Math.floor(s.phase / Math.PI); }
    }

    if (swim && swimming < BOATS) {
      // the swimmer surfaces beside the hull and the paddle drifts away on the other side
      const out = unit(s.since / 0.8), bob = Math.sin(clock * 4.3 + it.id * 1.7);
      const sx = wx(0.7) + rx * (0.8 + out * 1.5), sz = wz(0.7) + rz * (0.8 + out * 1.5);
      place(swimmers, swimming, sx, y + bob * 0.09 - 0.02 - (1 - unit(s.since / 0.45)) * 0.8, sz,
        yaw + Math.sin(clock * 1.3 + it.id) * 0.5, Math.sin(clock * 3.1 + it.id) * 0.14, Math.sin(clock * 3.7 + it.id * 2) * 0.16);
      const drift = Math.min(s.since * 0.7, 1.7);
      place(paddles, swimming, wx(-2.2 - drift) - rx * (0.9 + drift), y + 0.07 + Math.sin(clock * 3.5 + it.id) * 0.04,
        wz(-2.2 - drift) - rz * (0.9 + drift), yaw + 0.8 + Math.sin(clock * 0.7 + it.id) * 0.9, Math.sin(clock * 2.9 + it.id) * 0.05, 0);
      swimming++;
      // churning ring round the swimmer
      for (let k = 0; k < RING; k++) {
        const a = k / RING * TAU + clock * 1.9, beat = Math.sin(clock * 9 + k * 2.4), radius = 1.05 + beat * 0.22;
        const ax = Math.cos(a), az = Math.sin(a), size = 0.85 + Math.sin(clock * 6.3 + k * 1.3) * 0.25;
        quad(sx + ax * radius, y + LIFT + 0.02, sz + az * radius, -az, ax, size * 1.35, size, (0.62 + beat * 0.2) * out, 0);
      }
      s.churn += dt * 26;
      while (s.churn >= 1) {
        s.churn -= 1;
        const a = rnd() * TAU, r = 0.5 + rnd() * 0.8;
        drop(sx + Math.cos(a) * r, water, sz + Math.sin(a) * r, Math.cos(a) * 1.2, 1.2 + rnd() * 2.8, Math.sin(a) * 1.2, 0.2 + rnd() * 0.35, 0.45, 0.65);
        if (rnd() < 0.2) puff(sx + spread(0.8), y + LIFT, sz + spread(0.8), spread(0.8), spread(0.8), 0.8, 0.7, 1.6, 0.8, 0.55);
      }
    }
  }

  function track(dt, clock, items) {
    dt = dt > 0 ? Math.min(dt, 0.1) : 0;                                     // a stalled tab must not fling everything
    clock = Number.isFinite(clock) ? clock : 0;
    frame++; quads = 0; swimming = 0;

    // age the foam first, so that what is shed this frame is drawn where it was shed
    const slow = Math.max(0, 1 - dt * 0.9);
    for (let i = 0; i < TRAIL; i++) {
      const f = trail[i];
      if (f.life <= 0) continue;
      f.age += dt;
      if (f.age >= f.life) { f.life = 0; continue; }
      f.x += f.vx * dt; f.z += f.vz * dt; f.vx *= slow; f.vz *= slow;
    }
    let live = 0;
    for (let i = 0; i < SPRAY; i++) {
      const d = drops[i];
      if (d.life <= 0) continue;
      d.age += dt; d.vy -= GRAVITY * dt;
      d.x += d.vx * dt; d.y += d.vy * dt; d.z += d.vz * dt;
      if (d.age >= d.life || (d.vy < 0 && d.y < d.floor)) d.life = 0;
    }

    if (items) for (let i = 0; i < items.length; i++) {
      const it = items[i];
      if (!it || !Number.isFinite(+it.x) || !Number.isFinite(+it.y) || !Number.isFinite(+it.z)) continue;
      const s = state[it.id];
      if (s && s.frame !== frame) boat(s, it, dt, clock);
    }

    for (let i = 0; i < TRAIL; i++) {
      const f = trail[i];
      if (f.life <= 0) continue;
      const t = f.age / f.life, grow = f.grow * f.age;
      quad(f.x, f.y, f.z, f.ax, f.az, f.len + grow, f.wid + grow, f.alpha * (1 - t) * Math.min(1, 0.35 + f.age * 8), 0);
    }
    for (let i = 0; i < SPRAY; i++) {
      const d = drops[i];
      if (d.life <= 0) continue;
      const t = d.age / d.life, p = live * 3;
      dropPos[p] = d.x; dropPos[p + 1] = d.y; dropPos[p + 2] = d.z;
      dropSize[live] = d.size * (0.8 + t * 0.7); dropAlpha[live] = d.alpha * (1 - t * t);
      live++;
    }

    foam.visible = quads > 0; foamGeo.setDrawRange(0, quads * 6);
    if (quads) for (let i = 0; i < foamAttr.length; i++) send(foamAttr[i], quads * 4);
    spray.visible = live > 0; sprayGeo.setDrawRange(0, live);
    if (live) for (let i = 0; i < sprayAttr.length; i++) send(sprayAttr[i], live);
    for (let i = 0; i < 2; i++) {
      const m = i ? paddles : swimmers;
      m.count = swimming; m.visible = swimming > 0; m.instanceMatrix.needsUpdate = true;
    }
  }

  function clear() {
    for (let i = 0; i < TRAIL; i++) trail[i].life = 0;
    for (let i = 0; i < SPRAY; i++) drops[i].life = 0;
    for (let i = 0; i < BOATS; i++) state[i].frame = -9;
    trailNext = dropNext = quads = swimming = 0;
    foamGeo.setDrawRange(0, 0); sprayGeo.setDrawRange(0, 0);
    swimmers.count = paddles.count = 0;
    foam.visible = spray.visible = swimmers.visible = paddles.visible = false;
  }

  clear();
  return {track, clear};
}
