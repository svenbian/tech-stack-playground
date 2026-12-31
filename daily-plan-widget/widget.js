// DAILY PLAN WIDGET
// Shows today's plan from a JSON list like SAMPLE_PLAN below.

// ===== 1. WHERE THE PLAN COMES FROM: CHANGE THIS ONE LINE =====
// Empty = use the sample plan. To use your own, put its https address here,
// and add the address's host name to "hosts" in widget.json.
const PLAN_URL = "";
// ==============================================================

// 24-hour local times. Items must not overlap.
const SAMPLE_PLAN = [
  { start_time: "07:30", end_time: "08:00", title: "Eat breakfast" },
  { start_time: "08:15", end_time: "09:00", title: "Morning walk" },
  { start_time: "09:30", end_time: "11:00", title: "Study Python" },
  { start_time: "11:30", end_time: "12:00", title: "Call the dentist" },
  { start_time: "13:00", end_time: "14:30", title: "Work on CV" },
  { start_time: "17:30", end_time: "18:30", title: "Gym" },
  { start_time: "21:00", end_time: "22:00", title: "Read" },
];

// ===== 2. COLORS: each has a light mode and a dark mode value =====
const GROUND = { light: "#F3FBFA", dark: "#0C1B1A" };
const INK = { light: "#0C2321", dark: "#E9F6F4" };
const GRAY = { light: "#0C2321B3", dark: "#E9F6F4B3" };
const DIM = { light: "#0C23219E", dark: "#E9F6F48C" };   // finished items
const TEAL = { light: "#0F766E", dark: "#4FD1C5" };      // the current item

// ===== 3. HELPERS =====
const FULL = { maxWidth: "infinity", maxHeight: "infinity" };
const LEFT = { maxWidth: "infinity", frameAlign: "leading" };
const t = (s, font, weight, o = {}) => Text(String(s), { font, weight, color: INK, lineLimit: 1, ...o });
const minutes = time => +time.slice(0, 2) * 60 + +time.slice(3);
const settingsOf = ctx => ctx.settings ?? Object.fromEntries(Object.entries(widget.settings).map(([key, s]) => [key, s.default]));
const dayKey = ms => { const d = new Date(ms); return d.getFullYear() + "-" + (d.getMonth() + 1) + "-" + d.getDate(); };
const span = i => i.start_time + "–" + i.end_time;

// Keep only items that make sense, in time order, so one bad item can't break the widget.
const TIME = /^([01]\d|2[0-3]):[0-5]\d$/;
const clean = list => list
  .filter(i => i && TIME.test(i.start_time) && TIME.test(i.end_time) && i.end_time > i.start_time && i.title)
  .map(i => ({ start_time: i.start_time, end_time: i.end_time, title: String(i.title).slice(0, 80) }))
  .sort((a, b) => (a.start_time < b.start_time ? -1 : 1)).slice(0, 40);

// A saved plan counts only on the day it was fetched, so yesterday's never shows as today's.
const planOf = ctx => (!PLAN_URL ? SAMPLE_PLAN : ctx.state.day === dayKey(ctx.now) ? ctx.state.items : []);

// Everything the pictures need to know about this moment.
function look(ctx) {
  const d = new Date(ctx.now), now = d.getHours() * 60 + d.getMinutes();
  const items = planOf(ctx).map(i => ({ ...i, state: now >= minutes(i.end_time) ? "done" : now >= minutes(i.start_time) ? "now" : "next" }));
  const at = items.findIndex(i => i.state !== "done"), main = items[at];
  return { now, items, main, at, offline: !!(PLAN_URL && ctx.state.offline),
    label: !main ? "Today" : main.state === "now" ? "Now" : "Next" };
}

// The day as an arc: thick parts are planned items, the dot is the present time.
function arc(v, w, h) {
  const first = minutes(v.items[0].start_time), length = minutes(v.items[v.items.length - 1].end_time) - first, pad = 6;
  const point = share => [(pad + (w - 2 * pad) * (0.5 - 0.5 * Math.cos(share * Math.PI))) / w, (pad + (h - 2 * pad) * (1 - Math.sin(share * Math.PI))) / h];
  const curve = (a, b, steps, paint) => Path({ d: Array.from({ length: steps + 1 }, (_, n) => [n ? "L" : "M", ...point(a + (b - a) * n / steps).map(p => +p.toFixed(3))]), width: w, height: h, lineCap: "round", ...paint });
  const [x, y] = point(Math.min(1, Math.max(0, (v.now - first) / length)));
  return ZStack({ align: "topLeading", width: w, height: h, label: "Your day so far" },
    curve(0, 1, 24, { stroke: { color: INK, opacity: 0.18 }, lineWidth: 2 }),
    v.items.map(i => curve((minutes(i.start_time) - first) / length, (minutes(i.end_time) - first) / length, 5, { stroke: i.state === "done" ? { color: TEAL, opacity: 0.4 } : TEAL, lineWidth: 5, lineCap: "butt" })),
    Circle({ fill: INK, width: 12, height: 12, offset: { x: x * w - 6, y: y * h - 6 } }));
}

// The main item in words: Now or Next, its title, its times.
// A title longer than "fits" letters gets the smaller font and more lines.
const hero = (v, font, fits, smaller, lines) => VStack({ align: "leading", spacing: 4, ...LEFT },
  HStack({ spacing: 8 }, t(v.label, 15, "semibold", { color: TEAL, ...LEFT }), v.offline ? t("Offline", 15, "regular", { color: GRAY, fixedSize: true }) : null),
  t(v.main ? v.main.title : "All done", v.main?.title.length > fits ? smaller : font, "bold", { lineLimit: lines, minScale: 0.8, lineGap: 0, accentable: true, privacy: true, ...LEFT }),
  t(v.main ? span(v.main) : v.items.length + " of " + v.items.length + " finished", 15, "regular", { color: GRAY }));

// One line of the list: mark, time, title.
function row(i, height) {
  const now = i.state === "now", done = i.state === "done", color = now ? TEAL : done ? DIM : INK;
  return HStack({ spacing: 10, height, maxWidth: "infinity" },
    Capsule({ fill: now ? TEAL : { color: INK, opacity: done ? 0.15 : 0.35 }, width: 4, height: now ? 22 : 10 }),
    t(i.start_time, 15, now ? "semibold" : "regular", { color: now ? TEAL : done ? DIM : GRAY, monospacedDigit: true, width: 46, frameAlign: "leading" }),
    t(i.title, i.title.length > 18 ? 13 : 15, now ? "bold" : done ? "regular" : "semibold", { color, lineLimit: 2, lineGap: 0, privacy: true, ...LEFT }),
    now ? t("Now", 15, "semibold", { color: TEAL, fixedSize: true }) : done ? Icon("check", { font: 17, color: DIM, label: "Finished" }) : null);
}

// The list. If the whole day doesn't fit, start at the current item and put finished ones last.
function plan(ctx, v, height, rows) {
  const left = v.items.filter(i => i.state !== "done"), done = settingsOf(ctx).showCompleted || !left.length ? v.items.filter(i => i.state === "done") : [];
  const all = left.length + done.length, items = all <= rows ? [...done, ...left] : [...left, ...done];
  return List({ id: "plan", spacing: 0 },
    Header({ height: 32 }, t((left.length ? left.length + " left today" : "All done today") + (v.offline ? " · offline" : ""), 15, "semibold", { minScale: 0.8, ...LEFT })),
    items.map(i => row(i, (height - 32) / Math.min(rows, Math.max(all, 3)))));
}

// ===== 4. THE WIDGET =====
widget = {
  layout: 2,
  settings: { showCompleted: { title: "Show completed", type: "toggle", default: true } },
  initialState: { items: [], day: "", offline: false },
  refreshMinutes: 15,

  // Runs about every 15 minutes. iOS picks the exact moment.
  async load(ctx) {
    if (!PLAN_URL) return;
    try {
      const reply = await fetch(PLAN_URL);
      if (!reply.ok) throw new Error("HTTP " + reply.status);
      const list = await reply.json();
      if (!Array.isArray(list)) throw new Error("The plan is not a list");
      Object.assign(ctx.state, { items: clean(list), day: dayKey(ctx.now), offline: false });
    } catch (error) {
      ctx.state.offline = true;   // keep the saved plan and show the label
    }
  },

  // Pictures made ahead of time, so the widget changes exactly when an item starts or ends.
  timeline(ctx) {
    const d = new Date(ctx.now), at = m => new Date(d.getFullYear(), d.getMonth(), d.getDate(), 0, m).getTime();
    const times = planOf(ctx).flatMap(i => [minutes(i.start_time) - 10, minutes(i.start_time), minutes(i.end_time)]).map(at);
    for (let n = 1; n <= 4; n++) times.push(ctx.now + n * 900000);   // the dot moves each 15 minutes
    times.push(at(1440));                                            // midnight: a new day
    return [...new Set(times)].filter(ms => ms > ctx.now).sort((a, b) => a - b).slice(0, 60).map(ms => ({ at: ms, state: {} }));
  },

  // A hint to Smart Stacks: useful in the 10 minutes before an item starts.
  relevantNow(ctx) {
    const v = look(ctx);
    return v.items.some(i => minutes(i.start_time) - v.now > 0 && minutes(i.start_time) - v.now <= 10);
  },

  render(ctx) {
    const v = look(ctx), f = ctx.family, W = ctx.width - 40, H = ctx.height - 40;
    const root = { containerBackground: { linear: [GROUND, GROUND] }, tint: TEAL, color: INK, design: "rounded", padding: 4, spacing: 0, align: "leading", ...FULL };
    if (!v.items.length) return VStack({ ...root, align: "center", spacing: 8 },
      Icon("calendar", { font: 34, style: "duotone", color: TEAL, label: "Calendar" }),
      t("No plan for today", 17, "semibold", { lineLimit: 2, textAlign: "center" }),
      v.offline ? t("Offline", 13, "regular", { color: GRAY }) : null);
    if (f === "small") return VStack(root, arc(v, W, 34), Spacer({ minLength: 0 }), hero(v, 17, 22, 13, 3));
    if (f === "medium") return VStack({ ...root, padding: { top: 0, bottom: 4, leading: 4, trailing: 4 } }, plan(ctx, v, H + 4, 3));
    if (f === "extraWide") return HStack({ ...root, spacing: 32 },
      VStack({ align: "leading", spacing: 16, width: (W - 32) / 2, maxHeight: "infinity" }, arc(v, (W - 32) / 2, 170), Spacer({ minLength: 0 }), hero(v, 34, 32, 28, 3)),
      VStack({ spacing: 0, ...FULL }, plan(ctx, v, H, 7)));
    if (f === "large") return VStack(root,
      HStack({ spacing: 16, height: 88, align: "top" }, hero(v, 28, 10, 17, 2), arc(v, 104, 60)),
      Spacer({ minLength: 0, height: 4 }), plan(ctx, v, H - 92, 6));
    return VStack(root, arc(v, W, 130), VStack({ height: 92, ...LEFT, frameAlign: "bottomLeading" }, hero(v, 28, 16, 20, 2)),
      Spacer({ minLength: 0, height: 12 }), plan(ctx, v, H - 234, 7));
  },
  extraWide: ctx => widget.render(ctx),

  // The same facts on the Lock Screen, where iOS chooses the colors.
  lockScreen: {
    circular: ctx => { const v = look(ctx); return VStack({ spacing: 0 }, Text(v.main ? v.label : "Plan", { font: 13 }), Text(v.main ? (v.main.state === "now" ? v.main.end_time : v.main.start_time) : v.items.length ? "Done" : "None", { font: 15, weight: "semibold", lineLimit: 1, minScale: 0.6 })); },
    rectangular: ctx => { const v = look(ctx); return VStack({ align: "leading", spacing: 0, ...LEFT },
      Text(v.main ? v.label + " " + span(v.main) : "Today", { font: 15, weight: "semibold", lineLimit: 1, minScale: 0.6 }),
      Text(v.main ? v.main.title : v.items.length ? "All done" : "No plan for today", { font: v.main?.title.length > 30 ? 13 : 15, lineLimit: 2, minScale: 0.8, privacy: true })); },
    inline: ctx => { const v = look(ctx); return Text(v.main ? (v.main.state === "now" ? "Until " + v.main.end_time : v.main.start_time) + " " + v.main.title.slice(0, 12) : v.items.length ? "Plan: all done" : "No plan for today", { privacy: true }); },
  },
};
