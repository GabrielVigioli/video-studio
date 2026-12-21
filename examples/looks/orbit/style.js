// Science 3D: Sun, Moon and Earth in one model. The camera flies from a side view of the shadow cone into the shadow
// itself, where the Moon covers the Sun. One preset, P.science. Everything is a pure function of t (safe to seek).
export default function ({ THREE, P, ease, clamp01, stars, glowTexture }) {
  const RAD = Math.PI / 180, PX = 2 * Math.tan(17 * RAD) / 1920;  // world units per pixel at distance 1 (34 degree lens)
  const vec = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z), mix = (a, b, k) => a + (b - a) * k;
  const sm = (x) => { x = clamp01(x); return x * x * (3 - 2 * x); };
  const pair = (v, d) => v == null ? d : Array.isArray(v) ? v : [v, v];
  const raw = (c) => new THREE.Color(c).convertLinearToSRGB();  // these shaders write display colours directly

  // The model, in illustrative units. Bodies sit on one axis that climbs 58 degrees, so it fills a 9:16 frame diagonally.
  const ELEV = 58, AXIS = vec(0, Math.sin(ELEV * RAD), -Math.cos(ELEV * RAD)), SIDE = vec(0, Math.cos(ELEV * RAD), Math.sin(ELEV * RAD));
  const PATH = vec(.8, 0, 0).addScaledVector(SIDE, .6).normalize();  // the Moon crosses along this
  const SUN_R = 1.5, EARTH_R = .85, SUN_AT = 2.9, EARTH_AT = -2.89;
  // type: [radius of the body in front, its apparent size against the Sun, its place on the axis in the side view]
  const TYPES = { total: [.42, 1.035, -.7], annular: [.42, .9, -.25], transit: [.1, .13, -.7] };

  // ---------- shaders ----------
  const NOISE = `
    float h3(vec3 p){ p = fract(p * .3183099 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
    float n3(vec3 x){ vec3 i = floor(x), f = fract(x); f = f * f * (3. - 2. * f);
      return mix(mix(mix(h3(i), h3(i + vec3(1., 0., 0.)), f.x), mix(h3(i + vec3(0., 1., 0.)), h3(i + vec3(1., 1., 0.)), f.x), f.y),
                 mix(mix(h3(i + vec3(0., 0., 1.)), h3(i + vec3(1., 0., 1.)), f.x), mix(h3(i + vec3(0., 1., 1.)), h3(i + vec3(1.)), f.x), f.y), f.z); }
    float fbm(vec3 p){ float a = .5, s = 0.; for (int i = 0; i < 5; i++) { s += a * n3(p); p = p * 2.03 + 7.1; a *= .5; } return s / .97; }`;
  const BALL = 'varying vec3 o; varying vec3 w; varying vec3 c; void main(){ o = normalize(position); vec4 q = modelMatrix * vec4(position, 1.); w = q.xyz; c = modelMatrix[3].xyz; gl_Position = projectionMatrix * viewMatrix * q; }';
  const BALL_F = 'varying vec3 o; varying vec3 w; varying vec3 c;' + NOISE;
  const FRAME = 'vec3 N = normalize(w - c), E = normalize(cameraPosition - w);';
  const SUN_F = BALL_F + `uniform float t; uniform float hot; uniform vec3 hue;
    void main(){ ${FRAME} float m = max(dot(N, E), 0.), g = fbm(o * 5. + vec3(0., t * .08, 0.)), s = fbm(o * 15. - t * .1);
      vec3 k = mix(hue * vec3(.95, .42, .2), hue, smoothstep(.34, .6, g));
      k = mix(k, vec3(1., .96, .8), smoothstep(.5, .72, g * .6 + s * .45) * .85);
      k = mix(k, hue * vec3(1., .48, .2), pow(1. - m, 2.) * .75);
      gl_FragColor = vec4(mix(k, vec3(1., .97, .86), hot * (.4 + .6 * m)), 1.); }`;
  const EARTH_F = BALL_F + `uniform float t; uniform vec3 sun; uniform vec3 moon; uniform vec3 ray; uniform float r; uniform float tip;
    void main(){ ${FRAME} vec3 L = normalize(sun - w);
      float h = fbm(o * 2.2 + 3.7), cloud = smoothstep(.52, .7, fbm(o * 3.4 + vec3(t * .03, 9., 0.))), land = smoothstep(.51, .525, h);
      vec3 k = mix(mix(vec3(.02, .12, .36), vec3(.05, .44, .7), smoothstep(.38, .52, h)), mix(vec3(.2, .52, .22), vec3(.76, .6, .34), smoothstep(.56, .68, h)), land);
      k = mix(k, vec3(.93, .97, 1.), smoothstep(.8, .88, abs(o.y) + h * .08 - .04)); k = mix(k, vec3(1.), cloud * .85);
      float day = smoothstep(-.12, .35, dot(N, L));
      vec3 q = w - moon; float ax = dot(q, ray), off = length(q - ray * ax), um = max(r * (1. - ax / tip), .07);
      float lit = ax > 0. ? smoothstep(um, um + .42, off) : 1.;  // the soft edge is kept narrow so the dark spot reads
      vec3 city = vec3(1., .7, .3) * land * (1. - cloud) * (1. - day) * smoothstep(.62, .75, n3(o * 38.)) * .9;
      k = k * (.04 + 1.15 * day * (.05 + .95 * lit)) + city + vec3(.25, .6, 1.) * pow(1. - max(dot(N, E), 0.), 3.) * (.15 + .85 * day * lit);
      gl_FragColor = vec4(k, 1.); }`;
  const MOON_F = BALL_F + `uniform vec3 sun; uniform vec3 hue;
    float pit(vec3 p){ vec3 i = floor(p), f = fract(p); float m = 1.;
      for (int x = -1; x <= 1; x++) for (int y = -1; y <= 1; y++) for (int z = -1; z <= 1; z++) { vec3 g = vec3(float(x), float(y), float(z)), j = vec3(h3(i + g), h3(i + g + 5.3), h3(i + g + 9.1)); m = min(m, length(g + j * .9 - f)); }
      return m; }
    void main(){ ${FRAME} float a = pit(o * 3.2), b = pit(o * 7.), v = .7 + .7 * (fbm(o * 2.4) - .5);
      v *= mix(.6, 1., smoothstep(.16, .34, a)); v += .16 * (smoothstep(.3, .36, a) - smoothstep(.36, .5, a)); v *= mix(.75, 1., smoothstep(.15, .32, b));
      float d = smoothstep(-.05, .5, dot(N, normalize(sun - w)));
      gl_FragColor = vec4(hue * v * (1.2 * d + vec3(.03, .04, .075)), 1.); }`;
  const CORONA_V = 'varying vec2 p; void main(){ p = (uv - .5) * 10.; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }';  // p in Sun radii
  const CORONA_F = NOISE + `varying vec2 p; uniform float t; uniform float k; uniform float total;
    void main(){ float r = length(p), x = max(r - .97, 0.); vec2 d = p / max(r, .001);
      float big = fbm(vec3(d * 1.7, 3. + t * .05)), strand = fbm(vec3(d * 9., r * .35 - t * .14)), hair = fbm(vec3(d * 27., r * .2 - t * .06));
      float len = .5 + 1.7 * big * big + .75 * pow(abs(dot(d, vec2(.82, .57))), 3.);
      float a = exp(-x * 2.1 / len) * (.4 + 2.1 * strand * strand) * (.65 + .7 * hair) + .9 * exp(-x * 9.);
      a *= (1. - smoothstep(2.6, 5., r)) * k;
      vec3 col = mix(vec3(1., .98, .93), vec3(1., .64, .28), smoothstep(.05, 1.1, x)); col = mix(col, vec3(.52, .5, 1.), smoothstep(1.2, 3.4, x) * .7);
      col = mix(col, vec3(1., .22, .3), exp(-x * 30.) * total * .55);
      gl_FragColor = vec4(col, clamp(a, 0., 1.)); }`;
  const CONE_V = 'uniform float r0; uniform float r1; uniform float len; varying float v; varying vec3 n; varying vec3 e; void main(){ float r = mix(r0, r1, position.y); v = position.y; vec4 m = modelViewMatrix * vec4(position.x * r, v * len, position.z * r, 1.); n = normalize(normalMatrix * vec3(position.x, (r0 - r1) / len, position.z)); e = normalize(-m.xyz); gl_Position = projectionMatrix * m; }';
  const CONE_F = 'uniform vec3 body; uniform vec3 rim; uniform float t; uniform float k; uniform float fill; uniform float edge; uniform float flow; uniform float soft; varying float v; varying vec3 n; varying vec3 e; void main(){ float f = pow(1. - abs(dot(normalize(n), normalize(e))), 3.), a = fill + edge * f; a *= 1. + flow * sin(v * 46. - t * 7.); a *= 1. - smoothstep(1. - soft, 1., v); gl_FragColor = vec4(mix(body, rim, f), clamp(a, 0., 1.) * k); }';
  const GRID_F = 'varying vec3 w; uniform float k; void main(){ vec2 g = w.xz / 2., q = abs(fract(g - .5) - .5) / fwidth(g); float l = 1. - min(min(q.x, q.y), 1.); gl_FragColor = vec4(.35, .62, 1., l * .4 * exp(-length(w.xz) * .07) * k); }';
  const AIR_F = 'varying vec3 o; varying vec3 w; varying vec3 c; uniform float k; uniform float warm; void main(){ ' + FRAME + ' float m = max(dot(N, E), 0.), a = m < .157 ? pow(m / .157, 2.4) : exp((.157 - m) * 13.); gl_FragColor = vec4(mix(vec3(.28, .6, 1.), vec3(1., .5, .2), warm * .85), a * k * .85); }';

  const shader = (vertexShader, fragmentShader, values, opts) => new THREE.ShaderMaterial({ vertexShader, fragmentShader, uniforms: Object.fromEntries(Object.entries(values).map(([k, v]) => [k, v && v.isShared ? v : { value: v }])), ...opts });
  const GLOW = { transparent: true, depthWrite: false, blending: THREE.AdditiveBlending };

  // ---------- preset ----------
  P.science = (s, ctx) => {
    const group = new THREE.Group(), time = { value: 0, isShared: true }, [R, RATIO, MOON_AT] = TYPES[s.type] || TYPES.total, hasEarth = s.earth !== false;
    const ball = (r, mat) => { const m = new THREE.Mesh(new THREE.SphereGeometry(r, 96, 64), mat); group.add(m); return m; };
    const sun = ball(SUN_R, shader(BALL, SUN_F, { t: time, hot: 0, hue: raw(s.sunColor || '#ffb42c') })); sun.position.copy(AXIS).multiplyScalar(SUN_AT);
    const moon = ball(R, shader(BALL, MOON_F, { sun: sun.position, hue: raw(s.moonColor || '#d9d6cf') }));
    const earth = ball(EARTH_R, shader(BALL, EARTH_F, { t: time, sun: sun.position, moon: moon.position, ray: vec(), r: R, tip: 1 })); earth.visible = hasEarth;
    const bright = stars(130, 31); bright.material.size = 4; group.add(stars(900, s.seed ?? 9), bright);

    const sprite = (inner, outer, over) => { const m = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTexture(inner, outer), ...GLOW, depthTest: !over, toneMapped: false })); if (over) m.renderOrder = 9; group.add(m); return m; };
    const glow = sprite('rgba(255,238,190,1)', 'rgba(255,140,40,.4)'), bead = sprite('rgba(255,255,250,1)', 'rgba(255,214,150,.5)', true), streak = sprite('rgba(255,255,255,1)', 'rgba(255,196,120,.55)', true);
    glow.position.copy(sun.position);
    const corona = new THREE.Mesh(new THREE.PlaneGeometry(SUN_R * 10, SUN_R * 10), shader(CORONA_V, CORONA_F, { t: time, k: 0, total: 0 }, GLOW)); corona.position.copy(sun.position); group.add(corona);

    const cone = (order, values, opts) => { const m = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 1, 72, 1, true).translate(0, .5, 0), shader(CONE_V, CONE_F, { r0: 1, r1: 1, len: 1, t: time, k: 1, ...values }, { transparent: true, depthWrite: false, ...opts }));
      m.frustumCulled = false; m.renderOrder = order; group.add(m); return m; };
    const beam = cone(1, { body: raw('#ffb347'), rim: raw('#ffe2a0'), fill: .13, edge: .3, flow: .28, soft: .18 }, { blending: THREE.AdditiveBlending });
    const half = cone(2, { body: raw('#1a2a6e'), rim: raw('#7aa2ff'), fill: .3, edge: .4, flow: 0, soft: .5 });
    const dark = cone(3, { body: raw('#03020c'), rim: raw('#8a7bff'), fill: .93, edge: .4, flow: 0, soft: .01 });
    const lay = (m, from, dir, r0, r1, len, k) => { m.visible = k > .002; m.position.copy(from); m.quaternion.setFromUnitVectors(vec(0, 1, 0), dir); const u = m.material.uniforms; u.r0.value = r0; u.r1.value = r1; u.len.value = len; u.k.value = k; };

    const orbit = new THREE.Mesh(new THREE.TorusGeometry(1, .006, 6, 180), new THREE.MeshBasicMaterial({ color: 0x9fc0ff, transparent: true, depthWrite: false }));
    orbit.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(AXIS, PATH, AXIS.clone().cross(PATH))); group.add(orbit);
    const grid = new THREE.Mesh(new THREE.PlaneGeometry(90, 90).rotateX(-Math.PI / 2), shader(BALL, GRID_F, { k: 1 }, GLOW)); grid.position.y = -4.7; group.add(grid);
    // Earth's own horizon under the aligned view: a dark limb with a band of air that turns sunset orange in totality
    const limb = new THREE.Mesh(new THREE.SphereGeometry(40, 192, 96), new THREE.MeshBasicMaterial({ color: 0x02040b, toneMapped: false }));
    const air = new THREE.Mesh(new THREE.SphereGeometry(40.5, 192, 96), shader(BALL, AIR_F, { k: 1, warm: 0 }, GLOW)); limb.frustumCulled = air.frustumCulled = false; group.add(limb, air);

    // ---------- labels ----------
    const SPOT = { sun: [-1, 0], moon: [-1, 0], earth: [1, 0], shadow: [1, 0], corona: [0, -1] };  // the side of the body where its label sits
    const tags = (s.labels || (s.label ? [{ text: s.label, on: s.labelOn, at: s.labelAt, big: s.big }] : [])).map((l) => ({ el: ctx.label(l.text, l.big), obj: new THREE.Object3D(), at: l.at ?? .5, on: SPOT[l.on] ? l.on : 'sun', half: (l.big ? 44 : 28) + String(l.text).length * (l.big ? 26 : 15) }));
    const labels = [...tags], noteText = s.scaleNote ?? 'Illustrative scale'; let note = null;
    if (noteText) { note = { el: ctx.label(noteText), obj: new THREE.Object3D(), at: 0 }; Object.assign(note.el.style, { fontSize: '29px', fontWeight: '700', padding: '11px 20px', color: '#cfe0ff' }); labels.push(note); }
    labels.forEach((l) => group.add(l.obj));

    // ---------- state: camera and bodies for a time ----------
    const [q0, q1] = pair(s.view, ['side', 'side']).map((v) => v === 'align' ? 1 : 0), [m0, m1] = pair(s.moon, [-1.9, 0]), zoom = pair(s.zoom, [1, 1.04]), yaws = pair(s.yaw, [116, 106]), pitch = s.pitch ?? 18;
    const state = (t, d) => {
      const x = clamp01(t / Math.max(d, .1)), q = mix(q0, q1, ease(x / .72)), dist = mix(25, 19, q) / mix(...zoom, sm(x)), turn = 1 - (1 - q) ** 1.7;
      const a = mix(mix(...yaws, sm(x)), 0, turn) * RAD, b = mix(pitch, -ELEV, turn) * RAD, dir = vec(Math.sin(a) * Math.cos(b), Math.sin(b), Math.cos(a) * Math.cos(b));
      const right = vec(Math.cos(a), 0, -Math.sin(a)), up = dir.clone().cross(right), at = AXIS.clone().multiplyScalar(mix(.5, SUN_AT, q)), pos = at.clone().addScaledVector(dir, dist);
      // turning the camera (not moving it) puts the target at (478, 685) px and keeps it exactly on the shadow axis
      const look = at.clone().addScaledVector(right, 32 * PX * dist).addScaledVector(up, -205 * PX * dist);
      const F = look.clone().sub(pos).normalize(), X = F.clone().cross(vec(0, 1, 0)).normalize(), U = X.clone().cross(F);
      // during the flight the distances stretch, so that at the end the Moon is just big enough to cover the Sun
      const eAt = mix(EARTH_AT, SUN_AT - dist - 3.4, 1 - (1 - q) ** 2.2), mAt = mix(MOON_AT, SUN_AT - dist + dist * R / (SUN_R * RATIO), q ** 2.5), orb = mAt - eAt;
      const th = mix(m0, m1, ease((x - .04) / .86)) * 2 * R / RATIO / orb;
      return { q, pos, look, F, X, U, orb, earth: AXIS.clone().multiplyScalar(eAt), moon: AXIS.clone().multiplyScalar(eAt + orb * Math.cos(th)).addScaledVector(PATH, orb * Math.sin(th)) };
    };

    const out = {
      group, bg: '#04050f', labels,
      update(t, d) {
        const c = state(t, d), side = 1 - sm(c.q / .4); time.value = t;
        moon.position.copy(c.moon); moon.rotation.y = .6 + t * .04; earth.position.copy(c.earth); earth.rotation.y = t * .16; sun.rotation.y = t * .05;

        // how much of the Sun is still visible from the camera (0 = covered)
        const toSun = sun.position.clone().sub(c.pos), toMoon = c.moon.clone().sub(c.pos), aS = Math.asin(SUN_R / toSun.length()), aM = Math.asin(Math.min(1, R / toMoon.length()));
        toSun.normalize(); toMoon.normalize();
        const vis = Math.max(clamp01((toSun.angleTo(toMoon) - (aM - aS)) / (2 * aS)), 1 - RATIO * RATIO, 0), inside = sm((c.q - .5) * 2), total = (1 - sm(vis / .1)) * inside, light = Math.sqrt(vis);
        sun.material.uniforms.hot.value = sm(c.q) * .9; corona.material.uniforms.k.value = .45 * (1 - sm(c.q * 2)) + 1.2 * total; corona.material.uniforms.total.value = total; corona.lookAt(c.pos);
        glow.scale.setScalar(SUN_R * (5.4 + .15 * Math.sin(t * 2.3))); glow.material.opacity = .9 * light;
        // the last (or first) bead of sunlight on the limb
        const spark = inside * sm(vis / .012) * Math.exp(-(((vis - .02) / .06) ** 2)), gap = toMoon.sub(toSun); if (gap.lengthSq() < 1e-9) gap.copy(PATH); gap.normalize();
        bead.position.copy(sun.position).addScaledVector(gap, -SUN_R); streak.position.copy(bead.position); bead.visible = streak.visible = spark > .01;
        bead.scale.setScalar(.01 + spark * (4.6 + .3 * Math.sin(t * 11))); streak.scale.set(.01 + spark * 17, .01 + spark * .55, 1);

        // sunlight, half shadow and full shadow
        const ray = c.moon.clone().sub(sun.position), D = ray.length(); ray.normalize(); const tip = D * R / (SUN_R - R), reach = c.orb + (hasEarth ? .9 : 1.6), toEarth = c.earth.clone().sub(sun.position), far = toEarth.length();
        lay(beam, sun.position, toEarth.normalize(), SUN_R * .98, EARTH_R * 1.1, far, side);
        lay(half, c.moon, ray, R, R + reach * (SUN_R + R) / D * .55, reach, side * .8); lay(dark, c.moon, ray, R * .985, .004, tip, side);  // the half shadow is drawn narrower than real
        earth.material.uniforms.ray.value.copy(ray); earth.material.uniforms.tip.value = tip;
        orbit.position.copy(c.earth); orbit.scale.setScalar(c.orb); orbit.material.opacity = .5 * side; orbit.visible = hasEarth && side > .01; grid.material.uniforms.k.value = side; grid.visible = side > .01;

        const rise = sm((c.q - .6) / .4), phi = (77.4 + 14 * (1 - rise)) * RAD; limb.visible = air.visible = hasEarth && rise > 0;
        limb.position.copy(c.pos).addScaledVector(c.F, 44 * Math.cos(phi)).addScaledVector(c.U, -44 * Math.sin(phi)); air.position.copy(limb.position);
        air.material.uniforms.k.value = rise; air.material.uniforms.warm.value = total;

        const spots = { sun: [sun.position, SUN_R], corona: [sun.position, SUN_R], moon: [c.moon, R], earth: [c.earth, EARTH_R], shadow: [c.moon.clone().addScaledVector(ray, tip * .5), R * .5] };
        for (const l of tags) { const [p, r] = spots[l.on], [x, y] = SPOT[l.on], px = PX * p.distanceTo(c.pos);
          l.obj.position.copy(p).addScaledVector(c.X, x * (r + (l.half + 14) * px)).addScaledVector(c.U, y * (r + 104 * px) - (y ? 0 : 62 * px)); }
        if (note) note.obj.position.copy(c.pos).addScaledVector(c.F, 30).addScaledVector(c.X, 190 * PX * 30).addScaledVector(c.U, -242 * PX * 30);

        const n = (a, b) => Math.round(mix(a, b, light));  // space warms up with the visible Sun
        out.bg = s.bg || `radial-gradient(circle at ${mix(58, 44, c.q).toFixed(1)}% ${mix(24, 36, c.q).toFixed(1)}%, rgb(${n(30, 118)},${n(34, 54)},${n(88, 44)}) 0%, rgb(${n(17, 48)},${n(20, 26)},${n(62, 70)}) 30%, #0a0f30 58%, #03040d 100%)`;
      },
      cam(t, d) { const c = state(t, d); return [c.pos.toArray(), c.look.toArray()]; },
    };
    return out;
  };
}
