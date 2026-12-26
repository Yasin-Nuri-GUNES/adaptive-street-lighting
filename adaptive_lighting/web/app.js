import { createScene } from "./scene.js";

const CHART_WINDOW_S = 120;
const SAMPLE_S = 0.5;
const FRAME_MS = 50; // The server sends a state this often.
const $ = (id) => document.getElementById(id);
const number = (value, digits = 0) =>
  value.toLocaleString("tr", { minimumFractionDigits: digits, maximumFractionDigits: digits });
const clock = (seconds) => {
  const whole = Math.floor(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
};

const setup = await (await fetch("api/setup")).json();
const scene = createScene($("scene"), setup);
let previous = null;
let current = null;
let receivedAt = 0;
let history = [];
let hoverTime = null;

// ---- Talking to the server ------------------------------------------------

async function send(type, data = {}) {
  try {
    const response = await fetch("api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ type, ...data }),
    });
    if (response.status === 400 && type === "add") {
      showStatus("Yol dolu, birinin çıkmasını bekle", "alert", 2500);
    }
  } catch {
    showStatus("Komut gönderilemedi, program kapanmış olabilir", "alert");
  }
}

const stream = new EventSource("api/stream");
stream.onmessage = (event) => {
  const state = JSON.parse(event.data);
  const restarted = !current || current.run_id !== state.run_id;
  previous = restarted ? state : current;
  current = state;
  receivedAt = performance.now();
  if (restarted) history = [];
  const last = history.at(-1);
  if (!last || state.time_s - last.time >= SAMPLE_S) {
    history.push({ time: state.time_s, power: state.adaptive_power_w });
    history = history.filter((point) => point.time >= state.time_s - CHART_WINDOW_S - 1);
    drawChart();
  }
  showState(state);
};
stream.onerror = () =>
  showStatus("Bağlantı koptu. Terminaldeki program kapanmış olabilir.", "alert");

// ---- Scene ----------------------------------------------------------------

function blend(before, after, share) {
  const known = new Map(before.map((item) => [item.id, item]));
  return after.map((item) => {
    const old = known.get(item.id);
    if (!old) return item;
    const position = old.position_m + (item.position_m - old.position_m) * share;
    return { ...item, position_m: position };
  });
}

function animate() {
  if (current) {
    const share = Math.min((performance.now() - receivedAt) / FRAME_MS, 1);
    scene.draw({
      duties: current.duties.map(
        (duty, index) => previous.duties[index] + (duty - previous.duties[index]) * share,
      ),
      objects: blend(previous.objects, current.objects, share),
      tracks: blend(previous.tracks, current.tracks, share),
    });
  }
  requestAnimationFrame(animate);
}
requestAnimationFrame(animate);

// ---- Controls and numbers -------------------------------------------------

function setText(element, text) {
  if (element.textContent !== text) element.textContent = text;
}

let noticeUntil = 0;
function showStatus(text, kind, holdMs = 0) {
  noticeUntil = performance.now() + holdMs;
  setText($("status"), text);
  $("status").dataset.kind = kind;
}

function statusOf(state) {
  if (state.failsafe) return ["Sensörden veri gelmiyor: güvenli mod, bütün yol aydınlık", "alert"];
  if (state.finished) return ["Senaryo bitti", "idle"];
  if (state.paused) return ["Duraklatıldı", "idle"];
  return ["Çalışıyor", "ok"];
}

function showState(state) {
  if (performance.now() >= noticeUntil) showStatus(...statusOf(state));
  const total = state.duration_s ? ` / ${clock(state.duration_s)}` : "";
  setText($("clock"), clock(state.time_s) + total);

  const scenario = setup.scenarios.find((item) => item.name === state.scenario);
  if (document.activeElement !== $("scenario")) $("scenario").value = state.scenario;
  setText($("scenario-text"), scenario.description);
  setText($("pause"), state.paused ? "Devam et" : "Duraklat");
  $("pause").disabled = state.finished;
  for (const button of $("speeds").children) {
    button.setAttribute("aria-pressed", String(Number(button.dataset.speed) === state.speed));
  }
  for (const button of $("senders").querySelectorAll("button")) {
    button.disabled = state.paused || state.replaying;
  }
  $("noise").checked = state.noise && !state.replaying;
  $("noise").disabled = state.replaying;
  $("cut").checked = !state.sensor_connected;
  if (document.activeElement !== $("base-level")) {
    $("base-level").value = Math.round(state.base_level * 100);
  }
  setText($("base-level-text"), `%${$("base-level").value}`);

  setText($("saving"), `%${number(state.saving_percent)}`);
  setText($("fixed"), `${number(state.fixed_wh, 1)} Wh`);
  setText($("adaptive"), `${number(state.adaptive_wh, 1)} Wh`);
  // Without the simulated truth nobody knows who really passed below a lamp.
  const noPasses = state.replaying ? "Kayıtta ölçülemez" : "Henüz yok";
  setText($("passes"), state.passes ? `${state.lit_passes} / ${state.passes}` : noPasses);
}

for (const { name, title } of setup.scenarios) $("scenario").add(new Option(title, name));
for (const speed of setup.speeds) {
  const button = document.createElement("button");
  button.textContent = `${speed}×`;
  button.dataset.speed = speed;
  button.onclick = () => send("speed", { value: speed });
  $("speeds").append(button);
}
$("scenario").onchange = (event) => send("scenario", { value: event.target.value });
$("pause").onclick = () => send("pause", { value: !current.paused });
$("restart").onclick = () => send("restart");
$("noise").onchange = (event) => send("noise", { value: event.target.checked });
$("cut").onchange = (event) => send("sensor", { value: !event.target.checked });
$("base-level").oninput = (event) => send("base_level", { value: event.target.value / 100 });
for (const button of $("senders").querySelectorAll("button")) {
  button.onclick = () =>
    send("add", {
      kind: button.dataset.kind,
      direction: Number(button.dataset.direction),
      speed_kmh: Number($("vehicle-speed").value),
    });
}

// ---- Power chart ----------------------------------------------------------

const SVG = "http://www.w3.org/2000/svg";
const chart = $("chart");
const PLOT = { left: 40, right: 58, top: 24, bottom: 22 };

function shape(name, attributes, text) {
  const element = document.createElementNS(SVG, name);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
  if (text !== undefined) element.textContent = text;
  return element;
}

function chartScale() {
  const width = chart.clientWidth;
  const height = chart.clientHeight;
  const end = Math.max(current?.time_s ?? 0, CHART_WINDOW_S);
  const start = end - CHART_WINDOW_S;
  return {
    width, height, start, end,
    x: (time) =>
      PLOT.left + ((time - start) / CHART_WINDOW_S) * (width - PLOT.left - PLOT.right),
    y: (power) =>
      PLOT.top + (1 - power / setup.max_power_w) * (height - PLOT.top - PLOT.bottom),
    timeAt: (x) =>
      start + ((x - PLOT.left) / (width - PLOT.left - PLOT.right)) * CHART_WINDOW_S,
  };
}

function drawChart() {
  const { width, height, start, end, x, y } = chartScale();
  const svg = shape("svg", { viewBox: `0 0 ${width} ${height}` });
  const right = width - PLOT.right;

  for (const share of [0, 0.25, 0.5, 0.75]) {
    const power = setup.fixed_power_w * share;
    const line = share === 0 ? "axis" : "grid";
    svg.append(
      shape("line", { class: line, x1: PLOT.left, x2: right, y1: y(power), y2: y(power) }),
      shape("text", { x: PLOT.left - 8, y: y(power) + 4, "text-anchor": "end" }, number(power)),
    );
  }
  for (let time = Math.ceil(start / 30) * 30; time <= end; time += 30) {
    svg.append(shape("text", { x: x(time), y: height - 4, "text-anchor": "middle" }, clock(time)));
  }

  const points = history.filter((point) => point.time >= start);
  if (points.length) {
    const line = points.map((p) => `${x(p.time).toFixed(1)},${y(p.power).toFixed(1)}`).join("L");
    const last = points.at(-1);
    const area = `M${x(points[0].time)},${y(0)}L${line}L${x(last.time)},${y(0)}z`;
    svg.append(shape("path", { class: "area", d: area }));
    const fixedY = y(setup.fixed_power_w);
    // Close to the reference line the value moves below it to stay readable.
    const crowded = Math.abs(y(last.power) - fixedY) < 14;
    const valueY = crowded ? fixedY + 20 : y(last.power) + 4;
    svg.append(
      shape("line", { class: "reference", x1: PLOT.left, x2: right, y1: fixedY, y2: fixedY }),
      shape(
        "text",
        { class: "value", x: PLOT.left, y: fixedY - 9 },
        `Sabit aydınlatma: ${number(setup.fixed_power_w)} W`,
      ),
      shape("path", { class: "line", d: `M${line}` }),
      shape("circle", { cx: x(last.time), cy: y(last.power), r: 5 }),
      shape(
        "text",
        { class: "value", x: x(last.time) + 10, y: valueY },
        `${number(last.power)} W`,
      ),
    );
  }

  const hovered = hoverTime === null ? null : nearest(points, hoverTime);
  if (hovered) {
    const lineX = x(hovered.time);
    svg.append(
      shape("line", { class: "axis", x1: lineX, x2: lineX, y1: PLOT.top, y2: y(0) }),
      shape("circle", { cx: lineX, cy: y(hovered.power), r: 5 }),
    );
    showTip(hovered, lineX, y(hovered.power));
  } else {
    $("tip").hidden = true;
  }
  chart.replaceChildren(svg);
}

function nearest(points, time) {
  return points.reduce(
    (best, point) =>
      !best || Math.abs(point.time - time) < Math.abs(best.time - time) ? point : best,
    null,
  );
}

function showTip(point, x, y) {
  const tip = $("tip");
  const value = document.createElement("b");
  value.textContent = `${number(point.power)} W adaptif`;
  tip.replaceChildren(value, `${number(setup.fixed_power_w)} W sabit, ${clock(point.time)}`);
  tip.hidden = false;
  const room = chart.offsetLeft + chart.clientWidth - tip.offsetWidth;
  tip.style.left = `${Math.min(chart.offsetLeft + x + 12, room)}px`;
  tip.style.top = `${Math.max(chart.offsetTop + y - tip.offsetHeight - 12, 0)}px`;
}

function hover(time) {
  hoverTime = time;
  drawChart();
}
chart.addEventListener("pointermove", (event) =>
  hover(chartScale().timeAt(event.clientX - chart.getBoundingClientRect().left)),
);
chart.addEventListener("pointerleave", () => hover(null));
chart.addEventListener("focus", () => {
  if (chart.matches(":focus-visible")) hover(history.at(-1)?.time ?? null);
});
chart.addEventListener("blur", () => hover(null));
chart.addEventListener("keydown", (event) => {
  const step = { ArrowLeft: -2, ArrowRight: 2 }[event.key];
  if (!step || !history.length) return;
  event.preventDefault();
  const from = hoverTime ?? history.at(-1).time;
  hover(Math.min(Math.max(from + step, history[0].time), history.at(-1).time));
});
new ResizeObserver(drawChart).observe(chart);
