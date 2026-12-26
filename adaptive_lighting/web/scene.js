// Draws the road at night. Darkness is a layer of its own that the lamps cut
// holes into, so whoever stands below a dim lamp really is hard to see.

const HEIGHT = 364;
const MIN_WIDTH = 860;
const SIDE = 34;
const LAMP_HEAD = 88;
const GROUND = 194;
const WALK = { top: 204, bottom: 234 };
const ROAD = { top: 240, bottom: 308 };
const FEET = 228;
const LANES = { "-1": 268, "1": 301 }; // Right-hand traffic: the near lane drives right.
const POOL_Y = 254;
const PAINTS = ["#c9d1dc", "#b5483f", "#4f78b3", "#d9b45c", "#6d9a78"];
const JACKETS = ["#e07a5f", "#7fb3a6", "#d6c06a", "#8fa8d8", "#c98bb0"];
// Eyes see a lamp at 10% power as far brighter than a tenth of a full one.
const visible = (level) => level ** 0.55;
const FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif';

const decimal = new Intl.NumberFormat("tr", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

export function createScene(canvas, setup) {
  const context = canvas.getContext("2d");
  const backdrop = document.createElement("canvas");
  const darkness = document.createElement("canvas");
  let width = 0;
  let scale = 1;

  const toX = (meters) => SIDE + (meters / setup.road_length_m) * (width - 2 * SIDE);

  function resize() {
    const wanted = Math.max(canvas.parentElement.clientWidth, MIN_WIDTH);
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    if (wanted === width && ratio === scale) return;
    width = wanted;
    scale = ratio;
    for (const layer of [canvas, backdrop, darkness]) {
      layer.width = Math.round(width * scale);
      layer.height = Math.round(HEIGHT * scale);
    }
    canvas.style.width = `${width}px`;
    canvas.style.height = `${HEIGHT}px`;
    drawBackdrop(prepare(backdrop), width);
  }

  function prepare(layer) {
    const target = layer.getContext("2d");
    target.setTransform(scale, 0, 0, scale, 0, 0);
    return target;
  }

  function draw(view) {
    resize();
    prepare(canvas);
    context.globalCompositeOperation = "source-over";
    context.drawImage(backdrop, 0, 0, width, HEIGHT);

    const lamps = setup.lamp_positions_m.map((meters, index) => ({
      x: toX(meters),
      level: view.duties[index] / 255,
    }));
    for (const lamp of lamps) drawPost(context, lamp.x);

    const cars = view.objects.filter((item) => item.kind === "vehicle");
    const people = view.objects.filter((item) => item.kind === "pedestrian");
    for (const person of people) drawPerson(context, toX(person.position_m), person);
    for (const direction of [-1, 1]) {
      for (const car of cars) {
        if (heading(car) === direction) drawCar(context, toX(car.position_m), car);
      }
    }

    const reach = ((width - 2 * SIDE) / lamps.length) * 0.78;
    drawDarkness(lamps, cars, reach);
    drawLight(lamps, cars, reach);
    drawReadings(context, lamps);
    drawTags(context, view.tracks, toX, width);
  }

  function drawDarkness(lamps, cars, reach) {
    const shade = prepare(darkness);
    shade.globalCompositeOperation = "source-over";
    shade.clearRect(0, 0, width, HEIGHT);
    shade.fillStyle = "rgba(5, 8, 17, 0.84)";
    shade.fillRect(0, GROUND, width, ROAD.bottom + 10 - GROUND);
    shade.globalCompositeOperation = "destination-out";
    for (const lamp of lamps) {
      pool(shade, lamp.x, POOL_Y, reach, 82, `rgba(0, 0, 0, ${0.95 * visible(lamp.level)})`);
    }
    for (const car of cars) {
      const x = toX(car.position_m) + heading(car) * 48;
      pool(shade, x, LANES[heading(car)] - 6, 44, 13, "rgba(0, 0, 0, 0.6)");
    }
    context.drawImage(darkness, 0, 0, width, HEIGHT);
  }

  function drawLight(lamps, cars, reach) {
    context.globalCompositeOperation = "lighter";
    for (const { x, level } of lamps) {
      pool(context, x, POOL_Y, reach, 78, `rgba(255, 196, 104, ${0.2 * level})`);
      const beam = context.createLinearGradient(0, LAMP_HEAD, 0, POOL_Y);
      beam.addColorStop(0, `rgba(255, 214, 138, ${0.3 * level})`);
      beam.addColorStop(1, "rgba(255, 214, 138, 0)");
      context.fillStyle = beam;
      context.beginPath();
      context.moveTo(x - 9, LAMP_HEAD + 4);
      context.lineTo(x + 9, LAMP_HEAD + 4);
      context.lineTo(x + reach * 0.7, POOL_Y);
      context.lineTo(x - reach * 0.7, POOL_Y);
      context.fill();
      pool(context, x, LAMP_HEAD + 3, 34, 24, `rgba(255, 220, 150, ${0.75 * visible(level)})`);
    }
    for (const car of cars) {
      const x = toX(car.position_m) + heading(car) * 48;
      pool(context, x, LANES[heading(car)] - 6, 42, 11, "rgba(255, 240, 205, 0.3)");
    }
    context.globalCompositeOperation = "source-over";
    for (const { x, level } of lamps) {
      const mix = (dark, bright) => Math.round(dark + (bright - dark) * visible(level));
      context.fillStyle = `rgb(${mix(84, 255)}, ${mix(88, 238)}, ${mix(98, 200)})`;
      roundRect(context, x - 11, LAMP_HEAD, 22, 5, 2.5);
    }
  }

  return { draw };
}

// Ids may be numbers or text; either way an object keeps its color.
function pick(colors, id) {
  let sum = 0;
  for (const letter of String(id)) sum = (sum * 31 + letter.codePointAt(0)) % 9973;
  return colors[sum % colors.length];
}

function heading(item) {
  return item.velocity_mps < 0 ? -1 : 1;
}

function pool(target, x, y, radiusX, radiusY, color) {
  target.save();
  target.translate(x, y);
  target.scale(1, radiusY / radiusX);
  const gradient = target.createRadialGradient(0, 0, 0, 0, 0, radiusX);
  gradient.addColorStop(0, color);
  gradient.addColorStop(0.45, color);
  gradient.addColorStop(1, color.replace(/[\d.]+\)$/, "0)"));
  target.fillStyle = gradient;
  target.beginPath();
  target.arc(0, 0, radiusX, 0, 2 * Math.PI);
  target.fill();
  target.restore();
}

function roundRect(target, x, y, width, height, radius) {
  target.beginPath();
  target.roundRect(x, y, width, height, radius);
  target.fill();
}

function drawBackdrop(target, width) {
  const sky = target.createLinearGradient(0, 0, 0, GROUND);
  sky.addColorStop(0, "#080b14");
  sky.addColorStop(1, "#182036");
  target.fillStyle = sky;
  target.fillRect(0, 0, width, HEIGHT);

  // A fixed pseudo-random row of houses: the street looks the same every time.
  let seed = 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (let x = -10; x < width; ) {
    const house = { width: 54 + random() * 66, height: 34 + random() * 52 };
    const top = GROUND - house.height;
    target.fillStyle = "#10162a";
    target.fillRect(x, top, house.width, house.height);
    for (let row = top + 10; row < GROUND - 14; row += 17) {
      for (let column = x + 9; column < x + house.width - 11; column += 15) {
        target.fillStyle = random() < 0.1 ? "#57492f" : "#161d34";
        target.fillRect(column, row, 6, 8);
      }
    }
    x += house.width + 4 + random() * 22;
  }

  target.fillStyle = "#35503f";
  target.fillRect(0, GROUND, width, WALK.top - GROUND);
  target.fillStyle = "#8d8a86";
  target.fillRect(0, WALK.top, width, WALK.bottom - WALK.top);
  target.fillStyle = "#b9b5ae";
  target.fillRect(0, WALK.bottom, width, ROAD.top - WALK.bottom);
  target.fillStyle = "#4b4e57";
  target.fillRect(0, ROAD.top, width, ROAD.bottom - ROAD.top);
  target.fillStyle = "#d9d6cd";
  for (let x = 8; x < width; x += 44) target.fillRect(x, 273, 22, 2.5);
  target.fillStyle = "#b9b5ae";
  target.fillRect(0, ROAD.bottom, width, 5);
  target.fillStyle = "#0b0e15";
  target.fillRect(0, ROAD.bottom + 5, width, HEIGHT);
}

function drawPost(target, x) {
  target.fillStyle = "#59606e";
  target.fillRect(x - 1.5, LAMP_HEAD + 4, 3, WALK.top - LAMP_HEAD);
  roundRect(target, x - 4, WALK.top - 4, 8, 8, 2);
}

function drawPerson(target, x, person) {
  // One full step cycle every 1.5 m, so the feet match the ground they cover.
  const swing = Math.sin((person.position_m / 1.5) * 2 * Math.PI) * 6;
  const moving = Math.abs(person.velocity_mps) > 0.05;
  const stride = moving ? swing : 2;
  target.save();
  target.translate(x, FEET);
  target.lineCap = "round";
  target.strokeStyle = "#2c3447";
  target.lineWidth = 4;
  target.beginPath();
  target.moveTo(-stride, 0);
  target.lineTo(0, -13);
  target.lineTo(stride, 0);
  target.stroke();
  target.strokeStyle = pick(JACKETS, person.id);
  target.lineWidth = 8;
  target.beginPath();
  target.moveTo(0, -15);
  target.lineTo(0, -23);
  target.stroke();
  target.lineWidth = 3;
  target.beginPath();
  target.moveTo(0, -23);
  target.lineTo(-stride * 0.8, -13);
  target.stroke();
  target.fillStyle = "#e8c4a0";
  target.beginPath();
  target.arc(0, -32, 4.5, 0, 2 * Math.PI);
  target.fill();
  target.restore();
}

function drawCar(target, x, car) {
  target.save();
  target.translate(x, LANES[heading(car)]);
  target.scale(heading(car), 1);
  target.fillStyle = pick(PAINTS, car.id);
  target.beginPath();
  target.moveTo(-17, -13);
  target.lineTo(-10, -23);
  target.lineTo(7, -23);
  target.lineTo(16, -13);
  target.fill();
  roundRect(target, -28, -14, 56, 10, 4);
  target.fillStyle = "#27303f";
  target.beginPath();
  target.moveTo(-13, -14);
  target.lineTo(-8, -21);
  target.lineTo(6, -21);
  target.lineTo(12, -14);
  target.fill();
  target.fillStyle = "#fff3d2";
  target.fillRect(25, -12, 3, 4);
  target.fillStyle = "#e5483d";
  target.fillRect(-28, -12, 3, 4);
  for (const wheel of [-17, 17]) {
    target.fillStyle = "#14161b";
    target.beginPath();
    target.arc(wheel, -4.5, 5, 0, 2 * Math.PI);
    target.fill();
    target.fillStyle = "#8b919c";
    target.beginPath();
    target.arc(wheel, -4.5, 2, 0, 2 * Math.PI);
    target.fill();
  }
  target.restore();
}

function drawReadings(target, lamps) {
  target.textAlign = "center";
  lamps.forEach(({ x, level }, index) => {
    target.fillStyle = "#ecebe4";
    target.font = `600 15px ${FONT}`;
    target.fillText(`%${Math.round(level * 100)}`, x, 62);
    target.fillStyle = "#9aa3b4";
    target.font = `12px ${FONT}`;
    target.fillText(`L${index + 1}`, x, 42);
  });
}

function describe(track) {
  const speed = Math.abs(track.velocity_mps);
  const pedestrian = track.kind === "pedestrian";
  const name = pedestrian ? "Yaya" : "Araç";
  if (speed < 0.05) return `${name} duruyor`;
  const text = pedestrian ? `${decimal.format(speed)} m/s` : `${Math.round(speed * 3.6)} km/sa`;
  return track.velocity_mps > 0 ? `${name} ${text} →` : `← ${name} ${text}`;
}

function drawTags(target, tracks, toX, width) {
  target.font = `12px ${FONT}`;
  target.textAlign = "center";
  for (const [kind, firstRow, rowStep] of [["pedestrian", 178, -23], ["vehicle", 327, 23]]) {
    const rows = [];
    const sorted = tracks
      .filter((track) => track.kind === kind)
      .sort((a, b) => a.position_m - b.position_m);
    for (const track of sorted) {
      const text = describe(track);
      const size = target.measureText(text).width + 16;
      const x = Math.min(Math.max(toX(track.position_m), size / 2 + 4), width - size / 2 - 4);
      // The first row whose last tag ends before this one starts.
      let row = rows.findIndex((end) => end + 4 <= x - size / 2);
      if (row < 0) row = rows.length < 2 ? rows.length : 1;
      rows[row] = x + size / 2;
      const y = firstRow + row * rowStep;
      target.fillStyle = "#2a3347";
      roundRect(target, x - size / 2, y - 10, size, 20, 6);
      target.fillStyle = "#ecebe4";
      target.fillText(text, x, y + 4);
    }
  }
}
