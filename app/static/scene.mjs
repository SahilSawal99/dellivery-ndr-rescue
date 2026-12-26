// The front page's 3D scene: a blue-washed house, a courier and a parcel. scene-kit.mjs makes the surfaces and shapes, and
// three.mjs (three.js, MIT licence) draws them. `at` runs from 0 to 4, one number for each part of the story in home.html.
const HOUSE = "#3f74d6", PLINTH = "#274f9f", TRIM = "#f3f0ea", TEAK = "#8f5732", CLAY = "#b8593a", IRON = "#23252b", STEEL = "#c9ccd2", RUBBER = "#1b1b1e";
const IVORY = "#efe7d3", MARIGOLD = "#ffae1f", BLUE = "#2746cf", KRAFT = "#c59463", INK = "#12162b", WHITE = "#ffffff";
const LEAF = ["#6fa544", "#549040", "#8dbb55", "#47803a"], BLOSSOM = ["#f0338c", "#ff58a6", "#d8237a", "#ff7dbb"], PETAL = ["#ff9d0a", "#ffb81c", "#ff7f11"];
const FONT = '"Anek Latin", "Anek Devanagari", "Anek Tamil", sans-serif';
const { min, max, sin, cos, PI } = Math;
const mix = (a, b, t) => a + (b - a) * t;
const during = (from, to, x) => { const t = min(1, max(0, (x - from) / (to - from))); return t * t * (3 - 2 * t); }; // 0 before, 1 after, soft between
const hop = (t, height) => sin(t * PI) * height;

// Where the camera stands and looks, for each part of the story.
const VIEWS = [
  { eye: [9.8, 5.4, 18.2], to: [0.2, 1.3, 0.8] },
  { eye: [3.6, 2.7, 14.8], to: [0.5, 1.55, 0.6] },
  { eye: [1.5, 2.6, 13.6], to: [0.1, 2.05, 3.0] },
  { eye: [-2.2, 3.0, 14.0], to: [-0.3, 1.95, 3.0] },
  { eye: [3.4, 2.75, 14.4], to: [0.55, 1.58, 0.7] },
];

export async function mount(T, makeKit, canvas, { night = false, still = false, day = { name: "FRI", number: "25" } } = {}) {
  const renderer = new T.WebGLRenderer({ canvas, alpha: true, antialias: false, powerPreference: "high-performance" });
  const large = canvas.clientWidth >= 900, { paint, wrap, ball, limb, slab, mould, leaves, bake, sky, lens, dice } = makeKit(T, { fine: large }), roll = dice(77);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFShadowMap;
  renderer.toneMapping = T.ACESFilmicToneMapping;
  const scene = new T.Scene(), camera = new T.PerspectiveCamera(27, 1, 3, 40), world = new T.Group(), glass = lens(renderer, scene, camera);
  scene.add(world);

  // Building takes a moment, so it stops for breath: the page can scroll, and take what a visitor types, in between.
  let since = performance.now();
  const rest = async () => { if (performance.now() - since > 14) { await new Promise((done) => { setTimeout(done); }); since = performance.now(); } };

  // -- small helpers -------------------------------------------------------------------------------
  const plaster = (color, more) => paint(color, { of: "plaster", bump: 1.6, roughness: 0.92, ...more }), wood = (color, more) => paint(color, { of: "wood", bump: 1.2, roughness: 0.62, ...more });
  const clay = paint(CLAY, { of: "clay", bump: 1.5, roughness: 0.88 }), iron = paint(IRON, { roughness: 0.5, metalness: 0.55 }), chrome = paint("#e6e8ec", { roughness: 0.12, metalness: 1 }), steel = paint(STEEL, { roughness: 0.35, metalness: 0.9 });
  const lacquer = (color, more) => paint(color, { roughness: 0.38, clearcoat: 1, clearcoatRoughness: 0.06, ...more }), rubber = paint(RUBBER, { roughness: 0.86 }), cloth = (color) => paint(color, { of: "cloth", bump: 0.6, roughness: 0.95 });
  const add = (parent, shape, material, [x, y, z] = [0, 0, 0], { cast = true, receive = true } = {}) => {
    const mesh = new T.Mesh(shape, typeof material === "string" ? paint(material) : material);
    mesh.position.set(x, y, z);
    mesh.castShadow = cast;
    mesh.receiveShadow = receive;
    parent.add(mesh);
    return mesh;
  };
  let laid = 0; // so that two boxes of the same surface do not look alike
  const box = (parent, [w, h, d], material, at, round = 0.03, size = 1, turn = false) =>
    add(parent, wrap(new T.RoundedBoxGeometry(w, h, d, 3, min(round, w / 2.1, h / 2.1, d / 2.1)), size, turn, laid = (laid + 0.37) % 1), material, at);
  const rod = (parent, radius, length, material, at, turn = [0, 0, 0], end = radius) => {
    const mesh = add(parent, wrap(new T.CylinderGeometry(end, radius, length, 20)), material, at);
    mesh.rotation.set(...turn);
    return mesh;
  };
  const turned = (parent, outline, material, at = [0, 0, 0], sides = 40) => add(parent, wrap(new T.LatheGeometry(outline.map(([x, y]) => new T.Vector2(x, y)), sides), 0.6), material, at); // as on a potter's wheel
  const wire = (parent, points, radius, material, bends = 40) => add(parent, new T.TubeGeometry(new T.CatmullRomCurve3(points.map((p) => new T.Vector3(...p))), bends, radius, 8), material);
  const group = (parent, x = 0, y = 0, z = 0) => { const g = new T.Group(); g.position.set(x, y, z); parent.add(g); return g; };
  const foliage = new T.MeshStandardMaterial({ vertexColors: true, side: T.DoubleSide, roughness: 0.6, envMapIntensity: 0.8 });
  const plant = (parent, clumps, look, at) => add(parent, leaves(clumps, look), foliage, at);
  // A picture that is drawn with the page's own fonts, so Hindi and Tamil look as they do in the chat.
  const picture = (w, h, draw) => {
    const sheet = document.createElement("canvas");
    sheet.width = w;
    sheet.height = h;
    const texture = new T.CanvasTexture(sheet), pen = sheet.getContext("2d");
    texture.colorSpace = T.SRGBColorSpace;
    texture.anisotropy = 8;
    texture.redraw = (...values) => { pen.clearRect(0, 0, w, h); draw(pen, ...values); texture.needsUpdate = true; };
    return texture;
  };
  const sticker = (parent, texture, w, h, at, more = {}) =>
    add(parent, new T.PlaneGeometry(w, h), new T.MeshStandardMaterial({ map: texture, transparent: true, roughness: 0.85, ...more }), at, { cast: false });
  const lines = (pen, text, width) => {
    const found = [""];
    for (const word of text.split(" ")) {
      const longer = `${found.at(-1)} ${word}`.trim();
      if (pen.measureText(longer).width > width && found.at(-1)) found.push(word);
      else found[found.length - 1] = longer;
    }
    return found;
  };
  const speckle = (pen, w, h, count, size, strength) => { // takes tiny bits away: powder, worn paint
    pen.globalCompositeOperation = "destination-out";
    for (let n = 0; n < count; n += 1) { pen.globalAlpha = roll() * strength; pen.fillRect(roll() * w, roll() * h, 1 + roll() * size, 1 + roll() * size); }
    pen.globalAlpha = 1;
    pen.globalCompositeOperation = "source-over";
  };
  const spot = picture(128, 128, (pen) => {
    const fade = pen.createRadialGradient(64, 64, 0, 64, 64, 64);
    for (const [n, a] of [[0, 1], [0.12, 0.55], [0.35, 0.16], [1, 0]]) fade.addColorStop(n, `rgb(255 255 255 / ${a})`);
    pen.fillStyle = fade; pen.fillRect(0, 0, 128, 128);
  });
  spot.redraw();
  const halo = new T.MeshBasicMaterial({ map: spot, color: "#ffb765", transparent: true, opacity: 0, blending: T.AdditiveBlending, depthWrite: false });
  const shine = (parent, size, at) => add(parent, new T.PlaneGeometry(size, size), halo, at, { cast: false, receive: false }); // the glow around a lamp at night

  // -- the ground: a piece of a street, cut out ------------------------------------------------------------
  const ground = group(world), paving = paint("#d8cbb8", { of: "paver", bump: 3, roughness: 0.9 }), concrete = plaster("#bdb8ae", { bump: 2 });
  box(ground, [8.3, 0.62, 7.7], paint("#8a5c3d", { of: "earth", bump: 4, roughness: 1 }), [0.2, -0.49, 1.25], 0.1, 1.6);
  box(ground, [8.32, 0.18, 5.38], paving, [0.2, -0.09, 0.08], 0.02, 1.35);
  box(ground, [8.32, 0.14, 1.96], paint("#5b5d63", { of: "asphalt", bump: 3, roughness: 0.94 }), [0.2, -0.125, 3.86], 0.02, 0.9);
  box(ground, [8.32, 0.16, 0.2], concrete, [0.2, -0.1, 5.0], 0.02);
  for (let n = 0; n < 13; n += 1) box(ground, [0.625, 0.2, 0.15], plaster(n % 2 ? "#2c2d32" : "#e9e6df"), [-3.62 + n * 0.637, -0.075, 2.84], 0.025);
  const worn = picture(256, 48, (pen) => { pen.fillStyle = "#f4f1ea"; pen.fillRect(4, 4, 248, 40); speckle(pen, 256, 48, 900, 5, 0.9); });
  worn.redraw();
  for (let x = -3.2; x <= 4; x += 1.45) sticker(ground, worn, 0.8, 0.1, [x, -0.052, 4.05]).rotation.x = -PI / 2;
  rod(ground, 0.27, 0.02, paint("#4a4c52", { of: "asphalt", bump: 6, roughness: 0.55, metalness: 0.6 }), [-1.9, -0.052, 3.4]);
  await rest();
  const rangoli = picture(512, 512, (pen) => {
    pen.translate(256, 256);
    [["#e0246f", 206, 30, 44], ["#ffffff", 156, 26, 40], ["#ffa51c", 108, 24, 36], ["#2c62d8", 64, 18, 26]].forEach(([color, far, w, h], ring) => {
      for (let n = 0; n < 12; n += 1) {
        pen.save(); pen.rotate((n + ring / 2) * PI / 6); pen.fillStyle = color; pen.beginPath(); pen.ellipse(0, far, w, h, 0, 0, PI * 2); pen.fill();
        pen.strokeStyle = "#ffffff"; pen.lineWidth = 5; pen.stroke(); pen.restore();
      }
    });
    pen.fillStyle = "#ffffff"; pen.beginPath(); pen.arc(0, 0, 30, 0, PI * 2); pen.fill();
    pen.setTransform(1, 0, 0, 1, 0, 0);
    speckle(pen, 512, 512, 26000, 3, 0.75);
  });
  rangoli.redraw();
  sticker(ground, rangoli, 1.3, 1.3, [0, 0.004, 2.02]).rotation.x = -PI / 2;
  const tuft = (x, z, w, d, n) => [x, 0.0, z, w, 0.09, d, n];
  await rest();
  plant(ground, [tuft(-3.75, 1.2, 0.1, 1.3, 260), tuft(-2.9, 0.12, 0.7, 0.06, 150), tuft(1.9, 0.1, 0.5, 0.05, 90), tuft(3.9, -0.6, 0.35, 1.6, 420), tuft(2.4, 2.74, 1.2, 0.03, 70), [0.2, -0.03, 5.06, 3.9, 0.05, 0.05, 520]], { long: 0.105, wide: 0.011, colors: LEAF, seed: 8, hang: -0.9 });
  await rest();
  plant(ground, [[-2.3, 0.0, 1.3, 1.1, 0.015, 0.9, 60], [-1.2, 0.0, 2.1, 1.6, 0.015, 0.5, 26]], { long: 0.065, wide: 0.03, colors: BLOSSOM, seed: 21, hang: 0 }); // fallen petals

  await rest();
  // -- the house: lime wash, a flat roof with a water tank, and one door --------------------------------------
  const house = group(world, 0, 0, -0.9), wash = plaster(HOUSE), trim = plaster(TRIM, { bump: 1 }), teak = wood(TEAK), dark = wood("#6d3f24");
  box(house, [4.7, 3.15, 2.6], wash, [-0.35, 1.57, -0.35], 0.035, 1.7);
  box(house, [5.0, 0.15, 2.9], trim, [-0.35, 3.2, -0.35], 0.03, 1.4);
  for (const [size, at] of [[[4.94, 0.42, 0.13], [-0.35, 3.47, 1.0]], [[0.13, 0.42, 2.72], [2.06, 3.47, -0.35]], [[0.13, 0.42, 2.72], [-2.76, 3.47, -0.35]], [[4.94, 0.42, 0.13], [-0.35, 3.47, -1.7]]]) {
    box(house, size, wash, at, 0.02, 1.7);
    box(house, [size[0] + 0.05, 0.07, size[2] + 0.05], trim, [at[0], 3.7, at[2]], 0.02, 1.4);
  }
  box(house, [4.76, 0.46, 2.66], plaster(PLINTH), [-0.35, 0.23, -0.35], 0.025, 1.2);
  await rest();
  const grime = picture(1024, 700, (pen) => { // rain and dust: under the roof, below the windows, and above the ground
    const streak = (x, y, w, h, color, a) => { const fade = pen.createLinearGradient(0, y, 0, y + h); fade.addColorStop(0, `rgb(${color} / ${a})`); fade.addColorStop(1, `rgb(${color} / 0)`); pen.fillStyle = fade; pen.fillRect(x, y, w, h); };
    for (let n = 0; n < 150; n += 1) streak(roll() * 1024, 0, 2 + roll() * 14, 40 + roll() * 210, "14 24 60", roll() * 0.12);
    for (const [from, to] of [[165, 420], [775, 1024]]) for (let n = 0; n < 34; n += 1) streak(from + roll() * (to - from), 440, 2 + roll() * 8, 40 + roll() * 130, "14 20 50", roll() * 0.2);
    for (let n = 0; n < 60; n += 1) { const x = roll() * 1024, r = 20 + roll() * 90, y = 600 + roll() * 90, puff = pen.createRadialGradient(x, y, 0, x, y, r); puff.addColorStop(0, "rgb(196 172 140 / .16)"); puff.addColorStop(1, "rgb(196 172 140 / 0)"); pen.fillStyle = puff; pen.fillRect(x - r, y - r, r * 2, r * 2); }
    for (let n = 0; n < 26; n += 1) { pen.fillStyle = `rgb(214 224 244 / ${0.1 + roll() * 0.22})`; pen.beginPath(); const x = roll() * 1024, y = roll() ** 0.4 * 640; for (let a = 0; a < 9; a += 1) pen.lineTo(x + cos(a * 0.7) * (4 + roll() * 20), y + sin(a * 0.7) * (3 + roll() * 12)); pen.fill(); }
  });
  grime.redraw();
  sticker(house, grime, 4.68, 3.1, [-0.35, 1.6, 0.955], { roughness: 1 });

  const tank = group(house, -1.75, 3.27, -0.6), black = paint("#1d1e22", { roughness: 0.42 });
  box(tank, [1.15, 0.12, 1.15], concrete, [0, 0.06, 0]);
  turned(tank, [[0, 0.12], [0.47, 0.12], ...[0, 1, 2, 3, 4].flatMap((n) => [[0.47, 0.16 + n * 0.16], [0.5, 0.19 + n * 0.16], [0.5, 0.24 + n * 0.16], [0.47, 0.27 + n * 0.16]]), [0.44, 0.97], [0.24, 1.1], [0.22, 1.1], [0.22, 1.17], [0, 1.19]], black);
  wire(house, [[-1.28, 3.42, -0.45], [-0.9, 3.4, -0.3], [2.16, 3.44, 0.2], [2.2, 3.1, 0.45], [2.13, 2.9, 0.5], [2.06, 2.6, 0.5], [2.06, 0.1, 0.5]], 0.028, paint("#dcdde0", { roughness: 0.5 }), 90);
  const dish = group(house, 1.35, 3.72, 0.4);
  rod(dish, 0.02, 0.5, steel, [0, 0.12, 0]);
  const bowl = turned(dish, [[0, 0], [0.12, 0.012], [0.22, 0.045], [0.31, 0.1], [0.315, 0.1], [0.22, 0.03], [0, -0.012]], paint("#d9dade", { roughness: 0.45, side: T.DoubleSide }), [0, 0.42, 0.04]);
  bowl.castShadow = bowl.receiveShadow = false;
  bowl.rotation.set(0.95, 0, 0.35);
  rod(dish, 0.012, 0.36, steel, [-0.07, 0.6, 0.2], [0.95, 0, 0.35]);
  add(dish, new T.SphereGeometry(0.035, 16, 12), "#b9bbc0", [-0.13, 0.7, 0.34]);

  for (const [y, z, w] of [[0.06, 1.42, 1.75], [0.12, 1.3, 1.5]]) box(house, [w, 0.12, z === 1.42 ? 1.0 : 0.72], plaster("#cfc6b8", { bump: 2 }), [0, y, z], 0.02, 1.1);
  // The roof over the door, with clay tiles.
  const porch = group(house, 0, 2.78, 0.95);
  porch.rotation.x = 0.36;
  box(porch, [1.86, 0.05, 0.86], dark, [0, -0.035, 0.4], 0.01, 0.6, true);
  for (let row = 0; row < 4; row += 1) for (let n = 0; n < 13; n += 1) {
    const shell = add(porch, wrap(new T.CylinderGeometry(0.079, 0.07, 0.27, 12, 1, false, -PI / 2, PI), 0.5, false, row * 0.3 + n * 0.17), paint(["#b8593a", "#a94e33", "#c36644"][(row * 5 + n * 3) % 3], { of: "clay", bump: 1.5, roughness: 0.86, side: T.DoubleSide }), [-0.86 + n * 0.1435, 0.005 + (row % 2) * 0.004, 0.1 + row * 0.215]);
    shell.rotation.x = PI / 2 - 0.05;
  }
  for (const x of [-0.82, 0.82]) { const arm = box(house, [0.07, 0.07, 0.74], dark, [x, 2.42, 1.22], 0.01, 0.6); arm.rotation.x = 0.72; }

  box(house, [1.34, 2.36, 0.14], dark, [0, 1.36, 0.95], 0.015, 0.7);
  const hall = picture(256, 512, (pen) => { // what one sees through the open door
    const wall = pen.createLinearGradient(0, 0, 0, 512); wall.addColorStop(0, "#ffd79a"); wall.addColorStop(0.75, "#e7a259"); wall.addColorStop(1, "#8a4b26");
    pen.fillStyle = wall; pen.fillRect(0, 0, 256, 512);
    pen.fillStyle = "rgb(120 58 24 / .45)"; pen.beginPath(); pen.moveTo(0, 0); pen.lineTo(52, 60); pen.lineTo(52, 430); pen.lineTo(0, 512); pen.fill();
    pen.fillStyle = "#7a4526"; pen.beginPath(); pen.moveTo(0, 512); pen.lineTo(52, 430); pen.lineTo(256, 430); pen.lineTo(256, 512); pen.fill();
    pen.fillStyle = "#5b2f18"; pen.fillRect(150, 130, 70, 92); pen.fillStyle = "#f7e6c4"; pen.fillRect(158, 138, 54, 76); pen.fillStyle = "#c3476b"; pen.beginPath(); pen.arc(185, 176, 18, 0, PI * 2); pen.fill();
  });
  hall.redraw();
  const inside = new T.MeshStandardMaterial({ map: hall, emissive: "#ffffff", emissiveMap: hall, emissiveIntensity: 0, roughness: 1 });
  add(house, new T.PlaneGeometry(1.08, 2.14), inside, [0, 1.25, 1.024], { cast: false });
  const door = group(house, -0.53, 0.18, 1.05);
  door.userData.alone = true;
  box(door, [1.06, 2.12, 0.06], teak, [0.53, 1.06, 0], 0.012, 0.8);
  for (const x of [0.28, 0.78]) for (const [y, h] of [[1.6, 0.72], [0.98, 0.3], [0.46, 0.5]]) {
    box(door, [0.4, h, 0.03], dark, [x, y, 0.028], 0.01, 0.7);
    box(door, [0.3, h - 0.1, 0.045], teak, [x, y, 0.032], 0.02, 0.6);
  }
  const brass = paint("#d9a441", { roughness: 0.25, metalness: 1 });
  for (const y of [0.1, 0.78, 1.18, 2.02]) for (let x = 0.09; x < 1; x += 0.11) add(door, new T.SphereGeometry(0.014, 10, 8), brass, [x, y, 0.032]);
  add(door, new T.TorusGeometry(0.05, 0.01, 10, 28), brass, [0.94, 1.03, 0.07]);
  add(door, new T.SphereGeometry(0.024, 14, 10), brass, [0.94, 1.08, 0.05]);
  await rest();
  bake(door);
  const missed = group(door, 0.53, 1.42, 0.065);
  const missedNote = picture(256, 180, (pen) => {
    pen.fillStyle = "#fffdf6"; pen.fillRect(4, 4, 248, 172);
    pen.fillStyle = "#c4123f"; pen.font = `800 50px ${FONT}`; pen.textAlign = "center"; pen.fillText("Missed", 128, 76);
    pen.fillStyle = INK; pen.font = `600 32px ${FONT}`; pen.fillText("nobody home", 128, 124);
  });
  missedNote.redraw();
  sticker(missed, missedNote, 0.5, 0.352, [0, 0, 0], { side: T.DoubleSide });
  // Marigolds over the door, as for a feast.
  const garland = [];
  for (let n = 0; n <= 22; n += 1) garland.push([-0.7 + n * 0.0636, 2.5 - 0.05 * sin((n % 5.5) / 5.5 * PI), 1.06]);
  for (const [n, count] of [[0, 11], [4, 2], [7, 3], [11, 2], [15, 3], [18, 2], [22, 11]]) for (let d = 1; d <= count; d += 1) garland.push([-0.7 + n * 0.0636, 2.5 - d * 0.064, 1.07]);
  garland.forEach(([x, y, z], n) => {
    const head = add(house, wrap(new T.SphereGeometry(0.037, 12, 9), 0.09, false, n * 0.13), paint(PETAL[n % 3], { of: "clay", bump: 3, roughness: 0.95 }), [x, y, z]);
    head.scale.set(1, 0.82, 1);
    head.rotation.set(roll(), roll() * 3, roll() - 0.5);
  });

  const curtain = new T.MeshStandardMaterial({ color: "#fff1dc", emissive: "#ffac52", emissiveIntensity: 0, roughness: 0.95, side: T.DoubleSide });
  const pane = new T.MeshStandardMaterial({ color: "#05070c", roughness: 0.04, transparent: true, blending: T.AdditiveBlending, depthWrite: false, envMapIntensity: 0.9 }); // only what it reflects
  const window_ = (x) => {
    const frame = group(house, x, 1.75, 0.95);
    box(frame, [1.06, 1.16, 0.03], "#1a1410", [0, 0, 0], 0.01);
    const folds = new T.PlaneGeometry(0.92, 1.04, 60, 1), p = folds.attributes.position;
    for (let n = 0; n < p.count; n += 1) p.setZ(n, sin(p.getX(n) * 52) * 0.011 + sin(p.getX(n) * 17) * 0.006);
    folds.computeVertexNormals();
    add(frame, folds, curtain, [0, 0, 0.045], { cast: false });
    for (const [size, at] of [[[1.12, 0.09, 0.13], [0, 0.56, 0.05]], [[1.12, 0.09, 0.13], [0, -0.56, 0.05]], [[0.09, 1.2, 0.13], [-0.52, 0, 0.05]], [[0.09, 1.2, 0.13], [0.52, 0, 0.05]], [[0.05, 1.06, 0.08], [0, 0, 0.06]], [[1.0, 0.045, 0.07], [0, 0.2, 0.06]]]) box(frame, size, trim, at, 0.012);
    add(frame, new T.PlaneGeometry(0.96, 1.06), pane, [0, 0, 0.082], { cast: false, receive: false }).userData.alone = true;
    for (let n = -4; n <= 4; n += 1) rod(frame, 0.0085, 1.1, iron, [n * 0.108, 0, 0.135]);
    for (const y of [-0.38, 0.38]) box(frame, [1.02, 0.022, 0.012], iron, [0, y, 0.135], 0.004);
    for (let n = -3.5; n <= 3.5; n += 1) add(frame, new T.TorusGeometry(0.043, 0.007, 8, 20), iron, [n * 0.108, 0.0, 0.135]);
    box(frame, [1.3, 0.07, 0.24], trim, [0, -0.63, 0.1], 0.015);
    box(frame, [1.42, 0.075, 0.42], trim, [0, 0.77, 0.19], 0.015).rotation.x = 0.09;
  };
  await rest();
  window_(-1.72);
  await rest();
  window_(1.42);
  // What a house in use has on its wall: a meter, its cable, a number, a letter box, a lamp.
  box(house, [0.24, 0.34, 0.12], paint("#c9ccd0", { roughness: 0.55 }), [-0.98, 2.35, 1.0], 0.015);
  box(house, [0.15, 0.1, 0.02], paint("#10151c", { roughness: 0.1 }), [-0.98, 2.41, 1.062], 0.005);
  wire(house, [[-0.98, 2.52, 0.98], [-0.98, 2.8, 0.975], [-0.95, 3.0, 0.985], [-0.8, 3.09, 0.985]], 0.011, rubber);
  const plate = picture(128, 128, (pen) => { pen.fillStyle = "#fdfcf8"; pen.beginPath(); pen.roundRect(2, 2, 124, 124, 12); pen.fill(); pen.strokeStyle = "#2746cf"; pen.lineWidth = 8; pen.strokeRect(12, 12, 104, 104); pen.fillStyle = "#2746cf"; pen.font = `800 66px ${FONT}`; pen.textAlign = "center"; pen.fillText("14", 64, 88); });
  plate.redraw();
  sticker(house, plate, 0.2, 0.2, [0.8, 1.88, 0.962], { roughness: 0.2 });
  box(house, [0.22, 0.27, 0.1], lacquer("#c81e3c"), [0.81, 1.45, 1.0], 0.02);
  box(house, [0.14, 0.018, 0.02], IRON, [0.81, 1.51, 1.048], 0.004);
  const bulb = new T.MeshStandardMaterial({ color: "#fff4dd", emissive: "#ffc06a", emissiveIntensity: 0, roughness: 0.4 });
  box(house, [0.08, 0.16, 0.05], iron, [-0.86, 1.98, 0.98], 0.01);
  add(house, new T.SphereGeometry(0.075, 24, 18), bulb, [-0.86, 2.0, 1.08]);
  shine(house, 1.5, [-0.86, 2.0, 1.17]);
  // Fairy lights along the roof.
  const row = Array.from({ length: 27 }, (_, n) => [-2.7 + n * 0.181, 3.6 - 0.055 * sin((n % 4.5) / 4.5 * PI), 1.085]);
  wire(house, row, 0.005, rubber, 120);
  for (const [x, y, z] of row) { add(house, new T.SphereGeometry(0.021, 10, 8), bulb, [x, y - 0.025, z], { cast: false }); shine(house, 0.34, [x, y - 0.025, z + 0.03]); }

  await rest();
  // -- plants ------------------------------------------------------------------------------------------------
  const pot = (x, z, s, material = clay) => {
    const all = group(world, x, 0, z);
    turned(all, [[0, 0], [0.13, 0], [0.145, 0.02], [0.2, 0.25], [0.225, 0.26], [0.225, 0.32], [0.2, 0.325], [0.185, 0.27], [0, 0.27]].map(([a, b]) => [a * s, b * s]), material);
    return all;
  };
  const around = (s, list) => list.map(([x, y, z, r, n]) => [x * s, y * s, z * s, r * s, r * s * 0.9, r * s, n]);
  const plants = [pot(-1.0, 1.05, 1.0), pot(1.2, 0.95, 0.9, plaster("#e9e4da")), pot(2.75, 0.75, 1.35), pot(1.75, 0.55, 0.8)];
  await rest();
  plant(plants[0], around(1, [[0, 0.62, 0, 0.27, 420], [0.12, 0.8, 0.05, 0.18, 220], [-0.12, 0.5, 0.08, 0.2, 200]]), { long: 0.11, wide: 0.034, colors: LEAF, seed: 2 });
  await rest();
  plant(plants[0], around(1, [[0, 0.68, 0, 0.29, 90], [0.12, 0.84, 0.05, 0.19, 50]]), { long: 0.05, wide: 0.026, colors: ["#ffffff", "#fff1f6", "#ffd9e8"], seed: 6 });
  await rest();
  plant(plants[1], [[0, 0.52, 0, 0.19, 0.3, 0.19, 110]], { long: 0.4, wide: 0.036, colors: ["#4f8a3c", "#3b7433", "#7bab55"], seed: 9, hang: -0.7 });
  await rest();
  plant(plants[2], around(1.35, [[0, 0.75, 0, 0.32, 620], [0.16, 0.98, -0.02, 0.22, 330], [-0.18, 0.88, 0.05, 0.2, 280], [0.02, 1.2, 0, 0.15, 180]]), { long: 0.14, wide: 0.052, colors: LEAF, seed: 12 });
  await rest();
  plant(plants[3], around(0.8, [[0, 0.5, 0, 0.25, 260]]), { long: 0.09, wide: 0.03, colors: LEAF, seed: 14 });
  await rest();
  plant(plants[3], around(0.8, [[0, 0.56, 0, 0.27, 120]]), { long: 0.045, wide: 0.022, colors: PETAL, seed: 15 });
  // The bougainvillea climbs up the corner and hangs over the roof.
  const climber = pot(-2.95, 0.62, 1.3);
  wire(climber, [[0, 0.3, 0], [0.06, 0.9, -0.08], [-0.04, 1.7, -0.16], [0.08, 2.6, -0.2], [0.35, 3.4, -0.3], [0.9, 3.72, -0.4]], 0.035, wood("#6b4a34"));
  wire(climber, [[0.02, 0.3, 0.03], [-0.08, 1.1, -0.02], [0.08, 2.0, -0.12], [0.02, 2.9, -0.16]], 0.022, wood("#6b4a34"));
  const vine = [[0.02, 1.15, 0, 0.24, 0.3, 0.2, 260], [-0.05, 1.75, 0, 0.3, 0.36, 0.24, 420], [0.05, 2.4, 0, 0.36, 0.38, 0.27, 560], [0.18, 3.0, 0, 0.45, 0.38, 0.3, 700], [0.55, 3.46, -0.1, 0.55, 0.32, 0.36, 760], [1.15, 3.66, -0.2, 0.5, 0.22, 0.32, 520], [0.62, 3.0, 0.02, 0.2, 0.3, 0.14, 230], [1.05, 3.3, 0.02, 0.17, 0.28, 0.13, 190], [1.62, 3.68, -0.2, 0.28, 0.14, 0.24, 200]];
  await rest();
  plant(climber, vine.map((c) => c.with(6, c[6] * 0.55)), { long: 0.12, wide: 0.04, colors: LEAF, seed: 31 });
  await rest();
  plant(climber, vine.map((c) => [c[0], c[1] + 0.02, c[2], c[3] * 1.06, c[4] * 1.06, c[5] * 1.08, c[6] * 1.15]), { long: 0.082, wide: 0.04, colors: BLOSSOM, seed: 32, hang: 0.3 });

  await rest();
  // -- the street lamp, and the cables ---------------------------------------------------------------------------
  const lamp = group(world, 3.8, 0, 2.3);
  rod(lamp, 0.085, 4.3, plaster("#b9b6ae", { bump: 2 }), [0, 2.1, 0], [0, 0, 0], 0.055);
  wire(lamp, [[0, 3.75, 0], [-0.15, 4.0, 0], [-0.5, 4.1, 0], [-0.8, 4.08, 0]], 0.022, steel);
  box(lamp, [0.42, 0.06, 0.15], steel, [-0.95, 4.06, 0], 0.025);
  box(lamp, [0.34, 0.02, 0.11], bulb, [-0.95, 4.025, 0], 0.008);
  shine(lamp, 2.4, [-0.95, 4.0, 0.1]);
  box(lamp, [0.7, 0.06, 0.06], iron, [0, 4.12, 0.02], 0.01);
  for (const x of [-0.28, 0, 0.28]) turned(lamp, [[0, 0], [0.03, 0], [0.036, 0.03], [0.022, 0.05], [0.036, 0.07], [0.02, 0.1], [0, 0.1]], lacquer("#e9e6df"), [x, 4.15, 0.02], 16);
  for (const [n, x] of [-0.28, 0, 0.28].entries()) wire(world, [[3.8 + x, 4.22, 2.32], [3.1 + x * 0.6, 3.85 - n * 0.03, 1.4], [2.35, 3.68, 0.35 - n * 0.12]], 0.007, rubber);
  const street = new T.PointLight("#ffc98c", 0, 11, 1.7), home = new T.PointLight("#ffbd78", 0, 6, 1.6), porchLight = new T.PointLight("#ffb765", 0, 5, 1.6);
  street.position.set(2.85, 3.85, 2.4);
  home.position.set(0, 1.5, 0.95);
  porchLight.position.set(-0.86, 2.0, 0.5);
  world.add(street, home, porchLight);
  for (const part of [ground, house, lamp]) { await rest(); bake(part); }

  await rest();
  // -- the scooter ---------------------------------------------------------------------------------
  const scooter = group(world, 2.3, 0, 3.5), body = group(scooter), metal = lacquer(IVORY);
  await rest();
  add(body, mould([ball(-0.46, 0.56, 0, 0.4, 0.2, 0.17), ball(-0.5, 0.47, 0.13, 0.3, 0.165, 0.11), ball(-0.5, 0.47, -0.13, 0.3, 0.165, 0.11), limb(-0.12, 0.6, 0, -0.62, 0.66, 0, 0.12, 0.09), slab(-0.13, 0.46, 0, 0.05, 0.19, 0.15, 0.04, 0.12),
    slab(0.14, 0.275, 0, 0.3, 0.03, 0.19, 0.03), slab(0.455, 0.6, 0, 0.026, 0.36, 0.21, 0.026, 0.24), limb(0.56, 0.36, 0, 0.375, 1.0, 0, 0.062, 0.055)], { step: 0.0165, melt: 0.09, cut: [ball(-0.56, 0.2, 0, 0.265, 0.265, 0.12), ball(0.64, 0.2, 0, 0.26, 0.26, 0.12)] }), metal);
  await rest();
  add(body, mould([ball(0.64, 0.3, 0, 0.27, 0.19, 0.085)], { step: 0.0165, cut: [ball(0.64, 0.17, 0, 0.245, 0.245, 0.068), slab(0.64, 0.05, 0, 0.4, 0.14, 0.2, 0.01)] }), metal);
  await rest();
  add(body, mould([ball(0.38, 1.03, 0, 0.1, 0.075, 0.1), limb(0.37, 1.04, 0.05, 0.33, 1.07, 0.2, 0.045, 0.026), limb(0.37, 1.04, -0.05, 0.33, 1.07, -0.2, 0.045, 0.026)], { step: 0.0125, melt: 0.05 }), metal);
  await rest();
  add(body, mould([limb(-0.12, 0.76, 0, -0.62, 0.785, 0, 0.055, 0.06), ball(-0.18, 0.755, 0, 0.17, 0.055, 0.135), ball(-0.5, 0.775, 0, 0.21, 0.06, 0.145)], { step: 0.0165, melt: 0.09 }), paint("#5a2f1d", { of: "plaster", bump: 0.8, roughness: 0.5 }));
  wire(body, [[0.52, 0.27, 0.215], [0.46, 0.56, 0.225], [0.395, 0.9, 0.19], [0.375, 0.965, 0.1], [0.37, 0.98, 0], [0.375, 0.965, -0.1], [0.395, 0.9, -0.19], [0.46, 0.56, -0.225], [0.52, 0.27, -0.215]], 0.0105, chrome, 70);
  for (const s of [-1, 1]) {
    const grip = rod(body, 0.023, 0.13, rubber, [0.315, 1.078, s * 0.27], [PI / 2, 0, 0]);
    grip.rotation.z = s * 0.2;
    wire(body, [[0.36, 1.08, s * 0.16], [0.43, 1.06, s * 0.22], [0.42, 1.06, s * 0.31]], 0.006, chrome);
    wire(body, [[0.34, 1.09, s * 0.17], [0.37, 1.22, s * 0.23], [0.35, 1.3, s * 0.27]], 0.006, chrome);
    add(body, new T.SphereGeometry(0.066, 24, 16), chrome, [0.335, 1.33, s * 0.285]).scale.set(0.3, 0.8, 1);
    box(body, [0.36, 0.012, 0.022], rubber, [0.14, 0.309, s * 0.09], 0.005);
    add(body, new T.SphereGeometry(0.026, 16, 12), paint("#ff8a1c", { roughness: 0.2 }), [0.5, 0.86, s * 0.15]);
  }
  add(body, new T.TorusGeometry(0.066, 0.011, 12, 36), chrome, [0.465, 1.04, 0]).rotation.y = PI / 2;
  const headlight = new T.MeshStandardMaterial({ color: "#fbfaf4", emissive: "#ffe6b8", emissiveIntensity: 0.15, roughness: 0.08, metalness: 0.3 });
  add(body, new T.SphereGeometry(0.066, 24, 16), headlight, [0.455, 1.04, 0]).scale.x = 0.5;
  add(body, new T.SphereGeometry(0.05, 20, 14), paint("#d3122b", { roughness: 0.15, emissive: "#c00018", emissiveIntensity: 0.25 }), [-0.845, 0.63, 0]).scale.set(0.45, 0.7, 1.3);
  const number = picture(256, 72, (pen) => { pen.fillStyle = "#fdfdfb"; pen.fillRect(0, 0, 256, 72); pen.strokeStyle = INK; pen.lineWidth = 5; pen.strokeRect(4, 4, 248, 64); pen.fillStyle = INK; pen.font = `700 46px ${FONT}`; pen.textAlign = "center"; pen.fillText("RJ 19 NDR", 128, 53); });
  number.redraw();
  sticker(body, number, 0.26, 0.073, [-0.855, 0.5, 0]).rotation.y = -PI / 2;
  rod(body, 0.032, 0.42, chrome, [-0.52, 0.2, -0.13], [0, 0, PI / 2 - 0.12]);
  rod(body, 0.02, 0.2, steel, [0.585, 0.3, 0], [0, 0, 0.27]);
  wire(body, [[0.0, 0.25, 0.1], [-0.06, 0.1, 0.17], [-0.1, 0.02, 0.2]], 0.01, steel);
  for (const s of [-1, 1]) { wire(body, [[-0.58, 0.84, s * 0.16], [-0.62, 0.885, s * 0.2], [-1.02, 0.885, s * 0.2], [-1.05, 0.885, s * 0.14], [-1.05, 0.885, 0]], 0.0095, chrome); wire(body, [[-0.72, 0.6, s * 0.12], [-0.84, 0.76, s * 0.17], [-0.92, 0.885, s * 0.2]], 0.0085, chrome); }
  for (const x of [-0.7, -0.82, -0.94]) rod(body, 0.007, 0.4, chrome, [x, 0.886, 0], [PI / 2, 0, 0]);
  await rest();
  bake(body);
  const wheels = [-0.56, 0.64].map((x) => {
    const wheel = group(scooter, x, 0.2, 0);
    add(wheel, new T.TorusGeometry(0.152, 0.05, 18, 48), rubber);
    for (let n = 0; n < 36; n += 1) { const lug = box(wheel, [0.012, 0.012, 0.062], rubber, [cos(n * PI / 18) * 0.199, sin(n * PI / 18) * 0.199, 0], 0.002); lug.rotation.z = n * PI / 18; }
    rod(wheel, 0.115, 0.055, metal, [0, 0, 0], [PI / 2, 0, 0]);
    for (const s of [-1, 1]) { add(wheel, new T.TorusGeometry(0.112, 0.01, 10, 36), chrome, [0, 0, s * 0.032]); add(wheel, new T.SphereGeometry(0.036, 16, 10), chrome, [0, 0, s * 0.026]); for (let n = 0; n < 5; n += 1) rod(wheel, 0.013, 0.012, iron, [cos(n * PI / 2.5) * 0.072, sin(n * PI / 2.5) * 0.072, s * 0.028], [PI / 2, 0, 0]); }
    return bake(wheel);
  });
  const beam = new T.PointLight("#ffe2a8", 0, 4, 1.6);
  beam.position.set(1.4, 0.9, 0);
  scooter.add(beam);

  await rest();
  // -- the parcel ----------------------------------------------------------------------------------
  const parcel = group(world), kraft = paint(KRAFT, { of: "card", bump: 0.7, roughness: 0.86 });
  box(parcel, [0.5, 0.34, 0.4], kraft, [0, 0, 0], 0.008, 0.5);
  const tape = paint(MARIGOLD, { roughness: 0.28, clearcoat: 0.6, clearcoatRoughness: 0.2 });
  box(parcel, [0.504, 0.004, 0.075], tape, [0, 0.17, 0], 0.001);
  for (const s of [-1, 1]) { box(parcel, [0.004, 0.13, 0.075], tape, [s * 0.25, 0.107, 0], 0.001); box(parcel, [0.5, 0.0015, 0.003], paint("#7d5836"), [0, 0.1703, s * 0.0395], 0.0005); }
  const label = picture(256, 192, (pen) => {
    pen.fillStyle = "#ffffff"; pen.fillRect(0, 0, 256, 192);
    pen.fillStyle = BLUE; pen.fillRect(0, 0, 256, 56); pen.fillStyle = "#fff"; pen.font = `800 38px ${FONT}`; pen.fillText("Dellivery", 16, 42);
    pen.fillStyle = INK;
    for (let x = 18, n = 0; x < 236; n += 1) { const w = 3 + ((n * 7) % 5) * 2; pen.fillRect(x, 72, w, 66); x += w + 4 + (n % 3) * 2; }
    pen.font = `600 24px ${FONT}`; pen.fillText("COD  ₹399", 18, 174);
  });
  label.redraw();
  for (const s of [-1, 1]) sticker(parcel, label, 0.2, 0.15, [s * -0.1, 0.03, s * 0.2015]).rotation.y = s < 0 ? PI : 0;
  await rest();
  bake(parcel);

  await rest();
  // -- two people. Forward is +z, and they are 1.7 tall; the house has the same scale --------------------------------------
  const skinOf = (color) => paint(color, { roughness: 0.52, sheen: 0.5, sheenRoughness: 0.5, sheenColor: "#ff9a70" });
  const face = (parent, skin, y, z, lean = 0) => {
    const head = group(parent, 0, y, z);
    head.rotation.x = lean;
    add(head, mould([ball(0, 0.02, 0, 0.082, 0.105, 0.095), ball(0, -0.045, 0.026, 0.06, 0.058, 0.066), limb(0, 0.012, 0.092, 0, -0.018, 0.106, 0.009, 0.0135), ball(-0.083, -0.005, -0.002, 0.012, 0.028, 0.019), ball(0.083, -0.005, -0.002, 0.012, 0.028, 0.019), limb(0, -0.07, -0.02, 0, -0.17, -0.03, 0.046, 0.052)], { step: 0.0085, melt: 0.025 }), skin);
    for (const s of [-1, 1]) {
      add(head, new T.SphereGeometry(0.0135, 14, 10), "#f7f3ee", [s * 0.031, 0.014, 0.083]).scale.set(1.15, 0.7, 0.6);
      add(head, new T.SphereGeometry(0.0085, 12, 8), paint("#1a0f0a", { roughness: 0.1 }), [s * 0.031, 0.014, 0.0885]).scale.z = 0.6;
      const brow = add(head, new T.SphereGeometry(0.017, 12, 6), "#1c120d", [s * 0.032, 0.037, 0.0835]);
      brow.scale.set(1, 0.2, 0.35);
      brow.rotation.z = s * -0.12;
    }
    wire(head, [[-0.02, -0.043, 0.0865], [0, -0.0505, 0.0925], [0.02, -0.043, 0.0865]], 0.0042, paint("#8c3a35", { roughness: 0.4 }), 14);
    return head;
  };
  // An arm hangs from its shoulder. `elbow` and `hand` say how it is bent; the sleeve ends above the elbow.
  const arm = (parent, side, [ex, ey, ez], [hx, hy, hz], skin, shirt, at) => {
    const joint = group(parent, ...at), s = side;
    add(joint, mould([limb(0, 0, 0, s * ex * 0.75, ey * 0.75, ez * 0.75, 0.062, 0.056)], { step: 0.0135 }), shirt);
    add(joint, mould([limb(s * ex * 0.5, ey * 0.5, ez * 0.5, s * ex, ey, ez, 0.043, 0.038), limb(s * ex, ey, ez, s * hx, hy, hz, 0.039, 0.027), ball(s * hx + (hx - ex) * s * 0.18, hy + (hy - ey) * 0.18, hz + (hz - ez) * 0.18, 0.036, 0.042, 0.036)], { step: 0.0115, melt: 0.03 }), skin);
    return bake(joint);
  };
  const HOLD = [[0.05, -0.27, 0.03], [0.045, -0.35, 0.3]], WAVE = [[0.2, 0.08, 0.1], [0.24, 0.36, 0.13]], REST = [[0.06, -0.28, 0.0], [0.07, -0.53, 0.06]], RIDE = [[0.09, -0.21, 0.14], [0.075, -0.24, 0.43]];

  const courier = { skin: skinOf("#9a6544"), shirt: cloth(MARIGOLD), trousers: cloth("#2a3152"), shoe: paint("#f2f2f0", { roughness: 0.6 }) };
  const helmet = (head) => {
    add(head, mould([ball(0, 0.045, -0.008, 0.125, 0.125, 0.142)], { step: 0.0115, cut: [slab(0, -0.075, 0.1, 0.075, 0.105, 0.13, 0.04), slab(0, -0.16, 0, 0.3, 0.09, 0.3, 0.01)] }), lacquer(BLUE));
    add(head, new T.SphereGeometry(0.145, 32, 12, PI * 0.2, PI * 0.6, PI * 0.3, PI * 0.16), paint("#0c0f18", { roughness: 0.06, side: T.DoubleSide }), [0, 0.02, 0.012]).rotation.x = -0.25;
    for (const s of [-1, 1]) wire(head, [[s * 0.09, -0.03, 0.01], [s * 0.066, -0.085, 0.03], [0, -0.108, 0.045]], 0.0055, rubber, 12);
  };
  const shoes = (parent, material, list) => { for (const [x, y, z] of list) { add(parent, mould([ball(x, y + 0.05, z + 0.02, 0.046, 0.046, 0.08), ball(x, y + 0.038, z + 0.085, 0.045, 0.034, 0.068)], { step: 0.012, melt: 0.04, cut: [slab(x, y - 0.06, z, 0.2, 0.068, 0.3, 0.004)] }), material); box(parent, [0.085, 0.02, 0.255], paint("#e4e2dd"), [x, y + 0.012, z + 0.045], 0.009); } };
  const badge = picture(256, 96, (pen) => { pen.fillStyle = INK; pen.font = `800 56px ${FONT}`; pen.textAlign = "center"; pen.fillText("Dellivery", 128, 66); });
  badge.redraw();
  const rider = group(world), standing = group(rider), riding = group(rider);
  await rest();
  add(standing, mould([ball(0, 0.91, 0, 0.15, 0.1, 0.11), ...[-1, 1].flatMap((s) => [limb(s * 0.078, 0.87, 0, s * 0.09, 0.48, 0.02, 0.082, 0.062), limb(s * 0.09, 0.48, 0.02, s * 0.095, 0.1, 0, 0.062, 0.056)])], { step: 0.0145, melt: 0.035 }), courier.trousers);
  await rest();
  add(standing, mould([ball(0, 1.17, 0, 0.172, 0.2, 0.115), limb(-0.13, 1.345, -0.005, 0.13, 1.345, -0.005, 0.068), ball(0, 0.98, 0, 0.165, 0.13, 0.122), limb(0, 1.38, 0, 0, 1.42, 0, 0.066, 0.062)], { step: 0.0145, melt: 0.09, cut: [slab(0, 0.8, 0, 0.4, 0.09, 0.4, 0.01)] }), courier.shirt);
  sticker(standing, badge, 0.26, 0.0975, [0, 1.24, -0.123]).rotation.y = PI;
  shoes(standing, courier.shoe, [[-0.095, 0, 0], [0.095, 0, 0]]);
  helmet(face(standing, courier.skin, 1.56, 0.005));
  await rest();
  bake(standing);
  const holding = group(standing), done = group(standing);
  for (const s of [-1, 1]) arm(holding, s, ...HOLD, courier.skin, courier.shirt, [s * 0.185, 1.33, 0]);
  arm(done, -1, ...REST, courier.skin, courier.shirt, [-0.185, 1.33, 0]);
  const waving = arm(done, 1, ...WAVE, courier.skin, courier.shirt, [0.185, 1.33, 0]);
  await rest();
  add(riding, mould([ball(0, 0.09, 0, 0.15, 0.11, 0.14), ...[-1, 1].flatMap((s) => [limb(s * 0.08, 0.08, 0.04, s * 0.14, 0.06, 0.4, 0.085, 0.064), limb(s * 0.14, 0.06, 0.4, s * 0.12, -0.36, 0.34, 0.063, 0.054)])], { step: 0.0145, melt: 0.035 }), courier.trousers);
  await rest();
  add(riding, mould([ball(0, 0.35, 0.03, 0.172, 0.2, 0.118), limb(-0.13, 0.52, 0.06, 0.13, 0.52, 0.06, 0.068), ball(0, 0.17, 0, 0.165, 0.12, 0.128), limb(0, 0.55, 0.075, 0, 0.59, 0.08, 0.066, 0.062)], { step: 0.0145, melt: 0.09 }), courier.shirt);
  shoes(riding, courier.shoe, [[-0.12, -0.46, 0.34], [0.12, -0.46, 0.34]]);
  helmet(face(riding, courier.skin, 0.735, 0.1));
  for (const s of [-1, 1]) arm(riding, s, ...RIDE, courier.skin, courier.shirt, [s * 0.185, 0.505, 0.06]);
  await rest();
  bake(riding);

  const resident = group(world), her = { skin: skinOf("#a8714d"), kurta: cloth("#e23d6d"), hair: paint("#17100d", { roughness: 0.45, sheen: 0.6, sheenColor: "#6b4a3a" }) };
  await rest();
  add(resident, mould([limb(-0.07, 0.6, 0, -0.085, 0.08, 0.0, 0.085, 0.075), limb(0.07, 0.6, 0, 0.085, 0.08, 0.0, 0.085, 0.075)], { step: 0.0145 }), cloth("#fbf6ee"));
  await rest();
  add(resident, mould([ball(0, 1.13, 0.005, 0.15, 0.2, 0.11), limb(-0.11, 1.3, -0.005, 0.11, 1.3, -0.005, 0.062), limb(0, 0.98, 0, 0, 0.55, 0, 0.135, 0.205)], { step: 0.0145, melt: 0.1, cut: [slab(0, 0.3, 0, 0.5, 0.17, 0.5, 0.01)] }), her.kurta);
  wire(resident, [[-0.15, 0.72, 0.17], [-0.13, 1.1, 0.14], [-0.09, 1.34, 0.07], [0, 1.4, -0.075], [0.09, 1.34, 0.07], [0.12, 1.12, 0.14], [0.14, 0.86, 0.165]], 0.026, cloth("#ffd27a"), 60);
  shoes(resident, paint("#8a4b2a", { roughness: 0.6 }), [[-0.085, 0, 0], [0.085, 0, 0]]);
  const herHead = face(resident, her.skin, 1.51, 0.0);
  await rest();
  add(herHead, mould([ball(0, 0.038, -0.016, 0.096, 0.106, 0.102), ball(0, 0.03, -0.125, 0.052, 0.05, 0.045)], { step: 0.0095, melt: 0.03, cut: [ball(0, -0.03, 0.09, 0.084, 0.1, 0.085), slab(0, -0.14, 0.06, 0.12, 0.1, 0.09, 0.02)] }), her.hair);
  add(herHead, new T.SphereGeometry(0.0055, 10, 8), "#c0142f", [0, 0.045, 0.0925]);
  for (const s of [-1, 1]) { arm(resident, s, ...HOLD, her.skin, her.kurta, [s * 0.165, 1.29, 0]); add(herHead, new T.SphereGeometry(0.009, 12, 8), brass, [s * 0.09, -0.04, 0.0]); }
  await rest();
  bake(resident);

  await rest();
  // -- the phone, with a real conversation on it -------------------------------------------------------
  const phone = group(world, 0.1, 2.15, 3.9), metalEdge = paint("#8d94a6", { roughness: 0.24, metalness: 1 });
  const plateOf = (w, h, r) => { const s = new T.Shape(), x = w / 2, y = h / 2; s.moveTo(-x + r, -y); s.lineTo(x - r, -y); s.absarc(x - r, -y + r, r, -PI / 2, 0); s.lineTo(x, y - r); s.absarc(x - r, y - r, r, 0, PI / 2); s.lineTo(-x + r, y); s.absarc(-x + r, y - r, r, PI / 2, PI); s.lineTo(-x, -y + r); s.absarc(-x + r, -y + r, r, PI, PI * 1.5); return s; };
  const plank = (parent, w, h, r, depth, material, z, bevel = 0.012) => add(parent, new T.ExtrudeGeometry(plateOf(w - bevel * 2, h - bevel * 2, r), { depth: depth - bevel * 2, bevelSize: bevel, bevelThickness: bevel, bevelSegments: 5, curveSegments: 24 }), material, [0, 0, z + bevel]);
  plank(phone, 1.4, 2.8, 0.2, 0.13, metalEdge, -0.065, 0.024);
  plank(phone, 1.372, 2.772, 0.19, 0.012, paint("#05060a", { roughness: 0.08, clearcoat: 1 }), 0.061, 0.004);
  plank(phone, 1.36, 2.76, 0.19, 0.012, lacquer("#27356f", { roughness: 0.5, clearcoatRoughness: 0.3 }), -0.074, 0.004);
  for (const [y, h] of [[0.62, 0.3], [0.24, 0.3]]) box(phone, [0.025, h, 0.045], metalEdge, [-0.705, y, 0], 0.01);
  box(phone, [0.025, 0.42, 0.045], metalEdge, [0.705, 0.45, 0], 0.01);
  for (const [x, y] of [[0.38, 1.08], [0.38, 0.74], [0.1, 0.91]]) { rod(phone, 0.14, 0.05, metalEdge, [x, y, -0.09], [PI / 2, 0, 0]); rod(phone, 0.1, 0.055, paint("#07080c", { roughness: 0.05, clearcoat: 1 }), [x, y, -0.092], [PI / 2, 0, 0]); }
  await rest();
  bake(phone);
  const screen = picture(640, 1300, (pen, chat) => {
    pen.save(); pen.beginPath(); pen.roundRect(0, 0, 640, 1300, 82); pen.clip();
    pen.fillStyle = "#eef1fa"; pen.fillRect(0, 0, 640, 1300);
    pen.fillStyle = "#ffffff"; pen.fillRect(0, 0, 640, 218);
    pen.fillStyle = INK; pen.textAlign = "left"; pen.font = `650 32px ${FONT}`; pen.fillText("9:41", 58, 62);
    pen.fillRect(540, 38, 44, 22); pen.fillStyle = "#05060a"; pen.beginPath(); pen.roundRect(230, 26, 180, 50, 25); pen.fill();
    pen.fillStyle = BLUE; pen.beginPath(); pen.roundRect(44, 110, 78, 78, 20); pen.fill();
    pen.fillStyle = MARIGOLD; pen.beginPath(); pen.roundRect(64, 132, 38, 34, 5); pen.fill();
    pen.fillStyle = INK; pen.font = `700 46px ${FONT}`; pen.fillText("Dellivery", 146, 165);
    pen.font = `500 40px ${FONT}`;
    const blocks = chat.map(([mine, text]) => ({ mine, rows: lines(pen, text, 430) }));
    const tall = (b) => b.rows.length * 52 + 44;
    let y = min(262, 1240 - blocks.reduce((sum, b) => sum + tall(b) + 22, 0)); // a long chat shows its end
    pen.beginPath(); pen.rect(0, 220, 640, 1080); pen.clip();
    for (const b of blocks) {
      const wide = max(...b.rows.map((row) => pen.measureText(row).width)) + 60, x = b.mine ? 600 - wide : 40;
      pen.fillStyle = b.mine ? BLUE : "#ffffff";
      pen.beginPath(); pen.roundRect(x, y, wide, tall(b), b.mine ? [30, 8, 30, 30] : [8, 30, 30, 30]); pen.fill();
      pen.fillStyle = b.mine ? "#ffffff" : INK;
      b.rows.forEach((line, n) => pen.fillText(line, x + 30, y + 58 + n * 52));
      y += tall(b) + 22;
    }
    pen.restore();
  });
  const SAMPLE = [[false, "Hi Asha, we could not reach you today. When should we come again?"], [true, "kal shaam ko bhej do"], [false, "Please confirm: tomorrow, evening. Haan ya nahi?"]];
  screen.redraw(SAMPLE);
  const lit = new T.MeshBasicMaterial({ map: screen, transparent: true });
  add(phone, new T.PlaneGeometry(1.32, 2.681), lit, [0, 0, 0.0745], { cast: false, receive: false });
  const cover = new T.MeshStandardMaterial({ color: "#000000", roughness: 0.05, transparent: true, blending: T.AdditiveBlending, depthWrite: false, envMapIntensity: 0.7 });
  add(phone, new T.ExtrudeGeometry(plateOf(1.3, 2.66, 0.17), { depth: 0.001, bevelEnabled: false, curveSegments: 24 }), cover, [0, 0, 0.078], { cast: false, receive: false }); // the glass over it
  const WORDS = [["tomorrow evening", -1.1, 1.02, 0.35, WHITE, INK], ["कल शाम को", 1.24, 0.66, 0.5, BLUE, WHITE], ["நாளை மாலை", -1.12, -0.62, 0.6, MARIGOLD, INK], ["kal shaam ko", 1.24, -0.9, 0.3, WHITE, INK]];
  const glowing = []; // what has to stay readable at night
  const bubbles = WORDS.map(([text, x, y, z, color, ink]) => {
    const bubble = group(phone, x, y, z), words = picture(512, 160, (pen) => { pen.fillStyle = ink; pen.textAlign = "center"; pen.font = `600 58px ${FONT}`; pen.fillText(text, 256, 99); });
    words.redraw();
    const candy = new T.MeshPhysicalMaterial({ color, roughness: 0.3, clearcoat: 1, clearcoatRoughness: 0.05, emissive: color, emissiveIntensity: 0 });
    glowing.push(candy);
    plank(bubble, 1.3, 0.44, 0.17, 0.11, candy, -0.11, 0.035);
    glowing.push(sticker(bubble, words, 1.24, 0.3875, [0, 0, 0.0035], { roughness: 0.3, emissive: "#ffffff", emissiveMap: words, emissiveIntensity: 0 }).material);
    return bubble;
  });

  await rest();
  // -- the calendar: a cover board, a pad of paper and a wire through both ---------------------------------------
  const calendar = group(world, 0.1, 2.05, 3.8), paper = new T.MeshStandardMaterial({ color: "#fbfaf7", roughness: 0.95, emissive: "#fbfaf7", emissiveIntensity: 0 });
  glowing.push(paper);
  plank(calendar, 1.98, 2.2, 0.05, 0.05, paint("#1d2f86", { of: "cloth", bump: 0.6, roughness: 0.7 }), -0.11);
  for (let n = 0; n < 9; n += 1) add(calendar, new T.PlaneGeometry(1.88, 2.06), paper, [sin(n * 2.3) * 0.005, -0.02 - n * 0.0035, -0.052 + n * 0.0075], { cast: n === 8 });
  box(calendar, [1.88, 0.42, 0.012], new T.MeshPhysicalMaterial({ color: BLUE, roughness: 0.35, clearcoat: 0.8, clearcoatRoughness: 0.2 }), [0, 0.8, 0.016], 0.005);
  for (let n = 0; n < 17; n += 1) for (const d of [-0.012, 0.012]) add(calendar, new T.TorusGeometry(0.062, 0.0075, 8, 24), chrome, [-0.84 + n * 0.105 + d, 1.055, -0.015], { receive: false }).rotation.y = PI / 2;
  await rest();
  bake(calendar);
  const page = (name, number_, slot = "") => picture(512, 440, (pen, title = name, date = number_, time_ = slot) => {
    pen.fillStyle = "#fbfaf7"; pen.fillRect(0, 0, 512, 440);
    pen.textAlign = "center"; pen.fillStyle = BLUE; pen.font = `700 62px ${FONT}`; pen.fillText(title, 256, 78);
    pen.fillStyle = INK; pen.font = `800 236px ${FONT}`; pen.fillText(date, 256, 292);
    pen.font = `600 54px ${FONT}`; pen.fillText(time_, 256, 380);
  });
  const chosen = page(day.name, day.number, day.slot || "evening");
  chosen.redraw();
  const sheetOf = (map, more) => new T.MeshStandardMaterial({ map, roughness: 0.95, emissive: "#ffffff", emissiveMap: map, emissiveIntensity: 0, side: T.DoubleSide, ...more });
  const chosenPaper = sheetOf(chosen);
  glowing.push(chosenPaper);
  add(calendar, new T.PlaneGeometry(1.86, 1.598), chosenPaper, [0, -0.215, 0.0125], { cast: false });
  const leaves_ = [0, 1].map((n) => { // the pages that turn over, and bend while they do
    const leaf = group(calendar, 0, 0.585, 0.016 + (2 - n) * 0.004), old = page("missed", "✕", "nobody home"), material = sheetOf(old);
    if (n) old.redraw("", "", ""); else old.redraw();
    glowing.push(material);
    leaf.sheet = new T.PlaneGeometry(1.86, 1.598, 1, 20).translate(0, -0.799, 0);
    leaf.flat = leaf.sheet.attributes.position.array.slice();
    add(leaf, leaf.sheet, material);
    return leaf;
  });
  const stamp = group(calendar, 0.86, 0.5, 0.12);
  for (const [r, depth, material] of [[0.32, 0.05, paint("#e2b04a", { roughness: 0.2, metalness: 1 })], [0.285, 0.064, lacquer("#12924f")]]) { const coin = add(stamp, new T.CylinderGeometry(r - 0.008, r, depth, 56), material); coin.rotation.x = PI / 2; }
  const tick = new T.Shape();
  tick.moveTo(-0.17, 0.0); tick.lineTo(-0.05, -0.13); tick.lineTo(0.18, 0.12); tick.lineTo(0.12, 0.18); tick.lineTo(-0.05, -0.02); tick.lineTo(-0.11, 0.06); tick.closePath();
  add(stamp, new T.ExtrudeGeometry(tick, { depth: 0.012, bevelSize: 0.006, bevelThickness: 0.006, bevelSegments: 3 }), lacquer(WHITE), [0, 0, 0.035]);

  await rest();
  // -- light: a clear morning, and the blue hour after sunset ----------------------------------------------------
  const FROM = [-7.5, 8.2, 8.0];
  await rest();
  const skies = [sky(renderer, { top: "#5b97e8", middle: "#a9cdf6", horizon: "#ffe6d6", ground: "#b39c86", sun: "#fff0d8", strength: 60, at: FROM }),
    sky(renderer, { top: "#0c1a4d", middle: "#27408f", horizon: "#d9688a", ground: "#2b2740", sun: "#a9bcff", strength: 7, at: FROM })];
  const sun = new T.DirectionalLight("#fff0d6", 3);
  sun.position.set(...FROM);
  sun.castShadow = true;
  sun.shadow.mapSize.set(large ? 3072 : 1536, large ? 3072 : 1536);
  Object.assign(sun.shadow.camera, { left: -6.6, right: 6.6, top: 5.6, bottom: -5.2, near: 3, far: 24 });
  sun.shadow.bias = -0.0003;
  sun.shadow.normalBias = 0.018;
  sun.shadow.radius = 3.2;
  scene.add(sun);
  const DAY = new T.Color("#ffe9c8"), NIGHT = new T.Color("#8fa6ff");

  // -- the story: everything's place follows from `at`, forwards and backwards --------------------------
  let at = 0, target = 0, dark_ = night ? 1 : 0, darkTarget = dark_, focus = null, time = 0, tiltX = 0, tiltY = 0, pointer = [0, 0], wide = true;
  const LOW = -0.055; // the road lies a little lower than the pavement
  function pose() {
    const leaving = during(1.15, 1.75, at), returns = during(3.05, 3.55, at), arrived = during(3.5, 3.95, at);
    const back = during(0.45, 0.95, at) * (1 - during(3.45, 3.7, at)); // 0: at the door, 1: on the scooter
    const idle = still ? 0 : 1;

    // The scooter goes off to the left, and comes back from the right.
    const x = at < 2.6 ? mix(2.3, -5.2, leaving) : mix(6.0, 2.95, returns);
    scooter.position.x = x;
    scooter.rotation.y = PI; // it drives to the left
    scooter.scale.setScalar(max(0.001, 1 - during(3.9, 4.9, Math.abs(x))));
    const rolling = leaving * (1 - leaving) + returns * (1 - returns);
    scooter.position.y = LOW + rolling * 0.05 * Math.abs(sin(time * 17)) * idle;
    scooter.rotation.z = rolling * 0.1 * idle;
    for (const wheel of wheels) wheel.rotation.z = x * 5;
    const size = scooter.scale.x;

    // The courier carries the parcel to the door, then rides off with it.
    const seat = [x + 0.24 * size, 0.79 * size + scooter.position.y, 3.5], foot = [mix(0.52, 1.3, arrived), 0, mix(1.5, 1.72, arrived)], mounted = back > 0.5, breath = sin(time * 1.9) * 0.006 * idle;
    const reach = [0, 1, 2].map((n) => mix(foot[n], seat[n], back));
    rider.position.set(reach[0], reach[1] + hop(back, 0.42) * (mounted ? 1 : 0.6), reach[2]);
    rider.rotation.y = mix(mix(-2.25, -2.0, arrived), -PI / 2, back);
    rider.scale.set(1, 1 + breath, 1).multiplyScalar(max(0.001, mix(1, size, back)));
    standing.visible = !mounted;
    riding.visible = mounted;
    const gave = arrived > 0.45;
    holding.visible = !gave;
    done.visible = gave;
    waving.rotation.z = sin(time * 6) * 0.16 * idle - 0.05;

    // The parcel: in the courier's hands, on the rack, and at last with the person who ordered it.
    const turn = rider.rotation.y, hands = [rider.position.x + sin(turn) * 0.42, 1.12, rider.position.z + cos(turn) * 0.42];
    const open = during(3.55, 3.9, at), step = mix(-0.35, 0.36, open), rack = [x + 0.84 * size, 1.065 * size + scooter.position.y, 3.5], given = [sin(0.3) * 0.4 + 0.02, 1.26, step + cos(0.3) * 0.4];
    const goal = [0, 1, 2].map((n) => mix(mix(hands[n], rack[n], back), given[n], arrived));
    parcel.position.set(goal[0], goal[1] + hop(back, 0.5) + hop(arrived, 0.18), goal[2]);
    parcel.rotation.y = mix(mix(turn, -PI / 2, back), 0.3, arrived);
    parcel.scale.setScalar(max(0.001, mix(1, size, back)));

    // The door stays shut until the second visit.
    door.rotation.y = -open * 1.95;
    inside.emissiveIntensity = open * mix(0.35, 0.8, dark_);
    home.intensity = open * mix(1.2, 5, dark_);
    curtain.emissiveIntensity = during(3.1, 3.5, at) * mix(0.16, 0.6, dark_) + dark_ * 0.1;
    const note = during(0.55, 0.9, at) * (1 - during(3.0, 3.2, at));
    missed.scale.setScalar(max(0.001, note));
    missed.rotation.z = -0.07 + (1 - note) * 0.6;
    resident.position.set(0.02, 0.18, step);
    resident.rotation.y = 0.3;
    resident.scale.set(1, 1 - breath, 1);
    resident.visible = open > 0.02;

    // The phone, then the calendar, rise in front of the house.
    const talk = during(1.35, 1.85, at) * (1 - during(2.3, 2.65, at));
    phone.visible = talk > 0.002;
    phone.position.y = mix(-2.6, 2.2, talk) + sin(time * 1.1) * 0.03 * idle;
    phone.rotation.set(-0.04 + tiltY * 0.14, mix(2.6, -0.16, talk) + tiltX * 0.3 + sin(time * 0.6) * 0.03 * idle, mix(-0.3, 0.02, talk));
    phone.scale.setScalar(wide ? 1 : 0.86);
    bubbles.forEach((bubble, n) => {
      const out = focus === null ? during(1.6 + n * 0.08, 1.86 + n * 0.08, at) : 0; // not over the visitor's own conversation
      bubble.scale.setScalar(max(0.001, out * (wide ? 1 : 0.8)));
      bubble.position.set(WORDS[n][1] * mix(0.3, wide ? 1 : 0.72, out), WORDS[n][2] + sin(time * 1.3 + n * 1.7) * 0.04 * idle, WORDS[n][3] + 0.2);
      bubble.rotation.set(sin(time * 0.9 + n) * 0.04 * idle, -WORDS[n][1] * 0.14, 0);
    });
    const book = during(2.35, 2.8, at) * (1 - during(3.15, 3.45, at));
    calendar.visible = book > 0.002;
    calendar.position.y = mix(-2.4, 2.1, book) + sin(time * 1.1 + 1) * 0.028 * idle;
    calendar.rotation.set(-0.05 + tiltY * 0.14, mix(-1.4, 0.2, book) + tiltX * 0.3, mix(0.25, -0.02, book));
    leaves_.forEach((leaf, n) => {
      const turned_ = during(2.62 + n * 0.1, 2.84 + n * 0.1, at), bend = sin(turned_ * PI) * 1.15, p = leaf.sheet.attributes.position;
      leaf.rotation.x = -turned_ * 2.95;
      leaf.visible = turned_ < 0.98;
      if (leaf.bend !== bend) { // paper follows its upper edge a little later
        for (let i = 0; i < p.count; i += 1) { const far = -leaf.flat[i * 3 + 1] / 1.598, a = bend * far; p.setXYZ(i, leaf.flat[i * 3], leaf.flat[i * 3 + 1] * cos(a * 0.6), far * sin(a) * -0.8); }
        p.needsUpdate = true;
        leaf.sheet.computeVertexNormals();
        leaf.bend = bend;
      }
    });
    const mark = focus === null ? during(2.9, 2.99, at) : 0; // a visitor's try books nothing, so it gets no stamp
    stamp.visible = mark > 0.01;
    stamp.scale.setScalar(mix(2.1, 1, mark));
    stamp.position.z = mix(0.9, 0.06, mark);

    [...plants, climber].forEach((one, n) => { one.rotation.z = sin(time * 0.9 + n) * (one === climber ? 0.003 : 0.014) * idle; });

    // Day and night.
    scene.environment = skies[dark_ > 0.5 ? 1 : 0];
    scene.environmentIntensity = dark_ > 0.5 ? mix(0.35, 0.62, dark_ * 2 - 1) : mix(1.0, 0.5, dark_ * 2);
    sun.color.lerpColors(DAY, NIGHT, dark_);
    sun.intensity = mix(3.9, 0.75, dark_);
    bulb.emissiveIntensity = mix(0.05, 5, dark_);
    halo.opacity = dark_ * 0.85;
    halo.visible = dark_ > 0.02;
    for (const material of glowing) material.emissiveIntensity = mix(0, 0.42, dark_);
    lit.color.setScalar(mix(1.5, 1.0, dark_));
    street.intensity = dark_ * 26;
    porchLight.intensity = dark_ * 5;
    headlight.emissiveIntensity = mix(0.1, 4, dark_);
    beam.intensity = dark_ * 6 * size;

    // The camera.
    const from = VIEWS[min(3, Math.floor(at))], next = VIEWS[min(4, Math.floor(at) + 1)], t = during(0, 1, at - min(3, Math.floor(at)));
    const eye = from.eye.map((v, n) => mix(v, next.eye[n], t)), to = from.to.map((v, n) => mix(v, next.to[n], t));
    const far = wide ? 1 : 1.22 + during(1.3, 1.8, at) * 0.3 - during(3.0, 3.5, at) * 0.3;
    camera.position.set(to[0] + (eye[0] - to[0]) * far + tiltX * 1.3, to[1] + (eye[1] - to[1]) * far - tiltY * 0.7, to[2] + (eye[2] - to[2]) * far);
    camera.lookAt(...to);
  }

  // -- drawing: only while it can be seen, and more simply on a slow machine -----------------------------
  let visible = true, covered = false, ready = false, last = 0, request = 0, slow = 0, simple = !large, quality = min(devicePixelRatio || 1, 1.75);
  if (simple) glass.simple();
  function resize() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    wide = w >= 900;
    renderer.setPixelRatio(quality);
    renderer.setSize(w, h, false);
    glass.size(w, h, quality);
    camera.aspect = w / h;
    // The words stand on the left, or on a phone below, so the scene moves out of their way.
    camera.setViewOffset(w, h, wide ? -w * 0.21 : 0, wide ? 0 : h * 0.2, w, h);
    camera.updateProjectionMatrix();
  }
  function draw() {
    if (!ready) return; // a first picture before everything is loaded would freeze the page
    pose();
    glass.draw();
  }
  function frame(now) {
    request = 0;
    const passed = min(0.05, (now - last) / 1000 || 0.016);
    const gap = now - last; // over three seconds: nobody was looking
    slow = gap > 45 && gap < 3000 ? slow + (gap > 400 ? 8 : 1) : max(0, slow - 1);
    last = now;
    if (slow > 25 && (!simple || quality > 0.8)) { // it cannot keep up: first without the soft contact shadows, then fewer pixels, then no shadows
      if (!simple) { simple = true; glass.simple(); } else {
        quality = max(0.75, quality * 0.7);
        if (quality < 1) sun.castShadow = false;
      }
      slow = 0;
      resize();
    }
    time += passed;
    const ease = 1 - Math.exp(-passed * 4.2), wanted = focus ?? target;
    at += (wanted - at) * ease;
    dark_ += (darkTarget - dark_) * ease;
    tiltX += (pointer[0] - tiltX) * ease;
    tiltY += (pointer[1] - tiltY) * ease;
    draw();
    again();
  }
  const again = () => { if (!request && ready && visible && !covered && !document.hidden && !still) request = requestAnimationFrame(frame); };
  const now = () => { if (still) { at = focus ?? target; dark_ = darkTarget; draw(); } else again(); };

  new ResizeObserver(() => { resize(); draw(); }).observe(canvas);
  new IntersectionObserver(([seen]) => { visible = seen.isIntersecting; now(); }).observe(canvas);
  document.addEventListener("visibilitychange", now);
  if (matchMedia("(hover: hover)").matches) addEventListener("pointermove", (event) => {
    pointer = [event.clientX / innerWidth - 0.5, event.clientY / innerHeight - 0.5];
  }, { passive: true });
  resize();
  pose();
  await glass.ready();
  await rest();
  ready = true;
  draw();
  again();

  return {
    go(place) { target = place; now(); },
    cover(yes) { if (yes !== covered) { covered = yes; now(); } }, // the rest of the page lies over it
    // While a visitor tries the agent, the scene shows their conversation, wherever the page is scrolled.
    show(place) { focus = place; now(); },
    chat(messages) { screen.redraw(messages.length ? messages : SAMPLE); now(); },
    date(name, number_, slot) { chosen.redraw(name, number_, slot); now(); },
    night(yes) { darkTarget = yes ? 1 : 0; now(); },
    draw,
  };
}
