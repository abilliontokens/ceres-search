/* The 3D map. Data: assets/data.js, assets/globe.js and one assets/area_<name>.js per close-up, all written by
   src/viewer_export.py. Classic scripts only, so the page works when opened straight from disk.

   World units are km. Latitude is planetocentric, longitude east-positive. x points to (0N, 0E), y to the
   north pole, -z to (0N, 90E). Heights are km above the smooth oval in DATA.maps. */
window.Ceres = (() => {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const DATA = window.CERES_DATA;
  const loadText = $("#load");
  if (!DATA || !window.THREE) {
    loadText.textContent = "The map data is missing. Run src/viewer_export.py and copy its output into viewer/assets (see viewer/README.md).";
    return null;
  }
  const MAPS = DATA.maps, RAD = Math.PI / 180, R0 = 470, FOV = 35;
  const PHONE = Math.min(innerWidth, innerHeight) < 600;
  const HOME = { lat: 5, lon: 330, dist: 1500, tilt: 0, head: 0 };
  const canvas = $("#gl"), labels = $("#labels"), card = $("#card"), tip = $("#tip");

  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const wrap = (d) => ((d % 360) + 540) % 360 - 180; // to -180..180
  const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids.filter((k) => k != null)); return n; };

  // ------------------------------------------------------------------ renderer
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
  } catch {
    loadText.textContent = "This browser cannot show 3D graphics (WebGL is off), so the map cannot be drawn. The findings still work.";
    return { DATA, el, showCard() {}, failed: true, layers: DATA.layers };
  }
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(FOV, 1, 1, 5000);
  const shared = {
    uEx: { value: 2 }, uLift: { value: 0 }, uDpr: { value: 1 },
    uShape: { value: new THREE.Vector2(MAPS.r_eq_km, MAPS.flat_km) },
  };

  const PLACE = `
    uniform float uEx; uniform vec2 uShape;
    vec3 dirOf(vec2 ll) { float c = cos(ll.y); return vec3(c * cos(ll.x), sin(ll.y), -c * sin(ll.x)); }
    vec3 place(vec3 p, float lift) { float s = sin(p.y); return dirOf(p.xy) * (uShape.x + uShape.y * s * s + uEx * p.z + lift); }`;

  const areas = DATA.areas.filter((a) => a.box), region = DATA.areas.find((a) => a.circle);
  const look = { // shared by the globe and the close-ups
    uMode: { value: 0 }, uAreas: { value: 1 }, uFar: { value: 1 }, uCover: { value: 0 }, uHatch: { value: 2 },
    uRange: { value: new THREE.Vector2(...MAPS.h_range_km) },
    uBox: { value: areas.map((a) => new THREE.Vector4(a.box[2], a.box[3], a.box[0], a.box[1])) },
    uSeal: { value: areas.map((a) => (a.sealed ? 1 : 0)) },
    uRegion: { value: new THREE.Vector4(...sphere(region.circle[0], region.circle[1]), region.circle[2]) },
    uRegionSeal: { value: region.sealed ? 1 : 0 },
    uFrame: { value: new THREE.Vector4(0, 0, -1, -1) }, // centre lon, lat, half width, half height of a photo
    uCount: { value: null },
  };
  function sphere(lat, lon) { const c = Math.cos(lat * RAD); return [c * Math.cos(lon * RAD), Math.sin(lat * RAD), -c * Math.sin(lon * RAD)]; }

  const TERRAIN_VERT = `${PLACE}
    varying vec2 vLL; varying vec3 vPos;
    void main() { vec3 w = place(position, 0.0); vLL = position.xy; vPos = w; gl_Position = projectionMatrix * viewMatrix * vec4(w, 1.0); }`;
  const TERRAIN_FRAG = `
    precision highp float;
    varying vec2 vLL; varying vec3 vPos;
    uniform sampler2D uPhoto, uRelief, uCount;
    uniform vec4 uPhotoBox, uReliefBox, uHole, uBox[${areas.length}], uRegion, uFrame;
    uniform float uSeal[${areas.length}], uRegionSeal, uEx, uMode, uAreas, uFar, uCover, uHatch, uIsGlobe;
    uniform vec2 uRange;
    vec2 inside(vec4 b, vec2 ll) { return vec2((ll.x - b.x) / (b.y - b.x), (b.w - ll.y) / (b.w - b.z)); }
    vec3 ramp(float t) {
      vec3 a = vec3(.10, .20, .32), b = vec3(.16, .45, .50), c = vec3(.62, .66, .50), d = vec3(.82, .58, .36), e = vec3(.97, .93, .86);
      return t < .25 ? mix(a, b, t * 4.) : t < .5 ? mix(b, c, t * 4. - 1.) : t < .75 ? mix(c, d, t * 4. - 2.) : mix(d, e, t * 4. - 3.);
    }
    void main() {
      vec2 ll = degrees(vLL);
      if (uIsGlobe > .5 && ll.x > uHole.x && ll.x < uHole.y && ll.y > uHole.z && ll.y < uHole.w) discard;
      vec3 up = vec3(cos(vLL.y) * cos(vLL.x), sin(vLL.y), -cos(vLL.y) * sin(vLL.x));
      vec3 east = vec3(-sin(vLL.x), 0., -cos(vLL.x)), north = cross(up, east);
      vec3 g = texture2D(uRelief, inside(uReliefBox, ll)).rgb; // height km, slope towards east, slope towards north
      vec3 n = normalize(up - uEx * (g.y * east + g.z * north));
      vec3 sun = up * .7071 + (east * .985 + north * .174) * .7071; // from the east, like the Sun in the photos
      float lit = clamp(dot(n, sun) / .7071, .15, 1.9);
      float mu = dot(normalize(cameraPosition - vPos), up);
      vec3 c = uMode < .5 ? vec3(texture2D(uPhoto, inside(uPhotoBox, ll)).r) * mix(1., lit, .38)
                          : ramp(clamp((g.x - uRange.x) / (uRange.y - uRange.x), 0., 1.)) * mix(1., lit, .8);
      c *= mix(1., .18 + .82 * smoothstep(-.02, .62, mu), uFar);
      if (uCover > .5) {
        float k = texture2D(uCount, vec2(ll.x / 360., (90. - ll.y) / 180.)).r;
        c = mix(c, mix(vec3(.06, .12, .2), mix(vec3(.12, .55, .62), vec3(1., .9, .5), clamp(k * 2. - 1., 0., 1.)), clamp(k * 2., 0., 1.)), .62);
      }
      vec2 px = max(fwidth(ll), vec2(1e-6));
      if (uAreas > .5) {
        float stripe = smoothstep(.44, .56, abs(fract((gl_FragCoord.x + gl_FragCoord.y) / uHatch) - .5) * 2.);
        float seal = 0., line = 0.;
        for (int i = 0; i < ${areas.length}; i++) {
          vec2 q = (abs(ll - vec2(uBox[i].x + uBox[i].y, uBox[i].z + uBox[i].w) * .5) - vec2(uBox[i].y - uBox[i].x, uBox[i].w - uBox[i].z) * .5) / px;
          float d = max(q.x, q.y);
          line = max(line, 1. - smoothstep(1., 2., abs(d)));
          if (d < 0.) seal = max(seal, uSeal[i]);
        }
        float km = acos(clamp(dot(up, uRegion.xyz), -1., 1.)) * ${R0.toFixed(1)};
        line = max(line, 1. - smoothstep(1., 2., abs(km - uRegion.w) / max(fwidth(km), 1e-6)));
        if (km < uRegion.w) seal = max(seal, uRegionSeal);
        c = mix(c, c * .62 , seal * stripe * uFar);
        c = mix(c, vec3(1.), line);
      }
      if (uFrame.z > 0.) {
        vec2 q = (abs(vec2(mod(ll.x - uFrame.x + 540., 360.) - 180., ll.y - uFrame.y)) - uFrame.zw) / px;
        c = mix(c, vec3(.35, .85, 1.), 1. - smoothstep(1.2, 2.2, abs(max(q.x, q.y))));
      }
      gl_FragColor = vec4(c, 1.);
    }`;

  // ------------------------------------------------------------------ terrain
  const bytes = (b64, type) => fetch(`data:${type};base64,${b64}`);

  async function unpackHeights(p) {
    const raw = new Uint8Array(await new Response((await bytes(p.gz, "application/octet-stream")).body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
    const n = p.rows * p.cols, out = new Float32Array(n);
    const above = new Int32Array(p.cols);
    for (let i = 0, k = 0; i < p.rows; i++) {
      for (let j = 0, run = 0; j < p.cols; j++, k++) {
        run += ((raw[k] | (raw[k + n] << 8)) << 16) >> 16;
        above[j] += run;
        out[k] = above[j] * p.step / 1000;
      }
    }
    return out;
  }

  /** Terrain of one map box: {box: [south, north, west, east], rows, cols, h}. */
  class Relief {
    constructor(box, pack, h) { Object.assign(this, { box, rows: pack.rows, cols: pack.cols, h, round: box[3] - box[2] > 359 }); }
    at(lat, lon) {
      const [s, n, w, e] = this.box, { rows, cols, h } = this;
      const y = clamp((n - lat) / (n - s) * rows - .5, 0, rows - 1);
      let x = (((lon - w) % 360 + 360) % 360) / (e - w) * cols - .5;
      const i = Math.min(Math.floor(y), rows - 2), fy = y - i;
      let j = Math.floor(x), fx = x - j, j1 = j + 1;
      if (this.round) { j = (j + cols) % cols; j1 %= cols; } else { j = clamp(j, 0, cols - 1); j1 = clamp(j1, 0, cols - 1); }
      const a = i * cols, b = a + cols;
      return (h[a + j] * (1 - fx) + h[a + j1] * fx) * (1 - fy) + (h[b + j] * (1 - fx) + h[b + j1] * fx) * fy;
    }
    contains(lat, lon, pad = 0) {
      const [s, n, w, e] = this.box, x = ((lon - w) % 360 + 360) % 360;
      return this.round || (lat > s + pad && lat < n - pad && x > pad && x < e - w - pad);
    }
    /** RGBA half floats: height, slope east, slope north (km per km). */
    texture() {
      const { rows, cols, h, round } = this, [s, n, w, e] = this.box, half = THREE.DataUtils.toHalfFloat;
      const out = new Uint16Array(rows * cols * 4), dy = 2 * (n - s) / rows * RAD * R0, dx = 2 * (e - w) / cols * RAD * R0;
      for (let i = 0, k = 0; i < rows; i++) {
        const up = Math.max(i - 1, 0) * cols, down = Math.min(i + 1, rows - 1) * cols, row = i * cols;
        const kx = 1 / (dx * Math.max(Math.cos((n - (i + .5) * (n - s) / rows) * RAD), .02));
        for (let j = 0; j < cols; j++, k += 4) {
          const l = j ? j - 1 : round ? cols - 1 : 0, r = j < cols - 1 ? j + 1 : round ? 0 : j;
          out[k] = half(h[row + j]);
          out[k + 1] = half(clamp((h[row + r] - h[row + l]) * kx, -4, 4));
          out[k + 2] = half(clamp((h[up + j] - h[down + j]) / dy, -4, 4));
        }
      }
      const t = new THREE.DataTexture(out, cols, rows, THREE.RGBAFormat, THREE.HalfFloatType);
      t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.generateMipmaps = true;
      if (round) t.wrapS = THREE.RepeatWrapping;
      t.needsUpdate = true;
      return t;
    }
    /** Grid of (lon, lat, height), nx by ny cells. A close-up runs into the globe's heights over its last
        0.4 degrees and gets a skirt, so no gap shows where the two meet. */
    geometry(nx, ny, around) {
      const [s, n, w, e] = this.box, skirt = this.round ? 0 : 1, cx = nx + 1 + 2 * skirt, cy = ny + 1 + 2 * skirt;
      const pos = new Float32Array(cx * cy * 3), idx = new Uint32Array((cx - 1) * (cy - 1) * 6);
      for (let i = 0, k = 0; i < cy; i++) {
        const y = clamp(i - skirt, 0, ny), lat = n - y * (n - s) / ny;
        for (let j = 0; j < cx; j++, k += 3) {
          const x = clamp(j - skirt, 0, nx), lon = w + x * (e - w) / nx;
          pos[k] = lon * RAD; pos[k + 1] = lat * RAD;
          let h = this.at(lat, lon);
          if (around) { const t = clamp(Math.min(lat - s, n - lat, lon - w, e - lon) / .4, 0, 1); if (t < 1) h = h * t + around.at(lat, lon) * (1 - t); }
          pos[k + 2] = h - (x !== j - skirt || y !== i - skirt ? 3 : 0);
        }
      }
      for (let i = 0, k = 0; i < cy - 1; i++) for (let j = 0; j < cx - 1; j++, k += 6) {
        const a = i * cx + j, b = a + cx;
        idx[k] = a; idx[k + 1] = b; idx[k + 2] = a + 1; idx[k + 3] = b; idx[k + 4] = b + 1; idx[k + 5] = a + 1;
      }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
      geo.setIndex(new THREE.BufferAttribute(idx, 1));
      return geo;
    }
  }

  async function terrain(pack, photoBox, heightBox, nx, ny) {
    const blob = await (await bytes(pack.photo, "image/webp")).blob();
    const opts = { colorSpaceConversion: "none", ...(PHONE && photoBox[1] < 90 ? { resizeWidth: 4096, resizeHeight: 4096, resizeQuality: "high" } : {}) };
    const [image, h] = await Promise.all([createImageBitmap(blob, opts), unpackHeights(pack.height)]);
    pack.photo = pack.height.gz = null; // the text copies are no longer needed
    const relief = new Relief(heightBox, pack.height, h);
    const photo = new THREE.Texture(image);
    Object.assign(photo, { format: THREE.RedFormat, flipY: false, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter,
      anisotropy: Math.min(8, renderer.capabilities.getMaxAnisotropy()), needsUpdate: true });
    if (relief.round) photo.wrapS = THREE.RepeatWrapping;
    const v = (b) => new THREE.Vector4(b[2], b[3], b[0], b[1]);
    const mat = new THREE.ShaderMaterial({ vertexShader: TERRAIN_VERT, fragmentShader: TERRAIN_FRAG, extensions: { derivatives: true },
      uniforms: { ...shared, ...look, uPhoto: { value: photo }, uRelief: { value: relief.texture() }, uPhotoBox: { value: v(photoBox) },
        uReliefBox: { value: v(heightBox) }, uHole: { value: new THREE.Vector4(1, 0, 1, 0) }, uIsGlobe: { value: relief.round ? 1 : 0 } } });
    const mesh = new THREE.Mesh(relief.geometry(nx, ny, relief.round ? null : globe.relief), mat);
    mesh.frustumCulled = false;
    return { relief, mesh, mat };
  }

  // ------------------------------------------------------------------ camera
  const view = { ...HOME };
  let globe = null, patch = null, flight = null, dirty = true;
  const patches = {};
  const draw = () => { dirty = true; };
  const height = (lat, lon) => (patch && patch.relief.contains(lat, lon, .1) ? patch : globe).relief.at(lat, lon);
  const radius = (lat, lon) => { const s = Math.sin(lat * RAD); return MAPS.r_eq_km + MAPS.flat_km * s * s + shared.uEx.value * height(lat, lon); };
  const point = (lat, lon, lift = 0) => new THREE.Vector3(...sphere(lat, lon)).multiplyScalar(radius(lat, lon) + lift);
  const latlon = (p) => [Math.asin(clamp(p.y / p.length(), -1, 1)) / RAD, (Math.atan2(-p.z, p.x) / RAD + 360) % 360];

  function axes() {
    const up = new THREE.Vector3(...sphere(view.lat, view.lon));
    const east = new THREE.Vector3(-Math.sin(view.lon * RAD), 0, -Math.cos(view.lon * RAD)), north = new THREE.Vector3().crossVectors(up, east);
    const h = view.head * RAD;
    return { up, fwd: north.multiplyScalar(Math.cos(h)).addScaledVector(east, Math.sin(h)) };
  }
  function placeCamera() {
    const { up, fwd } = axes(), t = view.tilt * RAD, target = point(view.lat, view.lon);
    camera.position.copy(target).addScaledVector(up, view.dist * Math.cos(t)).addScaledVector(fwd, -view.dist * Math.sin(t));
    const [la, lo] = latlon(camera.position), floor = radius(la, lo) + .02 * view.dist + .3;
    if (camera.position.length() < floor) camera.position.setLength(floor);
    camera.up.copy(fwd).multiplyScalar(Math.cos(t)).addScaledVector(up, Math.sin(t));
    camera.lookAt(target);
    camera.near = Math.max(.3, view.dist * .02); camera.far = view.dist + 1400;
    camera.updateProjectionMatrix(); camera.updateMatrixWorld();
  }
  const kmPerPx = () => 2 * view.dist * Math.tan(FOV / 2 * RAD) / canvas.clientHeight;

  function move(dx, dy) { // screen pixels
    const k = kmPerPx(), h = view.head * RAD, right = -dx * k, ahead = dy * k / Math.max(Math.cos(view.tilt * RAD), .35);
    view.lat = clamp(view.lat + (ahead * Math.cos(h) - right * Math.sin(h)) / R0 / RAD, -89, 89);
    view.lon = (view.lon + (ahead * Math.sin(h) + right * Math.cos(h)) / (R0 * Math.max(Math.cos(view.lat * RAD), .12)) / RAD + 360) % 360;
    changed();
  }
  function zoom(f) { view.dist = clamp(view.dist * f, 6, 2600); if (view.dist > 700) view.tilt = Math.min(view.tilt, tiltCap()); changed(); }
  const tiltCap = () => 78 - 58 * clamp((view.dist - 500) / 1000, 0, 1);
  function turn(dh, dt) { view.head = wrap(view.head + dh); view.tilt = clamp(view.tilt + dt, 0, tiltCap()); changed(); }
  function changed() { flight = null; draw(); }

  function flyTo(to, ms = 1600) {
    const from = { ...view }, end = { ...view, ...to };
    const quick = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const a = new THREE.Vector3(...sphere(from.lat, from.lon)), b = new THREE.Vector3(...sphere(end.lat, end.lon));
    const angle = a.angleTo(b), rise = clamp(angle / 1.2, 0, 1) * Math.max(0, Math.log(1500 / Math.max(from.dist, end.dist)));
    flight = { start: performance.now(), ms: quick ? 1 : ms, step(t) {
      const e = t < .5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2;
      const s = Math.sin(angle), p = s < 1e-4 ? b.clone() : a.clone().multiplyScalar(Math.sin((1 - e) * angle) / s).addScaledVector(b, Math.sin(e * angle) / s);
      [view.lat, view.lon] = e >= 1 ? [end.lat, (end.lon + 360) % 360] : latlon(p);
      view.dist = Math.exp(Math.log(from.dist) * (1 - e) + Math.log(end.dist) * e + rise * Math.sin(Math.PI * e));
      view.head = wrap(from.head + wrap(end.head - from.head) * e);
      view.tilt = from.tilt * (1 - e) + end.tilt * e;
    } };
    draw();
  }

  // ------------------------------------------------------------------ close-ups
  const loading = {};
  function loadPatch(key) {
    return loading[key] ??= new Promise((ok, fail) => {
      document.head.append(el("script", { src: `assets/area_${key}.js`, onload: ok, onerror: () => fail(new Error(`assets/area_${key}.js is missing`)) }));
    }).then(async () => {
      const a = MAPS.areas[key], name = `CERES_AREA_${key}`, pack = window[name], side = PHONE ? 512 : 1024;
      const t = await terrain(pack, a.photo_box, a.height_box, Math.min(side, pack.height.cols), Math.min(side, pack.height.rows));
      delete window[name];
      t.mesh.visible = false;
      scene.add(t.mesh);
      patches[key] = t;
      draw();
    }).catch((e) => { console.error(e); note(`The close-up of ${MAPS.areas[key].title} could not be loaded.`); });
  }
  const boxAt = (lat, lon) => Object.keys(MAPS.areas).find((k) => {
    const [s, n, w, e] = MAPS.areas[k].photo_box;
    return lat > s && lat < n && ((lon - w) % 360 + 360) % 360 < e - w;
  });
  /** Show the close-up under the view, if any; swap it in once it is loaded. */
  function choosePatch() {
    const key = view.dist < 900 ? boxAt(view.lat, view.lon) : null;
    if (key && !loading[key]) loadPatch(key);
    const next = (key && patches[key]) || null;
    if (next === patch) return;
    if (patch) patch.mesh.visible = false;
    patch = next;
    if (patch) patch.mesh.visible = true;
    const b = patch ? patch.relief.box : [1, 0, 1, 0], pad = patch ? .06 : 0;
    globe.mat.uniforms.uHole.value.set(b[2] + pad, b[3] - pad, b[0] + pad, b[1] - pad);
    const r = patch ? MAPS.areas[key].h_range_km : MAPS.h_range_km;
    look.uRange.value.set(...r);
    layers.forEach((l) => l.settle());
    drawRamp();
  }
  function goArea(key) {
    const [s, n, w, e] = MAPS.areas[key].photo_box;
    const spot = { ahuna: { lat: -10.6, lon: 316, dist: 95, tilt: 50, head: 0 }, haulani: { lat: 5.6, lon: 10.8, dist: 130, tilt: 48, head: 0 },
      ikapati: { lat: 33.6, lon: 45.6, dist: 165, tilt: 48, head: 0 }, occator: { lat: 19.6, lon: 239.4, dist: 270, tilt: 46, head: 0 } }[key];
    loadPatch(key);
    flyTo(spot ?? { lat: (s + n) / 2, lon: (w + e) / 2, dist: 200, tilt: 40, head: 0 });
  }

  // ------------------------------------------------------------------ layers
  const STYLE = { // colour and shape (0 dot, 1 ring, 2 diamond, 3 triangle, 4 square, 5 cross)
    names: ["#ffffff", 0], controls: ["#d9bd6a", 1], claims: ["#ffffff", 4], photos: ["#8fd0ee", 0],
    lights: ["#f0ab00", 2], heat: ["#e8502a", 3], change: ["#35a7e6", 0], glint: ["#f7f3b0", 5], colour: ["#e06a9f", 4], tiles: ["#4cba6b", 4], cand: ["#ff8b3d", 2],
  };
  const styleOf = (id) => STYLE[id.split("_")[0]] ?? ["#ffffff", 0];
  const POINT_VERT = `${PLACE}
    attribute float prom; uniform float uSize, uDpr, uLift; varying float vProm; varying float vFace;
    void main() { vProm = prom; vec3 wp = place(position, uLift);
      vFace = dot(normalize(wp), normalize(cameraPosition - wp));
      gl_Position = projectionMatrix * viewMatrix * vec4(wp, 1.0);
      gl_PointSize = uSize * uDpr * mix(.62, 1.0, prom); }`;
  const POINT_FRAG = `
    uniform vec3 uColor; uniform int uKind; varying float vProm; varying float vFace;
    void main() {
      vec2 p = gl_PointCoord * 2. - 1.; float d;
      if (uKind == 1) d = abs(length(p) - .68) + .62; else if (uKind == 2) d = abs(p.x) + abs(p.y);
      else if (uKind == 3) d = max(abs(p.x) * 1.15 - p.y * .58 + .28, p.y + .22) + .12; else if (uKind == 4) d = max(abs(p.x), abs(p.y)) + .18;
      else if (uKind == 5) d = min(abs(p.x - p.y), abs(p.x + p.y)) * 1.2 + max(length(p) - .1, 0.) * .72; else d = length(p) + .06;
      float a = 1. - smoothstep(.86, 1., d);
      if (a < .02 || vFace <= .02) discard;
      vec3 col = mix(vec3(.04), uColor, smoothstep(.42, .72, d));
      if (uKind == 0 && length(p) < .34) col = mix(col, vec3(1.), .55);
      gl_FragColor = vec4(col, a * mix(.62, 1., vProm));
    }`;

  class Layer {
    constructor(d) {
      Object.assign(this, d);
      this.on = d.id === "names";
      const [color, kind] = styleOf(d.id), n = d.points.length;
      this.color = color; this.kind = kind;
      this.pos = new Float32Array(n * 3);
      const main = new Float32Array(n);
      d.points.forEach((p, i) => { this.pos[i * 3] = p[0] * RAD; this.pos[i * 3 + 1] = p[1] * RAD; main[i] = p[2]; });
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(this.pos, 3));
      geo.setAttribute("prom", new THREE.BufferAttribute(main, 1));
      this.dots = new THREE.Points(geo, new THREE.ShaderMaterial({ vertexShader: POINT_VERT, fragmentShader: POINT_FRAG, transparent: true, depthWrite: false,
        uniforms: { ...shared, uColor: { value: new THREE.Color(color) }, uKind: { value: kind }, uSize: { value: d.id === "names" ? 6 : d.id === "photos" ? 10 : 18 } } }));
      this.dots.frustumCulled = false; this.dots.renderOrder = 2;
      this.objects = [this.dots];
      if (d.id === "controls") this.rings();
      this.objects.forEach((o) => { o.visible = this.on; scene.add(o); });
    }
    rings() { // true-size circles draped on the ground
      const N = 40, pts = [];
      for (const p of this.points) {
        const a = p[5] / 2 / R0 / RAD, ring = [];
        for (let i = 0; i < N; i++) { const t = i / N * 2 * Math.PI; ring.push([p[0] + a * Math.sin(t) / Math.cos(p[1] * RAD), p[1] + a * Math.cos(t)]); }
        for (let i = 0; i < N; i++) pts.push(...ring[i], 0, ...ring[(i + 1) % N], 0);
      }
      this.ringPos = new Float32Array(pts).map((v, i) => (i % 3 === 2 ? 0 : v * RAD));
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(this.ringPos, 3));
      this.ring = new THREE.LineSegments(geo, new THREE.ShaderMaterial({ uniforms: { ...shared, uColor: { value: new THREE.Color(this.color) } },
        vertexShader: `${PLACE} uniform float uLift; void main() { gl_Position = projectionMatrix * viewMatrix * vec4(place(position, uLift), 1.0); }`,
        fragmentShader: "uniform vec3 uColor; void main() { gl_FragColor = vec4(uColor, 1.); }" }));
      this.ring.frustumCulled = false; this.ring.renderOrder = 1;
      this.objects.push(this.ring);
    }
    /** Put every point on the ground that is showing (the globe's relief or a close-up's). */
    settle() {
      if (!this.on) return;
      for (const [pos, obj] of [[this.pos, this.dots], [this.ringPos, this.ring]]) {
        if (!pos) continue;
        for (let i = 0; i < pos.length; i += 3) pos[i + 2] = height(pos[i + 1] / RAD, pos[i] / RAD);
        obj.geometry.attributes.position.needsUpdate = true;
      }
    }
    show(on) { this.on = on; this.objects.forEach((o) => { o.visible = on; }); this.settle(); draw(); }
  }
  let layers = [];

  // ------------------------------------------------------------------ labels
  const pool = [];
  const areaLabels = DATA.areas.map((a) => ({ text: a.sealed ? `${a.name}: results sealed` : a.name, cls: a.sealed ? "area sealed" : "area", sealed: a.sealed, far: 4, near: 0,
    lat: a.box ? a.box[1] : a.circle[0] - a.circle[2] / R0 / RAD, lon: a.box ? (a.box[2] + a.box[3]) / 2 : a.circle[1],
    click: () => areaCard(a), rank: a.sealed ? 1e6 : 9e5 }));
  let nameLabels = [];
  const MAIN_NAMES = ["Ahuna Mons", "Occator", "Haulani", "Ikapati"];
  function label(i) {
    if (!pool[i]) { pool[i] = el("button", { type: "button", tabIndex: -1 }); pool[i].addEventListener("click", () => pool[i].item.click()); labels.append(pool[i]); }
    return pool[i];
  }
  const v3 = new THREE.Vector3();
  function project(lat, lon) { // CSS pixels, or null when behind the horizon or off screen
    v3.copy(point(lat, lon, shared.uLift.value));
    const facing = camera.position.clone().sub(v3).dot(v3);
    if (facing <= 0) return null;
    const front = v3.clone().applyMatrix4(camera.matrixWorldInverse).z < 0;
    v3.project(camera);
    const w = canvas.clientWidth, h = canvas.clientHeight, x = (v3.x + 1) / 2 * w, y = (1 - v3.y) / 2 * h;
    return front && x > -5 && x < w + 5 && y > -5 && y < h + 5 ? [x, y] : null;
  }
  function drawLabels() {
    const taken = [], k = kmPerPx(), show = [];
    if (look.uAreas.value) show.push(...areaLabels.filter((a) => a.sealed || view.dist < 1100));
    if (layers.find((l) => l.id === "names")?.on) show.push(...nameLabels.filter((n) => n.km / k > 16 || n.rank > 1e5));
    show.sort((a, b) => b.rank - a.rank);
    let used = 0;
    for (const it of show) {
      if (used > (PHONE ? 16 : 34)) break;
      const p = project(it.lat, it.lon);
      if (!p) continue;
      const w = it.text.length * 7 + 14 + (it.sealed ? 28 : 0), x = clamp(p[0] - w / 2, 2, Math.max(2, canvas.clientWidth - w - 2)), y = p[1] + (it.cls ? -22 : 5);
      if (y < 56 || taken.some((t) => x < t[2] && x + w > t[0] && y < t[3] && y + 20 > t[1])) continue;
      taken.push([x, y, x + w, y + 20]);
      const b = label(used++);
      b.item = it;
      if (b.textContent !== it.text) b.textContent = it.text;
      b.className = it.cls ?? "";
      b.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
      b.hidden = false;
    }
    for (let i = used; i < pool.length; i++) pool[i].hidden = true;
  }
  function drawScale() {
    const k = kmPerPx(), steps = [1, 2, 5, 10, 20, 50, 100, 200, 500], km = steps.findLast((s) => s / k <= 130) ?? 1;
    $("#scale i").style.width = `${km / k}px`;
    $("#scale span").textContent = `${km} km`;
  }
  function drawRamp() {
    const r = $("#ramp");
    r.hidden = !look.uMode.value && !look.uCover.value;
    if (r.hidden) return;
    r.replaceChildren(...(look.uCover.value
      ? [`Photos of each spot, 200 m per pixel or sharper`, el("i", { style: "background:linear-gradient(90deg,#0f1f33,#1f8c9e,#ffe680)" }), el("div", {}, el("span", { textContent: "0" }), el("span", { textContent: `${COVER_TOP} or more` }))]
      : ["Height above the average shape", el("i", { style: "background:linear-gradient(90deg,#1a3352,#297380,#9ea880,#d1945c,#f7eddb)" }),
        el("div", {}, ...[look.uRange.value.x, look.uRange.value.y].map((v) => el("span", { textContent: `${v > 0 ? "+" : "−"}${Math.abs(v).toFixed(1)} km` })))]));
  }

  // ------------------------------------------------------------------ cards
  function note(text) { showCard({ title: "Note", text }); }
  function showCard({ title, text, tag, rows = [], source, sealed }) {
    const close = el("button", { type: "button", className: "close", textContent: "×", ariaLabel: "Close" });
    close.addEventListener("click", hideCard);
    const dl = el("dl");
    rows.forEach(([k, v]) => dl.append(el("dt", { textContent: k }), el("dd", { textContent: v })));
    card.className = sealed ? "sealbox" : "";
    card.replaceChildren(close, el("h2", { textContent: title }), ...[
      tag && el("p", { className: "tag", textContent: tag }), text && el("p", { textContent: text }), rows.length ? dl : null,
      source && el("p", { className: "src", textContent: `Source: ${source}` })].filter(Boolean));
    card.hidden = false; card.scrollTop = 0; tip.hidden = true;
  }
  function hideCard() { card.hidden = true; look.uFrame.value.set(0, 0, -1, -1); marker.visible = false; draw(); }

  const marker = new THREE.Points(new THREE.BufferGeometry().setAttribute("position", new THREE.BufferAttribute(new Float32Array(3), 3)).setAttribute("main", new THREE.BufferAttribute(new Float32Array([1]), 1)),
    new THREE.ShaderMaterial({ vertexShader: POINT_VERT, fragmentShader: POINT_FRAG, transparent: true, depthTest: false, depthWrite: false,
      uniforms: { ...shared, uColor: { value: new THREE.Color("#ffffff") }, uKind: { value: 1 }, uSize: { value: 34 } } }));
  marker.frustumCulled = false; marker.renderOrder = 3; marker.visible = false;
  scene.add(marker);
  function mark(lat, lon) {
    marker.geometry.attributes.position.array.set([lon * RAD, lat * RAD, height(lat, lon)]);
    marker.geometry.attributes.position.needsUpdate = true; marker.visible = true; draw();
  }
  const coords = (lat, lon) => `${Math.abs(lat).toFixed(2)}° ${lat < 0 ? "south" : "north"}, ${lon.toFixed(2)}° east`;

  function itemCard(layer, i) {
    const p = layer.points[i], box = layer.id === "photos" ? p[5] : null;
    mark(p[1], p[0]);
    look.uFrame.value.set(0, 0, -1, -1);
    if (box) { const w = box[1] - box[0] === 360 ? 360 : ((box[1] - box[0]) % 360 + 360) % 360; look.uFrame.value.set(box[0] + w / 2, (box[2] + box[3]) / 2, w / 2, (box[3] - box[2]) / 2); }
    showCard({ title: p[3], tag: layer.group === "practice" ? DATA.practice_label : null, text: layer.group === "practice" ? layer.note : null,
      rows: [...p[4], ["Where", coords(p[1], p[0])]], source: layer.source });
  }
  function areaCard(a) { showCard({ title: a.sealed ? `${a.name}: results sealed` : a.name, text: a.text, sealed: a.sealed, source: a.source }); }
  function sealedAt(lat, lon) {
    return DATA.areas.find((a) => a.sealed && a.box && lat >= a.box[0] && lat <= a.box[1] && lon >= a.box[2] && lon <= a.box[3])
      ?? DATA.areas.find((a) => a.sealed && a.circle && new THREE.Vector3(...sphere(lat, lon)).angleTo(new THREE.Vector3(...sphere(a.circle[0], a.circle[1]))) * R0 <= a.circle[2]);
  }
  function groundCard(lat, lon) {
    mark(lat, lon); look.uFrame.value.set(0, 0, -1, -1);
    const cell = clamp(Math.floor(90 - lat), 0, 179) * 360 + Math.floor(lon) % 360, near = nameLabels.map((n) => [n.text, new THREE.Vector3(...sphere(lat, lon)).angleTo(n.dir) * R0]).sort((a, b) => a[1] - b[1])[0];
    const h = height(lat, lon), seal = sealedAt(lat, lon), best = COVER.best[cell] / 10;
    showCard({ title: "This spot on the ground", rows: [["Where", coords(lat, lon)],
      ["Height", `${Math.abs(h).toFixed(1)} km ${h < 0 ? "below" : "above"} the average shape`],
      ["Nearest named place", `${near[0]}, ${near[1].toFixed(0)} km from its centre`],
      ["Photos nearby", COVER.count[cell] ? `${COVER.count[cell].toLocaleString("en")}, the sharpest ${best < 10 ? best.toFixed(1) : best.toFixed(0)} m per pixel` : "none at 200 m per pixel or sharper"],
      ...(seal ? [["Search results", "Sealed until the rules are frozen"]] : [])], source: "data/maps, data/index/*.TAB", sealed: !!seal });
  }

  // ------------------------------------------------------------------ picking
  const ndc = new THREE.Vector2(), caster = new THREE.Raycaster();
  /** Distance along a ray to the ground, or null. */
  function hitGround(o, d, limit = 6000) {
    const top = MAPS.r_eq_km + shared.uEx.value * MAPS.h_range_km[1] + 1, b = o.dot(d), q = b * b - o.lengthSq() + top * top;
    if (q < 0) return null;
    let t = Math.max(0, -b - Math.sqrt(q)), end = Math.min(limit, -b + Math.sqrt(q)), last = t;
    const p = new THREE.Vector3(), gap = (s) => { p.copy(o).addScaledVector(d, s); const [la, lo] = latlon(p); return p.length() - radius(la, lo); };
    for (let i = 0; i < 4000 && t < end; i++) {
      const g = gap(t);
      if (g < 0) { let a = last, z = t; for (let k = 0; k < 24; k++) { const m = (a + z) / 2; if (gap(m) < 0) z = m; else a = m; } return z; }
      last = t; t += Math.max(g * .35, .0015 * Math.max(t, 20));
    }
    return null;
  }
  function pick(x, y, reach) {
    let best = null;
    for (const l of layers) {
      if (!l.on || l.id === "names") continue;
      l.points.forEach((p, i) => {
        const s = project(p[1], p[0]);
        if (!s) return;
        const d = Math.hypot(s[0] - x, s[1] - y) + (p[2] ? 0 : 3);
        if (d < reach && (!best || d < best.d)) best = { d, layer: l, i };
      });
    }
    if (best) {
      const p = best.layer.points[best.i], to = point(p[1], p[0], shared.uLift.value + .05).sub(camera.position), far = to.length();
      if (hitGround(camera.position, to.normalize(), far * .985) != null) return null;
    }
    return best;
  }
  function groundAt(x, y) {
    ndc.set(x / canvas.clientWidth * 2 - 1, 1 - y / canvas.clientHeight * 2);
    caster.setFromCamera(ndc, camera);
    const t = hitGround(caster.ray.origin, caster.ray.direction);
    return t == null ? null : latlon(caster.ray.origin.clone().addScaledVector(caster.ray.direction, t));
  }
  function click(x, y, touch) {
    const hit = pick(x, y, touch ? 20 : 11);
    if (hit) return itemCard(hit.layer, hit.i);
    const g = groundAt(x, y);
    if (!g) return hideCard();
    const key = boxAt(...g);
    if (key && view.dist > 480) return goArea(key);
    groundCard(...g);
  }

  // ------------------------------------------------------------------ input
  const held = new Map();
  let moved = 0, pinch = null, hoverAt = null;
  canvas.addEventListener("contextmenu", (e) => e.preventDefault());
  canvas.addEventListener("pointerdown", (e) => { canvas.setPointerCapture(e.pointerId); held.set(e.pointerId, [e.offsetX, e.offsetY]); if (held.size === 1) moved = 0; pinch = null; tip.hidden = true; });
  canvas.addEventListener("pointermove", (e) => {
    const was = held.get(e.pointerId);
    if (!was) { if (e.pointerType === "mouse") { hoverAt = [e.offsetX, e.offsetY]; draw(); } return; }
    const dx = e.offsetX - was[0], dy = e.offsetY - was[1];
    held.set(e.pointerId, [e.offsetX, e.offsetY]);
    moved += Math.abs(dx) + Math.abs(dy);
    if (held.size === 2) {
      const [a, b] = [...held.values()], now = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), r: Math.atan2(b[1] - a[1], b[0] - a[0]), y: (a[1] + b[1]) / 2 };
      if (pinch) { zoom(pinch.d / Math.max(now.d, 1)); turn(-wrap((now.r - pinch.r) / RAD), -(now.y - pinch.y) * .25); }
      pinch = now;
    } else if (moved > 4) {
      canvas.classList.add("drag");
      if (e.buttons & 2 || e.shiftKey || e.ctrlKey) turn(-dx * .3, -dy * .3); else move(dx, dy);
    }
  });
  const release = (e) => {
    if (!held.delete(e.pointerId)) return;
    canvas.classList.remove("drag"); pinch = null;
    if (e.type === "pointerup" && moved <= 4 && e.button === 0 && !held.size) click(e.offsetX, e.offsetY, e.pointerType !== "mouse");
  };
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);
  canvas.addEventListener("pointerleave", () => { hoverAt = null; tip.hidden = true; });
  canvas.addEventListener("wheel", (e) => { e.preventDefault(); zoom(Math.exp(clamp(e.deltaY * (e.deltaMode ? 30 : 1), -200, 200) * .0016)); }, { passive: false });
  canvas.addEventListener("keydown", (e) => {
    const s = 60, act = { ArrowLeft: () => (e.shiftKey ? turn(-8, 0) : move(s, 0)), ArrowRight: () => (e.shiftKey ? turn(8, 0) : move(-s, 0)),
      ArrowUp: () => (e.shiftKey ? turn(0, 6) : move(0, s)), ArrowDown: () => (e.shiftKey ? turn(0, -6) : move(0, -s)), "+": () => zoom(.8), "=": () => zoom(.8), "-": () => zoom(1.25), Escape: hideCard }[e.key];
    if (act) { e.preventDefault(); act(); }
  });
  $("#tools").addEventListener("click", (e) => {
    const v = e.target.dataset.view;
    if (v === "in") flyTo({ dist: Math.max(6, view.dist * .6) }, 350);
    if (v === "out") flyTo({ dist: Math.min(2600, view.dist / .6) }, 350);
    if (v === "north") flyTo({ head: 0 }, 500);
    if (v === "tilt") flyTo(view.tilt > 15 ? { tilt: 0 } : { tilt: 55, dist: Math.min(view.dist, 420) }, 700);
  });
  $("#surface").addEventListener("change", (e) => { look.uMode.value = +e.target.value; if (look.uMode.value) cover(false); drawRamp(); draw(); });
  const slider = $("#ex");
  function stretch(v) { shared.uEx.value = v; slider.value = v; $("#factor").textContent = `${v.toFixed(1)}×`; draw(); }
  slider.addEventListener("input", () => stretch(+slider.value));

  // ------------------------------------------------------------------ photo count overlay
  const u16 = (b64) => new Uint16Array(Uint8Array.from(atob(b64), (c) => c.charCodeAt(0)).buffer);
  const COVER = { count: u16(DATA.coverage.count), best: u16(DATA.coverage.best_m) }, COVER_TOP = 400;
  {
    const t = new THREE.DataTexture(Uint8Array.from(COVER.count, (c) => Math.min(255, c / COVER_TOP * 255)), 360, 180, THREE.RedFormat);
    t.magFilter = t.minFilter = THREE.LinearFilter; t.wrapS = THREE.RepeatWrapping; t.unpackAlignment = 1; t.needsUpdate = true;
    look.uCount.value = t;
  }
  function cover(on) { look.uCover.value = on ? 1 : 0; const box = $("#layer-coverage"); if (box) box.checked = on; drawRamp(); draw(); }

  // ------------------------------------------------------------------ frame loop
  let size = "";
  const stats = { frames: 0, force: false };
  function resize() {
    const w = canvas.clientWidth, h = canvas.clientHeight, dpr = Math.min(devicePixelRatio, PHONE ? 1.75 : 2), key = `${w}x${h}@${dpr}`;
    if (key === size || !w || !h) return;
    size = key; renderer.setPixelRatio(dpr); renderer.setSize(w, h, false); camera.aspect = w / h; shared.uDpr.value = dpr; look.uHatch.value = 20 * dpr; draw();
  }
  function frame(now) {
    requestAnimationFrame(frame);
    resize();
    if (flight) { const t = clamp((now - flight.start) / flight.ms, 0, 1); flight.step(t); if (t >= 1) flight = null; dirty = true; }
    if (!dirty && !stats.force) return;
    dirty = false; stats.frames++;
    choosePatch();
    placeCamera();
    shared.uLift.value = view.dist * .003 + shared.uEx.value * .15;
    look.uFar.value = clamp((view.dist - 260) / 420, 0, 1);
    renderer.render(scene, camera);
    drawLabels(); drawScale();
    if (hoverAt && !held.size) {
      const hit = pick(...hoverAt, 11);
      canvas.classList.toggle("hit", !!hit);
      tip.hidden = !hit;
      if (hit) { tip.textContent = hit.layer.points[hit.i][3]; tip.style.transform = `translate(${Math.min(hoverAt[0] + 14, canvas.clientWidth - 220)}px, ${hoverAt[1] + 16}px)`; }
    }
    $("#tools [data-view=tilt]").setAttribute("aria-pressed", view.tilt > 15);
    const vk = [view.lat, view.lon, view.dist, view.tilt, view.head].map((v) => v.toFixed(2)).join("/");
    if (vk !== frame._vk) { frame._vk = vk; for (const f of viewListeners) f(); }
    const at = view.dist < 480 ? boxAt(view.lat, view.lon) : "globe";
    document.querySelectorAll("#places button").forEach((b) => { b.setAttribute("aria-current", b.dataset.key === at); });
  }


  const viewListeners = [];
  function onFrame(fn) { viewListeners.push(fn); }
  function visiblePoint(lat, lon) { // on screen and not hidden by the ground in front of it
    if (!project(lat, lon)) return false;
    const to = point(lat, lon, shared.uLift.value).sub(camera.position), d = to.length();
    return hitGround(camera.position, to.normalize(), d * .985) == null;
  }
  function flyToLayer(id) {
    const l = layers.find((x) => x.id === id); if (!l || !l.points.length) return;
    const main = l.points.filter((p) => p[2]), use = main.length ? main : l.points, lon0 = use[0][0];
    const xs = use.map((p) => [p[1], lon0 + wrap(p[0] - lon0)]);
    const lat = xs.reduce((a, p) => a + p[0], 0) / xs.length, lon = (xs.reduce((a, p) => a + p[1], 0) / xs.length + 360) % 360;
    const c = new THREE.Vector3(...sphere(lat, lon));
    const spread = Math.max(...use.map((p) => new THREE.Vector3(...sphere(p[1], p[0])).angleTo(c))) * R0;
    flyTo({ lat, lon, dist: clamp(spread * 2.4, 130, 1700), tilt: spread < 180 ? 38 : 0, head: 0 });
  }
  const tileLines = new THREE.LineSegments(new THREE.BufferGeometry(), new THREE.ShaderMaterial({ uniforms: { ...shared, uColor: { value: new THREE.Color("#ffb020") } },
    vertexShader: `${PLACE} uniform float uLift; void main() { gl_Position = projectionMatrix * viewMatrix * vec4(place(position, uLift), 1.0); }`,
    fragmentShader: "uniform vec3 uColor; void main() { gl_FragColor = vec4(uColor, 1.); }" }));
  tileLines.frustumCulled = false; tileLines.renderOrder = 2; tileLines.visible = false;
  scene.add(tileLines);
  function setTileOutlines(list) { // list: {lat, lon, hLat, hLon}; at most 200
    const sel = list.slice(0, 200), pos = [];
    for (const t of sel) {
      const ring = [], N = 6;
      const c = [[t.lat - t.hLat, t.lon - t.hLon], [t.lat - t.hLat, t.lon + t.hLon], [t.lat + t.hLat, t.lon + t.hLon], [t.lat + t.hLat, t.lon - t.hLon]];
      for (let i = 0; i < 4; i++) for (let k = 0; k < N; k++) { const f = k / N, a = c[i], b = c[(i + 1) % 4]; ring.push([a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f]); }
      for (let i = 0; i < ring.length; i++) {
        const a = ring[i], b = ring[(i + 1) % ring.length];
        pos.push(a[1] * RAD, a[0] * RAD, height(a[0], a[1]), b[1] * RAD, b[0] * RAD, height(b[0], b[1]));
      }
    }
    tileLines.geometry.setAttribute("position", new THREE.BufferAttribute(new Float32Array(pos), 3));
    tileLines.visible = sel.length > 0;
    draw();
    return sel.length;
  }

  // ------------------------------------------------------------------ start
  const places = $("#places");
  [["globe", "Whole Ceres"], ...Object.entries(MAPS.areas).map(([k, a]) => [k, a.title])].forEach(([key, title]) => {
    const b = el("button", { type: "button", textContent: title });
    b.dataset.key = key;
    b.addEventListener("click", () => { hideCard(); if (key === "globe") flyTo({ dist: HOME.dist * fit(), tilt: 0, head: 0 }); else goArea(key); });
    places.append(b);
  });
  const fit = () => Math.max(1, .92 * canvas.clientHeight / canvas.clientWidth);

  const api = { DATA, el, showCard, hideCard, flyTo, goArea, cover, stretch, areaCard, view, stats, patches, project, groundAt, height, radius, camera, renderer, scene, itemCard, visiblePoint, flyToLayer, setTileOutlines, onFrame,
    get layers() { return layers; }, get patch() { return patch; }, get flying() { return !!flight; },
    showAreas(on) { look.uAreas.value = on ? 1 : 0; draw(); },
    findPlace(name) { const n = nameLabels.find((p) => p.text.toLowerCase() === name.trim().toLowerCase()); if (n) { n.click(); flyTo({ lat: n.lat, lon: n.lon, dist: clamp(n.km * 4, 60, 900), tilt: 0, head: 0 }); } return !!n; },
  };
  api.ready = (async () => {
    await new Promise((ok, fail) => document.head.append(el("script", { src: "assets/globe.js", onload: ok, onerror: () => fail(new Error("assets/globe.js is missing")) })));
    const n = PHONE ? 720 : 1440;
    globe = await terrain(window.CERES_GLOBE, [-90, 90, 0, 360], [-90, 90, 0, 360], n, n / 2);
    delete window.CERES_GLOBE;
    scene.add(globe.mesh);
    layers = DATA.layers.map((d) => new Layer(d));
    const names = layers.find((l) => l.id === "names");
    nameLabels = names.points.map((p, i) => ({ text: p[3], lat: p[1], lon: p[0], km: p[5], dir: new THREE.Vector3(...sphere(p[1], p[0])),
      rank: MAIN_NAMES.includes(p[3]) ? 2e5 : p[5], click: () => itemCard(names, i) }));
    layers.forEach((l) => l.settle());
    view.dist = HOME.dist * fit();
    stretch(2);
    requestAnimationFrame(frame);
    loadText.hidden = true;
  })().catch((e) => { console.error(e); loadText.textContent = `The map could not be drawn. ${e.message}. See viewer/README.md.`; });
  return api;
})();
