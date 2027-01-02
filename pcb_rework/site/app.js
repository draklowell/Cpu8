"use strict";
const SVG = "http://www.w3.org/2000/svg";
const $ = (id) => document.getElementById(id);
const svg = $("board");
const stage = $("stage");
const BUGS = {
  "BUG-002": "ROM /WE from GND to VCC",
  "BUG-003": "ALU operand nibbles",
  "BUG-004": "D6 onto BUS6",
  "BUG-005": "PULSE polarity and edge",
  "BUG-006": "Instruction register clock latch",
  "BUG-007": "Corrected latch pins",
};
const LAYERS = [["F", "Front copper"], ["B", "Back copper"], ["Z", "Pours"], ["S", "Silkscreen"], ["W", "Unchanged ALU pins"]];
const cache = new Map();
let index, board, home, view, isFlipped = false, selected = null, steps = [];

const escapeHtml = (text) => text.replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
const isOpen = (net) => !net || net.startsWith("unconnected-");
const plainNet = (net) => {
  if (isOpen(net)) return "not connected";
  if (board.id === "core_1" && net === "Net-(U5-D0)") return "latched IR enable";
  if (/^\/~\{?clk\}?$/i.test(net)) return "~{CLK}";
  if (net === "Net-(R2-Pad2)") return "R2 pull-up";
  if (net === "Net-(U1-Pad8)") return "delayed clock";
  const named = net.match(/^Net-\((\w+)-(.+)\)$/);
  if (named) return named[1] === "BC1" ? named[2].replace(/^\//, "") : `${named[1]} ${named[2]}`;
  return net.replace(/^\//, "");
};
const markup = (text) => escapeHtml(text).replace(/~\{([^}]*)\}/g, '<span class="ov">$1</span>');
const netHtml = (net) => markup(plainNet(net));
const netText = (net) => plainNet(net).replace(/~\{([^}]*)\}/g, "/$1");

function el(name, attributes = {}, parent = null, text = null) {
  const node = document.createElementNS(SVG, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (text !== null) node.textContent = text;
  parent?.append(node);
  return node;
}

function label(parent, x, y, text, className, { turn = 0, anchor = "middle" } = {}) {
  const swapped = isFlipped && !turn ? { start: "end", end: "start" }[anchor] || anchor : anchor;
  const mirror = isFlipped ? " scale(-1 1)" : "";
  return el("text", {
    class: className, "text-anchor": swapped, "dominant-baseline": "central",
    transform: `translate(${x} ${y})${mirror} rotate(${turn})`,
  }, parent, text);
}

function pinBox(pins, margin = 0) {
  const xs = Object.values(pins).map((p) => p[0]), ys = Object.values(pins).map((p) => p[1]);
  const x = Math.min(...xs) - margin, y = Math.min(...ys) - margin;
  return { x, y, w: Math.max(...xs) + margin - x, h: Math.max(...ys) + margin - y };
}

const boxOf = (points, margin) => pinBox(Object.fromEntries(points.map((p, i) => [i, p])), margin);

function collectSteps() {
  const list = [];
  const add = (step) => list.push({ ...step, id: list.length }) && list.at(-1);
  for (const part of board.parts) {
    if (Object.keys(part.old).length) add({ type: "old", part, box: pinBox(part.old, 6) });
  }
  board.cuts.forEach((cut, i) => add({ type: "cut", cut, n: i + 1, bug: cut.bug, box: boxOf(cut.marks, 7) }));
  for (const part of board.parts) add({ type: "new", part, box: pinBox(part.pins, 12) });
  let n = board.cuts.length;
  for (const jumper of board.jumpers) {
    const isStraight = jumper.kind === "straight";
    add({ type: "jump", jumper, n: isStraight ? null : ++n, bug: jumper.bug, box: boxOf([jumper.a, jumper.b], 6) });
  }
  const externals = board.externals.toSorted((first, second) => first.pin.localeCompare(second.pin, "en", { numeric: true }));
  for (const external of externals) add({ type: "external", external, bug: external.bug, box: boxOf([external.at], 8) });
  return list;
}

function wirePath({ a, b, kind }) {
  const dx = b[0] - a[0], dy = b[1] - a[1], length = Math.hypot(dx, dy);
  const bow = board.id === "alu_hub" || kind === "straight" ? 0 : Math.min(5, Math.max(0.9, length * 0.1));
  const cx = (a[0] + b[0]) / 2 - (dy / length) * bow * 2, cy = (a[1] + b[1]) / 2 + (dx / length) * bow * 2;
  return {
    d: `M${a[0]} ${a[1]}Q${cx} ${cy} ${b[0]} ${b[1]}`,
    at: (t) => [0, 1].map((i) => (1 - t) ** 2 * a[i] + 2 * t * (1 - t) * [cx, cy][i] + t * t * b[i]),
  };
}

function drawBase(root) {
  el("path", { class: "edge", d: board.outline, "fill-rule": "evenodd" }, root);
  const zones = (layer) => {
    const group = el("g", { class: `zones ${layer === "F" ? "front" : "back"}` }, root);
    if (board.zones[layer]) el("path", { class: `zone ${layer}`, d: board.zones[layer] }, group);
  };
  const tracks = (layer) => {
    const group = el("g", { class: { F: "front", B: "back" }[layer] || "" }, root);
    for (const [id, side, x1, y1, x2, y2, width, net] of board.tracks) {
      if (side !== layer) continue;
      el("path", { class: `track ${side}`, d: `M${x1} ${y1}L${x2} ${y2}`, "stroke-width": width, "data-net": net, "data-id": id }, group);
    }
  };
  const order = isFlipped ? ["I", "F", "B"] : ["I", "B", "F"];
  for (const layer of order) { zones(layer); tracks(layer); }
  const vias = el("g", {}, root);
  for (const [, x, y, size, drill, net] of board.vias) {
    el("circle", { class: "via", cx: x, cy: y, r: size / 2, "data-net": net }, vias);
    el("circle", { class: "hole", cx: x, cy: y, r: drill / 2 }, vias);
  }
  const pads = el("g", {}, root);
  board.pads.forEach((pad, i) => {
    el("path", { class: `pad ${pad.l}`, d: pad.d, "data-pad": i }, pads);
    if (pad.drill) el("circle", { class: "hole", cx: pad.at[0], cy: pad.at[1], r: pad.drill / 2 }, pads);
  });
  el("path", { class: "silk", d: board.silk }, root);
}

function drawChip(group, part, isNew) {
  const pins = isNew ? part.pins : part.old;
  const box = pinBox(pins, 1.3);
  const isWide = box.w > box.h;
  el("rect", { class: isNew ? "newbody" : "oldbody", x: box.x, y: box.y, width: box.w, height: box.h, rx: 0.6 }, group);
  const middle = [box.x + box.w / 2, box.y + box.h / 2];
  if (!isNew) {
    el("path", { class: "oldx", d: `M${box.x} ${box.y}l${box.w} ${box.h}m0 ${-box.h}l${-box.w} ${box.h}` }, group);
    label(group, ...middle, `remove ${part.ref} ${part.value}`, "partlabel old");
    return;
  }
  for (const [pin, [x, y]] of Object.entries(pins)) {
    const number = pin.split(".")[1], net = board.targets[pin];
    const shape = number === "1"
      ? el("rect", { x: x - 0.8, y: y - 0.8, width: 1.6, height: 1.6 }, group)
      : el("circle", { cx: x, cy: y, r: 0.8 }, group);
    shape.setAttribute("class", "newpin");
    shape.dataset.newpin = pin;
    if (board.externals.some((external) => external.pin === pin)) {
      const side = isWide ? Math.sign(y - middle[1]) : Math.sign(x - middle[0]);
      if (isWide) label(group, x, y - side * 1.9, number, "pinnum");
      else label(group, x - side * 1.7, y, number, "pinnum");
      continue;
    }
    const text = isOpen(net) ? "open" : netText(net);
    if (isWide) {
      const side = y < middle[1] ? -1 : 1;
      label(group, x, y - side * 1.9, number, "pinnum");
      label(group, x, y + side * 1.7, text, "pinlabel", { turn: -90, anchor: side < 0 ? "start" : "end" });
    } else {
      const side = x < middle[0] ? -1 : 1;
      label(group, x - side * 1.7, y, number, "pinnum");
      label(group, x + side * 1.8, y, text, "pinlabel", { anchor: side < 0 ? "end" : "start" });
    }
  }
  if (isWide) label(group, ...middle, `new ${part.ref} ${part.value}`, "partlabel new");
  else label(group, middle[0], box.y - 2.4, `new ${part.ref} ${part.value}`, "partlabel new");
}

function badge(layer, step, x, y, dx, dy) {
  const group = el("g", { class: `badge ${step.type}`, "data-step": step.id, "data-x": x, "data-y": y }, layer);
  const inner = el("g", { transform: `translate(${isFlipped ? -dx : dx} ${dy})` }, group);
  el("circle", { r: 8.5 }, inner);
  label(inner, 0, 0.5, step.n, "");
}

function drawExternal(layer, step) {
  const { pin, net, at: [x, y], kind } = step.external;
  const part = board.parts.find((item) => pin in item.pins);
  const text = netText(net), width = text.length * 7 + 10;
  const group = el("g", { class: `external ${kind}`, "data-step": step.id, "data-x": x, "data-y": y }, layer);
  let dx = isFlipped ? -30 : 30, dy = -17, turn = 0;
  if (part) {
    const box = pinBox(part.pins), isWide = box.w > box.h;
    const side = isWide ? Math.sign(y - box.y - box.h / 2) : Math.sign(x - box.x - box.w / 2);
    [dx, dy, turn] = isWide ? [0, side * (width / 2 + 9), -90] : [side * (width / 2 + 9), 0, 0];
  }
  el("path", { class: "lead", d: `M0 0L${dx} ${dy}` }, group);
  el("circle", { class: "dot", r: 3.5 }, group);
  const tag = el("g", { transform: `translate(${dx} ${dy})` }, group);
  el("rect", { x: -width / 2, y: -7, width, height: 14, rx: 3, transform: `rotate(${turn})` }, tag);
  label(tag, 0, 0.5, text, "", { turn });
}

function drawOverlay(root) {
  const trackById = new Map(board.tracks.map((track) => [track[0], track]));
  const viaById = new Map(board.vias.map((via) => [via[0], via]));
  const layers = Object.fromEntries(["removed", "parts", "straight", "wires", "marks"].map((name) => [name, el("g", { class: name === "straight" ? name : "" }, root)]));
  for (const step of steps) {
    const attributes = { "data-step": step.id };
    if (step.type === "cut") {
      const group = el("g", attributes, layers.removed);
      for (const id of step.cut.tracks) {
        const track = trackById.get(id), via = viaById.get(id);
        if (track) el("path", { class: "removed", d: `M${track[2]} ${track[3]}L${track[4]} ${track[5]}`, "stroke-width": Math.max(track[6], 0.3) }, group);
        if (via) el("circle", { class: "spoke", cx: via[1], cy: via[2], r: via[3] / 2 }, group);
      }
      for (const d of step.cut.spokes) el("path", { class: "spoke", d }, group);
      for (const [x, y] of step.cut.marks) {
        const mark = el("g", { ...attributes, "data-x": x, "data-y": y }, layers.marks);
        for (const className of ["cross under", "cross"]) el("path", { class: className, d: "M-6 -6L6 6M6 -6L-6 6" }, mark);
      }
      const isStacked = step.cut.marks.length === 2 && step.cut.marks[0][0] === step.cut.marks[1][0];
      badge(layers.marks, step, ...step.cut.marks[0], isStacked ? -18 : 0, isStacked ? 0 : 18);
    } else if (step.type === "old" || step.type === "new") {
      drawChip(el("g", attributes, layers.parts), step.part, step.type === "new");
    } else if (step.type === "external") {
      drawExternal(layers.marks, step);
    } else {
      const { jumper } = step, path = wirePath(jumper), isStraight = jumper.kind === "straight";
      const group = el("g", attributes, isStraight ? layers.straight : layers.wires);
      if (!isStraight) el("path", { class: "halo", d: path.d }, group);
      el("path", { class: `wire ${jumper.kind}`, d: path.d }, group);
      el("path", { class: "hit", d: path.d, "data-jump": step.id }, group);
      for (const [x, y] of [jumper.a, jumper.b]) el("circle", { class: "end", cx: x, cy: y, r: isStraight ? 0.35 : 0.55 }, group);
      if (!isStraight) {
        const spread = board.id === "alu_hub" ? 0.16 + 0.07 * (step.n % 6) : 0.5;
        const [dx, dy] = [jumper.b[0] - jumper.a[0], jumper.b[1] - jumper.a[1]], length = Math.hypot(dx, dy);
        const push = length < 4 ? 18 : 0;
        badge(layers.marks, step, ...path.at(spread), (-dy / length) * push, (dx / length) * push);
      }
    }
  }
}

function sizeMarks() {
  const { width, height } = svg.getBoundingClientRect();
  if (!width) return;
  const unit = Math.max(view.w / width, view.h / height);
  const scale = Math.min(unit, 0.16);
  for (const mark of svg.querySelectorAll("[data-x]")) {
    mark.setAttribute("transform", `translate(${mark.dataset.x} ${mark.dataset.y}) scale(${scale})`);
  }
}

function setView(next) {
  view = next;
  svg.setAttribute("viewBox", `${view.x} ${view.y} ${view.w} ${view.h}`);
  sizeMarks();
}

const mirrorBox = (box) => (isFlipped ? { ...box, x: 2 * axis() - box.x - box.w } : box);
const axis = () => home.x + home.w / 2;

function fit() {
  setView(mirrorBox(home));
}

function draw() {
  svg.replaceChildren();
  const root = el("g", isFlipped ? { transform: `translate(${2 * axis()} 0) scale(-1 1)` } : {}, svg);
  svg.classList.toggle("flipped", isFlipped);
  drawBase(root);
  drawOverlay(root);
  sizeMarks();
  applySelection();
}

function applySelection() {
  svg.classList.toggle("focused", selected !== null);
  for (const node of svg.querySelectorAll("[data-step]")) node.classList.toggle("on", Number(node.dataset.step) === selected);
  for (const node of $("steps").querySelectorAll(".step")) node.setAttribute("aria-pressed", Number(node.dataset.step) === selected);
}

function select(id, { zoom = true } = {}) {
  selected = id === selected ? null : id;
  applySelection();
  if (selected === null) { if (zoom) fit(); return; }
  if (!zoom) {
    const row = $("steps").querySelector(`.step[data-step="${id}"]`);
    if (row) row.closest("details")?.setAttribute("open", "");
    row?.scrollIntoView({ block: "nearest" });
    return;
  }
  const { x, y, w, h } = mirrorBox(steps[id].box);
  const width = Math.max(w, 26), height = Math.max(h, 22);
  setView({ x: x + (w - width) / 2, y: y + (h - height) / 2, w: width, h: height });
}

const usefulFunction = (pad) => (pad?.fn && !/^(Pin_.*|\d+)$/.test(pad.fn) && pad.fn !== netText(pad.net) ? pad.fn : "");
const pinHtml = (pin) => {
  if (pin.startsWith("via")) return `${netHtml(board.vias.find((via) => via[0] === pin)[5])} via`;
  const name = pin.replace(/^old /, ""), pad = board.pads.find((item) => item.pin === name);
  return `${pin.startsWith("old ") ? "socket " : ""}${markup(name)}${usefulFunction(pad) ? ` <em>${markup(usefulFunction(pad))}</em>` : ""}`;
};
const isNewPin = (pin) => board.parts.some((part) => pin in part.pins);

function stepHtml(step) {
  if (step.type === "old") return ["cut", "✕", `<b style="color:var(--remove)">${step.part.ref}</b>`, `Take the ${step.part.value} out of its socket. The socket stays.`, ""];
  if (step.type === "new") {
    const open = Object.keys(step.part.pins).filter((pin) => isOpen(board.targets[pin])).map((pin) => Number(pin.split(".")[1])).sort((a, b) => a - b);
    return ["part", "+", `<b style="color:var(--part)">${step.part.ref}</b>`, `Add a ${step.part.value} beside the board.${open.length ? ` Leave pins ${open.join(", ")} open.` : ""}`, ""];
  }
  if (step.type === "cut") {
    const { cut } = step;
    const what = cut.spokes.length ? `Cut ${cut.spokes.length === 1 ? "the pour spoke" : `${cut.spokes.length} pour spokes`}` : "Cut the track";
    const side = `${cut.l === "F" ? "front" : "back"} side${cut.under ? `, under the ${cut.under} socket` : ""}`;
    return ["cut", step.n, `<b>${pinHtml(cut.pin)}</b>`, `${what}${cut.toward ? ` to ${markup(cut.toward)}` : ""} on the ${side}`, netHtml(cut.net)];
  }
  if (step.type === "external") {
    const { pin, net, kind } = step.external;
    const details = [];
    if (kind === "repair") details.push("Supplies the copper that the cuts separate from the rest of the net");
    if (netText(net) === "/CLK") details.push("Inverted clock, backplane pin B73");
    return ["external", "◆", `<b>${isNewPin(pin) ? "new " : ""}${pinHtml(pin)} → ${netHtml(net)}</b>`, details.join(". "), ""];
  }
  const { jumper } = step;
  const isVia = [jumper.from, jumper.to].some((pin) => pin.startsWith("via"));
  const why = isVia ? "Scrape the solder mask off the via first" : jumper.kind === "repair" ? "Restores this net after the cuts" : "";
  const [from, to] = [jumper.from, jumper.to].map((pin) => (isNewPin(pin) ? `new ${pinHtml(pin)}` : pinHtml(pin)));
  return ["jump", step.n ?? "·", `<b>${from} → ${to}</b>`, why, netHtml(jumper.net)];
}

function rowHtml(step) {
  const [kind, number, title, detail, net] = stepHtml(step);
  return `<button class="step ${kind}" data-step="${step.id}" aria-pressed="false"><span class="n">${number}</span><span>${title}</span>${net || detail ? `<small>${[net && `<strong>${net}</strong>`, detail].filter(Boolean).join(". ")}</small>` : ""}</button>`;
}

const NOTES = {
  interface: "The track sits between two pads under the U4 socket. If the socket is already soldered, lift pin 12 out of it instead of cutting and wire the lifted leg to BUS6.",
  alu_hub: "All needed nets are already on the two old sockets, so no track has to be cut. Each new ALU signal pin gets one wire to a socket hole. Bright wires go to a different hole than before. VCC and GND come from off the board.",
  core_1: "The latch is wired with the BUG-007 correction: D on pin 3, O on pin 2. The current schematic has these reversed, so do not copy the pins from it.",
  core_2: "Cutting pin 27 of TABLE8 separates part of the ground pour, so B_IN0.1 needs its own GND connection. If you lift pin 27 out of the socket instead of cutting, both are unnecessary.",
  core_3: "Pin 27 of TABLE2, TABLE3 and TABLE5 also carries ground from one part of the board to another, so two more pins need a GND connection after the cuts. If you lift every pin 27 out of its socket instead of cutting, the cuts and both GND connections are unnecessary.",
};

const NOT_FIXED = {
  alu_hub: "BUG-001 (zero flag) and BUG-006 (argument register clocks)",
  core_1: "BUG-013 (interrupt enable) and BUG-014 (interrupt constant)",
  core_2: "BUG-006 (flag register clock)",
  register_file_accum: "BUG-006 (register clocks)",
  pc: "BUG-017 (open count-down input)",
};

function drawSteps() {
  const panel = $("steps"), sections = [];
  const wires = steps.filter((step) => step.n && step.type === "jump"), straight = steps.filter((step) => step.type === "jump" && !step.n);
  const cuts = steps.filter((step) => step.type === "cut");
  const bugs = index.boards.find((item) => item.id === board.id).bugs;
  sections.push(`<h2>${board.title}</h2>`);
  if (!steps.length) {
    sections.push("<p>This layout already matches its schematic. Nothing to remove or add.</p>");
  } else {
    sections.push(`<p>${bugs.map((bug) => `${bug}: ${BUGS[bug]}`).join("<br>")}</p>`);
    if (NOTES[board.id]) sections.push(`<p class="note">${NOTES[board.id]}</p>`);
    const section = (title, count, items) => items.length && sections.push(`<h3>${title}<span>${count}</span></h3>${items.map(rowHtml).join("")}`);
    section("Remove parts", "", steps.filter((step) => step.type === "old"));
    section("Cut", cuts.length, cuts);
    section("Add parts", "", steps.filter((step) => step.type === "new"));
    section(board.id === "alu_hub" ? "Rewired pins" : "Jumpers", wires.length, wires);
    section("Connect off the board", board.externals.length, steps.filter((step) => step.type === "external"));
    if (straight.length) sections.push(`<details><summary style="margin:18px 16px 4px;cursor:pointer;font-weight:650">Unchanged pins, wired to the same socket hole (${straight.length})</summary>${straight.map(rowHtml).join("")}</details>`);
  }
  const footer = [`Layout as fabricated (<code>61b65db</code>), compared with the ${index.revision ? `schematics at <code>${escapeHtml(index.revision)}</code>` : "current schematics"}.`];
  if (steps.length) footer.push(`With these changes applied, all ${board.verified} nets match the target netlist.`);
  if (NOT_FIXED[board.id]) footer.push(`Not included, because the schematics do not fix it yet: ${NOT_FIXED[board.id]}.`);
  sections.push(`<footer>${footer.join(" ")}</footer>`);
  panel.innerHTML = sections.join("");
  panel.scrollTop = 0;
}

async function open(id) {
  if (!cache.has(id)) cache.set(id, fetch(`data/${id}.json`).then((response) => {
    if (!response.ok) throw new Error(`Could not load ${id}: HTTP ${response.status}`);
    return response.json();
  }));
  const data = await cache.get(id);
  if (location.hash.slice(1) !== id) return;
  board = data;
  selected = null;
  steps = collectSteps();
  const [x, y, w, h] = board.box;
  const corners = [[x - 3, y - 3], [x + w + 3, y + h + 3]];
  for (const part of board.parts) {
    const box = pinBox(part.pins, 11);
    corners.push([box.x, box.y], [box.x + box.w, box.y + box.h]);
  }
  home = boxOf(corners, 0);
  home.y -= 10;
  home.h += 18;
  document.title = `${board.title} · CPU8 board rework`;
  for (const tab of $("tabs").children) tab.setAttribute("aria-current", tab.dataset.id === id);
  $("layers").lastChild.hidden = id !== "alu_hub";
  fit();
  draw();
  drawSteps();
}

function showTip(event) {
  const target = event.target, tip = $("tip");
  let html = "";
  if (target.dataset?.pad) {
    const pad = board.pads[target.dataset.pad];
    const change = board.changes.find((item) => item.pin === pad.pin);
    html = `<b>${markup(pad.pin)}</b> ${markup(usefulFunction(pad))}\n${netHtml(pad.net)}`;
    if (change) html += `\n<span style="color:var(--wire)">becomes ${netHtml(change.new)}</span>`;
  } else if (target.dataset?.newpin) {
    html = `<b>new ${target.dataset.newpin}</b>\n${netHtml(board.targets[target.dataset.newpin])}`;
  } else if (target.dataset?.jump) {
    const { jumper } = steps[target.dataset.jump];
    html = `<b>${pinHtml(jumper.from)} → ${pinHtml(jumper.to)}</b>\n${netHtml(jumper.net)}`;
  } else if (target.dataset?.net) html = netHtml(target.dataset.net);
  tip.hidden = !html;
  if (!html) return;
  tip.innerHTML = html;
  const bounds = stage.getBoundingClientRect(), x = event.clientX - bounds.left, y = event.clientY - bounds.top;
  tip.style.left = `${Math.min(x + 14, bounds.width - tip.offsetWidth - 6)}px`;
  tip.style.top = `${Math.min(y + 14, bounds.height - tip.offsetHeight - 6)}px`;
}

function toBoard(x, y) {
  const point = new DOMPoint(x, y).matrixTransform(svg.getScreenCTM().inverse());
  return [point.x, point.y];
}

function zoomAt(x, y, factor) {
  const [px, py] = toBoard(x, y);
  const width = Math.min(home.w * 1.6, Math.max(5, view.w * factor)), ratio = width / view.w;
  setView({ x: px - (px - view.x) * ratio, y: py - (py - view.y) * ratio, w: width, h: view.h * ratio });
}

const pointers = new Map();
let travelled = 0;
svg.addEventListener("wheel", (event) => {
  event.preventDefault();
  zoomAt(event.clientX, event.clientY, Math.exp(Math.max(-60, Math.min(60, event.deltaY)) * 0.004));
}, { passive: false });
svg.addEventListener("pointerdown", (event) => {
  if (!pointers.size) travelled = 0;
  pointers.set(event.pointerId, event);
});
window.addEventListener("pointermove", (event) => {
  const last = pointers.get(event.pointerId);
  if (!last) { if (svg.contains(event.target)) showTip(event); else $("tip").hidden = true; return; }
  $("tip").hidden = true;
  travelled += Math.hypot(event.clientX - last.clientX, event.clientY - last.clientY);
  if (pointers.size === 2) {
    const other = [...pointers.values()].find((item) => item.pointerId !== event.pointerId);
    const spread = (item) => Math.hypot(item.clientX - other.clientX, item.clientY - other.clientY);
    zoomAt((event.clientX + other.clientX) / 2, (event.clientY + other.clientY) / 2, spread(last) / Math.max(1, spread(event)));
  } else if (travelled > 4) {
    svg.classList.add("dragging");
    const [ax, ay] = toBoard(last.clientX, last.clientY), [bx, by] = toBoard(event.clientX, event.clientY);
    setView({ ...view, x: view.x + ax - bx, y: view.y + ay - by });
  }
  pointers.set(event.pointerId, event);
});
for (const type of ["pointerup", "pointercancel"]) window.addEventListener(type, (event) => {
  const wasDown = pointers.delete(event.pointerId);
  svg.classList.remove("dragging");
  if (!wasDown || travelled > 4 || type === "pointercancel") return;
  const step = event.target.closest?.("[data-step]");
  if (step) select(Number(step.dataset.step), { zoom: false });
  else if (selected !== null) select(selected, { zoom: false });
});
$("steps").addEventListener("click", (event) => {
  const row = event.target.closest(".step");
  if (row) select(Number(row.dataset.step));
});
$("fit").addEventListener("click", () => { selected = null; applySelection(); fit(); });
$("flip").addEventListener("click", () => {
  view = { ...view, x: 2 * axis() - view.x - view.w };
  isFlipped = !isFlipped;
  $("flip").setAttribute("aria-pressed", isFlipped);
  setView(view);
  draw();
});
for (const [key, name] of LAYERS) {
  const button = document.createElement("button");
  button.textContent = name;
  button.setAttribute("aria-pressed", "true");
  button.addEventListener("click", () => {
    const isHidden = svg.classList.toggle(`hide-${key}`);
    button.setAttribute("aria-pressed", !isHidden);
  });
  $("layers").append(button);
}
new ResizeObserver(() => { if (view) sizeMarks(); }).observe(svg);
window.addEventListener("hashchange", route);

function route() {
  const id = location.hash.slice(1);
  if (index.boards.some((item) => item.id === id)) {
    open(id).catch((error) => { $("steps").innerHTML = `<p>${escapeHtml(error.message)}</p>`; });
  } else location.replace(`#${index.boards[0].id}`);
}

fetch("data/index.json").then((response) => response.json()).then((data) => {
  index = data;
  for (const item of index.boards) {
    const tab = document.createElement("button");
    tab.dataset.id = item.id;
    tab.className = item.bugs.length ? "" : "clean";
    tab.innerHTML = `${item.title}<i>${item.bugs.length ? item.bugs.map((bug) => Number(bug.slice(4))).map((n) => `#${n}`).join(" ") : "no change"}</i>`;
    tab.addEventListener("click", () => { location.hash = item.id; });
    $("tabs").append(tab);
  }
  route();
});
