// Whitewater river sound, all synthesised with Web Audio (no files).
// createRiverSound(getContext) -> {start(), level(rough, speed), splash(strength), stop()}
// getContext() returns {ctx, out}, or null while sound is unavailable or locked.
// rough, speed and strength are all 0..1.
function createRiverSound(getContext) {
  const MASTER = 0.18;     // kept well under the commentary voice
  const FADE = 0.6;        // seconds to fade out on stop
  const MAX_SHOTS = 24;    // gurgles and splash parts sounding at once
  const buffers = new WeakMap();
  let wanted = false, g = null, rough = 0.2, speed = 0.4;

  const clamp = (v, fallback) => Number.isFinite(v) ? Math.min(1, Math.max(0, v)) : fallback;

  function noiseBuffers(ctx) {
    let b = buffers.get(ctx); if (b) return b;
    const n = Math.floor(ctx.sampleRate * 4);
    const white = ctx.createBuffer(1, n, ctx.sampleRate), brown = ctx.createBuffer(1, n, ctx.sampleRate);
    const w = white.getChannelData(0), r = brown.getChannelData(0);
    let x = 0;
    for (let i = 0; i < n; i++) { w[i] = Math.random() * 2 - 1; x = (x + 0.02 * w[i]) / 1.02; r[i] = x; }
    const first = r[0], drift = r[n - 1] - first;
    let peak = 0;
    for (let i = 0; i < n; i++) { r[i] -= drift * i / (n - 1); peak = Math.max(peak, Math.abs(r[i])); }   // seamless loop
    for (let i = 0; i < n; i++) r[i] /= peak || 1;
    b = {white, brown}; buffers.set(ctx, b); return b;
  }

  function node(graph, n) { graph.nodes.push(n); return n; }
  function gain(graph, value, to) {
    const a = node(graph, graph.ctx.createGain()); a.gain.value = value; a.connect(to); return a;
  }
  function filter(graph, type, freq, q, to) {
    const f = node(graph, graph.ctx.createBiquadFilter());
    f.type = type; f.frequency.value = freq; f.Q.value = q; f.connect(to); return f;
  }
  function loop(graph, buffer, to, rate) {
    const s = node(graph, graph.ctx.createBufferSource());
    s.buffer = buffer; s.loop = true; s.playbackRate.value = rate; s.connect(to);
    s.start(graph.ctx.currentTime, Math.random() * buffer.duration);
    graph.sources.push(s);
  }
  function wobble(graph, freq, depth, param) {
    const o = node(graph, graph.ctx.createOscillator()), a = node(graph, graph.ctx.createGain());
    o.frequency.value = freq; a.gain.value = depth; o.connect(a); a.connect(param);
    o.start(); graph.sources.push(o);
  }

  function build(ctx, out) {
    const graph = {ctx, out, nodes: [], sources: [], shots: new Set(), timer: null, applied: null};
    const buf = noiseBuffers(ctx), t = ctx.currentTime;
    const master = node(graph, ctx.createGain()); master.connect(out); graph.master = master;
    master.gain.setValueAtTime(0, t); master.gain.linearRampToValueAtTime(MASTER, t + 1.2);
    graph.noise = buf.white;

    // river bed: deep, steady water
    graph.bedGain = gain(graph, 0, master);
    graph.bedFilter = filter(graph, "lowpass", 400, 0, graph.bedGain);
    loop(graph, buf.brown, graph.bedFilter, 1);

    // whitewater roar: broadband, opens up as the water gets rougher; the surge stage makes it breathe
    graph.roarGain = gain(graph, 0, master);
    const surge = gain(graph, 1, graph.roarGain);
    graph.roarFilter = filter(graph, "lowpass", 900, 0, surge);
    loop(graph, buf.white, filter(graph, "highpass", 220, 0, graph.roarFilter), 0.93);
    wobble(graph, 0.23, 0.12, surge.gain);
    wobble(graph, 0.61, 0.07, surge.gain);

    // spray: bright hiss, mostly in rough water
    graph.sprayGain = gain(graph, 0, master);
    loop(graph, buf.white, filter(graph, "bandpass", 4200, 0.8, graph.sprayGain), 1.07);
    return graph;
  }

  function apply(graph) {
    const a = graph.applied;
    if (a && Math.abs(a.rough - rough) < 0.01 && Math.abs(a.speed - speed) < 0.01) return;   // safe to call every frame
    graph.applied = {rough, speed};
    const t = graph.ctx.currentTime;
    const to = (param, v) => {
      if (param.cancelAndHoldAtTime) param.cancelAndHoldAtTime(t); else param.cancelScheduledValues(t);
      param.setTargetAtTime(v, t, 0.4);
    };
    to(graph.bedGain.gain, 0.42 + 0.12 * speed);
    to(graph.bedFilter.frequency, 300 + 350 * speed + 150 * rough);
    to(graph.roarGain.gain, 0.06 + 0.44 * Math.pow(rough, 1.3) + 0.05 * speed);
    to(graph.roarFilter.frequency, 700 + 4300 * rough + 500 * speed);
    to(graph.sprayGain.gain, 0.2 * rough * rough);
  }

  // A short one-off sound: source -> (filter) -> envelope -> master. It frees itself when it ends.
  function shot(graph, source, shape, t, attack, dur, peak, offset) {
    const env = graph.ctx.createGain();
    env.gain.setValueAtTime(0.0001, t);
    env.gain.exponentialRampToValueAtTime(Math.max(0.0002, peak), t + attack);
    env.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    if (shape) { source.connect(shape); shape.connect(env); } else source.connect(env);
    env.connect(graph.master);
    const item = {source, free() {
      if (!graph.shots.delete(item)) return;
      source.disconnect(); if (shape) shape.disconnect(); env.disconnect();
    }};
    graph.shots.add(item); source.onended = item.free;
    if (offset === undefined) source.start(t); else source.start(t, offset);
    source.stop(t + dur + 0.05);
  }
  function burst(graph, type, f0, f1, q, t, attack, dur, peak) {
    const s = graph.ctx.createBufferSource(), f = graph.ctx.createBiquadFilter();
    s.buffer = graph.noise; s.loop = true; f.type = type; f.Q.value = q;
    f.frequency.setValueAtTime(f0, t); f.frequency.exponentialRampToValueAtTime(f1, t + dur);
    shot(graph, s, f, t, attack, dur, peak, Math.random() * 3);
  }
  function blip(graph, f0, f1, t, dur, peak) {
    const o = graph.ctx.createOscillator();
    o.type = "sine"; o.frequency.setValueAtTime(f0, t); o.frequency.exponentialRampToValueAtTime(f1, t + dur);
    shot(graph, o, null, t, 0.012, dur, peak);
  }

  // gurgles: little clusters of rising bubble tones
  function gurgle() {
    const graph = g, c = getContext();
    if (!graph || !c || c.ctx !== graph.ctx) return;
    if (Math.random() > 0.2 + 0.25 * speed + 0.2 * rough) return;
    let t = graph.ctx.currentTime + 0.02;
    for (let i = 1 + Math.floor(Math.random() * 3); i > 0 && graph.shots.size < MAX_SHOTS; i--) {
      const f = 220 + Math.random() * 520;
      blip(graph, f, f * (1.35 + Math.random() * 0.8), t, 0.05 + Math.random() * 0.08, 0.04 + Math.random() * 0.08);
      t += 0.04 + Math.random() * 0.07;
    }
  }

  function release(fade) {
    const graph = g; if (!graph) return; g = null;
    clearInterval(graph.timer);
    const t = graph.ctx.currentTime, m = graph.master.gain;
    if (m.cancelAndHoldAtTime) m.cancelAndHoldAtTime(t);
    else { const now = m.value; m.cancelScheduledValues(t); m.setValueAtTime(now, t); }
    m.linearRampToValueAtTime(0, t + fade);
    for (const s of graph.sources) s.stop(t + fade + 0.05);
    for (const item of graph.shots) item.source.stop(t + fade + 0.05);
    // wall-clock cleanup, so nodes are freed even if the context is suspended or closed
    setTimeout(() => {
      for (const item of [...graph.shots]) item.free();
      for (const n of graph.nodes) n.disconnect();
      graph.nodes.length = 0; graph.sources.length = 0;
    }, (fade + 0.15) * 1000);
  }

  // The current graph, built on demand once start() has been asked for and a context is available.
  function ready() {
    if (!wanted) return null;
    const c = getContext(); if (!c || !c.ctx || !c.out) return null;
    if (g && (g.ctx !== c.ctx || g.out !== c.out)) release(0.05);
    if (!g) { g = build(c.ctx, c.out); apply(g); g.timer = setInterval(gurgle, 120); }
    return g;
  }

  return {
    start() { wanted = true; ready(); },
    level(r, s) {
      rough = clamp(r, rough); speed = clamp(s, speed);
      const graph = ready(); if (graph) apply(graph);
    },
    splash(strength) {
      const graph = ready(), k = clamp(strength, 0.5);
      if (!graph || k === 0 || graph.shots.size > MAX_SHOTS - 3) return;
      const t = graph.ctx.currentTime + 0.02, j = 0.85 + Math.random() * 0.3;
      burst(graph, "bandpass", 1500 * j, 600 * j, 0.7, t, 0.012, 0.22 + 0.3 * k, 0.15 + 0.5 * k);       // slap
      burst(graph, "highpass", 2500 * j, 4500 * j, 0, t + 0.04, 0.05, 0.3 + 0.55 * k, 0.04 + 0.2 * k);  // spray
      blip(graph, 170 * j, 60, t, 0.12 + 0.12 * k, 0.08 + 0.25 * k);                                    // thump
    },
    stop() { wanted = false; release(FADE); },
  };
}
