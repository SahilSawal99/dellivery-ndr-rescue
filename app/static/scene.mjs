// The front page's 3D scene: a doorstep, a courier and a parcel. Everything in it is built here from simple shapes;
// three.mjs (three.js, MIT licence) draws it. `at` runs from 0 to 4, one number for each part of the story in home.html.
const KRAFT = "#c98d50", AMBER = "#f59e0b", INK = "#2a2521", CREAM = "#ffe9cf", TEAL = "#1c6b62", LEAF = "#4f7f3a", WHITE = "#fff8ee";
const FONT = '"Anek Latin", "Anek Devanagari", "Anek Tamil", sans-serif';
const { min, max, sin, cos, PI } = Math;
const mix = (a, b, t) => a + (b - a) * t;
const during = (from, to, x) => { const t = min(1, max(0, (x - from) / (to - from))); return t * t * (3 - 2 * t); }; // 0 before, 1 after, soft between
const hop = (t, height) => sin(t * PI) * height;

// Where the camera stands and looks, for each part of the story.
const VIEWS = [
  { eye: [10.6, 7.4, 16.4], to: [0.25, 1.05, 0.8] },
  { eye: [3.1, 3.3, 14.8], to: [0.5, 1.5, 0.4] },
  { eye: [1.5, 2.7, 13.6], to: [0.1, 2.05, 3.0] },
  { eye: [-2.2, 3.2, 14.0], to: [-0.3, 1.95, 3.0] },
  { eye: [2.2, 4.1, 14.8], to: [0.45, 1.4, 0.7] },
];

export function mount(T, canvas, { night = false, still = false, day = { name: "FRI", number: "25" } } = {}) {
  const renderer = new T.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: "low-power" });
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFShadowMap;
  renderer.toneMapping = T.NeutralToneMapping;
  const scene = new T.Scene(), camera = new T.PerspectiveCamera(27, 1, 0.5, 60), world = new T.Group();
  scene.add(world);

  // -- small helpers -------------------------------------------------------------------------------
  const paints = new Map();
  const paint = (color, more = {}) => {
    const key = color + JSON.stringify(more);
    if (!paints.has(key)) paints.set(key, new T.MeshStandardMaterial({ color, roughness: 0.82, ...more }));
    return paints.get(key);
  };
  const add = (parent, shape, material, [x, y, z] = [0, 0, 0], { cast = true, receive = true } = {}) => {
    const mesh = new T.Mesh(shape, typeof material === "string" ? paint(material) : material);
    mesh.position.set(x, y, z);
    mesh.castShadow = cast;
    mesh.receiveShadow = receive;
    parent.add(mesh);
    return mesh;
  };
  const glowing = []; // what has to stay readable at night
  const glows = (color, map = null) => {
    const material = new T.MeshStandardMaterial({ color: map ? "#fff" : color, map, transparent: !!map, emissive: map ? "#fff" : color, emissiveMap: map, emissiveIntensity: 0, roughness: 0.85 });
    glowing.push(material);
    return material;
  };
  const box = (parent, [w, h, d], material, at, round = 0.05) =>
    add(parent, new T.RoundedBoxGeometry(w, h, d, 3, min(round, w / 2.1, h / 2.1, d / 2.1)), material, at);
  // A flat shape with round corners, for a speech bubble.
  const pill = (parent, w, h, material) => {
    const shape = new T.Shape(), x = w / 2, y = h / 2, r = h * 0.48;
    shape.moveTo(-x + r, -y); shape.lineTo(x - r, -y); shape.absarc(x - r, -y + r, r, -PI / 2, 0); shape.absarc(x - r, y - r, r, 0, PI / 2);
    shape.lineTo(-x + 0.07, y); shape.absarc(-x + 0.07, y - 0.07, 0.07, PI / 2, PI); shape.lineTo(-x, -y + r); shape.absarc(-x + r, -y + r, r, PI, PI * 1.5);
    return add(parent, new T.ExtrudeGeometry(shape, { depth: 0.05, bevelSize: 0.02, bevelThickness: 0.02, bevelSegments: 4, curveSegments: 20 }), material, [0, 0, -0.05]);
  };
  const rod = (parent, radius, length, material, at, turn = [0, 0, 0]) => {
    const mesh = add(parent, new T.CylinderGeometry(radius, radius, length, 20), material, at);
    mesh.rotation.set(...turn);
    return mesh;
  };
  const group = (parent, x = 0, y = 0, z = 0) => { const g = new T.Group(); g.position.set(x, y, z); parent.add(g); return g; };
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
    add(parent, new T.PlaneGeometry(w, h), new T.MeshStandardMaterial({ map: texture, transparent: true, roughness: 0.9, ...more }), at, { cast: false });
  const lines = (pen, text, width) => {
    const found = [""];
    for (const word of text.split(" ")) {
      const longer = `${found.at(-1)} ${word}`.trim();
      if (pen.measureText(longer).width > width && found.at(-1)) found.push(word);
      else found[found.length - 1] = longer;
    }
    return found;
  };

  // -- the ground ----------------------------------------------------------------------------------
  const island = group(world);
  box(island, [8.3, 0.7, 7.7], "#ecd6ae", [0.2, -0.36, 1.25], 0.34);
  box(island, [8.32, 0.3, 7.72], "#c08f62", [0.2, -0.72, 1.25], 0.14);
  box(island, [8.32, 0.05, 1.75], "#6a6865", [0.2, 0, 3.75], 0.02);
  for (let x = -3.4; x <= 4; x += 1.3) box(island, [0.62, 0.02, 0.08], WHITE, [x, 0.03, 3.75], 0.008);
  box(island, [8.32, 0.12, 0.22], "#f6ecdc", [0.2, 0.04, 2.76], 0.04);
  const rangoli = picture(512, 512, (pen) => {
    pen.translate(256, 256);
    for (let ring = 0; ring < 3; ring += 1) for (let n = 0; n < 8; n += 1) {
      pen.save();
      pen.rotate((n * PI) / 4 + (ring * PI) / 8);
      pen.fillStyle = ["#c2413b", "#fff8ee", "#f59e0b"][ring];
      pen.beginPath();
      pen.ellipse(0, 190 - ring * 58, 34 - ring * 6, 52 - ring * 9, 0, 0, PI * 2);
      pen.fill();
      pen.restore();
    }
    pen.fillStyle = "#fff8ee";
    pen.beginPath(); pen.arc(0, 0, 26, 0, PI * 2); pen.fill();
    pen.setTransform(1, 0, 0, 1, 0, 0);
  });
  rangoli.redraw();
  sticker(island, rangoli, 1.25, 1.25, [0, 0.012, 2.0]).rotation.x = -PI / 2;

  // -- the house: a flat roof with a water tank, and one door --------------------------------------
  const house = group(world, 0, 0, -0.9);
  box(house, [4.7, 3.15, 2.6], CREAM, [-0.35, 1.57, -0.35], 0.06);
  box(house, [4.95, 0.2, 2.85], "#e9b98a", [-0.35, 3.2, -0.35], 0.05);
  box(house, [4.95, 0.42, 0.12], CREAM, [-0.35, 3.46, 1.0], 0.04);
  box(house, [0.12, 0.42, 2.7], CREAM, [2.06, 3.46, -0.35], 0.04);
  box(house, [4.72, 0.5, 0.1], "#c8674a", [-0.35, 0.25, 0.96], 0.03);
  const tank = group(house, -1.7, 3.3, -0.5);
  rod(tank, 0.48, 0.85, "#2d2b2a", [0, 0.6, 0]);
  rod(tank, 0.5, 0.05, "#2d2b2a", [0, 0.42, 0]);
  rod(tank, 0.5, 0.05, "#2d2b2a", [0, 0.72, 0]);
  add(tank, new T.CylinderGeometry(0.2, 0.46, 0.18, 20), "#2d2b2a", [0, 1.1, 0]);
  box(house, [1.55, 0.16, 0.9], "#e8d8c2", [0, 0.08, 1.4], 0.03);
  box(house, [1.9, 0.09, 0.95], "#c8674a", [0, 2.62, 1.32], 0.04).rotation.x = 0.14; // the awning
  box(house, [1.32, 2.36, 0.1], WHITE, [0, 1.33, 0.95], 0.03);
  const inside = add(house, new T.PlaneGeometry(1.06, 2.1), new T.MeshStandardMaterial({ color: "#3b2a1d", emissive: "#ffb45a", emissiveIntensity: 0 }), [0, 1.24, 1.006], { cast: false });
  const door = group(house, -0.53, 0.18, 1.04);
  box(door, [1.06, 2.12, 0.07], TEAL, [0.53, 1.06, 0], 0.02);
  for (const [x, y, h] of [[0.29, 1.5, 0.78], [0.77, 1.5, 0.78], [0.29, 0.55, 0.7], [0.77, 0.55, 0.7]]) box(door, [0.36, h, 0.03], "#237d72", [x, y, 0.035], 0.015);
  add(door, new T.SphereGeometry(0.045, 16, 12), paint("#e9b44c", { metalness: 0.6, roughness: 0.3 }), [0.95, 1.03, 0.08]);
  const missed = group(door, 0.53, 1.35, 0.09);
  const missedNote = picture(256, 180, (pen) => {
    pen.fillStyle = "#fff8ee"; pen.beginPath(); pen.roundRect(4, 4, 248, 172, 14); pen.fill();
    pen.fillStyle = "#b3263a"; pen.font = `800 50px ${FONT}`; pen.textAlign = "center"; pen.fillText("Missed", 128, 76);
    pen.fillStyle = INK; pen.font = `600 32px ${FONT}`; pen.fillText("nobody home", 128, 124);
  });
  missedNote.redraw();
  sticker(missed, missedNote, 0.62, 0.436, [0, 0, 0], { side: 2 });
  const glass = new T.MeshStandardMaterial({ color: "#51626b", emissive: "#ffb75e", emissiveIntensity: 0, roughness: 0.25 });
  const window_ = (x) => {
    box(house, [1.02, 1.12, 0.1], WHITE, [x, 1.72, 0.95], 0.03);
    box(house, [0.84, 0.94, 0.06], glass, [x, 1.72, 0.99], 0.02);
    for (const bar of [-0.21, 0, 0.21]) rod(house, 0.016, 0.94, WHITE, [x + bar, 1.72, 1.05]);
    box(house, [1.16, 0.08, 0.26], "#e8d8c2", [x, 1.12, 1.05], 0.03);
  };
  window_(-1.68);
  window_(1.42);

  const bush = (x, z, size, blossom) => {
    const plant = group(world, x, 0, z);
    add(plant, new T.CylinderGeometry(0.2 * size, 0.14 * size, 0.32 * size, 18), "#b9583a", [0, 0.16 * size, 0]);
    for (const [a, b, c, r] of [[0, 0.62, 0, 0.32], [0.2, 0.5, 0.08, 0.22], [-0.2, 0.52, -0.04, 0.23], [0.05, 0.82, 0.02, 0.2]])
      add(plant, new T.IcosahedronGeometry(r * size, 1), paint(LEAF, { flatShading: true }), [a * size, b * size, c * size]);
    if (blossom) for (let n = 0; n < 9; n += 1) add(plant, new T.IcosahedronGeometry(0.06 * size, 0), paint(blossom, { flatShading: true }),
      [cos(n * 2.4) * 0.3 * size, (0.5 + (n % 4) * 0.12) * size, (0.1 + sin(n * 2.4) * 0.26) * size]);
    return plant;
  };
  const plants = [bush(-1.15, 1.0, 0.95, "#d6417e"), bush(1.12, 0.95, 0.85), bush(2.55, 0.35, 1.5, "#d6417e"), bush(-3.05, 0.75, 1.15)];

  const lamp = group(world, 3.75, 0, 2.35);
  rod(lamp, 0.05, 3.5, INK, [0, 1.75, 0]);
  rod(lamp, 0.04, 0.8, INK, [-0.36, 3.46, 0], [0, 0, PI / 2]);
  const bulb = new T.MeshStandardMaterial({ color: WHITE, emissive: "#ffcf87", emissiveIntensity: 0 });
  box(lamp, [0.4, 0.09, 0.2], bulb, [-0.7, 3.4, 0], 0.04);
  const lampLight = new T.PointLight("#ffd3a0", 0, 9, 1.7);
  lampLight.position.set(3.0, 3.2, 2.4);
  const homeLight = new T.PointLight("#ffcf9a", 0, 6, 1.6);
  homeLight.position.set(0, 1.5, 0.9);
  world.add(lampLight, homeLight);

  // -- the scooter ---------------------------------------------------------------------------------
  const scooter = group(world, 2.3, 0, 3.5);
  const side = new T.Shape();
  side.moveTo(-0.86, 0.42); side.bezierCurveTo(-0.95, 0.85, -0.6, 0.98, -0.1, 0.9); side.lineTo(-0.02, 0.42);
  side.lineTo(0.42, 0.36); side.lineTo(0.62, 1.12); side.lineTo(0.76, 1.08); side.lineTo(0.62, 0.26); side.lineTo(-0.3, 0.2); side.closePath();
  const shell = new T.ExtrudeGeometry(side, { depth: 0.36, bevelEnabled: true, bevelSize: 0.06, bevelThickness: 0.06, bevelSegments: 5, curveSegments: 20 });
  add(scooter, shell, paint("#c2413b", { roughness: 0.35 }), [0, 0, -0.18]);
  box(scooter, [0.86, 0.14, 0.38], INK, [-0.46, 1.0, 0], 0.07);
  const wheels = [-0.6, 0.82].map((x) => {
    const wheel = group(scooter, x, 0.25, 0);
    add(wheel, new T.TorusGeometry(0.19, 0.075, 12, 28), INK);
    rod(wheel, 0.13, 0.1, "#d8d2c8", [0, 0, 0], [PI / 2, 0, 0]);
    box(wheel, [0.22, 0.03, 0.12], "#8d877d", [0, 0, 0], 0.01);
    return wheel;
  });
  add(scooter, new T.SphereGeometry(0.27, 20, 12, 0, PI * 2, 0, PI / 2), paint("#c2413b", { roughness: 0.35 }), [0.82, 0.3, 0]);
  rod(scooter, 0.035, 0.5, INK, [0.66, 1.22, 0], [0, 0, 0.2]);
  rod(scooter, 0.03, 0.68, INK, [0.6, 1.42, 0], [PI / 2, 0, 0]);
  const headlight = new T.MeshStandardMaterial({ color: WHITE, emissive: "#ffe2a8", emissiveIntensity: 0.2 });
  add(scooter, new T.SphereGeometry(0.1, 18, 12), headlight, [0.76, 1.2, 0]);
  const beam = new T.PointLight("#ffe2a8", 0, 4, 1.6);
  beam.position.set(1.4, 0.9, 0);
  scooter.add(beam);
  box(scooter, [0.62, 0.07, 0.56], INK, [-0.72, 1.1, 0], 0.03); // the rack that carries the parcel

  // -- the parcel ----------------------------------------------------------------------------------
  const parcel = group(world);
  const crate = group(parcel, 0, 0.27, 0);
  box(crate, [0.68, 0.54, 0.54], KRAFT, [0, 0, 0], 0.025);
  box(crate, [0.69, 0.55, 0.13], AMBER, [0, 0, 0], 0.02);
  const label = picture(256, 192, (pen) => {
    pen.fillStyle = "#fff8ee"; pen.fillRect(0, 0, 256, 192);
    pen.fillStyle = INK; pen.font = `800 38px ${FONT}`; pen.fillText("Dellivery", 18, 48);
    for (let x = 18, n = 0; x < 236; n += 1) { const w = 3 + ((n * 7) % 5) * 2; pen.fillRect(x, 70, w, 70); x += w + 4 + (n % 3) * 2; }
    pen.font = `600 24px ${FONT}`; pen.fillText("COD  ₹399", 18, 174);
  });
  label.redraw();
  sticker(crate, label, 0.26, 0.195, [-0.18, 0.1, 0.2725]);

  // -- two people ----------------------------------------------------------------------------------
  const person = ({ shirt, trousers, skin, helmet, hair }) => {
    const body = group(world);
    for (const x of [-0.1, 0.1]) add(body, new T.CapsuleGeometry(0.085, 0.42, 6, 14), trousers, [x, 0.3, 0]);
    add(body, new T.CapsuleGeometry(0.21, 0.36, 8, 20), shirt, [0, 0.86, 0]);
    add(body, new T.SphereGeometry(0.19, 24, 18), skin, [0, 1.36, 0]);
    if (helmet) {
      add(body, new T.SphereGeometry(0.235, 24, 14, 0, PI * 2, 0, PI * 0.56), paint(helmet, { roughness: 0.3 }), [0, 1.38, -0.01]);
      box(body, [0.32, 0.05, 0.16], INK, [0, 1.4, 0.19], 0.02);
    } else {
      add(body, new T.SphereGeometry(0.205, 24, 14, 0, PI * 2, 0, PI * 0.5), hair, [0, 1.39, -0.03]);
      add(body, new T.SphereGeometry(0.1, 16, 12), hair, [0, 1.4, -0.22]);
    }
    body.arms = [-1, 1].map((s) => {
      const arm = group(body, s * 0.25, 1.04, 0);
      add(arm, new T.CapsuleGeometry(0.062, 0.34, 6, 12), shirt, [0, -0.2, 0]);
      add(arm, new T.SphereGeometry(0.07, 14, 10), skin, [0, -0.42, 0]);
      return arm;
    });
    return body;
  };
  const rider = person({ shirt: AMBER, trousers: "#3a4350", skin: "#8d5a3a", helmet: "#f3efe8" });
  const resident = person({ shirt: "#9d2f5b", trousers: "#9d2f5b", skin: "#a56b45", hair: "#1f1714" });

  // -- the phone, with a real conversation on it -------------------------------------------------------
  const phone = group(world, 0.1, 2.15, 3.9);
  box(phone, [1.42, 2.72, 0.14], "#23201d", [0, 0, 0], 0.14);
  const screen = picture(640, 1280, (pen, chat) => {
    pen.fillStyle = "#f5f3ef"; pen.beginPath(); pen.roundRect(0, 0, 640, 1280, 76); pen.fill();
    pen.fillStyle = "#fff"; pen.beginPath(); pen.roundRect(0, 0, 640, 150, [76, 76, 0, 0]); pen.fill();
    pen.fillStyle = AMBER; pen.beginPath(); pen.roundRect(44, 48, 72, 72, 18); pen.fill();
    pen.fillStyle = INK; pen.textAlign = "left"; pen.font = `700 46px ${FONT}`; pen.fillText("Dellivery", 140, 100);
    pen.font = `500 40px ${FONT}`;
    const blocks = chat.map(([mine, text]) => ({ mine, rows: lines(pen, text, 430) }));
    const tall = (b) => b.rows.length * 52 + 44;
    let y = min(200, 1230 - blocks.reduce((sum, b) => sum + tall(b) + 22, 0)); // a long chat shows its end
    pen.save(); pen.beginPath(); pen.rect(0, 152, 640, 1128); pen.clip();
    for (const b of blocks) {
      const wide = max(...b.rows.map((row) => pen.measureText(row).width)) + 60, x = b.mine ? 600 - wide : 40;
      pen.fillStyle = b.mine ? "#fbe3b8" : "#fff";
      pen.beginPath(); pen.roundRect(x, y, wide, tall(b), b.mine ? [30, 8, 30, 30] : [8, 30, 30, 30]); pen.fill();
      pen.fillStyle = INK;
      b.rows.forEach((row, n) => pen.fillText(row, x + 30, y + 58 + n * 52));
      y += tall(b) + 22;
    }
    pen.restore();
  });
  const SAMPLE = [[false, "Hi Asha, we could not reach you today. When should we come again?"], [true, "kal shaam ko bhej do"], [false, "Please confirm: tomorrow, evening. Haan ya nahi?"]];
  screen.redraw(SAMPLE);
  const lit = new T.MeshBasicMaterial({ map: screen, transparent: true, toneMapped: false });
  add(phone, new T.PlaneGeometry(1.3, 2.6), lit, [0, 0, 0.0725], { cast: false, receive: false });
  const WORDS = [["tomorrow evening", -1.05, 1.02, 0.35, "#fff8ee"], ["कल शाम को", 1.2, 0.66, 0.5, "#fbe3b8"], ["நாளை மாலை", -1.08, -0.62, 0.6, "#fbe3b8"], ["kal shaam ko", 1.22, -0.9, 0.3, "#fff8ee"]];
  const bubbles = WORDS.map(([text, x, y, z, color]) => {
    const bubble = group(phone, x, y, z), words = picture(512, 160, (pen) => {
      pen.fillStyle = INK; pen.textAlign = "center"; pen.font = `600 58px ${FONT}`; pen.fillText(text, 256, 99);
    });
    words.redraw();
    pill(bubble, 1.3, 0.42, glows(color));
    sticker(bubble, words, 1.24, 0.3875, [0, 0, 0.024]);
    bubble.words = words;
    return bubble;
  });

  // -- the calendar ----------------------------------------------------------------------------------
  const calendar = group(world, 0.1, 2.05, 3.8);
  box(calendar, [1.9, 2.05, 0.16], glows(WHITE), [0, 0, 0], 0.09);
  box(calendar, [1.9, 0.46, 0.18], glows("#c2413b"), [0, 0.8, 0.005], 0.07);
  for (const x of [-0.5, 0.5]) add(calendar, new T.TorusGeometry(0.1, 0.025, 10, 24), INK, [x, 1.05, 0.04]).rotation.y = PI / 2;
  const page = (name, number, slot = "") => picture(512, 440, (pen, title = name, date = number, time = slot) => {
    pen.fillStyle = "#fff8ee"; pen.beginPath(); pen.roundRect(0, 0, 512, 440, 20); pen.fill();
    pen.textAlign = "center"; pen.fillStyle = "#8a4d00"; pen.font = `700 62px ${FONT}`; pen.fillText(title, 256, 78);
    pen.fillStyle = INK; pen.font = `800 236px ${FONT}`; pen.fillText(date, 256, 292);
    pen.font = `600 54px ${FONT}`; pen.fillText(time, 256, 380);
  });
  const chosen = page(day.name, day.number, day.slot || "evening");
  chosen.redraw();
  sticker(calendar, chosen, 1.74, 1.495, [0, -0.2, 0.084]).material = glows("", chosen);
  const leaves = [0, 1].map((n) => { // the pages that turn over
    const leaf = group(calendar, 0, 0.55, 0.09 + (2 - n) * 0.008), old = page("missed", "✕", "nobody home");
    if (n) old.redraw("", "", ""); else old.redraw();
    sticker(leaf, old, 1.74, 1.495, [0, -0.75, 0], { side: 2 });
    return leaf;
  });
  const stamp = group(calendar, 0.86, 0.5, 0.12);
  add(stamp, new T.CylinderGeometry(0.31, 0.31, 0.06, 40), glows("#2f8f57"), [0, 0, 0]).rotation.x = PI / 2;
  const tick = new T.Shape();
  tick.moveTo(-0.17, 0.0); tick.lineTo(-0.05, -0.13); tick.lineTo(0.18, 0.12); tick.lineTo(0.12, 0.18); tick.lineTo(-0.05, -0.02); tick.lineTo(-0.11, 0.06); tick.closePath();
  add(stamp, new T.ExtrudeGeometry(tick, { depth: 0.03, bevelEnabled: false }), glows(WHITE), [0, 0, 0.03]);

  // -- light: day and night ----------------------------------------------------------------------------
  const sky = new T.HemisphereLight("#fff3df", "#c79a6a", 1.5), sun = new T.DirectionalLight("#fff0d6", 2.7);
  sun.position.set(5.5, 9, 7.5);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -7, right: 7, top: 7, bottom: -5, near: 1, far: 26 });
  sun.shadow.bias = -0.0004;
  sun.shadow.normalBias = 0.03;
  sun.shadow.radius = 5;
  scene.add(sky, sun);
  const DAY = { sky: new T.Color("#fff3df"), ground: new T.Color("#c79a6a"), sun: new T.Color("#fff0d6") };
  const NIGHT = { sky: new T.Color("#5b74a8"), ground: new T.Color("#2c2530"), sun: new T.Color("#93aee6") };

  // -- the story: everything's place follows from `at`, forwards and backwards --------------------------
  let at = 0, target = 0, dark = night ? 1 : 0, darkTarget = dark, focus = null, time = 0, tiltX = 0, tiltY = 0, pointer = [0, 0], wide = true;
  function pose() {
    const leaves_ = during(1.15, 1.75, at), returns = during(3.05, 3.55, at), arrived = during(3.5, 3.95, at);
    const back = during(0.45, 0.95, at) * (1 - during(3.45, 3.7, at)); // 0: at the door, 1: on the scooter
    const idle = still ? 0 : 1;

    // The scooter goes off to the left, and comes back from the right.
    const x = at < 2.6 ? mix(2.3, -5.2, leaves_) : mix(6.0, 2.95, returns);
    scooter.position.x = x;
    scooter.rotation.y = PI; // it drives to the left
    scooter.scale.setScalar(max(0.001, 1 - during(3.9, 4.9, Math.abs(x))));
    const rolling = leaves_ * (1 - leaves_) + returns * (1 - returns);
    scooter.position.y = 0.02 + rolling * 0.12 * Math.abs(sin(time * 17)) * idle;
    for (const wheel of wheels) wheel.rotation.z = x * 3.6;
    const size = scooter.scale.x;

    // The rider carries the parcel to the door, then rides off with it.
    const seat = [x + 0.3 * size, 0.62 * size], walk = hop(back, 0.35);
    const finished = arrived;
    rider.position.set(mix(mix(0.5, 1.12, finished), seat[0], back), mix(finished * -0.14 + 0.16, seat[1], back) + walk, mix(mix(1.15, 1.75, finished), 3.5, back));
    rider.rotation.y = mix(mix(-2.05, -2.3, finished), -PI / 2, back);
    rider.scale.setScalar(max(0.001, mix(1, size, back)));
    const reach = mix(1.25, 0.95, back), sway = sin(time * 1.7) * 0.03 * idle;
    rider.arms.forEach((arm, n) => arm.rotation.set(-reach * (1 - finished * (1 - back) * 0.7) + sway, 0, n && at < 0.45 ? sin(time * 7) * 0.05 * idle : 0));

    // The parcel: in the rider's hands, on the rack, and at last with the person who ordered it.
    const hands = [0.02, 0.72, 0.92], rack = [x + 0.72 * size, 1.13 * size + scooter.position.y, 3.5], given = [-0.12, 0.17, 0.86];
    const goal = [0, 1, 2].map((n) => mix(mix(hands[n], rack[n], back), given[n], arrived));
    parcel.position.set(goal[0], goal[1] + hop(back, 0.7) * (back < 1 ? 1 : 0) + hop(arrived, 0.5), goal[2]);
    parcel.rotation.y = mix(-0.45, PI / 2, back) * (1 - arrived) + arrived * 0.5;
    parcel.scale.setScalar(max(0.001, mix(1, size, back)));

    // The door stays shut until the second visit.
    const open = during(3.55, 3.95, at);
    door.rotation.y = -open * 1.95;
    inside.material.emissiveIntensity = open * mix(0.5, 0.85, dark);
    homeLight.intensity = open * mix(1.5, 3.2, dark);
    glass.emissiveIntensity = during(3.1, 3.5, at) * mix(0.35, 1.1, dark);
    const note = during(0.55, 0.9, at) * (1 - during(3.0, 3.2, at));
    missed.scale.setScalar(max(0.001, note));
    missed.rotation.z = -0.07 + (1 - note) * 0.6;
    resident.position.set(0.12, 0.17, mix(-0.35, 0.4, open));
    resident.visible = open > 0.02;
    resident.arms[1].rotation.set(-0.2, 0, open * (2.5 + sin(time * 6) * 0.22 * idle)); // a wave
    resident.arms[0].rotation.set(-0.25, 0, -0.12);

    // The phone, then the calendar, rise in front of the house.
    const talk = during(1.35, 1.85, at) * (1 - during(2.3, 2.65, at));
    phone.visible = talk > 0.002;
    phone.position.y = mix(-2.6, 2.2, talk) + sin(time * 1.1) * 0.04 * idle;
    phone.rotation.set(-0.04 + tiltY * 0.12, mix(1.6, -0.12, talk) + tiltX * 0.25, mix(-0.3, 0.02, talk));
    phone.scale.setScalar(wide ? 1 : 0.86);
    bubbles.forEach((bubble, n) => {
      const out = focus === null ? during(1.6 + n * 0.08, 1.86 + n * 0.08, at) : 0; // not over the visitor's own conversation
      bubble.scale.setScalar(max(0.001, out * (wide ? 1 : 0.8)));
      bubble.position.set(WORDS[n][1] * mix(0.3, wide ? 1 : 0.72, out), WORDS[n][2] + sin(time * 1.3 + n * 1.7) * 0.05 * idle, WORDS[n][3] + 0.2);
      bubble.rotation.y = -WORDS[n][1] * 0.12;
    });
    const book = during(2.35, 2.8, at) * (1 - during(3.15, 3.45, at));
    calendar.visible = book > 0.002;
    calendar.position.y = mix(-2.4, 2.1, book) + sin(time * 1.1 + 1) * 0.035 * idle;
    calendar.rotation.set(-0.05 + tiltY * 0.12, mix(-1.4, 0.16, book) + tiltX * 0.25, mix(0.25, -0.02, book));
    leaves.forEach((leaf, n) => {
      const turn = during(2.62 + n * 0.1, 2.84 + n * 0.1, at);
      leaf.rotation.x = -turn * 2.95;
      leaf.visible = turn < 0.98;
    });
    const mark = focus === null ? during(2.9, 2.99, at) : 0; // a visitor's try books nothing, so it gets no stamp
    stamp.visible = mark > 0.01;
    stamp.scale.setScalar(mix(2.1, 1, mark));
    stamp.position.z = mix(0.9, 0.12, mark);

    plants.forEach((plant, n) => { plant.rotation.z = sin(time * 0.9 + n) * 0.018 * idle; });

    // Day and night.
    sky.color.lerpColors(DAY.sky, NIGHT.sky, dark);
    sky.groundColor.lerpColors(DAY.ground, NIGHT.ground, dark);
    sky.intensity = mix(1.75, 1.5, dark);
    sun.color.lerpColors(DAY.sun, NIGHT.sun, dark);
    sun.intensity = mix(2.6, 1.15, dark);
    bulb.emissiveIntensity = dark * 2.2;
    for (const material of glowing) material.emissiveIntensity = mix(0.22, 0.72, dark);
    lampLight.intensity = dark * 15;
    headlight.emissiveIntensity = mix(0.2, 1.6, dark);
    beam.intensity = dark * 5 * size;

    // The camera.
    const from = VIEWS[min(3, Math.floor(at))], next = VIEWS[min(4, Math.floor(at) + 1)], t = during(0, 1, at - min(3, Math.floor(at)));
    const eye = from.eye.map((v, n) => mix(v, next.eye[n], t)), to = from.to.map((v, n) => mix(v, next.to[n], t));
    const far = wide ? 1 : 1.22 + during(1.3, 1.8, at) * 0.3 - during(3.0, 3.5, at) * 0.3;
    camera.position.set(to[0] + (eye[0] - to[0]) * far + tiltX * 0.9, to[1] + (eye[1] - to[1]) * far - tiltY * 0.5, to[2] + (eye[2] - to[2]) * far);
    camera.lookAt(...to);
  }

  // -- drawing: only while it can be seen, and more simply on a slow machine -----------------------------
  let visible = true, last = 0, request = 0, slow = 0, quality = min(devicePixelRatio || 1, 1.75);
  function resize() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    wide = w >= 900;
    renderer.setPixelRatio(quality);
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    // The words stand on the left, or on a phone below, so the scene moves out of their way.
    camera.setViewOffset(w, h, wide ? -w * 0.21 : 0, wide ? 0 : h * 0.2, w, h);
    camera.updateProjectionMatrix();
  }
  function draw() {
    pose();
    renderer.render(scene, camera);
  }
  function frame(now) {
    request = 0;
    const passed = min(0.05, (now - last) / 1000 || 0.016);
    slow = now - last > 45 && now - last < 400 ? slow + 1 : max(0, slow - 1);
    last = now;
    if (slow > 25 && quality > 0.8) { // it cannot keep up: fewer pixels, then no shadows
      quality = max(0.75, quality * 0.7);
      if (quality < 1) sun.castShadow = false;
      slow = 0;
      resize();
    }
    time += passed;
    const ease = 1 - Math.exp(-passed * 4.2), wanted = focus ?? target;
    at += (wanted - at) * ease;
    dark += (darkTarget - dark) * ease;
    tiltX += (pointer[0] - tiltX) * ease;
    tiltY += (pointer[1] - tiltY) * ease;
    draw();
    again();
  }
  const again = () => { if (!request && visible && !document.hidden && !still) request = requestAnimationFrame(frame); };
  const now = () => { if (still) { at = focus ?? target; dark = darkTarget; draw(); } else again(); };

  new ResizeObserver(() => { resize(); draw(); }).observe(canvas);
  new IntersectionObserver(([seen]) => { visible = seen.isIntersecting; now(); }).observe(canvas);
  document.addEventListener("visibilitychange", now);
  if (matchMedia("(hover: hover)").matches) addEventListener("pointermove", (event) => {
    pointer = [event.clientX / innerWidth - 0.5, event.clientY / innerHeight - 0.5];
  }, { passive: true });
  resize();
  draw();
  again();

  return {
    go(place) { target = place; now(); },
    // While a visitor tries the agent, the scene shows their conversation, wherever the page is scrolled.
    show(place) { focus = place; now(); },
    chat(messages) { screen.redraw(messages.length ? messages : SAMPLE); now(); },
    date(name, number, slot) { chosen.redraw(name, number, slot); now(); },
    night(yes) { darkTarget = yes ? 1 : 0; now(); },
    draw,
  };
}
