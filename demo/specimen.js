"use strict";

const get = id => document.getElementById(id);
const menu = get("font"), weight = get("weight"), play = get("play"), size = get("size");
const proof = get("proof"), statusLine = get("status");
const count = n => n.toLocaleString("en-US");
const mb = n => (n / 1e6).toFixed(1) + " MB";
const fonts = specimen.fonts;
const faces = new Map();

if (specimen.tag) {
  get("release").textContent = "Release " + specimen.tag;
  get("release").href += "/tag/" + encodeURIComponent(specimen.tag);
}

// The same characters in the forms of different regions, then other scripts.
const examples = [
  ["ja", "骨直令", "Japanese"],
  ["zh-Hans", "骨直令", "Chinese (Simplified)"],
  ["zh-Hant", "骨直令", "Chinese (Traditional)"],
  ["ja", "鷹鑑響", "Many parts"],
  ["ko", "한국어", "Hangul"],
  ["ja", "ひかり", "Kana"],
];
for (const [lang, text, label] of examples) {
  const figure = document.createElement("figure");
  const sample = document.createElement("div");
  const caption = document.createElement("figcaption");
  sample.className = "type";
  sample.lang = lang;
  sample.textContent = text;
  caption.textContent = label;
  figure.append(sample, caption);
  get("samples").append(figure);
}

function setSize() {
  get("pixels").value = size.value + " px";
  proof.style.setProperty("--size", size.value + "px");
}

function setWeight() {
  get("value").value = weight.value;
  proof.style.setProperty("--weight", weight.value);
}

let frame;
function stop() {
  cancelAnimationFrame(frame);
  frame = null;
  play.textContent = "Play weight";
}

play.onclick = () => {
  if (frame) return stop();
  play.textContent = "Pause";
  const start = performance.now();
  const middle = (Number(weight.min) + Number(weight.max)) / 2;
  const range = (weight.max - weight.min) / 2;
  const phase = Math.acos((middle - weight.valueAsNumber) / range);
  function tick(now) {
    weight.value = Math.round(middle - range * Math.cos(phase + (now - start) * Math.PI / 3000));
    setWeight();
    frame = requestAnimationFrame(tick);
  }
  frame = requestAnimationFrame(tick);
};
weight.oninput = () => { stop(); setWeight(); };
size.oninput = setSize;
get("language").onchange = event => { get("custom").lang = event.target.value; };

async function selectFont() {
  stop();
  const id = menu.value, font = fonts[id];
  const url = encodeURIComponent(font.woff2) + "?v=" + font.woff2_sha256.slice(0, 12);
  proof.hidden = get("reference").hidden = true;
  play.disabled = true;
  [weight.min, weight.max] = font.weights;
  size.disabled = weight.disabled = false;
  setWeight();
  get("summary").textContent = `${font.name}: ${mb(font.original_bytes)} as shipped, ${mb(font.bytes)} here, ` +
    `built from shared parts with outlines within ${font.max_error} units of the original.`;
  statusLine.className = "";
  statusLine.textContent = "Loading " + font.woff2 + "…";
  get("download").href = url;
  get("download").download = font.woff2;
  get("download").textContent = "Download WOFF2 · " + mb(font.woff2_bytes);
  if (!faces.has(id)) {
    const face = new FontFace("VARClaudia" + id, 'url("' + url + '")', {weight: font.weights.join(" ")});
    faces.set(id, face);
    document.fonts.add(face);
  }
  const face = faces.get(id);
  try {
    await face.load();
  } catch {
    document.fonts.delete(face);
    faces.delete(id);
    if (menu.value !== id) return;
    statusLine.className = "error";
    statusLine.textContent = "Could not load " + font.woff2 + " in this browser." +
      (font.file.endsWith(".ttf") ? " The OTF may work." : "");
    size.disabled = weight.disabled = true;
    get("reference").hidden = false;
    return;
  }
  if (menu.value !== id) return;
  proof.style.setProperty("--family", face.family);
  statusLine.textContent = count(font.glyphs) + " glyphs  ·  " + count(font.codepoints) + " characters";
  play.disabled = false;
  proof.hidden = false;
}

for (const [id, font] of fonts.entries())
  menu.append(new Option(font.name.replace(" CJK JP VARClaudia", "") + " · " + mb(font.woff2_bytes), id));
const wanted = fonts.findIndex(font => location.hash && font.file.toLowerCase().includes(location.hash.slice(1).toLowerCase()));
if (wanted >= 0) menu.value = wanted;
menu.onchange = selectFont;
setSize();
selectFont();
