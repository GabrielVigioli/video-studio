// Low-poly World: a faceted island floating at dusk, where a cabin (or your own pieces) is assembled part by part.
// One preset, P.lowpoly. Every position is a pure function of t, so seeking gives the same frame as playing.
export default function ({ THREE, P, pop, rng, clamp01, stars, glowTexture }) {
  const RAD = Math.PI / 180, PX = 2 * Math.tan(17 * RAD) / 1920;  // world units per pixel at distance 1 (34 degree lens)
  const vec = (a) => new THREE.Vector3(...a), mix = (a, b, k) => a + (b - a) * k, fract = (x) => x - Math.floor(x);
  const sm = (x) => { x = clamp01(x); return x * x * (3 - 2 * x); };
  const pair = (v, d) => v == null ? d : Array.isArray(v) ? v : [v, v];

  // ---------- looks ----------
  const TIMES = {
    sunset: { bg: 'linear-gradient(180deg, #14484c 0%, #3f8a7a 17%, #f2c47e 38%, #ff9c50 54%, #d0643a 74%, #37473c 100%)',
      key: [0xffa65e, 4.4], sky: [0xbfe8d8, 0xc4733e, 1.3], fill: [0x79d6c4, .9], disc: 0xfff0bd, cloud: 0xffe3c6,
      halo: ['rgba(255,228,150,.95)', 'rgba(255,130,46,.4)'], near: 0x1f5a4a, far: 0xe08a55, tip: 0xffb772 },
    day: { bg: 'linear-gradient(180deg, #2f9fd0 0%, #8ad6e6 36%, #e6f6e0 58%, #a9d8b4 80%, #4f9a7c 100%)',
      key: [0xfff0d0, 4], sky: [0xd8f3ff, 0x86b070, 1.5], fill: [0xbfe6ff, .7], disc: 0xfffbe6, cloud: 0xffffff,
      halo: ['rgba(255,250,220,.9)', 'rgba(255,232,160,.3)'], near: 0x2f8560, far: 0xa5d6cf, tip: 0xe9f7ee },
    night: { bg: 'linear-gradient(180deg, #060d22 0%, #10284a 36%, #1f5566 60%, #123640 82%, #071a22 100%)',
      key: [0x9cc4ff, 2.2], sky: [0x5a86c0, 0x16302c, 1], fill: [0x3fa39a, .5], disc: 0xeaf4ff, cloud: 0x6f93b4,
      halo: ['rgba(200,226,255,.7)', 'rgba(90,150,230,.22)'], near: 0x0f3038, far: 0x2c5f74, tip: 0x5f93a6 },
  };
  const PALETTES = {
    forest: { grass: [0x5c9e30, 0x86bd3f], lip: 0x3f7a2a, pine: [0x226b45, 0x2f8450, 0x3f9a52], round: [0xf07f22, 0xffa232, 0xd95f1c], roof: 0xdb5623, door: 0x15776a },
    autumn: { grass: [0xa8912f, 0xc9a53c], lip: 0x7d6a24, pine: [0x3f6b3a, 0x567a3a, 0x2f5f42], round: [0xe2481f, 0xff8a1f, 0xffbe35], roof: 0x2f7468, door: 0xd9601f },
    snow: { grass: [0xdfeef2, 0xffffff], lip: 0xb4d3de, pine: [0x2c6b5a, 0xdcecef, 0x3c8068], round: [0xeef7f8, 0xffb066, 0xd3e6ea], roof: 0xd4512a, door: 0x1c7a70 },
  };
  const WOOD = 0xa9632f, STONE = 0x9a948a, CREAM = 0xffe0ad, END = new THREE.Color(0xf2c88c);
  const STAGE = { site: 0, base: .08, walls: .42, gables: .5, roof: .7, chimney: .82, done: 1 };
  // name: [point framed by the camera, its distance, where a label hangs]
  const FOCUS = { island: [[0, -.4, 0], 30, [0, 3.2, 0]], cabin: [[0, 1.25, 0], 16.5, [0, 2.75, .3]], roof: [[0, 2.1, 0], 12.5, [-.5, 2.3, .5]],
    chimney: [[.62, 2.5, -.25], 9.5, [.62, 3.15, -.25]], door: [[-.1, .75, .9], 9.5, [-.38, 1.2, 1]] };
  const SMOKE = [.62, 3.12, -.25], FALL = -.95;  // chimney mouth; angle of the waterfall on the rim (0 faces the camera)

  // ---------- faceted geometry ----------
  const hash = (x, y, z, k) => fract(Math.sin(Math.round(x * 400) * 12.9898 + Math.round(y * 400) * 78.233 + Math.round(z * 400) * 37.719 + k * 41.7) * 43758.5453);
  // Splits a geometry into loose triangles: corners move by `jit` (shared corners together), each facet gets its own shade.
  function facet(geo, color, { jit = 0, vary = .08, seed = 1, at = [0, 0, 0], rot = [0, 0, 0], size = [1, 1, 1], paint } = {}) {
    const g = geo.index ? geo.toNonIndexed() : geo, p = g.attributes.position, col = new Float32Array(p.count * 3);
    const base = new THREE.Color(color), c = new THREE.Color(), m = new THREE.Vector3(), v = new THREE.Vector3(), s = seed * .37;
    for (let i = 0; i < p.count && jit; i++) {
      const x = p.getX(i), y = p.getY(i), z = p.getZ(i);
      p.setXYZ(i, x + (hash(x, y, z, 1 + s) - .5) * jit, y + (hash(x, y, z, 2 + s) - .5) * jit, z + (hash(x, y, z, 3 + s) - .5) * jit);
    }
    for (let i = 0; i < p.count; i += 3) {
      m.set(0, 0, 0); for (let k = 0; k < 3; k++) m.add(v.fromBufferAttribute(p, i + k)); m.divideScalar(3);
      c.copy(paint ? paint(m, base) : base).multiplyScalar(1 - vary + 2 * vary * hash(m.x, m.y, m.z, 7 + s));
      for (let k = 0; k < 3; k++) col.set([c.r, c.g, c.b], (i + k) * 3);
    }
    g.setAttribute('color', new THREE.BufferAttribute(col, 3));
    return g.applyMatrix4(new THREE.Matrix4().compose(vec(at), new THREE.Quaternion().setFromEuler(new THREE.Euler(...rot)), vec(size)));
  }
  const box = (w, h, d, c, o) => facet(new THREE.BoxGeometry(w, h, d), c, { vary: .045, jit: .025, ...o });
  const cyl = (a, b, h, n, c, o) => facet(new THREE.CylinderGeometry(a, b, h, n), c, o);
  const blob = (r, c, o = {}) => facet(new THREE.IcosahedronGeometry(r, o.detail ?? 1), c, { jit: r * .28, ...o });
  const log = (len, along, seed, r = .105) => cyl(r, r, len, 6, WOOD, { jit: .025, seed, rot: along === 'x' ? [0, 0, Math.PI / 2] : [Math.PI / 2, 0, 0],
    paint: (m, base) => Math.abs(m.y) > len / 2 - .03 ? END : base });
  function merge(list) {
    const n = list.reduce((a, g) => a + g.attributes.position.count, 0) * 3, pos = new Float32Array(n), col = new Float32Array(n); let at = 0;
    for (const g of list) { pos.set(g.attributes.position.array, at); col.set(g.attributes.color.array, at); at += g.attributes.position.array.length; }
    const out = new THREE.BufferGeometry(); out.setAttribute('position', new THREE.BufferAttribute(pos, 3)); out.setAttribute('color', new THREE.BufferAttribute(col, 3));
    out.computeVertexNormals(); return out;  // loose triangles, so these are flat normals
  }
  const solid = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .86 });
  function mesh(...geos) { const m = new THREE.Mesh(merge(geos.flat()), solid); m.castShadow = m.receiveShadow = true; return m; }
  function swarm(n, geo, mat, place) {  // many small moving things in one draw call; place(o, i, t) poses number i
    const m = new THREE.InstancedMesh(geo, mat, n), o = new THREE.Object3D(); m.frustumCulled = false;
    m.tick = (t) => { for (let i = 0; i < n; i++) { o.scale.setScalar(1); o.rotation.set(0, 0, 0); place(o, i, t); o.updateMatrix(); m.setMatrixAt(i, o.matrix); } m.instanceMatrix.needsUpdate = true; };
    return m;
  }

  // ---------- set ----------
  const RIM = (a) => 1 + .07 * Math.sin(2 * a + 1) + .05 * Math.sin(3 * a + 2.4) + .03 * Math.sin(5 * a);
  const onRim = (a, r, y = 0) => [Math.sin(a) * r * RIM(a), y, Math.cos(a) * r * RIM(a)];
  function islandGeo(pal, seed) {
    const N = 22, r = rng(seed * 77 + 5), tri = [];
    const rings = [[0, 0], [1.1, 0], [2.1, 0], [2.85, .01], [3.3, -.05], [3.4, -.3], [3.08, -.5], [2.75, -1.15], [1.95, -2], [1.2, -2.75], [.55, -3.4], [0, -4.1]];
    const pts = rings.map(([R, y], k) => Array.from({ length: N }, (_, i) => {
      const a = (i + (k % 2) * .5) / N * Math.PI * 2, j = k > 5 && R ? .3 : 0;
      return onRim(a, R * (1 + (r() - .5) * j), y + (r() - .5) * j);
    }));
    for (let k = 0; k < rings.length - 1; k++) for (let i = 0; i < N; i++) {
      const a = pts[k][i], b = pts[k][(i + 1) % N], c = pts[k + 1][i], d = pts[k + 1][(i + 1) % N];
      tri.push(...(k % 2 ? [a, c, d, a, d, b] : [a, c, b, b, c, d]));
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(tri.flat()), 3));
    const [g0, g1] = pal.grass.map((c) => new THREE.Color(c)), lip = new THREE.Color(pal.lip), rock = [0x7a4a30, 0xb0703f, 0x8d5a3c, 0x6b4a42, 0x55403f].map((c) => new THREE.Color(c));
    return facet(g, 0xffffff, { vary: .07, seed, paint: (m) => m.y > -.1 ? g0.clone().lerp(g1, hash(m.x, m.y, m.z, 5)) : m.y > -.36 ? lip : rock[Math.min(4, Math.floor(-m.y * 1.45))] });
  }
  const pine = (pal, i) => { const c = pal.pine[i % 3], o = { jit: .09, seed: i }; return mesh(cyl(.07, .1, .4, 5, 0x7a4a2a, { at: [0, .18, 0] }),
    cyl(0, .54, .78, 7, c, { ...o, at: [0, .66, 0] }), cyl(0, .42, .68, 7, c, { ...o, at: [0, 1.08, 0] }), cyl(0, .29, .58, 7, c, { ...o, at: [0, 1.48, 0] })); };
  const roundTree = (pal, i) => { const c = pal.round[i % 3]; return mesh(cyl(.06, .1, .7, 5, 0x7a4a2a, { at: [0, .34, 0] }),
    blob(.5, c, { seed: i, at: [0, 1.02, 0], size: [1, 1.12, 1] }), blob(.31, c, { seed: i + 3, at: [.3, .74, .12] })); };

  // The cabin: [order 0..1, object, position, rotation]. Door side faces +z.
  function cabin(pal, s, glass) {
    const out = [], stage = (a, b, items) => items.forEach(([o, p = [0, 0, 0], r = [0, 0, 0]], i) => out.push([a + (b - a) * i / items.length, o, p, r]));
    const grp = (...o) => { const g = new THREE.Group(); g.add(...o); return g; }, pane = (geo) => new THREE.Mesh(geo, glass);
    stage(0, .08, [[mesh(box(2.5, .16, 2, STONE)), [0, .08, 0]],
      ...[[-1.2, .95], [1.2, .95], [1.2, -.95], [-1.2, -.95]].map(([x, z], i) => [mesh(blob(.24, 0xb3a99a, { detail: 0, seed: i, size: [1, .7, 1] })), [x, .1, z]])]);
    const walls = [], gables = [], rows = [];
    for (let k = 0; k < 6; k++) { const y = .265 + k * .19;
      walls.push([mesh(log(2.3, 'x', k)), [0, y, .8]], [mesh(log(1.9, 'z', k + 9)), [1, y + .095, 0]], [mesh(log(2.3, 'x', k + 20)), [0, y, -.8]], [mesh(log(1.9, 'z', k + 30)), [-1, y + .095, 0]]); }
    stage(.08, .42, walls);
    const PK = 2.46, A = .8;  // ridge height and slope
    for (let k = 0; k < 5; k++) { const y = 1.405 + k * .19, half = (PK - y) / Math.tan(A) - .1; for (const z of [.8, -.8]) gables.push([mesh(log(half * 2, 'x', k + z * 50)), [0, y, z]]); }
    stage(.42, .5, gables);
    for (let j = 4; j >= 0; j--) for (const side of [1, -1]) { const d = .2 + j * .36;
      rows.push([mesh(Array.from({ length: 6 }, (_, i) => box(.44, .075, .395, s.roof || pal.roof, { vary: .16, seed: j * 7 + i + side, at: [0, 0, -1 + i * .4] }))),
        [side * d * Math.cos(A), PK + .06 - d * Math.sin(A), 0], [0, 0, -side * (A - .08)]]); }
    stage(.5, .7, [...rows, [mesh(box(.24, .12, 2.5, WOOD)), [0, PK + .12, 0]]]);
    stage(.7, .82, [...Array.from({ length: 7 }, (_, k) => [mesh(box(.46, .2, .46, k % 2 ? STONE : 0xb58a6c, { jit: .06, vary: .1, seed: k })), [SMOKE[0], 1.68 + k * .19, SMOKE[2]], [0, k % 2 * .12, 0]]),
      [mesh(box(.6, .1, .6, 0x6f665f), cyl(.13, .15, .14, 6, 0xc65a2c, { at: [0, .1, 0] })), [SMOKE[0], 2.99, SMOKE[2]]]]);
    const win = () => grp(pane(new THREE.BoxGeometry(.46, .42, .06)), mesh(box(.6, .07, .12, CREAM, { at: [0, .24, 0] }), box(.64, .08, .16, CREAM, { at: [0, -.24, 0] }),
      box(.07, .5, .12, CREAM, { at: [-.26, 0, 0] }), box(.07, .5, .12, CREAM, { at: [.26, 0, 0] }), box(.035, .42, .1, CREAM), box(.46, .035, .1, CREAM)));
    const fence = [], posts = Array.from({ length: 5 }, (_, i) => onRim(.42 + i * .165, 2.95));
    posts.forEach((p, i) => { fence.push(box(.09, .52, .09, CREAM, { at: [p[0], .24, p[2]], seed: i })); const n = posts[i + 1]; if (!n) return;
      const dx = n[0] - p[0], dz = n[2] - p[2]; for (const y of [.2, .38]) fence.push(box(.045, .06, Math.hypot(dx, dz), CREAM, { at: [(p[0] + n[0]) / 2, y, (p[2] + n[2]) / 2], rot: [0, Math.atan2(dx, dz), 0] })); });
    stage(.82, .97, [
      [mesh(box(.86, .1, .42, 0xb3a99a)), [-.38, .07, 1.16]],
      [mesh(box(.5, .86, .08, s.door || pal.door), box(.07, .94, .12, CREAM, { at: [-.28, .02, 0] }), box(.07, .94, .12, CREAM, { at: [.28, .02, 0] }), box(.66, .08, .13, CREAM, { at: [0, .48, 0] }), blob(.04, 0xffc94a, { detail: 0, at: [.16, 0, .07] })), [-.38, .58, .94]],
      [win(), [.48, .8, .94]], [win(), [1.14, .8, 0], [0, Math.PI / 2, 0]], [win(), [-1.14, .8, 0], [0, -Math.PI / 2, 0]],
      [grp(pane(new THREE.CylinderGeometry(.14, .14, .06, 6).rotateX(Math.PI / 2)), mesh(facet(new THREE.TorusGeometry(.16, .035, 4, 6), CREAM))), [0, 1.72, .94]],
      [mesh(box(.58, .12, .16, WOOD), ...[-.2, -.07, .07, .2].map((x, i) => blob(.085, i % 2 ? 0xffb02e : 0xf0542d, { detail: 0, seed: i, at: [x, .11, .01] }))), [.48, .46, 1.02]],
      [grp(pane(new THREE.BoxGeometry(.1, .14, .1)), mesh(box(.15, .04, .15, 0x3c3a3a, { at: [0, .09, 0] }), box(.15, .04, .15, 0x3c3a3a, { at: [0, -.09, 0] }))), [-.84, .98, 1]],
      ...Array.from({ length: 5 }, (_, i) => [mesh(cyl(.2, .23, .07, 7, 0xc9bda9, { jit: .07, seed: i })), [-.36 + i * .1 + (i % 2) * .14, .025, 1.6 + i * .34]]),
      [mesh([0, 1, 2].flatMap((row) => Array.from({ length: 3 - row }, (_, i) => log(.75, 'z', row * 4 + i, .1).translate((i - (2 - row) / 2) * .2, .1 + row * .175, 0)))), [-1.62, 0, .15]],
      [mesh(cyl(.2, .25, .3, 8, WOOD, { jit: .03, at: [0, .15, 0], paint: (m, b) => m.y > .13 ? END : b }), cyl(.02, .025, .6, 5, CREAM, { at: [.14, .5, 0], rot: [0, 0, -.5] }), box(.2, .13, .04, 0xcfd6d6, { at: [0, .3, 0], rot: [0, 0, -.5] })), [1.55, 0, 1.35]],
      [mesh(fence)],
    ]);
    return out;
  }
  const SHAPES = { box: () => new THREE.BoxGeometry(1, 1, 1), cylinder: () => new THREE.CylinderGeometry(.5, .5, 1, 8), cone: () => new THREE.ConeGeometry(.5, 1, 8),
    pyramid: () => new THREE.ConeGeometry(.7071, 1, 4).rotateY(Math.PI / 4), blob: () => new THREE.IcosahedronGeometry(.5, 1) };

  // ---------- preset ----------
  P.lowpoly = (s, ctx) => {
    const L = TIMES[s.time] || TIMES.sunset, pal = PALETTES[s.palette] || PALETTES.forest, seed = s.seed ?? 3, r = rng(seed * 131 + 17);
    const group = new THREE.Group(), world = new THREE.Group(), hasCabin = s.landmark !== 'none'; group.add(world);

    const key = new THREE.DirectionalLight(...L.key); key.position.set(8, 6.8, 6); key.castShadow = true; key.shadow.mapSize.set(2048, 2048); key.shadow.bias = -.0005; key.shadow.normalBias = .025;
    Object.assign(key.shadow.camera, { left: -5.4, right: 5.4, top: 5.4, bottom: -5.4, near: 1, far: 26 });
    const fill = new THREE.DirectionalLight(...L.fill); fill.position.set(-7, 3, 6);
    const hearth = new THREE.PointLight(0xff9a3c, 0, 6, 1.7); hearth.position.set(.1, .95, 1.75); world.add(hearth);
    group.add(key, fill, new THREE.HemisphereLight(...L.sky)); if (s.time === 'night') group.add(stars());

    // island, scattered stones and flowers, pond and waterfall
    const ground = islandGeo(pal, seed), bits = [];
    for (let i = 0; i < 46; i++) { const a = r() * Math.PI * 2, p = onRim(a, 2.05 + r() * .95, .03), k = i % 3;
      bits.push(k === 0 ? blob(.06 + r() * .1, STONE, { detail: 0, seed: i, at: p }) : k === 1 ? blob(.045, pal.round[i % 2], { detail: 0, at: [p[0], .09, p[2]] }) : cyl(0, .06, .2, 4, pal.lip, { at: [p[0], .09, p[2]] })); }
    world.add(mesh(ground, bits));
    const water = new THREE.MeshStandardMaterial({ color: 0x3fc0b4, roughness: .25, emissive: 0x1b6f70, emissiveIntensity: .35, flatShading: true });
    const brook = new THREE.Group(), lipR = 3.36 * RIM(FALL); brook.rotation.y = FALL; world.add(brook);
    const pond = new THREE.Mesh(new THREE.CylinderGeometry(.58, .58, .04, 9), water); pond.position.set(0, .012, 2.2); pond.receiveShadow = true;
    const run = new THREE.Mesh(new THREE.BoxGeometry(.34, .04, lipR - 2.5), water); run.position.set(0, .008, (lipR + 2.5) / 2);
    const drops = swarm(44, new THREE.BoxGeometry(.13, .42, .08), water, (o, i, t) => { const f = fract(t * .5 + i * .6180), w = hash(i, 1, 2, 3) - .5;
      o.position.set(w * (.3 + f * .3), .02 - f * f * 3.6, lipR + .03 + Math.sqrt(f) * .22 + w * .05); o.scale.set(1 - f * .75, 1 - f * .5, 1 - f * .6); o.rotation.y = i; });
    brook.add(pond, run, drops);
    const debris = swarm(7, new THREE.IcosahedronGeometry(.2, 0), new THREE.MeshStandardMaterial({ color: 0x7d5440, roughness: .9, flatShading: true }), (o, i, t) => {
      const a = i * 2.4 + t * .06; o.position.set(Math.sin(a) * (1.7 + i * .22), -3 - (i % 3) * .45 + Math.sin(t * 1.1 + i) * .09, Math.cos(a) * (1.7 + i * .22)); o.rotation.set(t * .3 + i, t * .2, i); o.scale.setScalar(.5 + (i % 4) * .3); });
    world.add(debris);

    // trees: tall behind, low at the sides, almost none in front of the door
    const trees = [], count = s.trees ?? 22;
    for (let i = 0; i < count * 14 && trees.length < count; i++) {
      const a = (r() * 2 - 1) * Math.PI, rr = mix(1.75, 3.02, Math.sqrt(r())), p = onRim(a, rr), b = Math.abs(a), k = r();
      if ((b < 1.05 && (rr < 2.45 || a > -.22)) || (Math.abs(p[0]) < 1.95 && Math.abs(p[2]) < 1.4) || Math.abs(a - FALL) < .34) continue;
      if (trees.some((q) => Math.hypot(q.o.position.x - p[0], q.o.position.z - p[2]) < .52)) continue;
      const o = (k < .68 ? pine : roundTree)(pal, i); o.position.set(p[0], -.03, p[2]); o.rotation.y = r() * 6.28; world.add(o);
      trees.push({ o, size: b < 1.05 ? .4 + r() * .15 : b < 1.75 ? .52 + r() * .22 : .88 + r() * .5 });
    }

    // sky: mountains, clouds, far islets, sun, birds, balloon
    const hills = [];
    [[48, -15, 18], [62, -10, 20], [80, -4, 22]].forEach(([R, top, n], j) => { const c = new THREE.Color(L.near).lerp(new THREE.Color(L.far), j * .42), tip = new THREE.Color(L.tip);
      for (let i = 0; i < n; i++) { const a = (i + r() * .6) / n * Math.PI * 2, h = 27 + r() * 5, y = top - 3 + r() * 6;
        hills.push(facet(new THREE.ConeGeometry(11 + r() * 4, h, 6, 3), c, { jit: 2.6, seed: i + j * 30, vary: .07, at: [Math.sin(a) * R, y - h / 2, Math.cos(a) * R], paint: (m, b) => b.clone().lerp(tip, sm(m.y / h * 1.5 + .05) * .6) })); } });
    const range = mesh(hills); range.castShadow = range.receiveShadow = false; group.add(range);
    const clouds = Array.from({ length: 18 }, (_, i) => { const low = i < 8, a = i * 2.4 + r(), R = low ? 4 + r() * 8 : 41 + r() * 9;
      const o = mesh([0, 1, 2, 3, 4].map((k) => blob(.5 + r() * .45 - Math.abs(k - 2) * .1, L.cloud, { seed: i + k, vary: .03, at: [(k - 2) * .62, r() * .22, r() * .4], size: [1.15, .68, 1] })));
      o.castShadow = o.receiveShadow = false; o.scale.setScalar(low ? 1.5 + r() * 1.3 : 1.6 + r() * 1.6); o.position.set(Math.sin(a) * R, low ? -8 - r() * 4 : -7 + r() * 15, Math.cos(a) * R); o.rotation.y = low ? r() : a; group.add(o);
      return { o, x: o.position.x, v: .12 + r() * .25 }; });
    const islets = Array.from({ length: 6 }, (_, i) => { const o = new THREE.Group(), a = i * 1.047 + .35 + r() * .3; o.add(mesh(ground.clone()));
      for (let k = 0; k < 4; k++) { const q = (k % 2 ? pine : roundTree)(pal, i + k); q.position.set((k - 1.5) * 1.1, 0, (r() - .5) * 2); q.scale.setScalar(1.3); o.add(q); }
      o.scale.setScalar(.26 + r() * .3); o.position.set(Math.sin(a) * 38, -2 + r() * 6, Math.cos(a) * 38); group.add(o); return { o, y: o.position.y }; });
    const disc = new THREE.Mesh(new THREE.CircleGeometry(5, 14), new THREE.MeshBasicMaterial({ color: L.disc, toneMapped: false }));
    const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTexture(...L.halo), blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false })); halo.scale.setScalar(52); group.add(disc, halo);
    const wing = new THREE.BufferGeometry(); wing.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, -.1, 0, 0, .14, .46, 0, -.04], 3));
    const birds = swarm(12, wing, new THREE.MeshBasicMaterial({ color: 0x1c3a3a, side: THREE.DoubleSide }), (o, i, t) => { const b = i >> 1;
      o.position.set(-5.5 + t * 1.1 - b * .55, 3.1 + Math.abs(b - 2) * -.28 + Math.sin(t * 1.3 + b) * .1, -9 + (b % 3) * .5); o.rotation.set(0, i % 2 ? Math.PI : 0, .1 + Math.sin(t * 9 + b * 1.7) * .55); });
    const balloon = mesh(facet(new THREE.IcosahedronGeometry(.9, 2), 0xf2742a, { size: [1, 1.16, 1], paint: (m, b) => Math.floor((Math.atan2(m.x, m.z) / Math.PI + 1) * 5) % 2 ? b : new THREE.Color(CREAM) }),
      box(.34, .26, .34, WOOD, { at: [0, -1.5, 0] }), [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([x, z]) => cyl(.012, .012, .62, 4, 0x4a3426, { at: [x * .2, -1.14, z * .2], rot: [z * .16, 0, -x * .16] })));
    balloon.castShadow = false; group.add(birds, balloon);

    // pieces: order u in 0..1, flown in between build[0] and build[1]
    const glass = new THREE.MeshStandardMaterial({ color: 0x274b4c, roughness: .3, emissive: 0xffa233, emissiveIntensity: 0 });
    const list = hasCabin ? cabin(pal, s, glass) : [], own = s.pieces || [], [u0, u1] = hasCabin ? [.82, .97] : [0, 1];
    own.forEach((it, i) => list.push([u0 + (u1 - u0) * i / own.length, mesh(facet((SHAPES[it.shape] || SHAPES.box)(), it.color || pal.roof, { jit: .05, seed: i, size: it.size || [1, 1, 1] })), it.pos || [0, .5, 0], (it.rot || [0, 0, 0]).map((v) => v * RAD)]));
    const parts = list.map(([u, o, p, rot], i) => { const n = Math.hypot(p[0], p[2]) || 1; world.add(o); return { u, o, p, rot, out: [p[0] / n * 1.2, p[2] / n * 1.2], tw: (i % 2 ? 1 : -1) * .7 }; });
    const [b0, b1] = pair(s.build, ['site', 'done']).map((v) => STAGE[v] ?? clamp01(+v || 0)), start = s.at ?? .15, grow = s.grow ?? b0 === 0;
    const span = (d) => Math.max(.2, d * .85 - .55 - start);
    const litAt = (d) => s.lights === true || (s.lights !== false && hasCabin && b0 >= 1) ? -99 : s.lights !== false && hasCabin && b1 >= 1 ? start + span(d) + .25 : 1e9;

    let lit = 1e9;  // set by update before the swarms are posed
    const smoke = swarm(11, new THREE.IcosahedronGeometry(1, 0), new THREE.MeshStandardMaterial({ color: 0xfff0dc, roughness: 1, flatShading: true }), (o, i, t) => {
      const age = (t - lit) * .24 - i / 11, f = fract(age); o.position.set(SMOKE[0] + f * .8 + Math.sin(f * 5 + i) * .12, SMOKE[1] + f * 2.1, SMOKE[2] - f * .3);
      o.scale.setScalar(hasCabin && age > 0 ? (.07 + .3 * f) * Math.sqrt(1 - f) + .0001 : .0001); o.rotation.set(i, t * .5 + i, 0); });
    const fireflies = swarm(18, new THREE.IcosahedronGeometry(.035, 0), new THREE.MeshBasicMaterial({ color: 0xffdc6a, toneMapped: false }), (o, i, t) => {
      const p = onRim(i * 2.4, 1.6 + (i % 5) * .32); o.position.set(p[0] + Math.sin(t * .7 + i) * .25, .5 + (i % 4) * .35 + Math.sin(t * 1.1 + i * 2) * .2, p[2] + Math.cos(t * .6 + i) * .2);
      o.scale.setScalar(Math.max(.0001, sm((t - lit) / .8) * (.55 + .45 * Math.sin(t * 3 + i * 1.9)))); });
    world.add(smoke, fireflies);

    // labels and camera
    const labels = (s.labels || (s.label ? [{ text: s.label, on: s.labelOn, at: s.labelAt, big: s.big }] : [])).map((l) => {
      const obj = new THREE.Object3D(); obj.position.copy(vec(Array.isArray(l.on) ? l.on : (FOCUS[l.on] || FOCUS.cabin)[2])); world.add(obj); return { el: ctx.label(l.text, l.big), obj, at: l.at ?? .6 }; });
    const isPoint = (v) => Array.isArray(v) && typeof v[0] === 'number', spot = (v) => isPoint(v) ? [v, 14] : FOCUS[v] || FOCUS.island;
    const ends = (isPoint(s.focus) ? [s.focus, s.focus] : pair(s.focus, ['island', 'island'])).map(spot);
    const dist = pair(s.dist, [ends[0][1] * 1.05, ends[1][1] * .97]), yaw = pair(s.yaw, [-28, 24]), pitch = pair(s.pitch, [9, 12]);
    const state = (t, d) => {  // the focus point lands at (478, 685) px, the middle of the clear area above the captions
      const k = sm(t / Math.max(d, .1)), D = mix(...dist, k), a = mix(...yaw, k) * RAD, b = mix(...pitch, k) * RAD;
      const at = vec(ends[0][0]).lerp(vec(ends[1][0]), k), dir = vec([Math.sin(a) * Math.cos(b), Math.sin(b), Math.cos(a) * Math.cos(b)]), right = vec([Math.cos(a), 0, -Math.sin(a)]), up = dir.clone().cross(right);
      return { a, right, up, pos: at.clone().addScaledVector(dir, D), look: at.addScaledVector(right, 32 * PX * D).addScaledVector(up, -205 * PX * D) };
    };

    return {
      group, bg: s.bg || L.bg, labels,
      update(t, d) {
        const n = span(d); lit = litAt(d); world.position.y = Math.sin(t * .9) * .05;
        for (const q of parts) {
          const t0 = q.u < b0 ? -99 : q.u >= b1 && b1 < 1 ? 1e9 : start + (q.u - b0) / (b1 - b0 || 1) * n, k = clamp01((t - t0) / .55), away = (1 - k) ** 3;
          q.o.visible = t >= t0; if (!q.o.visible) continue;
          q.o.position.set(q.p[0] + q.out[0] * away, q.p[1] + 2.4 * away, q.p[2] + q.out[1] * away);
          q.o.rotation.set(q.rot[0] + q.tw * away, q.rot[1] + 1.4 * away, q.rot[2] + q.tw * away);
          q.o.scale.setScalar(Math.max(.0001, Math.min(1, k * 3) * (1 + .1 * Math.sin(Math.PI * clamp01((t - t0 - .42) / .26)))));
        }
        trees.forEach((q, i) => { q.o.scale.setScalar(q.size * (grow ? pop(t, i * .04 - .28) : 1)); q.o.rotation.z = Math.sin(t * 1.4 + i) * .018; });
        clouds.forEach((c) => { c.o.position.x = c.x + t * c.v; }); islets.forEach((c, i) => { c.o.position.y = c.y + Math.sin(t * .7 + i) * .2; });
        balloon.position.set(-4.2 + t * .1, 2.4 + t * .1, -13); balloon.rotation.y = t * .15;
        const on = sm((t - lit) / .7), flick = 1 + .07 * Math.sin(t * 9) + .05 * Math.sin(t * 14.3); glass.emissiveIntensity = 2.1 * on * flick; hearth.intensity = 7 * on * flick;
        for (const m of [drops, debris, birds, smoke, fireflies]) m.tick(t);
        const c = state(t, d), f = c.look.clone().sub(c.pos).normalize();  // the low sun stays behind the subject and sinks slowly
        halo.position.copy(c.pos).addScaledVector(f, 152).addScaledVector(c.right, 9.3 - c.a * 6).addScaledVector(c.up, 22.5 - t * .3);
        disc.position.copy(halo.position).addScaledVector(f, -1.5); disc.lookAt(c.pos);
      },
      cam(t, d) { const c = state(t, d); return [c.pos.toArray(), c.look.toArray()]; },
    };
  };
}
