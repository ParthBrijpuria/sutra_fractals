"use strict"
const ME = "Person", INTELLIGENCE = "Intelligence", $ = s => document.querySelector(s)
const still = matchMedia("(prefers-reduced-motion: reduce)")
let name = null      // the canopy on the screen
let last = 0         // the newest entry of its record that is here
let canopy = null, record = []
let mode = null      // what the field sends: null is a new ask, else {label, hint, send}
let side = null      // what the panel shows: ["record"], ["promises"], ["resources"], ["promise", id] or ["resource", name]
let from = null      // where the lit point was, so that it can move

/* ---------- small tools ---------- */
// h("p.class", {attributes}, ...children): text is always text, never HTML
const SVG = ["g", "circle", "path", "text", "defs", "linearGradient", "radialGradient", "stop"]
function h(tag, attrs = {}, ...kids) {
  const [t, ...cls] = tag.split("."), e = SVG.includes(t) ? document.createElementNS("http://www.w3.org/2000/svg", t) : document.createElement(t)
  if (cls.length) e.setAttribute("class", cls.join(" "))
  for (const [k, v] of Object.entries(attrs)) k.startsWith("on") ? e.addEventListener(k.slice(2), v) : v != null && v !== false && e.setAttribute(k, v)
  e.append(...kids.flat(Infinity).filter(k => k != null && k !== false))
  return e
}
const usd = n => "$" + Math.max(0, n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const handle = what => what.split(": ")[0].trim()
const more = what => what.split(": ").slice(1).join(": ")
const amount = (what, n) => what === INTELLIGENCE ? usd(n) : String(+n.toFixed(3))
const uses = xs => xs.map(x => x.how_much ? `${x.resource} (${amount(x.resource, x.how_much)})` : x.resource).join(", ")
const who = by => by === ME ? "You" : by
const cut = (s, n) => s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s
// each canopy keeps one colour, worked out from its name; none of them is the colour of a state
const colour = n => ["#a274ff", "#17c9d1", "#c6e52f", "#ff9142", "#e56bff", "#ffd23f"][[...n].reduce((sum, c) => (sum * 31 + c.codePointAt(0)) >>> 0, 7) % 6]
const isOpen = p => p.worked_out.standing !== "closed"
const fileURL = file => "/files/" + [name, ...file.split("/")].map(encodeURIComponent).join("/")

/* ---------- the door ---------- */
class No extends Error {}
async function knock(path, body) {
  let r, data
  try {
    r = await fetch(path, { method: body ? "POST" : "GET", headers: { "X-Door": "1" }, body: body && JSON.stringify(body) })
    data = await r.json()
  } catch { throw new No("The program doesn't answer. Is it still running?") }
  if (!r.ok) throw Object.assign(new No(data.refused), { answered: true })
  return data
}
let busy = false
async function act(path, body, tell = refused) { // true if the door took it
  if (busy) return false
  busy = true; tell(null)
  try { await knock(path, { by: ME, ...body }); return true }
  catch (e) { if (!(e instanceof No)) throw e; tell(e.message); return false }
  finally { busy = false; look() }
}
function refused(text) { $("#refused").textContent = text || ""; $("#refused").hidden = !text }
const reply = (promise, says, reason) => act("/reply", { canopy: name, promise, says, reason })

async function look() {
  const asked = name
  if (!asked) return
  try {
    const s = await knock(`/canopy?name=${encodeURIComponent(asked)}&since=${last}`)
    $("#lost").hidden = true
    if (!s || asked !== name || s.last <= last) return
    record.push(...s.record.filter(r => r.id > last)); last = s.last; canopy = s.canopy
    draw()
  } catch (e) {
    if (!(e instanceof No)) throw e
    if (e.answered) { choose(null); refused(e.message) } else $("#lost").hidden = false
  }
}
const latest = async () => (await theList("", 1)).canopies[0]?.name
async function choose(n) {
  name = n; last = 0; canopy = null; record = []; from = null
  setMode(null); field.value = ""; show(null); refused(null)
  history.replaceState(null, "", n ? "#" + encodeURIComponent(n) : location.pathname)
  $("#which span").textContent = n || ""; document.body.style.setProperty("--own", colour(n || "")); lookAtAll().catch(() => {})
  for (const s of ["#ask", "#now", "#left", "#parts"]) $(s).hidden = !n
  $("#start").hidden = !!n; document.title = n || "Canopy"
  stage()
  if (n) await look()
  else { const first = await latest().catch(() => null); $("#back").hidden = !first; $("#back").onclick = () => choose(first); $("#start textarea").focus() }
}

/* ---------- what a promise means for the person ---------- */
function current() {
  const all = Object.entries(canopy.promises)
  return all.find(([, p]) => isOpen(p) && !p.worked_out.waits_for_its_turn) || all.at(-1) || []
}
const offered = p => isOpen(p) && p.worked_out.turn === "to" && p.worked_out.answer?.answer === "part" ? p.worked_out.answer.will_be_true : null
const needsMe = p => isOpen(p) && p.to === ME && (p.worked_out.turn === "to" || !!p.worked_out.stuck)
const tone = p => needsMe(p) ? "waits" : isOpen(p) ? p.worked_out.waits_for_its_turn ? "soft" : "works" : p.worked_out.closed_as === "done" ? "done" : "soft"
function standing(p) {
  const w = p.worked_out, a = w.answer?.answer
  if (w.standing === "closed") return { done: "Done", failed: "Not kept", "let go": "Ended", "answered with no": "Said no", "replaced by another promise": "Replaced" }[w.closed_as] || w.closed_as
  if (w.waits_for_its_turn) return "Waits for its turn"
  if (w.stuck) return "Stuck"
  if (w.standing === "handed over") return "Finished, waits for your yes"
  if (w.turn === "to") return w.standing === "agreed" ? "Can't keep it as promised" : a === "part" ? "Can do a part of it" : "Yes, if it gets more"
  const again = w.failures ? ", failed and tries again" : ""
  return (w.standing === "asked" || !canopy.worked_out.awake && !w.answer ? "Thinks about it" : "At work") + again
}
function actions(id, p) { // [label, what it does, is it the main one]
  const w = p.worked_out, a = w.answer, offer = offered(p), out = []
  if (!isOpen(p) || p.to !== ME) return out
  const less = ["Ask for less", () => setMode({ label: "Instead of the present ask", hint: "What is enough?", text: offer || p.will_be_true, send: t => act("/ask", { of: name, will_be_true: t, replaces: +id }) })]
  const give = main => {
    const needs = w.turn === "to" && a?.needs || []
    for (const n of needs) handle(n.resource) === INTELLIGENCE && n.how_much
      ? out.push([`Give ${usd(n.how_much)}`, () => act("/give", { canopy: name, what_it_is: INTELLIGENCE, use_counts: "used up", how_much: n.how_much }), main])
      : out.push([`Give ${cut(handle(n.resource), 28)}`, () => openGive(n), main])
    if (!needs.length) out.push(["Give more", () => openGive(), main])
  }
  if (w.waits_for_its_turn) ;
  else if (w.stuck) { const failed = w.stuck.includes("failed"); give(!failed); if (failed) out.push(["Go on", () => reply(+id, "go on"), true]); out.push(less) }
  else if (w.standing === "handed over") out.push(["Accept", () => reply(+id, "accept"), true], ["Send back", () => setMode({ label: "Send it back", hint: "What has to change?", send: t => reply(+id, "send back", t) })])
  else if (w.turn === "to") { // what is agreed already isn't changed, it is replaced
    if (offer) out.push(["Yes, do that", () => w.standing === "asked" ? reply(+id, "yes") : act("/ask", { of: name, will_be_true: offer, replaces: +id }), true])
    give(!out.length); out.push(less)
  }
  out.push(["End it", () => reply(+id, "end")])
  return out.sort((x, y) => !!y[2] - !!x[2])
}
const buttons = (id, p) => { const a = actions(id, p); return a.length ? h("div.row", {}, a.map(([t, f, main]) => h(main ? "button.main" : t === "End it" ? "button.quiet" : "button", { type: "button", onclick: async e => { e.target.disabled = true; await f(); e.target.disabled = false } }, t))) : null }
const works = made => made.map(m => { const file = handle(m), r = canopy.resources[file]
  return r?.worked_out.file ? h("a.file", { href: fileURL(file), target: "_blank", rel: "noopener", title: more(m) }, h("span", {}, file)) : h("span.file.dim", {}, file) })

/* ---------- drawing ---------- */
function draw() {
  const [id, p] = current(), n = $("#now"), w = p?.worked_out, held = document.activeElement
  const at = n.contains(held) ? held.textContent : null
  $("#ask textarea").placeholder = mode?.hint || (p ? "Ask for the next thing" : `Ask ${cut(name, 30)} for anything`)
  document.title = (p && needsMe(p) ? "Needs you: " : "") + name
  const said = p ? `${standing(p)}: ${cut(p.will_be_true, 120)}` : ""; if ($("#said").textContent !== said) $("#said").textContent = said // read aloud only when it changes
  if (!p) n.replaceChildren(h("h1", {}, "Nothing promised yet"))
  else {
    const offer = offered(p), title = offer || p.will_be_true
    const doing = canopy.worked_out.awake === +id && record.findLast(r => r.what === "step" && r.promise === +id && r.id > record.findLast(q => q.what === "woke").id)
    const text = w.stuck || (w.standing === "handed over" || w.closed_as === "done" ? w.handover?.words : isOpen(p) && w.turn === "from" ? doing?.words
      : isOpen(p) || w.closed_as === "answered with no" || w.closed_as === "failed" && w.answer?.answer !== "yes" ? w.answer?.words : null) // an old yes says nothing about how it ended
    const made = (w.standing === "handed over" || w.closed_as === "done") && w.handover ? works(w.handover.made) : []
    n.replaceChildren(h("div.about", { tabindex: -1 }, [
      h("p." + tone(p), {}, standing(p), h("span", { id: "clock" })),
      h("h1" + (title.length > 150 ? ".long" : title.length > 60 ? ".mid" : ""), {}, h("button.title", { type: "button", onclick: () => show(["promise", +id]) }, h("span", {}, title))),
      offer && h("p.dim.words", {}, (w.standing === "asked" ? "You asked: " : "It promised: ") + p.will_be_true),
      text && h("p.words", {}, text),
      made.slice(0, 3), made.length > 3 && h("button.link", { type: "button", onclick: () => show(["promise", +id]) }, `and ${made.length - 3} more`)]), buttons(id, p) || "")
  }
  if (at) [...n.querySelectorAll("button, a")].find(b => b.textContent === at)?.focus()
  const r = canopy.resources[INTELLIGENCE], l = r.worked_out
  $("#left").replaceChildren(h("b", {}, usd(r.how_much - l.used)), h("p.soft", {}, `left of ${usd(r.how_much)}`), l.held > .005 && h("p.dim", {}, `${usd(l.held)} of it held`) || "", h("div.row", {}, h("button", { type: "button", onclick: () => openGive() }, "Give")))
  n.hidden = side?.[0] === "promise" && side[1] === +id // the panel says the same, and more
  clock(); stage(); panel()
}
function clock() {
  const e = $("#clock"), woke = canopy?.worked_out.awake && record.findLast(r => r.what === "woke")
  if (e) { const s = woke ? Math.max(0, Math.round(Date.now() / 1000 - woke.at)) : 0; e.textContent = woke && current()[0] == canopy.worked_out.awake ? `, ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}` : "" }
}

/* The ground: a current that parts around the canopy, as water does around a stone. Light runs along it while the canopy works */
function flow(x, y, R, L, W, H) {
  const key = [x, y, R, W, H].join(); if (flow.key === key) return
  flow.key = key
  const a = R * 1.07, gap = H / 46, lines = []
  for (let k = 0; k < 34; k++) for (const side of [-1, 1]) {
    const s = (k + .35) * gap, d = [], end = Math.atan2(s, W * .56) // s: how far from the middle this line runs where nothing is in its way
    const turns = Array.from({ length: 81 }, (_, i) => [Math.atan2(s, (1 - i / 40) * W * .56), end + (Math.PI - 2 * end) * i / 80]).flat().sort((a, b) => b - a) // close together far out and near the canopy
    for (const t of turns) { const q = s / Math.sin(t) / 2, r = q + Math.sqrt(q * q + a * a); d.push(`${(x + r * Math.cos(t)).toFixed(1)} ${(y + side * r * Math.sin(t)).toFixed(1)}`) }
    lines.push(h("path", { d: "M" + d.join("L") }));
  }
  $("#flow svg").replaceChildren(h("defs", {}, h("linearGradient", { id: "hue", gradientUnits: "userSpaceOnUse", x1: L, y1: 0, x2: L + W, y2: 0 }, ["one", "own", "two"].map((c, i) => h("stop", { offset: i / 2, "stop-color": `var(--${c})` })))), ...lines)
}

/* The canopy: every promise is a line, from the one who asks, through the canopy, back to the one who accepts */
function stage() {
  const svg = $("#stage"), had = document.activeElement?.closest?.("#stage .hit")?.dataset.key, rem = parseFloat(getComputedStyle(document.documentElement).fontSize)
  const L = $("#list").offsetWidth, W = innerWidth - L - (side ? $("#side").offsetWidth : 0), H = innerHeight, x = L + W / 2, y = H * .445, R = Math.min(H * .335, W * (side ? .25 : .29)), out = Math.min(R * 1.38, W / 2 - 3 * rem), me = 1.45 * rem
  $("#fold").ariaExpanded = L > 0
  svg.setAttribute("viewBox", `0 0 ${innerWidth} ${H}`)
  const now = performance.now(), sync = s => `animation-delay:-${now % (s * 1000)}ms` // drawing again must not restart the motion
  const curve = (a, b, c, d) => `M${a} ${b}C${(a + c) / 2} ${b} ${(a + c) / 2} ${d} ${c} ${d}`
  const path = (d, stroke, more = {}) => h("path", { d, fill: "none", stroke, "stroke-width": 1.2, ...more })
  const names = [], all = [h("defs", {}, h("linearGradient", { id: "rim", x1: 0, y1: 0, x2: 0, y2: 1 }, h("stop", { offset: 0, "stop-color": "var(--own)" }), h("stop", { offset: 1, "stop-color": "color-mix(in srgb, var(--own) 38%, #050505)" })))]
  const [id, p] = canopy ? current() : [], w = p?.worked_out, open = p && isOpen(p), mine = p && needsMe(p), awake = canopy?.worked_out.awake, C = mine ? "var(--waits)" : "var(--works)"
  const hit = (key, label, open, ...kids) => { const e = h("g.hit", { tabindex: 0, role: "button", "aria-label": label, "data-key": key, onclick: open, onkeydown: e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open() } } }, ...kids); e.dataset.tip = label; return e }

  all[0].append(h("radialGradient", { id: "glow" }, h("stop", { offset: 0, "stop-color": C, "stop-opacity": .55 }), h("stop", { offset: 1, "stop-color": C, "stop-opacity": 0 })))
  flow(x, y, R, L, W, H); $("#flow").classList.toggle("on", !!awake)
  all.push(h("circle", { cx: x, cy: y, r: R, fill: "#000", stroke: "url(#rim)", "stroke-width": 2, "stroke-dasharray": canopy ? null : "3 7" }))
  if (awake) all.push(h("g.turn", { style: `transform-origin:${x}px ${y}px;${sync(6)}` }, Array.from({ length: 48 }, (_, i) => { // an arc that fades out behind its tip
    const a = i / 48 * 3.8, b = (i + 1.1) / 48 * 3.8, q = t => `${x + R * Math.cos(t)} ${y + R * Math.sin(t)}`; return path(`M${q(a)}A${R} ${R} 0 0 1 ${q(b)}`, C, { "stroke-width": 3.2, "stroke-opacity": (i / 48) ** 2 }) })))

  if (canopy) {
    const kept = "color-mix(in srgb, var(--own) 55%, #0a0a0a)"
    const list = Object.entries(canopy.promises), waiting = list.filter(([, q]) => q.worked_out.waits_for_its_turn)
    const before = list.filter(([i, q]) => i !== id && !isOpen(q) && !q.worked_out.closed_as.startsWith("replaced")).reverse().slice(0, 10) // older ones are in the list of promises
    const step = Math.min(.17, .54 / Math.ceil(before.length / 2 || 1)) * R
    before.forEach(([i, q], k) => {
      const Y = y + (k % 2 ? 1 : -1) * Math.ceil((k + 1) / 2) * step, done = q.worked_out.closed_as === "done", made = done ? q.worked_out.handover.made : [], size = Math.min(4, step * .3)
      all.push(hit("p" + i, `${standing(q)}: ${cut(q.will_be_true, 300)}`, () => show(["promise", +i]),
        path(curve(x - R, y, x, Y) + (done ? curve(x, Y, x + R, y) : ""), "transparent", { "stroke-width": Math.min(18, step * .9) }),
        h("path.lit", { d: curve(x - R, y, x, Y), fill: "none", stroke: done ? kept : "#4a4a4a", "stroke-width": 1.1 }), done && h("path.lit", { d: curve(x, Y, x + R, y), fill: "none", stroke: kept, "stroke-width": 1.1 }),
        done ? made.slice(0, 5).map((_, j) => h("path.gem", { d: `M${x + j * size * 3} ${Y - size * 1.4}l${size * 1.4} ${size * 1.4}l${-size * 1.4} ${size * 1.4}l${-size * 1.4} ${-size * 1.4}z`, fill: "var(--own)" })) : h("circle.lit", { cx: x, cy: Y, r: size, fill: "#0a0a0a", stroke: "#8a8a8a" })))
      if (step > rem * 1.6) names.push(h("text", { x: x + (Math.min(5, made.length || 1) - 1) * size * 3 + 14, y: Y - 7, style: "text-anchor:start;font-size:.8rem;pointer-events:none" }, cut(done ? handle(made[0]) + (made.length > 1 ? ` +${made.length - 1}` : "") : standing(q), Math.floor(R * .62 / (rem * .45)))))
    })

    all.push(...names)
    const has = Object.values(canopy.resources).filter(r => !r.worked_out.made_by), rests = new Set(open ? p.rests_on.map(r => r.resource) : [])
    has.sort((a, b) => rests.has(handle(b.what_it_is)) - rests.has(handle(a.what_it_is)))
    const shown = has.slice(0, has.length > 5 ? 4 : 5), places = shown.length + (has.length > 5), spread = Math.min(1.5, .36 * (places - 1))
    const spot = k => { const a = Math.PI / 2 + (places > 1 ? spread * (.5 - k / (places - 1)) : 0); return [x + R * .83 * Math.cos(a), y + R * .83 * Math.sin(a)] }
    const px = !p ? x : w.standing === "handed over" ? x + R : w.standing === "asked" && open ? x - R : x
    shown.forEach((r, k) => { const [X, Y] = spot(k), n = handle(r.what_it_is), on = rests.has(n)
      if (on && px === x) all.push(path(`M${x} ${y + 8}C${x} ${y + R * .45} ${X} ${y + R * .4} ${X} ${Y - 6}`, "var(--own)", { "stroke-opacity": .6, "stroke-dasharray": "2 5" }))
      all.push(hit("r" + n, cut(r.what_it_is, 300) + (r.how_much != null ? `. ${amount(n, r.how_much - r.worked_out.used)} left` : ""), () => show(["resource", n]), h("circle", { cx: X, cy: Y, r: 15, fill: "transparent" }), h("circle.lit.ring", { cx: X, cy: Y, r: 4.5, fill: "#0a0a0a", stroke: on ? "var(--own)" : "#7a7a7a", "stroke-width": 1.5 }), h("text", { x: X, y: Y + 1.25 * rem, style: "font-size:.8rem" + (on ? ";fill:#ededed" : "") }, cut(n, 13)))) })
    if (has.length > 5) { const [X, Y] = spot(places - 1); all.push(hit("more", `${has.length - 4} more resources`, () => show(["resources"]), h("circle", { cx: X, cy: Y, r: 15, fill: "transparent" }), h("text", { x: X, y: Y + 5 }, `+${has.length - 4}`))) }

    if (p) {
      const quiet = "#333", done = w.closed_as === "done", lit = open ? C : done ? "var(--done)" : "#8f8f8f", stop = open ? px : done ? x + out - me : x
      const run = open && (awake || mine) && !still.matches
      const bits = [path(`M${x - out + me} ${y}H${x + out - me}`, "transparent", { "stroke-width": 26 }), open || done ? path(`M${stop} ${y}H${x + out - me}`, quiet, { "stroke-dasharray": "2 5" }) : null, path(`M${x - out + me} ${y}H${stop}`, lit, { "stroke-width": 1.8, "stroke-opacity": run ? .45 : 1, class: "lit" })]
      if (run && awake) bits.push(h("path.run", { d: `M${x - out + me} ${y}H${stop}`, pathLength: 1, fill: "none", stroke: "#fff", "stroke-width": 1.8, "stroke-dasharray": ".12 1.13", style: sync(2.6) }))
      if (open) bits.push(h("g.point", {}, h("circle" + (awake ? ".beat" : ""), { cx: px, cy: y, r: 3.2 * rem, fill: "url(#glow)", style: sync(2.4) }), h("circle.ring", { cx: px, cy: y, r: 7, fill: "#fff", stroke: C, "stroke-width": 3 })))
      if (!open && !done) bits.push(h("circle", { cx: x, cy: y, r: 5, fill: "#0a0a0a", stroke: "#cfcfcf", "stroke-width": 1.5 }))
      if (w.handover && (done || w.standing === "handed over")) w.handover.made.slice(0, 5).forEach((_, j, a) => bits.push(h("path", { d: `M${x + (j - (a.length - 1) / 2) * 20} ${y - 8}l8 8l-8 8l-8-8z`, fill: "var(--own)" })))
      all.push(hit("p" + id, `${standing(p)}: ${cut(p.will_be_true, 300)}`, () => show(["promise", +id]), bits))
    }
    waiting.slice(0, 6).forEach(([i, q], k) => all.push(hit("p" + i, `Waits for its turn: ${cut(q.will_be_true, 300)}`, () => show(["promise", +i]), h("circle", { cx: x - out, cy: y - 2.9 * rem - k * 1.3 * rem, r: 9, fill: "transparent" }), h("circle.lit.ring", { cx: x - out, cy: y - 2.9 * rem - k * 1.3 * rem, r: 4.5, fill: "#0a0a0a", stroke: "#a1a1a1", "stroke-width": 1.5 }))))
    const person = (X, t, on) => all.push(h("circle", { cx: X, cy: y, r: me, fill: "#0b0b0b", stroke: on ? C : "#444" }), h("circle", { cx: X, cy: y - .3 * rem, r: .28 * rem, fill: "none", stroke: "#ededed", "stroke-width": 1.4 }), h("path", { d: `M${X - .53 * rem} ${y + .6 * rem}a${.53 * rem} ${.53 * rem} 0 0 1 ${1.06 * rem} 0`, fill: "none", stroke: "#ededed", "stroke-width": 1.4 }), h("text", { x: X, y: y + me + 1.35 * rem }, t))
    person(x - out, waiting.length ? `You ask, ${waiting.length} more wait${waiting.length > 1 ? "" : "s"}` : "You ask", mine && px < x); person(x + out, "You accept", w?.standing === "handed over")
    const moved = from && from.id === id && open && from.at !== (px - x) / R ? from.at * R - (px - x) : 0; from = { id, at: (px - x) / R }
    svg.replaceChildren(...all.filter(Boolean))
    if (moved && !still.matches) svg.querySelector(".point")?.animate([{ transform: `translateX(${moved}px)` }, { transform: "none" }], { duration: 900, easing: "cubic-bezier(.6,0,.2,1)" })
  } else svg.replaceChildren(...all)
  if (had) svg.querySelector(`[data-key="${CSS.escape(had)}"]`)?.focus()
}

/* ---------- the panel: everything, one click away ---------- */
function show(what) {
  const back = document.activeElement
  if (what && !side) show.back = back
  side = what; document.body.classList.toggle("side", !!what); $("#side").hidden = !what
  for (const b of document.querySelectorAll("#parts button")) b.ariaPressed = b.dataset.show === what?.[0]
  if (canopy) { draw(); panel(true) }
  if (what) { $("#side").scrollTop = 0; $("#side").focus({ preventScroll: true }) } else if (show.back?.isConnected) { show.back.focus(); show.back = null }
}
const entry = r => h("li" + (["step", "woke", "slept"].includes(r.what) ? ".step" : ""), {}, h("small.dim", {}, `${new Date(r.at * 1000).toLocaleString([], { dateStyle: "short", timeStyle: "medium" })}, ${who(r.by)}`), r.words)
function panel(fresh) {
  if (!side) return
  const e = $("#side"), [kind, key] = side, at = e.scrollTop, focus = e.contains(document.activeElement) ? document.activeElement.textContent : null
  const top = t => h("div.top", {}, h("span.soft", {}, t), h("button", { type: "button", onclick: () => show(null) }, "Close"))
  const facts = rows => h("dl", {}, rows.filter(r => r && r[1] != null && r[1] !== "" && r[1].length !== 0).map(([t, d]) => h("div", {}, h("dt", {}, t), h("dd", {}, d))))
  const link = (t, to) => h("button.link", { type: "button", onclick: () => show(to) }, t)
  const list = (rows, none) => rows.length ? h("ul", {}, rows) : h("p.dim", {}, none)
  let kids
  if (kind === "record") {
    if (!fresh && e.querySelector("ol")?.dataset.of === name) { const o = e.querySelector("ol"), n = +o.dataset.last; o.prepend(...record.filter(r => r.id > n).reverse().map(entry)); o.dataset.last = last; return }
    kids = [top("Record, newest first"), h("ol", { "data-last": last, "data-of": name }, record.toReversed().map(entry))]
  } else if (kind === "promises") kids = [top("Promises, newest first"), list(Object.entries(canopy.promises).reverse().map(([i, p]) => h("li", {}, h("button", { type: "button", onclick: () => show(["promise", +i]) }, h("b", {}, p.will_be_true), h("small." + tone(p), {}, standing(p))))), "Nothing promised yet.")]
  else if (kind === "resources") kids = [top("Resources"), list(Object.values(canopy.resources).map(r => { const n = handle(r.what_it_is), l = r.worked_out
    return h("li", {}, h("button", { type: "button", onclick: () => show(["resource", n]) }, h("b", {}, n), h("small", {}, r.how_much != null ? `${amount(n, r.how_much - l.used)} left of ${amount(n, r.how_much)}` : more(r.what_it_is) || "There"))) }), "Nothing here."), h("div.row", { style: "margin-top:1.4rem" }, h("button", { type: "button", onclick: () => openGive() }, "Give"))]
  else if (kind === "promise") {
    const p = canopy.promises[key], w = p.worked_out, a = w.answer, d = w.handover, ask = record.find(r => r.id === key)
    kids = [top("Promise"), h("h2.words", {}, p.will_be_true), facts([
      ["Now", standing(p) + (w.stuck ? `. ${w.stuck}` : "")], ["Asked", ask && ask.words !== "Asked: " + p.will_be_true ? ask.words.replace("Asked: ", "") : null], ["Who to whom", `${p.from} to ${p.to === ME ? "you" : p.to}`],
      ["Rests on", p.rests_on.map(r => h("div", {}, link(r.resource, ["resource", r.resource]), r.how_much ? ` ${amount(r.resource, r.how_much)}` + (isOpen(p) ? `, ${amount(r.resource, w.holds[r.resource] ?? 0)} of it left` : "") : ""))],
      a && ["Answer", a.words], a?.answer === "part" && a.will_be_true !== p.will_be_true && ["Offers", a.will_be_true], a?.needs?.length && ["Needs", uses(a.needs)],
      d && ["Handed over", d.words], d && ["Made", works(d.made)], d && ["Checked", d.checked], ["Used", uses(Object.entries(w.used).map(([resource, how_much]) => ({ resource, how_much })))]]),
      buttons(key, p), h("p.dim", { style: "margin:1.6rem 0 .6rem" }, "What happened"), h("ol", {}, record.filter(r => r.promise === key).reverse().map(entry))]
  } else {
    const r = canopy.resources[key], l = r?.worked_out, by = l?.made_by && canopy.promises[l.made_by]
    kids = !r ? [top("Resource"), h("p", {}, `${key} is not there any more.`)] : [top("Resource"), h("h2.words", {}, key), facts([
      ["What it is", more(r.what_it_is)], ["Belongs to", r.owner], ["When it is used, it", { copied: "stays as it is (copied)", "comes back": "comes back", "used up": "is used up" }[r.use_counts]],
      r.how_much != null && ["How much", `${amount(key, r.how_much)} given, ${amount(key, l.used)} used, ${amount(key, l.held)} held, ${amount(key, Math.max(0, l.free))} free`],
      by && ["Made for", link(cut(by.will_be_true, 160), ["promise", +l.made_by])]]),
      h("div.row", {}, r.how_much != null && h("button", { type: "button", onclick: () => openGive({ resource: r.what_it_is, use_counts: r.use_counts }) }, "Give more")), l.file && works([r.what_it_is])]
  }
  e.replaceChildren(...kids.flat().filter(Boolean)); e.scrollTop = fresh ? 0 : at
  if (focus && !fresh) [...e.querySelectorAll("button, a")].find(b => b.textContent === focus)?.focus()
}

/* ---------- what the person does ---------- */
const field = $("#ask textarea")
let draft = "" // a half-typed ask, while the field is used for something else
function setMode(m) {
  if (m && !mode) draft = field.value
  const back = mode && !m ? draft : ""
  mode = m; $("#mode").hidden = !m; $("#mode span").textContent = m?.label || ""
  field.value = m ? m.text || "" : back; field.placeholder = m?.hint || "Ask for the next thing"; field.ariaLabel = m?.hint || "Ask"
  if (m) { field.focus(); field.select() }
}
$("#mode button").onclick = () => setMode(null)
$("#ask").onsubmit = async e => {
  e.preventDefault(); const text = field.value.trim(); if (!text) return field.focus()
  if (await (mode ? mode.send(text) : act("/ask", { of: name, will_be_true: text }))) setMode(null) // the words stay if the door says no
}
const sends = form => e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit() } }
field.onkeydown = sends($("#ask"))

const sf = $("#start"), first = sf.elements.first, called = sf.elements.name
let named = false // the person chose the name; until then it follows the first ask
function short(ask) { // a name from the first words: no list marks, no small word at the end
  const all = ask.replace(/^(\s|\d+[.)]\s|[-*#>`"'])+/, "").split("\n")[0].replace(/[`"*]/g, "").split(/\s+/).slice(0, 5)
  while (all.length > 1 && /^(\W*|an?|the|for|of|in|on|to|with|and|or|that|about|from|my|your)$/i.test(all.at(-1))) all.pop()
  return [...all.join(" ")].slice(0, 40).join("").replace(/[\s.,:;!?-]+$/, "")
}
const callIt = () => { if (!named) called.value = first.value.trim() && (short(first.value) || "Canopy") }
first.oninput = callIt; first.onkeydown = sends(sf)
called.oninput = () => { named = !!called.value.trim() }; called.onchange = callIt
sf.onsubmit = async e => {
  e.preventDefault(); if (sf.ariaBusy === "true") return
  sf.ariaBusy = "true"
  const ask = first.value.trim(), told = t => { sf.querySelector(".refused")?.remove(); t && sf.append(h("p.refused", { role: "alert" }, t)) }
  try {
    let n = called.value.trim()
    if (!named) { // a name that nobody chose must not stop the start: the next free one
      const has = new Set((await theList(n, 1000)).canopies.map(c => c.name.toLowerCase())), base = n // shortcut: with more than 1,000 such names the door may still say no
      for (let i = 2; has.has(n.toLowerCase()); i++) n = `${base} ${i}`
    }
    if (!await act("/start", { name: n, how_much: +sf.elements.how_much.value }, told)) return
    first.value = called.value = ""; named = false
    await choose(n); field.focus()
    if (ask && !await act("/ask", { of: n, will_be_true: ask }) && name === n) field.value = ask // the words stay
  } catch (e) { if (!(e instanceof No)) throw e; told(e.message) } finally { sf.ariaBusy = "false" }
}

const give = $("#give"), gf = give.querySelector("form"), g = n => gf.elements[n]
function shape() {
  const other = g("kind").value === "other", counted = !other || g("use_counts").value !== "copied"
  for (const e of gf.querySelectorAll("[data-other]")) e.hidden = !other
  gf.querySelector("[data-much]").hidden = !counted; gf.querySelector("[data-much] span").textContent = other ? "How much" : "In dollars"
}
gf.oninput = shape
function openGive(need) { // need: what is missing, {resource, how_much}
  const other = need && handle(need.resource) !== INTELLIGENCE
  g("kind").value = other ? "other" : INTELLIGENCE; g("what_it_is").value = other ? need.resource : ""; g("use_counts").value = need?.use_counts || (other && need.how_much ? "used up" : "copied"); g("how_much").value = need?.how_much || 1
  gf.querySelector(".refused").hidden = true; shape(); give.showModal(); (other ? g("what_it_is") : g("how_much")).focus()
}
gf.onsubmit = async e => {
  if (!e.submitter?.value) return
  e.preventDefault(); const other = g("kind").value === "other", counts = other ? g("use_counts").value : "used up", told = t => { const r = gf.querySelector(".refused"); r.textContent = t || ""; r.hidden = !t }
  if (await act("/give", { canopy: name, what_it_is: other ? g("what_it_is").value : INTELLIGENCE, use_counts: counts, how_much: counts === "copied" ? null : +g("how_much").value }, told)) give.close()
}

for (const b of document.querySelectorAll("#parts button")) b.onclick = () => show(side?.[0] === b.dataset.show ? null : [b.dataset.show])

/* ---------- the list of canopies ---------- */
let most = 50 // so many names are loaded
let wide = innerWidth >= 1200
try { const was = localStorage.getItem("list"); if (was) wide = was === "open" } catch { /* the browser keeps nothing: it starts as if new */ }
function fold() { document.body.classList.toggle("list", wide); stage() }
$("#fold").onclick = () => {
  wide = !$("#list").offsetWidth
  try { localStorage.setItem("list", wide ? "open" : "folded") } catch { /* not kept, but it still folds */ }
  fold(); if (wide && !$("#list").offsetWidth) { show(null); $("#fold").focus() } // no room for both: the panel gives way
  lookAtAll().catch(() => {})
}
$("#new").onclick = () => choose(null)
const theList = (has, most) => knock(`/list?for=${ME}&has=${encodeURIComponent(has)}&most=${most}`)
async function lookAtAll() {
  if (!wide) return
  const has = $("#find").value.trim(), got = await theList(has, most)
  if (has === $("#find").value.trim()) list(got.canopies, got.more, has)
}
$("#find").oninput = () => { most = 50; lookAtAll().catch(() => {}) }
function list(rows, more, has) {
  const box = $("#list div"), now = JSON.stringify([rows, more, has, name]), held = box.contains(document.activeElement) ? document.activeElement.textContent : null
  if (list.now === now) return
  list.now = now; $("#find").hidden = !has && !more && rows.length < 9
  box.replaceChildren(...[["waits", "Wait for you"], ["works", "At work"], ["sleeps", "Asleep"]].flatMap(([state, title]) => {
    const some = rows.filter(r => r.state === state)
    return some.length ? [h("h2." + state, {}, title), h("ul", {}, some.map(r => h("li", {}, h("button." + state, { type: "button", title: r.name, "aria-current": r.name === name && "true", onclick: () => r.name !== name && choose(r.name) }, h("span", {}, r.name)))))] : []
  }), more ? h("button", { type: "button", onclick: () => { most += 50; lookAtAll().catch(() => {}) } }, "Show more") : "", rows.length || !has ? "" : h("p.dim", {}, "No canopy has this in its name."))
  if (held) [...box.querySelectorAll("button")].find(b => b.textContent === held)?.focus()
}
addEventListener("keydown", e => {
  if (e.key === "Escape" && !give.open) mode ? setMode(null) : side && show(null)
  if (e.key === "/" && !e.target.closest("input, textarea, select") && name) { e.preventDefault(); field.focus() }
})
const tip = $("#tip")
function tell(e) {
  const t = e.target.closest?.("[data-tip]"); tip.hidden = !t; if (!t) return
  tip.textContent = t.dataset.tip; const b = e.clientX ? { x: e.clientX, y: e.clientY } : (r => ({ x: r.x + r.width / 2, y: r.y + r.height / 2 }))(t.getBoundingClientRect())
  tip.style.left = Math.min(b.x + 14, innerWidth - tip.offsetWidth - 12) + "px"; tip.style.top = Math.min(b.y + 16, innerHeight - tip.offsetHeight - 12) + "px"
}
$("#stage").onpointermove = tell; $("#stage").onpointerleave = () => tip.hidden = true
$("#stage").addEventListener("focusin", e => e.target.matches(":focus-visible") && tell(e)); $("#stage").addEventListener("focusout", () => tip.hidden = true)
addEventListener("resize", stage)

;(async () => {
  let first; for (;;) { try { first = await latest(); break } catch { $("#lost").hidden = false; await new Promise(r => setTimeout(r, 1000)) } }
  $("#lost").hidden = true
  let wanted = null; try { wanted = decodeURIComponent(location.hash.slice(1)) } catch { /* not one of our links */ }
  fold(); await choose(wanted || first || null)
  setInterval(() => lookAtAll().catch(() => {}), 2000)
  setInterval(clock, 1000)
  for (;;) { await new Promise(r => setTimeout(r, 1000)); await look().catch(console.error) }
})()
