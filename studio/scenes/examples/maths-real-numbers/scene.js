// Real Numbers, Class 10 Chapter 1 (16:9). Every time comes from the narration: K.S(scene, sentence),
// K.findWord(scene, sentence, "word"), so re-voicing the script keeps the pictures in sync.
const sp = K.split();               // board area on the right, presenter on the left
const right = sp.board;              // the space beside the presenter

// one presenter for the whole video, changing pose as the explanation moves on
K.presenter({
  at: K.S(0, 0), keep: true,
  poses: [
    { at: K.S(0, 0), pose: "wave" },
    { at: K.S(0, 0) + 2.2, pose: "point" },
    { at: K.S(1, 0), pose: "explain" },
    { at: K.S(1, 2), pose: "point" },
    { at: K.S(2, 0), pose: "point" },
    { at: K.S(3, 0), pose: "explain" },
    { at: K.S(3, 1) + 3, pose: "cheer" },
    { at: K.S(4, 0), pose: "think" },
    { at: K.S(4, 1), pose: "point" },
    { at: K.S(4, 3), pose: "cheer" },
    { at: K.S(5, 0), pose: "explain" },
  ],
});

// ---------------------------------------------------------------- 0. what real numbers are
K.heading("Real Numbers क्या हैं?", { at: K.S(0, 0), box: right, sub: "number line के सारे numbers" });
K.numberLine({
  at: K.S(0, 0) + 1.2, from: -2, to: 3, step: 1,
  box: { x: right.x + right.w * 0.04, y: right.y + right.h * 0.42, w: right.w * 0.92, h: right.h * 0.3 },
  marks: [
    { value: 0.75, label: "3/4", at: K.findWord(0, 1, "तीन"), color: "yellow" },
    { value: Math.SQRT2, label: "√2", at: K.findWord(0, 1, "root"), color: "pink" },
    { value: -1.5, label: "−1.5", at: K.findWord(0, 1, "rational"), color: "green" },
  ],
});
K.chips([["rational: 3/4, −1.5", "yellow"], ["irrational: √2", "pink"]],
  { at: [K.findWord(0, 1, "तीन") + 0.3, K.findWord(0, 1, "root") + 0.3], box: right, y: right.y + right.h * 0.8 });

// ---------------------------------------------------------------- 1. the Fundamental Theorem of Arithmetic
// K.stack / K.pair split the space so nothing can overlap, whatever the aspect ratio
const [h1, s1, rest1] = K.stack(right, [0.15, 0.27, 0.58]);
const [treeBox, eqBox] = K.pair(rest1, [1, 1]);
K.heading("Fundamental Theorem of Arithmetic", { at: K.S(1, 0), box: h1, y: h1.y, size: K.landscape ? 50 : 40 });
K.steps(["Composite number = primes का product", "ये तरीका unique है (बस order बदल सकता है)"], {
  at: [K.S(1, 0) + 0.6, K.S(1, 1)], box: s1, size: K.landscape ? 40 : 32,
});
K.factorTree(140, { at: K.S(1, 2), step: 0.7, box: treeBox });
K.formula("140 = 2^2 \\times 5 \\times 7", { at: K.findWord(1, 2, "बराबर"), size: K.landscape ? 60 : 46, box: eqBox, y: eqBox.y + eqBox.h * 0.25, sub: "primes: 2, 2, 5, 7" });

// ---------------------------------------------------------------- 2. HCF and LCM by prime factorisation
const b2 = K.board({ at: K.S(2, 0), box: right });
b2.line("6 = 2 \\times 3", K.S(2, 0) + 1.0, { note: "prime factorisation" });
b2.line("20 = 2^2 \\times 5", K.S(2, 0) + 2.6);
b2.line("HCF: common primes, सबसे छोटी power", K.S(2, 1), { size: 40 });
b2.line("LCM: हर prime, सबसे बड़ी power", K.findWord(2, 1, "LCM"), { size: 40 });
b2.line("HCF = 2", K.S(2, 2) + 0.4, { note: "2 common है", color: "yellow" });
const lcm = b2.line("LCM = 2^2 \\times 3 \\times 5 = 60", K.findWord(2, 2, "LCM"), { color: "yellow" });
b2.box(lcm, K.findWord(2, 2, "LCM") + 1.6);

// ---------------------------------------------------------------- 3. HCF x LCM = product
K.heading("एक काम का rule", { at: K.S(3, 0), box: right });
K.formula("HCF \\times LCM = a \\times b", { at: K.S(3, 0) + 0.8, box: right, sub: "किन्हीं दो positive integers a, b के लिए" });
K.chips([["2 \\times 60 = 120", "yellow"], ["6 \\times 20 = 120", "green"]],
  { at: [K.S(3, 1) + 0.6, K.findWord(3, 1, "6")], box: right, y: right.y + right.h * 0.7, size: 46 });

// ---------------------------------------------------------------- 4. why root 2 is irrational
const b4 = K.board({ at: K.S(4, 0), box: right });
b4.line("मान लो  \\sqrt{2} = \\frac{a}{b}", K.S(4, 0) + 0.8, { note: "a, b में common factor नहीं" });
b4.line("2 = \\frac{a^2}{b^2} \\Rightarrow a^2 = 2b^2", K.S(4, 1) + 0.4, { note: "square करो" });
b4.line("\\Rightarrow a even, a = 2c", K.findWord(4, 1, "even"), { note: "a even" });
b4.line("4c^2 = 2b^2 \\Rightarrow b^2 = 2c^2", K.S(4, 2), { note: "b भी even" });
b4.line("a, b दोनों में factor 2", K.findWord(4, 2, "common"), { color: "red", note: "contradiction!" });
const last = b4.line("\\therefore \\sqrt{2} irrational है", K.S(4, 3) + 0.5, { color: "yellow" });
b4.box(last, K.S(4, 3) + 2);

// ---------------------------------------------------------------- 5. recap
K.heading("याद रखें", { at: K.S(5, 0), box: right });
K.cards([
  ["\\frac{p}{q}", "Rational", "blue"],
  ["\\sqrt{2}, \\sqrt{3}, \\sqrt{5}", "Irrational", "pink"],
  ["R", "Real = दोनों मिलकर", "green"],
], { at: [K.S(5, 0) + 0.6, K.S(5, 0) + 1.6, K.S(5, 0) + 2.6], box: { x: right.x, y: right.y + right.h * 0.26, w: right.w, h: right.h * 0.5 }, width: 330 });
K.text("इसी तरीके से √3 और √5 भी irrational साबित होते हैं", { at: K.S(5, 1), box: right, y: right.y + right.h * 0.82, size: 34, color: "orange" });
