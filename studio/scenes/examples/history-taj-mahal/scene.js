// Taj Mahal: its architecture (9:16). A full-bleed illustrated world, built part by part as the narration names
// each part, with the camera walking over it and pins naming what is shown. Reconstructions are labelled.
const T0 = K.S(0, 0);                       // the world appears after the title card
const world = K.world({ full: true, w: 1200, h: 1900, at: T0 - 0.2, keep: true });
const A = K.art;

// ---- the setting (drawn at once, fades in)
A.sky({ top: "#7FC2EA", bottom: "#FCE3C2" });
A.sun({ x: 960, y: 260, r: 55 });
A.cloud({ x: 260, y: 300, w: 260 });
A.cloud({ x: 820, y: 420, w: 200 });
A.water({ x: 0, y: 1040, w: 1200, h: 60, at: K.findWord(0, 1, "Yamuna"), enter: "fade" });   // the river behind
A.ground({ y: 1100, h: 800, color: "#D8C7A0" });

// ---- the building, part by part (y = ground line 1100; x = centre 600)
const back = [
  A.minaret({ x: 270, y: 1062, w: 46, h: 470, at: K.S(2, 1) + 0.2 }),       // the two rear minarets, behind
  A.minaret({ x: 930, y: 1062, w: 46, h: 470, at: K.S(2, 1) + 0.2 }),
];
const plinth = A.block({ x: 600, y: 1112, w: 860, h: 70, color: "#EFE8DA", arches: 0, cornice: false, at: T0 + 0.4, dur: 1.2 });
const body = A.block({ x: 600, y: 1042, w: 470, h: 300, iwan: true, chamfer: true, arches: 1, tiers: 2, at: T0 + 1.2, dur: 1.6 });
const dome = A.dome({ x: 600, y: 742, w: 300, h: 380, style: "onion", at: K.findWord(1, 0, "गुंबद") - 0.3, dur: 1.6 });
const chhatris = [
  A.chhatri({ x: 432, y: 742, w: 74, h: 110, at: K.findWord(1, 1, "छोटे") }),
  A.chhatri({ x: 768, y: 742, w: 74, h: 110, at: K.findWord(1, 1, "छोटे") + 0.3 }),
];
const front = [
  A.minaret({ x: 175, y: 1112, w: 56, h: 560, at: K.findWord(2, 1, "चार") }),
  A.minaret({ x: 1025, y: 1112, w: 56, h: 560, at: K.findWord(2, 1, "चार") + 0.25 }),
];
// the garden in front: a water channel lined with cypress trees (its plan, the four parts, comes in scene 3)
A.garden({ x: 600, y: 1900, w: 1150, h: 760, trees: 6, at: T0 + 2.6, dur: 2 });
A.label("Illustrative reconstruction", { at: T0 + 0.5, keep: true });

// ---- camera tour: x, y = the world point at the centre of the view; zoom 1 = the whole world fits
world.camera([
  { at: T0 - 0.2, x: 600, y: 900, zoom: 1.12, dur: 0.1 },
  { at: T0 + 2.5, x: 600, y: 1000, zoom: 1.3, dur: 6, drift: 0.004 },         // slow push-in while it is introduced
  { at: K.S(1, 0) - 0.3, x: 600, y: 650, zoom: 2.4, dur: 1.6 },               // the dome
  { at: K.S(1, 1) + 0.2, x: 600, y: 700, zoom: 1.8, dur: 1.2 },               // dome + chhatris
  { at: K.S(2, 0) - 0.3, x: 600, y: 1040, zoom: 1.55, dur: 1.6 },             // the plinth
  { at: K.S(2, 1), x: 600, y: 880, zoom: 1.1, dur: 1.4 },                     // all four minarets
  { at: K.S(3, 0) - 0.3, x: 600, y: 1380, zoom: 1.2, dur: 2 },                // down into the garden
]);

// ---- pins: names on screen as the narrator says them
world.pin(600, 720, "Shah Jahan · Mumtaz Mahal", { at: K.findWord(0, 0, "Shah"), side: "top", len: 160, sub: "एक याद में बना मकबरा" });
world.pin(1080, 1060, "Agra · Yamuna", { at: K.findWord(0, 1, "Yamuna"), side: "left", len: 90, color: "blue", sub: "नदी के किनारे" });
world.pin(600, 430, "Onion dome", { at: K.findWord(1, 0, "onion"), side: "right", len: 110, sub: "सफ़ेद marble" });
world.pin(768, 650, "Chhatri", { at: K.findWord(1, 1, "chhatri"), side: "right", len: 90, color: "green" });
world.pin(600, 1080, "Plinth (चबूतरा)", { at: K.findWord(2, 0, "plinth"), side: "bottom", len: 90 });
world.pin(175, 640, "मीनार", { at: K.findWord(2, 1, "मीनारें"), side: "right", len: 80, color: "pink" });
world.pin(1025, 640, "मीनार", { at: K.findWord(2, 1, "मीनारें") + 0.2, side: "left", len: 80, color: "pink" });
world.pin(600, 1500, "पानी की नहर", { at: K.S(3, 1), side: "right", len: 120, color: "blue", sub: "पानी में Taj का अक्स" });

// ---- the charbagh plan, in a card over the garden
const card = { x: K.W * 0.1, y: K.layout.main.y + 20 * K.u, w: K.W * 0.8, h: K.W * 0.62 };
const plan = K.world({ box: card, w: 1000, h: 760, at: K.findWord(3, 0, "चार"), until: K.S(3, 1) + 0.2 });
A.ground({ into: plan.g, y: 0, h: 760, w: 1000, color: "#E8DDC4", grass: false });
A.garden({ into: plan.g, view: "plan", x: 500, y: 700, w: 640, h: 640 });
plan.pin(320, 220, "1", { at: K.findWord(3, 0, "चार") + 0.5, side: "top", len: 30, color: "yellow" });
plan.pin(680, 220, "2", { at: K.findWord(3, 0, "चार") + 0.8, side: "top", len: 30, color: "yellow" });
plan.pin(320, 540, "3", { at: K.findWord(3, 0, "चार") + 1.1, side: "bottom", len: 30, color: "yellow" });
plan.pin(680, 540, "4", { at: K.findWord(3, 0, "चार") + 1.4, side: "bottom", len: 30, color: "yellow" });
K.text("चारबाग़: चार हिस्से", { at: K.findWord(3, 0, "charbagh"), box: { x: card.x, y: card.y + card.h + 16 * K.u, w: card.w }, size: 44, weight: 800, bg: true });
