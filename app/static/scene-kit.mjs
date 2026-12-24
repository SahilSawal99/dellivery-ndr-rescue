// What the front page's 3D scene is made of: surfaces, moulded shapes, leaves, a sky to reflect, and the soft shadow
// where things touch. All of it is computed here, so there are no pictures or models to download.
const { min, max, abs, sin, cos, sqrt, floor, hypot, PI } = Math;
const clamp = (x, a = 0, b = 1) => min(b, max(a, x));
const mix = (a, b, t) => a + (b - a) * t;
const soft = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };

// The same "random" numbers on every visit, so the scene always looks the same.
function dice(seed) {
  let a = seed * 2654435769 >>> 0;
  return () => { a = a + 0x6d2b79f5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
}

// Cloudy noise that repeats without a seam: from 0 to 1, about 0.5 on average.
function clouds(size, cells, octaves, seed) {
  const out = new Float32Array(size * size);
  let weight = 0.5, total = 0;
  for (let o = 0; o < octaves; o += 1, weight /= 1.8) {
    const n = cells << o, roll = dice(seed + o), grid = Float32Array.from({ length: n * n }, roll);
    total += weight;
    for (let y = 0; y < size; y += 1) {
      const gy = y * n / size, y0 = floor(gy), ty = gy - y0, sy = ty * ty * (3 - 2 * ty), a = (y0 % n) * n, b = ((y0 + 1) % n) * n;
      for (let x = 0; x < size; x += 1) {
        const gx = x * n / size, x0 = floor(gx), tx = gx - x0, sx = tx * tx * (3 - 2 * tx), c = x0 % n, d = (x0 + 1) % n;
        out[y * size + x] += weight * mix(mix(grid[a + c], grid[a + d], sx), mix(grid[b + c], grid[b + d], sx), sy);
      }
    }
  }
  for (let n = 0; n < out.length; n += 1) out[n] /= total;
  return out;
}

export function kit(T, { fine = true } = {}) {
  const SIZE = fine ? 512 : 256;
  const big = clouds(SIZE, 3, 5, 11), small = clouds(SIZE, 24, 4, 23), grain = Float32Array.from({ length: SIZE * SIZE }, dice(5));

  // -- surfaces: how bright each point is (it multiplies the paint), and how high it stands --------------------
  // Each gives [red, green, blue, height], all from 0 to 1. u and v run from 0 to 1 over one repeat.
  const tile = (n, count, gap) => { const t = n * count % 1; return min(t, 1 - t) < gap ? 0 : 1; };
  const SURFACES = {
    plaster: (u, v, a, b, g) => { const s = 0.8 + a * 0.2 + (b - 0.5) * 0.09; return [s, s, s * 1.01, b * 0.65 + a * 0.25 + g * 0.1]; },
    asphalt: (u, v, a, b, g) => { const stone = g > 0.86 ? 0.3 : 0, s = 0.6 + a * 0.3 + (b - 0.5) * 0.16 + stone; return [s, s, s, g * 0.6 + b * 0.4]; },
    paver: (u, v, a, b, g) => {
      const row = floor(v * 6), x = u * 3 + (row % 2) * 0.5, joint = tile(v, 6, 0.028) && tile(x, 1, 0.014), tint = sin(floor(x % 3) * 91.7 + row * 47.3) * 0.055;
      const s = joint ? 0.85 + tint + (a - 0.5) * 0.24 + (g - 0.5) * 0.06 : 0.44 + a * 0.12;
      return [s, s * 0.99, s * 0.975, joint ? 0.72 + b * 0.24 + g * 0.04 : 0.1];
    },
    wood: (u, v, a, b, g) => {
      const wave = sin((u * 14 + a * 0.9 + sin(v * PI * 2) * 0.1) * PI * 2) * 0.5 + 0.5, s = 0.78 + wave * 0.13 + (b - 0.5) * 0.16 + (g - 0.5) * 0.05;
      return [s, s * 0.965, s * 0.92, wave * 0.5 + b * 0.4 + g * 0.1];
    },
    card: (u, v, a, b, g) => { const rib = sin(v * PI * 2 * 46) * 0.5 + 0.5, fleck = g > 0.985 ? -0.12 : 0, s = 0.87 + (a - 0.5) * 0.16 + (b - 0.5) * 0.08 + rib * 0.022 + fleck; return [s, s * 0.99, s * 0.97, rib * 0.4 + b * 0.5]; },
    cloth: (u, v, a, b) => { const weave = (sin(u * PI * 2 * 60) * sin(v * PI * 2 * 60)) * 0.5 + 0.5, s = 0.87 + (a - 0.5) * 0.2 + weave * 0.07; return [s, s, s, weave * 0.7 + b * 0.3]; },
    clay: (u, v, a, b, g) => { const s = 0.78 + a * 0.26 + (b - 0.5) * 0.14; return [s, s * 0.985, s * 0.97, b * 0.7 + g * 0.3]; },
    earth: (u, v, a, b, g) => { const stone = soft(0.6, 0.67, b), s = 0.62 + a * 0.36 + stone * 0.13 + (g - 0.5) * 0.16; return [s, s * (0.97 + stone * 0.05), s * (0.93 + stone * 0.13), b * 0.8 + g * 0.2]; },
  };
  const sheet = (size) => { const c = document.createElement("canvas"); c.width = c.height = size; return c; };
  const made = new Map();
  function surface(name) {
    if (made.has(name)) return made.get(name);
    const look = sheet(SIZE), height = sheet(SIZE), pens = [look, height].map((c) => c.getContext("2d")), [paint, bump] = pens.map((pen) => pen.createImageData(SIZE, SIZE));
    for (let y = 0, n = 0; y < SIZE; y += 1) for (let x = 0; x < SIZE; x += 1, n += 1) {
      const [r, g, b, h] = SURFACES[name](x / SIZE, y / SIZE, clamp((big[n] - 0.5) * 1.7 + 0.5), small[n], grain[n]), at = n * 4;
      paint.data[at] = r * 255; paint.data[at + 1] = g * 255; paint.data[at + 2] = b * 255; paint.data[at + 3] = 255;
      bump.data[at] = bump.data[at + 1] = bump.data[at + 2] = h * 255; bump.data[at + 3] = 255;
    }
    pens[0].putImageData(paint, 0, 0);
    pens[1].putImageData(bump, 0, 0);
    const maps = [look, height].map((c, n) => {
      const texture = new T.CanvasTexture(c);
      texture.wrapS = texture.wrapT = T.RepeatWrapping;
      texture.anisotropy = 8;
      if (!n) texture.colorSpace = T.SRGBColorSpace;
      return texture;
    });
    made.set(name, maps);
    return maps;
  }

  const paints = new Map();
  // One material for each colour, surface and finish. `of`: the surface, `bump`: how rough it is to the touch.
  function paint(color, { of = "", bump = 1, ...more } = {}) {
    const key = JSON.stringify([color, of, bump, more]);
    if (!paints.has(key)) {
      const [map, bumpMap] = of ? surface(of) : [];
      const Kind = more.clearcoat || more.sheen ? T.MeshPhysicalMaterial : T.MeshStandardMaterial;
      paints.set(key, new Kind({ color, roughness: 0.8, ...(of && { map, bumpMap, bumpScale: bump }), ...more }));
    }
    return paints.get(key);
  }

  // Lays a surface over a shape at its real size, so that bricks and grain are as large on a step as on a wall.
  function wrap(shape, size = 1, turn = false, shift = 0) {
    const p = shape.attributes.position, n = shape.attributes.normal, uv = new Float32Array(p.count * 2);
    for (let i = 0; i < p.count; i += 1) {
      const [x, y, z] = [p.getX(i), p.getY(i), p.getZ(i)], [a, b, c] = [abs(n.getX(i)), abs(n.getY(i)), abs(n.getZ(i))];
      const [u, v] = b >= a && b >= c ? [x, z] : a >= c ? [z, y] : [x, y];
      uv[i * 2] = (turn ? v : u) / size + shift;
      uv[i * 2 + 1] = (turn ? u : v) / size + shift * 1.7;
    }
    shape.setAttribute("uv", new T.BufferAttribute(uv, 2));
    return shape;
  }

  // -- moulded shapes: balls, limbs and slabs that melt into one another, as in clay -----------------------------
  const ball = (x, y, z, a, b = a, c = a) => ({
    lo: [x - a, y - b, z - c], hi: [x + a, y + b, z + c],
    far(px, py, pz) {
      const u = (px - x) / a, v = (py - y) / b, w = (pz - z) / c, k = hypot(u, v, w), g = hypot(u / a, v / b, w / c);
      return g ? k * (k - 1) / g : -min(a, b, c);
    },
  });
  const limb = (ax, ay, az, bx, by, bz, r, s = r) => {
    const dx = bx - ax, dy = by - ay, dz = bz - az, long = dx * dx + dy * dy + dz * dz, m = max(r, s);
    return {
      lo: [min(ax, bx) - m, min(ay, by) - m, min(az, bz) - m], hi: [max(ax, bx) + m, max(ay, by) + m, max(az, bz) + m],
      far(x, y, z) { const px = x - ax, py = y - ay, pz = z - az, t = clamp((px * dx + py * dy + pz * dz) / long); return hypot(px - dx * t, py - dy * t, pz - dz * t) - mix(r, s, t); },
    };
  };
  const slab = (x, y, z, w, h, d, round, lean = 0) => {
    const c = cos(lean), s = sin(lean), rw = abs(w * c) + abs(h * s), rh = abs(w * s) + abs(h * c);
    return {
      lo: [x - rw, y - rh, z - d], hi: [x + rw, y + rh, z + d],
      far(px, py, pz) {
        const ux = px - x, uy = py - y, a = abs(ux * c + uy * s) - w + round, b = abs(uy * c - ux * s) - h + round, e = abs(pz - z) - d + round;
        return hypot(max(a, 0), max(b, 0), max(e, 0)) + min(max(a, b, e), 0) - round;
      },
    };
  };
  // Turns such shapes into one smooth skin ("surface nets"). `melt`: how far they flow together, `cut`: what is taken away.
  function mould(shapes, { step = 0.02, melt = 0.04, cut = [] } = {}) {
    if (!fine) step *= 1.35;
    const lo = [0, 1, 2].map((n) => min(...shapes.map((s) => s.lo[n])) - melt / 2 - step * 2), hi = [0, 1, 2].map((n) => max(...shapes.map((s) => s.hi[n])) + melt / 2 + step * 2);
    const [nx, ny, nz] = lo.map((v, n) => Math.ceil((hi[n] - v) / step) + 1);
    const far = (x, y, z) => {
      let d = 1e9;
      for (const shape of shapes) { const e = shape.far(x, y, z), h = max(melt - abs(d - e), 0) / melt; d = min(d, e) - h * h * melt / 4; }
      for (const shape of cut) { const e = -shape.far(x, y, z), h = max(0.02 - abs(d - e), 0) / 0.02; d = max(d, e) + h * h * 0.005; }
      return d;
    };
    const value = new Float32Array(nx * ny * nz), where = new Int32Array(nx * ny * nz).fill(-1), id = (i, j, k) => (k * ny + j) * nx + i;
    for (let k = 0, n = 0; k < nz; k += 1) for (let j = 0; j < ny; j += 1) for (let i = 0; i < nx; i += 1, n += 1) {
      const d = value[n] = far(lo[0] + i * step, lo[1] + j * step, lo[2] + k * step);
      for (let skip = floor(d / step * 0.5) - 1; skip > 0 && i + 1 < nx; skip -= 1) { i += 1; n += 1; value[n] = d; } // empty space: the next points are outside too
    }
    const v = new Float32Array(8), points = [], normals = [], faces = [], corners = [0, 1, 2, 3, 4, 5, 6, 7].map((c) => [c & 1, c >> 1 & 1, c >> 2 & 1]);
    const edges = corners.flatMap((c, n) => [1, 2, 4].filter((bit) => !(n & bit)).map((bit) => [n, n | bit]));
    for (let k = 0; k < nz - 1; k += 1) for (let j = 0; j < ny - 1; j += 1) for (let i = 0; i < nx - 1; i += 1) {
      let below = 0;
      const from = id(i, j, k);
      for (let c = 0; c < 8; c += 1) { v[c] = value[from + (c & 1) + (c >> 1 & 1) * nx + (c >> 2) * nx * ny]; below += v[c] < 0; }
      if (!below || below === 8) continue;
      const sum = [0, 0, 0];
      let count = 0;
      for (const [a, b] of edges) if (v[a] < 0 !== v[b] < 0) {
        const t = v[a] / (v[a] - v[b]);
        for (const n of [0, 1, 2]) sum[n] += mix(corners[a][n], corners[b][n], t);
        count += 1;
      }
      const at = [i, j, k].map((c, n) => lo[n] + (c + sum[n] / count) * step), e = step * 0.6;
      const slope = [far(at[0] + e, at[1], at[2]) - far(at[0] - e, at[1], at[2]), far(at[0], at[1] + e, at[2]) - far(at[0], at[1] - e, at[2]), far(at[0], at[1], at[2] + e) - far(at[0], at[1], at[2] - e)];
      const length = hypot(...slope) || 1;
      where[id(i, j, k)] = points.length / 3;
      points.push(...at);
      normals.push(...slope.map((s) => s / length));
    }
    for (let k = 1; k < nz - 1; k += 1) for (let j = 1; j < ny - 1; j += 1) for (let i = 1; i < nx - 1; i += 1) {
      const from = id(i, j, k), inside = value[from] < 0;
      if (value[from + 1] < 0 === inside && value[from + nx] < 0 === inside && value[from + nx * ny] < 0 === inside) continue;
      for (const [other, a, b] of [[id(i + 1, j, k), [0, 1, 0], [0, 0, 1]], [id(i, j + 1, k), [0, 0, 1], [1, 0, 0]], [id(i, j, k + 1), [1, 0, 0], [0, 1, 0]]]) {
        if (value[other] < 0 === inside) continue;
        const cell = (p, q) => where[id(i - a[0] * p - b[0] * q, j - a[1] * p - b[1] * q, k - a[2] * p - b[2] * q)], q = [cell(0, 0), cell(1, 0), cell(1, 1), cell(0, 1)];
        faces.push(...(inside ? [q[0], q[1], q[2], q[0], q[2], q[3]] : [q[0], q[2], q[1], q[0], q[3], q[2]]));
      }
    }
    const shape = new T.BufferGeometry();
    shape.setAttribute("position", new T.BufferAttribute(new Float32Array(points), 3));
    shape.setAttribute("normal", new T.BufferAttribute(new Float32Array(normals), 3));
    shape.setIndex(faces);
    return wrap(shape, 0.5);
  }

  // -- leaves and petals -------------------------------------------------------------------------------------------
  // `clumps`: [x, y, z, width, height, depth, how many]. Each leaf is folded a little along its middle and looks outwards,
  // so a bush is bright on the side of the sun and dark inside.
  function leaves(clumps, { long = 0.12, wide = 0.05, colors, seed = 1, hang = 0.2 }) {
    const roll = dice(seed), points = [], normals = [], tints = [], shades = colors.map((c) => new T.Color(c)), a = new T.Vector3(), out = new T.Vector3(), along = new T.Vector3(), side = new T.Vector3(), face = new T.Vector3(), tint = new T.Color();
    for (const [x, y, z, w, h, d, count] of clumps) for (let n = 0; n < count * (fine ? 1 : 0.6); n += 1) {
      const up = roll() * 2 - 1, turn = roll() * PI * 2, flat = sqrt(1 - up * up), deep = 1 - roll() ** 2.2 * 0.5;
      out.set(flat * cos(turn), up, flat * sin(turn));
      a.set(x + out.x * w * deep, y + out.y * h * deep, z + out.z * d * deep);
      out.set(out.x / w, out.y / h, out.z / d).normalize();
      along.set(roll() - 0.5, roll() - 0.5 - hang, roll() - 0.5).addScaledVector(out, 0.55).normalize();
      side.crossVectors(along, out).normalize();
      face.crossVectors(side, along).normalize();
      const l = long * (0.65 + roll() * 0.7), s = wide * (0.7 + roll() * 0.6), fold = s * (0.35 + roll() * 0.4), bright = mix(0.5, 1.12, soft(0.5, 1, deep)) * (0.85 + roll() * 0.3);
      tint.copy(shades[floor(roll() * shades.length)]).multiplyScalar(bright);
      const put = (m, q, lift) => {
        points.push(a.x + along.x * m + side.x * q + face.x * lift, a.y + along.y * m + side.y * q + face.y * lift, a.z + along.z * m + side.z * q + face.z * lift);
        const nx = mix(face.x, out.x, 0.72) - side.x * q / s * 0.35, ny = mix(face.y, out.y, 0.72) - side.y * q / s * 0.35 + 0.12, nz = mix(face.z, out.z, 0.72) - side.z * q / s * 0.35, k = hypot(nx, ny, nz);
        normals.push(nx / k, ny / k, nz / k);
        tints.push(tint.r, tint.g, tint.b);
      };
      const base = [0, 0, 0], tip = [l, 0, -fold * 0.8], left = [l * 0.45, -s, fold], right = [l * 0.45, s, fold];
      for (const p of [base, tip, right, base, left, tip]) put(...p);
    }
    const shape = new T.BufferGeometry();
    for (const [name, list] of [["position", points], ["normal", normals], ["color", tints]]) shape.setAttribute(name, new T.BufferAttribute(new Float32Array(list), 3));
    return shape;
  }

  // Everything in a group that never moves becomes one mesh for each material. The picture is the same, with far fewer steps.
  function bake(group) {
    group.updateMatrixWorld(true);
    const back = group.matrixWorld.clone().invert(), found = new Map();
    const look = (mesh) => {
      if (mesh.userData.alone && mesh !== group) return; // it moves by itself
      mesh.children.forEach(look);
      if (!mesh.isMesh) return;
      const key = `${mesh.material.uuid}${mesh.castShadow}${mesh.receiveShadow}`;
      found.set(key, [...(found.get(key) || []), mesh]);
    };
    look(group);
    for (const meshes of found.values()) {
      const parts = meshes.map((mesh) => {
        const part = mesh.geometry.index ? mesh.geometry.toNonIndexed() : mesh.geometry.clone();
        for (const name of Object.keys(part.attributes)) if (!["position", "normal", "uv", "color"].includes(name)) part.deleteAttribute(name);
        part.clearGroups();
        return part.applyMatrix4(mesh.matrixWorld.clone().premultiply(back));
      });
      const one = new T.Mesh(T.mergeGeometries(parts), meshes[0].material);
      one.castShadow = meshes[0].castShadow;
      one.receiveShadow = meshes[0].receiveShadow;
      for (const mesh of meshes) mesh.removeFromParent();
      group.add(one);
    }
    return group;
  }

  // -- the sky that glass, chrome and paint reflect, and that lights the shadows ------------------------------------------
  function sky(renderer, { top, middle, horizon, ground, sun, strength, at }) {
    const c = document.createElement("canvas"), pen = c.getContext("2d"), roll = dice(3);
    c.width = 512; c.height = 256;
    const fade = pen.createLinearGradient(0, 0, 0, 256);
    for (const [n, color] of [[0, top], [0.32, middle], [0.495, horizon], [0.515, ground], [1, ground]]) fade.addColorStop(n, color);
    pen.fillStyle = fade; pen.fillRect(0, 0, 512, 256);
    for (let n = 0; n < 26; n += 1) { // clouds, so that a curved surface has something to show
      const x = roll() * 512, y = 40 + roll() * 72, w = 24 + roll() * 60, puff = pen.createRadialGradient(0, 0, 0, 0, 0, w);
      puff.addColorStop(0, "rgb(255 255 255 / .3)"); puff.addColorStop(1, "rgb(255 255 255 / 0)");
      pen.setTransform(1, 0, 0, 0.3, x, y); pen.fillStyle = puff; pen.fillRect(-w, -w, w * 2, w * 2);
    }
    const map = new T.CanvasTexture(c), around = new T.Scene(), maker = new T.PMREMGenerator(renderer);
    map.colorSpace = T.SRGBColorSpace;
    around.add(new T.Mesh(new T.SphereGeometry(20, 48, 24), new T.MeshBasicMaterial({ map, side: T.BackSide })));
    const disc = new T.Mesh(new T.SphereGeometry(1.6, 16, 12), new T.MeshBasicMaterial({ color: new T.Color(sun).multiplyScalar(strength) }));
    disc.position.set(...at).setLength(17);
    around.add(disc);
    const light = maker.fromScene(around, 0.02).texture;
    maker.dispose(); map.dispose();
    return light;
  }

  // -- the lens: draws the scene, darkens where things touch, then turns light into colours ---------------------------------
  function lens(renderer, scene, camera) {
    const flat = new T.OrthographicCamera(-1, 1, 1, -1, 0, 1), page = new T.Scene(), plane = new T.Mesh(new T.PlaneGeometry(2, 2));
    plane.frustumCulled = false;
    page.add(plane);
    const color = new T.WebGLRenderTarget(4, 4, { type: T.HalfFloatType, samples: 4, depthTexture: new T.DepthTexture(4, 4) }), touch = new T.WebGLRenderTarget(4, 4, { depthBuffer: false });
    const vertexShader = "varying vec2 at; void main() { at = uv; gl_Position = vec4(position.xy, 0., 1.); }";
    const place = "uniform sampler2D depth; uniform mat4 back; vec3 spot(vec2 p) { vec4 v = back * vec4(vec3(p, texture2D(depth, p).r) * 2. - 1., 1.); return v.xyz / v.w; }";
    const uniforms = { depth: { value: color.depthTexture }, picture: { value: color.texture }, touch: { value: touch.texture }, back: { value: camera.projectionMatrixInverse }, front: { value: camera.projectionMatrix }, texel: { value: new T.Vector2() }, dim: { value: 1 } };
    const touching = new T.ShaderMaterial({ uniforms, vertexShader, depthTest: false, fragmentShader: `
      varying vec2 at; uniform mat4 front; uniform vec2 texel; ${place}
      void main() {
        if (texture2D(depth, at).r >= 1.) { gl_FragColor = vec4(1.); return; }
        vec3 p = spot(at), r = spot(at + vec2(texel.x, 0.)) - p, l = p - spot(at - vec2(texel.x, 0.)), u = spot(at + vec2(0., texel.y)) - p, d = p - spot(at - vec2(0., texel.y));
        vec3 n = normalize(cross(abs(r.z) < abs(l.z) ? r : l, abs(u.z) < abs(d.z) ? u : d));
        ivec2 cell = ivec2(gl_FragCoord.xy) & 3; float turn = float((cell.x * 5 + cell.y * 11) & 15) / 16. * 6.283, dark = 0.;
        const float R = .55;
        for (int i = 0; i < 16; i++) {
          float k = (float(i) + .5) / 16., a = turn + float(i) * 2.4;
          vec3 v = spot(at + vec2(cos(a) * front[0][0], sin(a) * front[1][1]) * R * k * .5 / -p.z) - p;
          float near = dot(v, v), f = max(R * R - near, 0.) / (R * R);
          dark += f * f * max(dot(v, n) - .012, 0.) / (near + .004) * .16;
        }
        gl_FragColor = vec4(vec3(clamp(1. - dark, 0., 1.)), 1.);
      }` });
    const develop = new T.ShaderMaterial({ uniforms, vertexShader, depthTest: false, blending: T.NoBlending, transparent: true, defines: { TOUCH: 1 }, fragmentShader: `
      varying vec2 at; uniform sampler2D picture, touch; uniform vec2 texel; uniform float dim; ${place}
      void main() {
        vec4 c = texture2D(picture, at); c.a = min(c.a, 1.); // glass and glows add to what is behind them, not to how solid it is
        float shade = 1.;
        #if TOUCH
          float here = spot(at).z, sum = 0., all = 0.;
          for (int y = -2; y < 2; y++) for (int x = -2; x < 2; x++) {
            vec2 q = at + (vec2(x, y) + .5) * texel; float w = max(.001, 1. - abs(spot(q).z - here) * 5.);
            sum += texture2D(touch, q).r * w; all += w;
          }
          shade = sum / all;
        #endif
        vec3 light = c.a > 0. ? c.rgb / c.a : c.rgb;
        light *= mix(vec3(.13, .07, .1) + shade * vec3(.87, .93, .9), vec3(1.), smoothstep(.9, 2.2, max(light.r, max(light.g, light.b))));
        gl_FragColor = vec4(light * dim, 1.);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
        gl_FragColor = vec4(gl_FragColor.rgb * c.a, c.a);
      }` });
    return {
      size(w, h, ratio) {
        const [x, y] = [w, h].map((n) => max(2, floor(n * ratio)));
        color.setSize(x, y);
        touch.setSize(x >> 1, y >> 1);
        uniforms.texel.value.set(2 / x, 2 / y);
      },
      async ready() { renderer.setRenderTarget(color); const done = renderer.compileAsync(scene, camera); renderer.setRenderTarget(null); await done; }, // the graphics card gets ready while the page goes on
      simple() { develop.defines.TOUCH = 0; develop.needsUpdate = true; },
      dim(value) { uniforms.dim.value = value; },
      draw() {
        renderer.setRenderTarget(color);
        renderer.render(scene, camera);
        if (develop.defines.TOUCH) { plane.material = touching; renderer.setRenderTarget(touch); renderer.render(page, flat); }
        plane.material = develop;
        renderer.setRenderTarget(null);
        renderer.render(page, flat);
      },
    };
  }

  return { paint, surface, wrap, ball, limb, slab, mould, leaves, bake, sky, lens, dice };
}
