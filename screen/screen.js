"use strict"
const ME = "Person", INTELLIGENCE = "Intelligence", $ = s => document.querySelector(s)
const still = matchMedia("(prefers-reduced-motion: reduce)")
let name = null      // the canopy on the screen
let last = 0         // the newest entry of its record that is here
let canopy = null, record = []
let going = [], just = new Map() // what the agent does at this moment, and what was written down a moment ago
let mode = null      // where typed words go: null is a new ask, else a promise: {of, verb, label, hint, text, send, fits}
let deep = 10        // so many closed promises and made resources are here, and ten times as many entries
let older = {}       // of what there is more: {promises, resources, record}
let side = null      // what the panel shows: ["overview"], ["record"], ["promises"], ["resources"], ["promise", id] or ["resource", name]
let known = null     // the agents that were on the field already: a new one comes in

/* ---------- small tools ---------- */
// h("p.class", {attributes}, ...children): text is always text, never HTML
const SVG = ["g", "circle", "path", "text", "tspan", "svg"]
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
const brief = s => { const [head, ...rest] = s.split("\n"); return head.trimEnd() + (rest.some(l => l.trim()) ? " …" : "") } // a title: the first line
const who = by => by === ME ? "You" : by
const cut = (s, n) => s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s
// a figure is an agent, and nothing else: one run, from waking to sleeping. Agents that follow each other look different
const point = (r, i, n) => { const a = i / n * 2 * Math.PI; return [24 + r * Math.sin(a), 24 - r * Math.cos(a)] }
const polygon = (n, r) => "M" + Array.from({ length: n }, (_, i) => point(r, i, n).join(" ")).join("L") + "Z"
const petals = (n, far, r) => Array.from({ length: n }, (_, i) => { const [x, y] = point(far, i + .5, n); return `M${x - r} ${y}a${r} ${r} 0 1 1 ${2 * r} 0a${r} ${r} 0 1 1 ${-2 * r} 0` }).join("")
const FIGURES = [ // [colour, outline in a box of 48, how far down the eyes are, how thick a round edge goes around it]
  ["#ff4d8d", "M0 24a24 24 0 1 1 48 0a24 24 0 1 1-48 0"], ["#a66bff", "M14 8Q24-5 34 8Q43 20 47 33Q51 47 34 47H14Q-3 47 1 33Q5 20 14 8Z", 4], ["#5a90ff", "M24 0C44 0 48 4 48 24S44 48 24 48S0 44 0 24S4 0 24 0Z"],
  ["#1fd8e8", "M24 4C38-7 55 10 44 24C55 38 38 55 24 44C10 55-7 38 4 24C-7 10 10-7 24 4Z"], ["#d4f03c", "M17 7H31A17 17 0 0 1 31 41H17A17 17 0 0 1 17 7Z"], ["#ffffff", "M0 33V26C0 12 10 2 24 2S48 12 48 26V33Q48 45 36 45H12Q0 45 0 33Z", 1],
  ["#ff9a4d", polygon(6, 15.5), 0, 18], ["#ffd84d", petals(6, 14.8, 10) + polygon(6, 17)], ["#7cc9ff", "M24 3C36 14 43 24 43 31.7A19 14 0 0 1 5 31.7C5 24 12 14 24 3Z", 6, 5], ["#ff7466", "M5 36V31a19 19 0 0 1 38 0V36Z", 6, 10], ["#f08bff", polygon(4, 17), 0, 18], ["#c3b5fd", "M7 5L19 12H29L41 5V30A17 13 0 0 1 7 30Z", 2, 10]]
const seed = s => [...s].reduce((sum, c) => (sum * 31 + c.codePointAt(0)) >>> 0, 7)
const nth = a => 1 + (canopy.promises[a.promise]?.worked_out.way.filter(x => x.what === "woke").findIndex(x => x.id === a.id) ?? -1) // of its promise, 0: not known
function look_of(a) { // the same wherever this agent is shown
  return FIGURES[(seed(name) + (canopy.promises[a.promise]?.worked_out.number || a.id) * 5 + nth(a)) % FIGURES.length]
}
function figure(a, more = {}) {
  const [fill, d, low = 0, edge = 0] = look_of(a), does = !awake(a) ? "sleeps" : a.to === "work" ? "types" : "reads"
  const eye = side => h("g", { transform: `translate(${side * 8} 0)` }, h("g.eye" + (side < 0 ? ".l" : ".r"), more, h("path", { d: does === "sleeps" ? "M-4 1H4" : "M0-4.8V4.8", stroke: "#0a0a0a", "stroke-width": does === "sleeps" ? 3.6 : 5.25, "stroke-linecap": "round" })))
  return h("g.agent." + does, {}, h("path.body", { d, fill, stroke: fill, "stroke-width": edge, "stroke-linejoin": "round" }), h("g", { transform: `translate(24 ${24 + low})` }, h("g.look", more, eye(-1), eye(1))))
}
const portrait = a => h("svg", { viewBox: "0 0 48 48", "aria-hidden": "true" }, figure(a))
function mark(p) { // a promise: how far it is on its way, and the finished work in the middle
  const { now } = phases(p), ring = (from, n, c) => n > 0 && h("circle", { cx: 12, cy: 12, r: 9.5, pathLength: 5, stroke: c, "stroke-dasharray": Array.from({ length: n }, () => ".68 .32").join(" ") + ` 0 ${5 - n}`, "stroke-dashoffset": -from - .16 })
  const over = !isOpen(p) && p.worked_out.closed_as !== "done", lit = over ? 0 : now + 1
  return h("svg.mark." + tone(p), { viewBox: "0 0 24 24", "aria-hidden": "true" }, ring(lit, 5 - lit, "#383838"), ring(0, lit, "currentColor"), !over && now > 2 && h("path", { d: GEM(12, 12, 4), fill: "currentColor", stroke: "none" }))
}
const GEM = (x, y, r) => `M${x} ${y - r}l${r} ${r}l${-r} ${r}l${-r} ${-r}z`
const isOpen = p => p.worked_out.standing !== "closed"
const fileURL = file => "/files/" + [name, ...file.split("/")].map(encodeURIComponent).join("/")
const fileLink = (file, kind, attrs, ...kids) => h("a." + kind, { href: fileURL(file), target: "_blank", rel: "noopener", onclick: e => { if (e.ctrlKey || e.metaKey || e.shiftKey) return; e.preventDefault(); openFile(file) }, ...attrs }, kids)
async function openFile(file) { // in the app of this computer; which one, the program decides
  refused(null)
  try { if ((await knock("/open", { name, file })).opened === "browser") open(fileURL(file), "_blank", "noopener") }
  catch (e) { if (!(e instanceof No)) throw e; refused(e.message) }
}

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
function refused(text) { $("#refused").textContent = text || ""; $("#refused").hidden = !text; if (text) uncover() }
const reply = (promise, says, reason) => act("/reply", { canopy: name, promise, says, reason })

/* A button that is drawn again while it is pressed gets no click: what comes from the door waits until the press is over */
let press = null, over = null
const pressed = () => press ??= new Promise(r => over = () => { press = null; r() })
const released = () => press && setTimeout(over) // the click comes first
addEventListener("pointerdown", pressed); addEventListener("keydown", e => e.key === " " && pressed())
for (const t of ["pointerup", "pointercancel", "keyup", "blur"]) addEventListener(t, released)
addEventListener("pointermove", e => e.buttons || released()) // the button came up where we don't see it

async function look() {
  const asked = name, since = last, far = deep
  if (!asked) return
  try {
    const s = await knock(`/canopy?name=${encodeURIComponent(asked)}&since=${since}&most=${far}`)
    await press
    $("#lost").hidden = true
    if (!s || asked !== name || far !== deep) return
    const other = JSON.stringify(going) !== JSON.stringify(s.now || []), fresh = since && s.canopy ? s.record.filter(r => r.id > last && r.what === "step").flatMap(r => r.d.did) : []
    for (const x of [...fresh, ...(s.now || []).filter(x => x.done)]) if (!x.failed && !x.web && HOW[x.kind] && !going.some(y => y.done && y.kind === x.kind && y.what === x.what)) just.set(low(x.what), { ...x, just: performance.now() }) // what was over quickly is still seen
    going = s.now || []
    if (!s.canopy || s.last <= last) return other && canopy && draw()
    if (!since) $("#side ol.story")?.removeAttribute("data-of") // all of it is new
    record = since ? [...record, ...s.record.filter(r => r.id > last)] : s.record; older = since ? { ...s.more, record: older.record } : s.more
    last = s.last; canopy = s.canopy
    draw()
  } catch (e) {
    if (!(e instanceof No)) throw e
    if (e.answered) { choose(null); refused(e.message) } else $("#lost").hidden = false
  }
}
async function showOlder() { deep *= 3; last = 0; await look() }
const latest = async () => (await theList("", 1)).canopies[0]?.name
async function choose(n) {
  name = n; last = 0; deep = 10; seen = null; allKept = false; canopy = null; record = []; going = []; just.clear(); known = null; view = { x: 0, y: 0, k: 1 }
  setMode(null); field.value = ""; show(null); refused(null)
  history.replaceState(null, "", n ? "#" + encodeURIComponent(n) : location.pathname)
  $("#which span").textContent = n || ""; lookAtAll().catch(() => {})
  for (const s of ["#ask", "#now", "#left", "#parts", "#zoom"]) $(s).hidden = !n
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
const asks = p => p.worked_out.turn === "to" && !!p.worked_out.answer?.needs.some(n => n.resource === "Reply") // it has a question
const offered = p => isOpen(p) && p.worked_out.turn === "to" && p.worked_out.answer?.answer === "part" ? p.worked_out.answer.will_be_true : null
const needsMe = p => isOpen(p) && p.to === ME && (p.worked_out.turn === "to" || !!p.worked_out.stuck)
const tone = p => needsMe(p) ? "waits" : isOpen(p) ? p.worked_out.awake ? "works" : "soft" : p.worked_out.closed_as === "done" ? "done" : "soft"
function standing(p) {
  const w = p.worked_out, a = w.answer?.answer
  if (w.standing === "closed") return { done: "Accepted", failed: "Not kept", "let go": "Ended", "answered with no": "Said no", "replaced by another promise": "Replaced" }[w.closed_as] || w.closed_as
  if (w.waits_for_its_turn) return "Waits for its turn"
  if (w.stuck) return "Stuck"
  if (w.standing === "handed over") return "Finished, waits for your yes"
  if (asks(p)) return "Has a question for you"
  if (w.turn === "to") return w.standing === "agreed" ? "Can't keep it as promised" : a === "part" ? "Can do a part of it" : "Yes, if it gets more"
  if (!w.awake) return w.failures ? "Failed, tries again soon" : "Starts soon" // as soon as there is room for one more agent
  return (w.awake.to === "answer" ? "Thinks about it" : "At work") + (w.failures ? ", failed and tries again" : "")
}
function actions(id, p) { // [label, what it does, is it the main one]
  const w = p.worked_out, a = w.answer, offer = offered(p), out = []
  if (!isOpen(p) || p.to !== ME) return out
  const give = main => {
    const needs = w.turn === "to" && a?.needs || []
    for (const n of needs) handle(n.resource) === INTELLIGENCE && n.how_much
      ? out.push([`Give ${usd(n.how_much)}`, () => act("/give", { canopy: name, what_it_is: INTELLIGENCE, use_counts: "used up", how_much: n.how_much }), main])
      : out.push([`Give ${cut(handle(n.resource), 28)}`, () => openGive(n), main])
    if (!needs.length) out.push(["Give more", () => openGive(), main])
  }
  if (w.waits_for_its_turn) ;
  else if (w.stuck) { const failed = w.stuck.includes("failed"); give(!failed); if (failed) out.push(["Go on", () => reply(+id, "go on"), true]) }
  else if (w.standing === "handed over") out.push(["Accept", () => reply(+id, "accept"), true], ["Send back", () => setMode({ of: id, verb: "Send back", label: `Sends ${quoted(p)} back`, hint: "What has to be better?", send: t => reply(+id, "send back", t), fits: p => p.worked_out.standing === "handed over" })])
  else if (asks(p)) { out.push(["Decide yourself", () => reply(+id, "tell", "Decide yourself")], ["Reply", () => toReply(id)]) }
  else if (w.turn === "to") { // what is agreed already isn't changed, it is replaced
    if (offer) out.push(["Yes, do that", () => w.standing === "asked" ? reply(+id, "yes") : act("/ask", { of: name, will_be_true: offer, replaces: +id }), true])
    give(!out.length)
  }
  out.push(["Change it", () => setMode({ of: id, verb: "Change it", label: `Changes ${quoted(p)}`, hint: "What should be true now?", text: offer || p.will_be_true, fits: isOpen,
    send: t => t === p.will_be_true || act("/ask", { of: name, will_be_true: t, replaces: +id }) })], ["End it", () => reply(+id, "end")])
  return out.filter(([t]) => !(mode && !covers() && +mode.of === +id && mode.verb === t)).sort((x, y) => !!y[2] - !!x[2]) // what the field is turned to needs no button
}
const quoted = p => `“${cut(brief(p.will_be_true), 70)}”`
const toReply = (id, quiet) => setMode({ of: id, verb: "Reply", label: "Your reply to the question", hint: "Your reply", send: t => reply(+id, "tell", t), fits: asks }, quiet)
const buttons = (id, p) => { const a = actions(id, p); return a.length ? h("div.row", {}, a.map(([t, f, main]) => h(main ? "button.main" : t === "End it" ? "button.quiet" : "button", { type: "button", onclick: async e => { e.target.disabled = true; await f(); e.target.disabled = false; if (canopy) draw() } }, t))) : null }
const keptURL = (id, file) => fileURL(`kept/${id}/${file}`) // as it was accepted, whatever happened to the file later
function outputOf({ made, words = "", open_first }) { // the agent names it, or says with null that there is none; older handovers don't, so there it is a guess: the page its words name first, else index.html, else the first
  const files = made.map(handle); if (open_first !== undefined) return files.find(f => f === open_first)
  const pages = files.filter(f => /\.html?$/i.test(f)), all = pages.length ? pages : files, at = f => low(words).indexOf(low(f))
  return all.filter(f => at(f) >= 0).sort((a, b) => at(a) - at(b))[0] || all.find(f => low(f) === "index.html") || all[0]
}
function works(id, hand) { // the result as a button, then the other files
  const result = outputOf(hand), all = hand.made.map(m => {
    const file = handle(m), kept = canopy.promises[id].worked_out.kept.includes(file), r = canopy.resources[file], main = file === result, kind = main ? "output" : "file", says = main ? [sign("open"), "View output"] : h("span", {}, file), title = main ? `${file}: ${more(m)}` : more(m)
    return kept && !(r?.worked_out.file && !r.worked_out.changed) ? h("a." + kind, { href: keptURL(id, file), target: "_blank", rel: "noopener", title: `${title} (as you accepted it)` }, says)
      : (r ? r.worked_out.file : older.resources) ? fileLink(file, kind, { title }, says) : h("span.file.dim", {}, file) })
  return all.sort((a, b) => b.matches(".output") - a.matches(".output"))
}

/* ---------- drawing ---------- */
function draw() {
  const [id, p] = current(), n = $("#now"), w = p?.worked_out, held = document.activeElement
  if (mode && !busy && !(canopy.promises[mode.of] && mode.fits(canopy.promises[mode.of]))) { // the promise went on meanwhile
    const typed = mode.verb === "Change it" && field.value !== mode.text && field.value
    setMode(null); if (typed) field.value = typed
  }
  if (p && asks(p) && seen !== id) { seen = id; if (!mode && !field.value) toReply(id, true) }
  const at = n.contains(held) ? held.textContent : null
  document.title = (p && needsMe(p) ? "Needs you: " : "") + name
  const said = p ? `${standing(p)}: ${cut(brief(p.will_be_true), 120)}` : ""; if ($("#said").textContent !== said) $("#said").textContent = said // read aloud only when it changes
  if (!p) n.replaceChildren()
  else {
    const offer = offered(p), title = brief(offer || p.will_be_true)
    const step = does(agentsOf(id).at(-1))
    const text = w.stuck || (w.standing === "handed over" || w.closed_as === "done" ? w.handover?.words : isOpen(p) && w.turn === "from" ? null
      : isOpen(p) || w.closed_as === "answered with no" || w.closed_as === "failed" && w.answer?.answer !== "yes" ? w.answer?.words : null) // an old yes says nothing about how it ended
    const made = (w.standing === "handed over" || w.closed_as === "done") && w.handover ? works(id, w.handover) : []
    const mine = needsMe(p), all = () => show(["promise", +id])
    n.className = mine || made.length > 1 ? "tall" : "" // files and actions get a row of their own
    n.replaceChildren(mark(p), h("div.about", { tabindex: -1 },
      h("h1", {}, h("button.title", { type: "button", onclick: all }, title)),
      h("p.state", {}, h("span." + tone(p), {}, standing(p)), h("span", { id: "clock", "data-from": w.awake ? phases(p).all.find(a => a.from).from : null }), step ? tag(step, true) : !mine && text && h("span.step", { title: text }, text)),
      offer && h("p.dim.words", {}, (w.standing === "asked" ? "You asked: " : "It promised: ") + brief(p.will_be_true)),
      mine && text && h("p.words" + (asks(p) ? ".whole" : ""), {}, text), w.standing === "handed over" && unseen(w.handover)),
      h("div.does", {}, made.slice(0, 3), made.length > 3 && h("button.link", { type: "button", onclick: all }, `and ${made.length - 3} more`), buttons(id, p)))
  }
  if (at) [...n.querySelectorAll("button, a")].find(b => b.textContent === at)?.focus()
  const r = canopy.resources[INTELLIGENCE], l = r.worked_out
  const says = `${usd(r.how_much - l.used)} left of ${usd(r.how_much)}` + (l.held > .005 ? `, ${usd(l.held)} of it held` : ""), arc = (n, c) => h("circle", { cx: 10, cy: 10, r: 8, pathLength: 100, "stroke-dasharray": `${Math.max(0, Math.min(100, n / (r.how_much || 1) * 100))} 100`, stroke: c })
  $("#left").replaceChildren(h("button", { type: "button", title: `${says}. Give more`, "aria-label": `Intelligence: ${says}. Give more`, onclick: () => openGive() },
    h("svg", { viewBox: "0 0 20 20", "aria-hidden": "true" }, arc(r.how_much || 1, "#333"), arc(r.how_much - l.used, "#8a8a8a"), arc(l.free, "#fff")), usd(r.how_much - l.used), h("span", {}, " left")))
  n.hidden = !p || side?.[0] === "promise" && side[1] === +id // the panel says the same, and more
  const box = $("#life div"), on = box.contains(held) && held.dataset.of
  box.replaceChildren(...p ? life(id, p) : []); if (on) box.querySelector(`[data-of="${CSS.escape(on)}"]`)?.focus()
  aim(); stage(); panel(); clock()
}

/* ---------- what an agent does, and who it is ---------- */
const KINDS = { // [word, sign]; the colours are in the style sheet
  thinks: ["Thinks", "M12 4v3M12 17v3M4 12h3M17 12h3M6.5 6.5l2 2M15.5 15.5l2 2M17.5 6.5l-2 2M8.5 15.5l-2 2"], lists: ["Lists its files", "M5 7h14M5 12h14M5 17h9"],
  reads: ["Reads", "M12 7C9.5 5 6.5 5 4 5.5V18c2.5-.5 5.5-.5 8 1.5 2.5-2 5.5-2 8-1.5V5.5C17.5 5 14.5 5 12 7ZM12 7v12.5"], searches: ["Searches", "M5 11a6 6 0 1 0 12 0a6 6 0 1 0-12 0M15.5 15.5L20 20"],
  writes: ["Writes", "M7 4h7l4 4v12H7ZM12.5 10.5v6M9.5 13.5h6"], changes: ["Changes", "M5 19l1-4L16 5l3 3L9 18ZM14 7l3 3"],
  looks: ["Looks at", "M2.5 12C5 7.5 8.5 5.5 12 5.5S19 7.5 21.5 12C19 16.5 15.5 18.5 12 18.5S5 16.5 2.5 12ZM9.3 12a2.7 2.7 0 1 0 5.4 0a2.7 2.7 0 1 0-5.4 0"], reminded: ["Reminded", "M9 14 4 9l5-5M4 9h10a5.5 5.5 0 0 1 0 11h-3"] }
function pill(kind, title, word, what, ...kids) {
  return h("span.tag." + kind, { title }, h("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, h("path", { d: KINDS[kind.split(".")[0]]?.[1] || "" })), h("b", {}, word), what && (what.nodeType ? what : h("span", {}, what)), kids)
}
const bare = what => what?.replace(/^https?:\/\/(www\.)?/, "")
const inFiles = x => x.kind === "searches" && !x.web // what it looks for there is a pattern, and no words for people
function tag(x, now) { // one step: {kind, what, screens, n: how often in a row, at}
  const word = inFiles(x) ? "Searches its files" : KINDS[x.kind]?.[0] || x.kind, on = x.screens?.length ? x.screens.join(" and ") : ""
  return pill(x.kind + (now ? ".now" : "") + (x.failed ? ".not" : ""), [word, inFiles(x) && "for", x.what, on && "on " + on, x.failed && "(did not work)", x.at && clockTime(x.at)].filter(Boolean).join(" "), word, !inFiles(x) && bare(x.what),
    on && h("i", {}, h("span.off", {}, "on "), on, x.failed && ", didn't work"), !on && x.failed && h("i", {}, "didn't work"), x.n > 1 && h("em", {}, "×" + x.n))
}
const same = (a, b) => a && a.kind === b.kind && (a.what === b.what || inFiles(a) && inFiles(b)) && !a.failed === !b.failed && (a.screens || []).join() === (b.screens || []).join()
const counted = did => did.reduce((all, x) => {
  const was = all.at(-1)
  if (same(was, x)) { was.n++; if (was.what !== x.what) was.what += ", " + x.what }
  else if (x.kind === "looks" && was?.kind === "looks" && was.what === x.what && was.n === 1 && !was.failed && !x.failed && was.screens.length === 1 && x.screens.length) was.screens = [...was.screens, ...x.screens] // on one screen and then on the other
  else all.push({ ...x, n: 1 })
  return all
}, [])
const DONE = { reads: "Read", writes: "Wrote", changes: "Changed", looks: "Looked", reminded: "Reminded" }
function totals(a) { // what the whole run comes to: one tag for each kind
  const all = Object.entries(DONE).flatMap(([kind, word]) => {
    const xs = a.did.filter(x => x.kind === kind && !x.failed), often = new Map(), n = xs.length; if (!n) return []
    for (const x of xs) often.set(x.what, (often.get(x.what) || 0) + 1)
    const web = xs.filter(x => x.web).length, one = often.size === 1, reads = kind === "reads", named = reads || kind === "writes" || kind === "changes"
    return pill(kind, `${word} ${[...often].map(([what, k]) => what + (k > 1 ? ` ×${k}` : "")).join(", ")}`, word, named && h(reads && !one ? "span" : "span.name", {}, one ? bare(xs[0].what) : `${often.size} ${!web ? "files" : web === n ? "pages" : "files and pages"}`),
      n > 1 && h(reads && !one ? "em.spare" : "em", {}, "×" + n))
  })
  return all.length || awake(a) || !a.did.length ? all : [tag(counted(a.did).at(-1))]
}
function agents(rows) { // {id of its waking: an agent, with what it did}
  const all = {}
  for (const { run, what, at, promise, d } of rows) {
    if (!run) continue
    const a = all[run] ??= { id: run, promise, at, did: [], size: 0 }; a.size++
    if (what === "woke") a.to = d.to
    else if (what === "step") a.did.push(...(d.did.length ? d.did : [{ kind: "thinks" }]).map(x => ({ ...x, at })))
    else if (what === "reminded") a.did.push({ kind: "reminded", what: d.missing.join(" "), at })
    else if (what === "slept") Object.assign(a, { end: at, used: d.used, about: d.estimate, failed: d.failure, note: d.note })
  }
  return all
}
const awake = a => canopy.promises[a.promise]?.worked_out.awake?.run === a.id
const title = a => nth(a) ? `Agent ${nth(a)}` : "Agent"
const role = a => awake(a) ? a.to === "answer" ? "answers" : "works" : a.failed ? "failed" : { answer: "answered", work: "worked" }[a.to] || ""
const clockTime = at => new Date(at * 1000).toLocaleTimeString([], { timeStyle: "medium" })
function facts_of(a) { // how long and what it used
  const used = awake(a) ? canopy.promises[a.promise].worked_out.awake.used : a.used
  return h("span.much", {}, awake(a) ? h("span", { "data-from": a.at }) : a.end && lasts(a.end - a.at), used != null && ` · ${awake(a) || a.about ? "about " : ""}${used > 0 && used < .005 ? "under $0.01" : usd(used)}`)
}
const goes = a => a && going.findLast(x => x.run === a.id && !x.done && !x.failed) // at this moment
const does = a => a && awake(a) ? goes(a) || a.did.at(-1) : null // now, or last
function story(a, card) { // what it did: the totals, and a click puts every step in its order in their place
  const sum = totals(a), key = "t" + a.id, now = does(a), steps = h("div.tags", {}, now && tag(now, true))
  if (card || a.did.length <= sum.length) return [h("div.tags.sum", {}, sum), steps]
  const head = h("button.tags.sum", { type: "button", "aria-label": `${sum.map(e => e.title).join(". ") || "What it did"}. Every step`, onclick: () => { opened.has(key) ? opened.delete(key) : opened.add(key); fill(); fit(head.parentNode) } })
  const fill = () => {
    const open = opened.has(key), live = goes(a); head.ariaExpanded = open
    head.replaceChildren(...sum.length && !open ? sum : [h("span.dim", {}, "Every step")])
    steps.replaceChildren(...open ? [...counted(a.did).map((x, i, xs) => tag(x, now && !live && i === xs.length - 1)), ...live ? [tag(live, true)] : []] : now ? [tag(now, true)] : [])
  }
  fill(); return [head, steps]
}
function fit(box) { // never more than two rows: if they don't fit, the names of the files go, then the signs and "5 files"
  let all = [...box.querySelectorAll(".sum")]
  for (const e of all) e.classList.remove("tight", "tighter")
  for (const less of ["tight", "tighter"]) { all = all.filter(e => new Set([...e.children].map(t => t.offsetTop)).size > 2); for (const e of all) e.classList.add(less) }
}

/* ---------- the files ---------- */
const low = file => file.toLowerCase(), HOW = { writes: "written", changes: "changed", reads: "read", looks: "looked at" }
function rowsOf(id) { // the record of a promise and of what it replaces
  const chain = new Set(); for (let i = +id; i && !chain.has(i); i = canopy.promises[i]?.worked_out.replaces) chain.add(i)
  return record.filter(r => chain.has(r.promise))
}
function filesOf(id) { // what was handed over, and what was made since, in the order in which it came: {its name in small letters: its name}
  const w = canopy.promises[id].worked_out, all = new Map(), add = f => all.has(low(f)) || all.set(low(f), f)
  const hand = made => { const names = new Set(made.map(m => low(handle(m)))); for (const k of [...all.keys()]) names.has(k) || all.delete(k); for (const m of made) add(handle(m)) }
  for (const r of rowsOf(id)) r.what === "handed over" ? hand(r.d.made) : r.what === "step" && r.d.did.forEach(x => !x.failed && !x.web && (x.kind === "writes" || x.kind === "changes") && add(x.what))
  if (w.standing === "handed over" || w.closed_as === "done") hand(w.handover.made)
  return all
}
function doneTo(file, id) { // "play.html · written, changed ×3"; only the name when the record of its promise isn't all here
  const often = {}; if (record.some(r => r.id === +id)) for (const x of [...rowsOf(id).flatMap(r => r.what === "step" ? r.d.did : []), ...going.filter(x => x.done)]) if (!x.failed && !x.web && HOW[x.kind] && low(x.what) === low(file)) often[x.kind] = (often[x.kind] || 0) + 1
  return [file, Object.keys(HOW).filter(k => often[k]).map(k => HOW[k] + (often[k] > 1 ? ` ×${often[k]}` : "")).join(", ")].filter(Boolean).join(" · ")
}

/* ---------- the life of a promise: how far it is on its way, and what it takes ---------- */
const PHASES = ["Opened", "Agreed", "At work", "Handing over", "Accepted"]
function phases(p) { // [{s: how long, used, about: an estimate, from: it runs since, waited: for the one who asked}], and where it stands
  const all = PHASES.map(() => ({ s: 0, used: 0, waited: 0 })), been = new Set([0])
  let now = 0, run = null, held = 0, asked = null, back = 0
  for (const { at, what, ...d } of p.worked_out.way) {
    if (asked && what !== "slept") { all[now].waited += at - asked; asked = null }
    if (now === 3) all[3].s += at - held
    if (what === "woke") run = { at, in: d.to === "work" ? now = 2 : now }
    else if (what === "slept") { const a = all[run.in]; a.s += at - run.at; a.used += d.used; a.about ||= d.estimate; run = null } // comes after "closed" when the agent was stopped
    else if (what === "answered") d.answer === "yes" ? now = 1 : d.answer !== "no" && (asked = at)
    else if (what === "told") now = 0
    else if (what === "said yes") now = 1
    else if (what === "handed over") { now = 3; held = at }
    else if (what === "sent back") { now = 1; back++ }
    else if (what === "closed") now = 4
    been.add(now)
  }
  if (run) { const a = all[run.in]; a.from = run.at - a.s; a.used += p.worked_out.awake.used; a.about = true }
  if (now === 3) all[3].from = held - all[3].s
  return { all, now, been, back }
}
const agentsOf = id => Object.values(agents(record.filter(r => r.promise === +id)))
const unseen = d => d?.unseen?.length > 0 && h("p.unseen", {}, d.unseen.slice(0, 3).join(" ") + (d.unseen.length > 3 ? ` And ${d.unseen.length - 3} more like this.` : ""))
function looked(r) { // the program found nothing that wasn't seen: then these were, after their last change
  const all = new Set(r.d.unseen ? record.filter(x => x.promise === r.promise && x.id < r.id && x.what === "step").flatMap(x => x.d.did).filter(x => x.kind === "looks" && !x.failed).map(x => x.what) : []), names = r.d.made.map(handle).filter(n => all.has(n))
  return names.length > 0 && h("p.seen", {}, `${names.join(", ")} ${names.length > 1 ? "were seen after their" : "was seen after its"} last change.`)
}
function life(id, p) {
  const w = p.worked_out, { all, now, been, back } = phases(p), you = p.to === ME ? "you" : p.to, about = all.some(a => a.about)
  const before = []; for (let q = canopy.promises[w.replaces]; q; q = canopy.promises[q.worked_out.replaces]) before.push(q.worked_out.used[INTELLIGENCE] || 0)
  const note = (t, c = "") => t && h("small" + c, {}, t), again = n => n > 1 ? ` ${n} times` : ""
  const notes = [w.replaces && note(`Changed${again(before.length)}` + (before.length ? `, ${usd(before.reduce((a, b) => a + b))} used before` : ""), ".again"), null, back > 0 && note(`Sent back${again(back)}`, ".again")]
  const here = w.stuck || (now === 3 ? `Waits for ${you === "you" ? "your" : you + "'s"} yes` : now < 3 && (!w.awake || w.failures) ? standing(p) : null)
  const row = (a, i) => h("li" + (i === now ? ".now" : been.has(i) ? ".past" : ""), i === now ? { "aria-current": "step" } : {}, h("b", {}, i === 4 && now === 4 ? standing(p) : PHASES[i]),
    (a.from || a.s >= 1) && h("span", a.from ? { "data-from": a.from } : {}, lasts(a.s)), a.used > 0 && h("span.much", {}, (a.about ? "about " : "") + (a.used < .005 ? "under $0.01" : usd(a.used))),
    notes[i], a.waited >= 1 && note(`Waited ${lasts(a.waited)} for ${you}`), i === now && here && note(here, "." + tone(p)), i === now && step && h("small", {}, tag(step, true)))
  const step = does(agentsOf(id).at(-1))
  const takes = [...new Set([...p.rests_on.map(r => r.resource), ...Object.keys(w.used)])].map(n => {
    const r = canopy.resources[n], aside = p.rests_on.find(x => x.resource === n)?.how_much, used = w.used[n], did = w.did[n], left = w.holds[n] ?? 0, num = x => amount(n, x), kind = r?.use_counts || (aside || used != null ? "used up" : "copied")
    const [says, small] = kind === "copied" ? [did ? did.times > 1 ? `${did.times} times` : "once" : isOpen(p) ? "not used yet" : "not used", did?.last]
      : kind === "comes back" ? [`${num(aside)} ${isOpen(p) ? "taken" : "given back"}`, isOpen(p) && "Free again when it is closed"]
      : [used != null ? `${about && n === INTELLIGENCE ? "about " : ""}${num(used)} used` : isOpen(p) ? "" : "nothing used", aside && (isOpen(p) ? `${num(left)} left of ${num(aside)} set aside` : `${num(aside)} was set aside`)]
    return h("li", {}, h("button", { type: "button", "data-of": n, onclick: () => show(["resource", n]) }, sign(n, r), h("b", {}, n), h("span", {}, says), kind === "used up" && aside && isOpen(p) && h("i", { "aria-hidden": "true" }, h("i", { style: `width:${between(left / aside, 0, 1) * 100}%` })), small && h("small", {}, small.kind ? tag(small) : small)))
  })
  return [h("ol.way", {}, all.map(row)), takes.length > 0 && h("ul.takes", { "aria-label": "What it takes" }, takes)].filter(Boolean)
}
let shown = innerWidth >= 600 // the life of the present promise, beside the canopy
try { shown = (localStorage.getItem("life") || (shown ? "open" : "folded")) === "open" } catch { /* not kept: it starts as the room allows */ }
$("#unfold").onclick = () => {
  shown = !shown
  try { localStorage.setItem("life", shown ? "open" : "folded") } catch { /* not kept, but it still folds */ }
  stage()
}
const lasts = s => { s = Math.max(0, Math.round(s)); const m = Math.floor(s / 60), h = Math.floor(m / 60); return (h ? `${h}:${String(m % 60).padStart(2, "0")}` : m) + ":" + String(s % 60).padStart(2, "0") }
function clock() {
  for (const e of document.querySelectorAll("[data-from]")) e.textContent = lasts(Date.now() / 1000 - e.dataset.from)
}

/* The canvas: only the canopy zooms and moves, the rest of the screen stays */
let view = { x: 0, y: 0, k: 1 } // the corner that is seen, and how much of the canopy fits: less is nearer
let mid = null // the middle of the free room, and how far the canopy reaches from there
let gliding = 0
const between = (n, low, high) => Math.min(high, Math.max(low, n))
function frame() {
  const { x, y, wide, high } = mid, k = view.k
  view.x = between(view.x, x - wide - x * k, x + wide - x * k); view.y = between(view.y, y - high - y * k, y + high - y * k) // it can't get lost
  const svg = $("#stage"), dots = 26 * 2 ** (Math.log2(1 / k) - Math.floor(Math.log2(1 / k)))
  svg.setAttribute("viewBox", `${view.x} ${view.y} ${innerWidth * k} ${innerHeight * k}`)
  svg.style.backgroundSize = `${dots}px ${dots}px`; svg.style.backgroundPosition = `${(x - view.x) / k - dots / 2}px ${(y - view.y) / k - dots / 2}px`
  const [less, more, reset] = $("#zoom").children
  less.disabled = k >= 2.5; more.disabled = k <= .125; reset.disabled = k === 1 && Math.hypot(view.x, view.y) < 1
}
function zoomed(by, x = mid.x, y = mid.y, v = view) { const k = between(v.k / by, .125, 2.5); return { x: v.x + x * (v.k - k), y: v.y + y * (v.k - k), k } } // what is under (x, y) stays there
function glide(to) {
  cancelAnimationFrame(gliding); const a = view, start = performance.now()
  const go = now => { const t = still.matches ? 1 : between((now - start) / 220, 0, 1), e = 1 - (1 - t) ** 3; view = t === 1 ? { ...to } : { x: a.x + (to.x - a.x) * e, y: a.y + (to.y - a.y) * e, k: a.k + (to.k - a.k) * e }; frame(); glide.to = t < 1 && to; if (t < 1) gliding = requestAnimationFrame(go) }
  glide.to = to; gliding = requestAnimationFrame(go)
}
const nearer = by => glide(zoomed(by, mid.x, mid.y, glide.to || view)) // quick clicks add up
const whole = () => glide({ x: 0, y: 0, k: 1 })
function stop() { cancelAnimationFrame(gliding); glide.to = null }

/* The canopy: every promise is a line, from the one who asks, through the canopy, back to the one who accepts */
let spots = new Map() // where each file was last, seen from the middle of the canopy
function stage() {
  const svg = $("#stage"), had = document.activeElement?.closest?.("#stage .hit")?.dataset.key, rem = parseFloat(getComputedStyle(document.documentElement).fontSize)
  const box = $("#life"); box.hidden = !canopy || !!side || !current()[1]; box.className = shown ? "" : "folded"; $("#unfold").ariaExpanded = shown
  const under = !side && innerWidth - $("#list").offsetWidth < 36 * rem ? 2.1 * rem : 0 // no room for the tabs beside the name: they go below it
  document.body.classList.toggle("slim", innerWidth - $("#list").offsetWidth - (side && !covers() ? $("#side").offsetWidth : 0) < 36 * rem) // a narrow dock: its buttons and what the agent does now go below
  document.body.classList.toggle("low", under > 0); document.body.style.setProperty("--low", under + "px")
  const way = shown && !box.hidden ? 17.5 * rem : 0, beside = innerWidth - $("#list").offsetWidth - way > 46 * rem // else the dock goes below it
  document.body.style.setProperty("--way", beside ? way + "px" : "0px"); box.style.maxHeight = (beside ? innerHeight - 1.3 * rem : $("footer").offsetTop - .8 * rem) - 4.3 * rem - under + "px"
  const L = $("#list").offsetWidth + way, W = innerWidth - L - (side && !covers() ? $("#side").offsetWidth : 0), H = innerHeight, x = L + W / 2, top = 4.6 * rem + under, room = H - $("#now").offsetHeight - $("#mode").offsetHeight - 6.7 * rem - top, y = top + room / 2, R = Math.max(90, Math.min(room / 2, H * .37, W * (side ? .25 : .29))), out = Math.min(R * 1.38, W / 2 - 3 * rem), me = 1.45 * rem
  $("#fold").ariaExpanded = L > way
  document.body.classList.toggle("tight", way > 0 && W < 21 * rem) // no room for both: the life of the promise, until it is folded
  if (mid) { view.x += (x - mid.x) * (1 - view.k); view.y += (y - mid.y) * (1 - view.k) } // the room changed: what is in its middle stays there
  mid = { x, y, wide: out, high: R, left: L }; $("#zoom").classList.toggle("up", W < 67 * rem); frame() // no room beside the dock: it goes up
  const now = performance.now(), sync = s => `animation-delay:-${now % (s * 1000)}ms` // drawing again must not restart the motion
  const path = (d, stroke, more = {}) => h("path", { d, fill: "none", stroke, "stroke-width": 1.2, ...more })
  const all = []
  const [id, p] = canopy ? current() : [], w = p?.worked_out, open = p && isOpen(p), mine = p && needsMe(p), C = "var(--waits)"
  const hit = (key, label, open, ...kids) => { const e = h("g.hit", { tabindex: 0, role: "button", "aria-label": label, "data-key": key, onclick: open, onkeydown: e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open() } } }, ...kids); e.dataset.tip = label; return e }

  if (canopy) {
    all.push(h("circle", { cx: x, cy: y, r: R, fill: "none", stroke: "#303030", "stroke-width": 1.2 }))
    const list = Object.entries(canopy.promises), waiting = list.filter(([, q]) => q.worked_out.waits_for_its_turn)
    // the agents of this promise, one after the other on its way; with many, the latest
    const team = p ? agentsOf(id) : [], places = between(Math.floor(R * 1.84 / (4.4 * rem)), 2, 6), here = team.length > places ? team.slice(1 - places) : team, before = team.length - here.length
    const gap = Math.min(R * 1.84 / (here.length + !!before), 8.5 * rem), X = k => x + (k - (here.length + !!before - 1) / 2) * gap, tall = Math.min(2.6 * rem, gap * .62), v = y - Math.max(0, 6.3 * rem - R * .6) // the height of the way: in a small circle above the middle, so that names don't meet
    const busy = here.findLast(awake), at = busy ? X(here.indexOf(busy) + !!before) : x, now_ = goes(busy), tool = now_ && (now_.web ? "Web tool" : "File tool")

    const has = Object.values(canopy.resources).filter(r => !r.worked_out.made_by), rests = new Set(busy ? p.rests_on.map(r => r.resource) : [])
    has.sort((a, b) => rests.has(handle(b.what_it_is)) - rests.has(handle(a.what_it_is)))
    const row = (n, up) => k => { const spread = Math.min(2.3, Math.max(Math.min(1.5, .36 * (n - 1)), (up ? 5.4 : 3.8) * rem / (R * .83) * (n - 1))), a = (up ? -1 : 1) * (Math.PI / 2 + (n > 1 ? spread * (.5 - k / (n - 1)) : 0)); return [x + R * .83 * Math.cos(a), y + R * .83 * Math.sin(a)] } // in a small circle the names need more of it
    const small = R < 10 * rem, most = small ? 4 : 5, few = (xs, n = xs.length) => xs.slice(0, n > most ? most - 1 : most)
    const thing = (X, Y, drawn, t, on) => [h("circle", { cx: X, cy: Y, r: 15, fill: "#0a0a0a" }), drawn, h("text", { x: X, y: Y + 1.4 * rem, style: "font-size:.8rem" + (on ? ";fill:#ededed" : "") }, cut(t, 13))]
    const from = v + tall * .675 + 2.9 * rem, shown = few(has), others = has.length - shown.length, spot = row(shown.length + (others > 0))
    shown.forEach((r, k) => { const [X, Y] = spot(k), n = handle(r.what_it_is), on = rests.has(n), uses = on && n === tool, d = Object.hasOwn(SIGNS, n) ? SIGNS[n] : SIGNS.given, c = uses ? look_of(busy)[0] : on ? "#d4d4d4" : "#8a8a8a"
      const line = uses && !(HOW[now_.kind] && !now_.web) // else the line goes to the file
      if (on) all.unshift(path(`M${at} ${from}C${at} ${(from + Y) / 2} ${X} ${(from + Y) / 2} ${X} ${Y - 12}`, line ? c : "#fff", line ? { "stroke-width": 1.8 } : { "stroke-opacity": .3, "stroke-dasharray": "2 5" }))
      all.push(hit("r" + n, cut(r.what_it_is, 300) + (r.how_much != null ? `. ${amount(n, r.how_much - r.worked_out.used)} left` : ""), () => show(["resource", n]), thing(X, Y, h("g", { transform: `translate(${X - .62 * rem} ${Y - .62 * rem}) scale(${1.24 * rem / 24})` }, h("path.lit", { d, fill: "none", stroke: c, "stroke-width": 1.7, "stroke-linecap": "round", "stroke-linejoin": "round" })), n, on))) })
    const count = (key, t, X, Y, label, to) => all.push(hit(key, label, () => show(to), h("circle", { cx: X, cy: Y, r: 15, fill: "#0a0a0a" }), h("text", { x: X, y: Y + 5 }, t)))
    if (others) count("more", `+${others}`, ...spot(shown.length), `${others} more resources`, ["resources"])
    // the files: those of this promise beside the agent, those of earlier ones along the top, each under the sign of its promise
    const using = new Map([...just].filter(([, x]) => now - x.just < 1500)); for (const x of going) if (!x.done && !x.failed && !x.web && HOW[x.kind]) using.set(low(x.what), x)
    const mine_ = p ? filesOf(id) : new Map(), taken = new Set(mine_.keys()), placed = new Map(), dots = [], fresh_ = new Map()
    const past = list.filter(([i, q]) => i !== id && !isOpen(q) && !q.worked_out.closed_as.startsWith("replaced")).reverse()
    const theirs = new Map(past.map(([i, q]) => [i, new Map(q.worked_out.closed_as !== "done" ? [] : q.worked_out.handover.made.map(m => [low(handle(m)), handle(m)]).filter(([k]) => !taken.has(k) && taken.add(k)))]))
    for (const x of going) if (x.kind === "writes" && !x.web && !x.failed && !taken.has(low(x.what))) { mine_.set(low(x.what), x.what); taken.add(low(x.what)) } // a new one is there as soon as it is begun
    const own = mine_.size; if (small) for (const files of theirs.values()) for (const k of files.keys()) taken.delete(k) // those have no dots here
    for (const [k, u] of using) if (!u.just && !taken.has(k)) mine_.set(k, u.what) // a file of nobody here, such as one that was given: there only while it is used
    const pick = (files, most) => { // with many the first ones, and always those in use
      const all = [...files], few = all.slice(0, most); let k = few.length
      for (const e of all.slice(most)) if (using.has(e[0]) && !using.get(e[0]).just) { while (k-- > 0 && using.has(few[k][0])); if (k >= 0) few[k] = e }
      return few
    }
    const dot = (key, file, of, X, Y, r, g, kind, text, main) => {
      const u = using.get(key), says = (main ? "View output: " : "") + doneTo(file, of), e = hit("f" + key, says, () => openFile(file), h("rect", { x: X - g / 2, y: Y - g / 2, width: g + (text ? (text.textContent.length * .45 + .2) * rem : 0), height: g, fill: "transparent" }), u && h("circle.spark", { cx: X, cy: Y, r: r * 2.4, style: u.just ? `animation-delay:${u.just - now}ms` : sync(2) }), main && h("circle.rim", { cx: X, cy: Y, r: r + .28 * rem }), h("circle.file", { cx: X, cy: Y, r }), text)
      e.classList.add("dot", ...kind.split("."), ...u ? [u.kind, u.just ? "just" : "now"] : []); e.setAttribute("aria-label", main ? says : `${says}. Open it`)
      placed.set(key, [X, Y, g]); dots.push(e)
    }
    const closed = small ? 0 : R < 14 * rem ? 3 : 5, many = Math.max(past.length, canopy.worked_out.so_far.asked - waiting.length - 1), were = past.slice(0, many > closed ? Math.max(0, closed - 1) : closed), rest = many - were.length, over = small ? () => [x - R * .85, y - R * .72] : row(were.length + (rest > 0), true)
    were.forEach(([i, q], k) => {
      const [X, Y] = over(k), files = theirs.get(i), few = pick(files, 8), g = .68 * rem, sign_ = mark(q); for (const [n, v] of Object.entries({ x: X - .6 * rem, y: Y - .6 * rem, width: 1.2 * rem, height: 1.2 * rem })) sign_.setAttribute(n, v)
      all.push(hit("p" + i, `${standing(q)}: ${cut(brief(q.will_be_true), 300)}`, () => show(["promise", +i]), h("circle", { cx: X, cy: Y, r: .85 * rem, fill: "#0a0a0a" }), sign_))
      few.forEach(([key, file], j) => { const inRow = Math.min(4, few.length - (j - j % 4)); dot(key, file, i, X + (j % 4 - (inRow - 1) / 2) * g, Y + 1.25 * rem + Math.floor(j / 4) * g, .19 * rem, g, "done") })
      const used = few.find(([key]) => using.has(key) && !using.get(key).just); if (used) all.push(h("text." + using.get(used[0]).kind, { x: X, y: Y - 1.1 * rem, style: "fill:var(--c);font-size:.8rem" }, cut(used[1], 20)))
      if (files.size > few.length) all.push(hit("n" + i, `${files.size - few.length} more files`, () => show(["promise", +i]), h("text", { x: X, y: Y + 1.25 * rem + 2 * g + .25 * rem, style: "font-size:.72rem" }, `+${files.size - few.length}`)))
    })
    if (rest > 0) count("past", `+${rest}`, ...over(were.length), `${rest} ${were.length ? "more" : "earlier"} promises`, ["promises"])
    {
      const main = p && (w.standing === "handed over" || w.closed_as === "done") && w.handover.made.length > 0 && outputOf(w.handover), others_ = new Map([...mine_].filter(([k]) => !main || k !== low(main))) // the result stands on top of the others
      const few = pick(others_, main ? small ? 9 : 11 : 12), more_ = others_.size - few.length, all_ = few.length + (more_ > 0), named = (small ? mine_.size : own) <= 5, g = (small ? .95 : 1.3) * rem, r = (small ? .26 : .34) * rem, base = v - tall * .675 - (small ? .95 : 2) * rem, by = busy ? at : here.length ? X(here.length - 1 + !!before) : x, kind = w?.closed_as === "done" ? "done" : "idle"
      const letters = small ? 10 : 16, per = named ? 2 : 5, long_ = f => (1.5 + Math.min(letters, f.length) * (small ? .37 : .45)) * rem, wide = named ? Math.max(0, ...few.map(([, f]) => long_(f))) : g, rows = Math.ceil(all_ / per), inRow = j => Math.min(per, all_ - j * per), high = base - rows * g - (rows ? .25 * rem : 0)
      const reach = (Y, half) => Math.sqrt(Math.max(0, R * R - (y - Y) ** 2)) - .6 * rem - half, room_ = Math.min(main ? reach(high, long_(main) / 2) : R, ...Array.from({ length: rows }, (_, j) => reach(base - j * g, inRow(j) * wide / 2))), gx = room_ > 0 ? between(by, x - room_, x + room_) : x
      const spot_ = i => [gx + (i % per - (inRow(Math.floor(i / per)) - 1) / 2) * wide - (named ? wide / 2 - r - .3 * rem : 0), base - Math.floor(i / per) * g] // row by row upwards, each in the middle
      const label = (X, Y, file) => h("text.name" + (small ? ".little" : ""), { x: X, y: Y + .28 * rem }, cut(file, letters))
      few.forEach(([key, file], i) => { const [X, Y] = spot_(i); dot(key, file, id, X, Y, r, g, kind, named && label(X + r + .4 * rem, Y, file)) })
      if (main) { const X = gx - long_(main) / 2 + r + .3 * rem; dot(low(main), main, id, X, high, r * 1.15, g, kind + ".main", label(X + r + .7 * rem, high, main), true) }
      if (more_) { const [X, Y] = spot_(few.length); all.push(hit("files", `${more_} more files`, () => show(["promise", +id]), h("circle", { cx: X, cy: Y, r: g / 2, fill: "transparent" }), h("text", { x: X + .2 * rem, y: Y + .28 * rem, style: "font-size:.8rem" }, `+${more_}`))) }
      const names = [...using].filter(([k, u]) => !u.just && mine_.has(k)).map(([, u]) => u.what)
      if (!named && names.length) all.push(h("text." + [...using.values()].find(u => !u.just && mine_.has(low(u.what))).kind, { x: gx, y: base - rows * g + .15 * rem, style: "fill:var(--c);font-size:.8rem" }, cut(names.join(", "), 26)))
      if (busy) for (const [k, u] of using) if (!u.just && placed.has(k)) { const [X, Y, g] = placed.get(k), from = v - tall * .82, r_ = Math.min(r, g * .3) + 4; all.push(h("path.thread." + u.kind, { d: `M${at} ${from}Q${at} ${Y + (from - Y) * .45} ${X} ${Y + r_}` })) }
      all.push(dots)
    }

    if (p) {
      const handed = w.standing === "handed over", done = w.closed_as === "done", end = here.length ? X(here.length - 1 + !!before) : open ? x - R * .5 : x, stop = done ? x + out - me : handed ? x + R : busy ? at : end, start = x - out + me, move = busy && !still.matches
      all.push(hit("p" + id, `${standing(p)}: ${cut(brief(p.will_be_true), 300)}`, () => show(["promise", +id]),
        path(`M${start} ${v}H${x + out - me}`, "transparent", { "stroke-width": 26 }), (open || done) && path(`M${stop} ${v}H${x + out - me}`, "#3a3a3a", { "stroke-dasharray": "2 5" }),
        path(`M${start} ${v}H${stop}`, done ? "var(--done)" : open ? "#e5e5e5" : "#6f6f6f", { "stroke-width": 1.5, "stroke-opacity": move ? .35 : .6, class: "lit" }), move && h("path.run", { d: `M${start} ${v}H${stop}`, pathLength: 1, fill: "none", stroke: look_of(busy)[0], "stroke-width": 2, "stroke-dasharray": ".12 1.13", style: sync(2.6) })))
      if (before) count("before", `+${before}`, X(0), v, `${before} agents before`, ["promise", +id])
      here.forEach((a, k) => {
        const on = a === busy, size = on ? tall * 1.35 : tall, cx = X(k + !!before), cy = v, e = hit("a" + a.id, `${title(a)} ${role(a)}. ${totals(a).map(e => e.getAttribute("title")).join(", ")}`, () => { show(["promise", +id]); $(`#side [data-run="${a.id}"]`)?.scrollIntoView() },
          h("circle", { cx, cy, r: size * .64, fill: "#0a0a0a" }), on && h("circle.glow", { cx, cy, r: size * .92, fill: look_of(a)[0], style: sync(3.2) }),
          h("g", { transform: `translate(${cx - size / 2} ${cy - size / 2}) scale(${size / 48})` }, figure(a, { style: sync(6) })),
          h("text", { x: cx, y: cy + size * .5 + 1.3 * rem, style: on ? "fill:#fff;font-weight:500" : "fill:#d4d4d4" }, title(a)), h("text", { x: cx, y: cy + size * .5 + 2.45 * rem, style: "font-size:.8rem" + (a.failed ? ";fill:#ff8f86" : "") }, role(a), on && [" ", h("tspan", { "data-from": a.at })]))
        e.card = () => [h("b", {}, portrait(a), `${title(a)} ${role(a)}`, facts_of(a)), ...story(a, true)]; all.push(e)
      })
    }
    waiting.slice(0, 6).forEach(([i, q], k) => all.push(hit("p" + i, `Waits for its turn: ${cut(brief(q.will_be_true), 300)}`, () => show(["promise", +i]), h("circle", { cx: x - out, cy: v - 2.9 * rem - k * 1.3 * rem, r: 9, fill: "transparent" }), h("circle.lit.ring", { cx: x - out, cy: v - 2.9 * rem - k * 1.3 * rem, r: 4.5, fill: "#0a0a0a", stroke: "#a1a1a1", "stroke-width": 1.5 }))))
    const person = (X, t, on) => all.push(h("circle", { cx: X, cy: v, r: me, fill: "#0b0b0b", stroke: on ? C : "#444" }), h("circle", { cx: X, cy: v - .3 * rem, r: .28 * rem, fill: "none", stroke: "#ededed", "stroke-width": 1.4 }), h("path", { d: `M${X - .53 * rem} ${v + .6 * rem}a${.53 * rem} ${.53 * rem} 0 0 1 ${1.06 * rem} 0`, fill: "none", stroke: "#ededed", "stroke-width": 1.4 }), h("text", { x: X, y: v + me + 1.35 * rem }, t))
    person(x - out, waiting.length ? `You ask, ${waiting.length} more wait${waiting.length > 1 ? "" : "s"}` : "You ask", mine && w.standing !== "handed over"); person(x + out, "You accept", w?.standing === "handed over")
    svg.replaceChildren(...all.flat().filter(Boolean))
    for (const e of dots) { // a new file appears, and one that moves to another group goes there
      const k = e.dataset.key, [X, Y] = placed.get(k.slice(1)), here_ = [X - x, Y - y], was = spots.get(k), same = spots.of === name && spots.size_ === R, moved = was && Math.hypot(was.at[0] - here_[0], was.at[1] - here_[1]) > 1
      const s = same && was && !moved ? was : { at: here_, from: same && moved ? [was.at[0] - here_[0], was.at[1] - here_[1]] : null, since: same ? now : -1e6 }; fresh_.set(k, s)
      if (!still.matches && now - s.since < 600) e.animate(s.from ? [{ transform: `translate(${s.from[0]}px,${s.from[1]}px)` }, {}] : [{ opacity: 0 }, {}], { duration: 600, delay: s.since - now, easing: "cubic-bezier(.2,.8,.2,1)" })
    }
    spots = Object.assign(fresh_, { of: name, size_: R })
    const last_ = team.at(-1)?.id; if (known?.[0] === name && last_ > (known[1] || 0) && !still.matches) svg.querySelector(`[data-key="a${last_}"]`)?.animate([{ opacity: 0, transform: `translateX(${-gap / 2}px)` }, {}], { duration: 700, easing: "cubic-bezier(.2,.8,.2,1)" })
    known = [name, last_]; clock()
  } else svg.replaceChildren(...all)
  if (had) svg.querySelector(`[data-key="${CSS.escape(had)}"]`)?.focus()
}

/* ---------- the overview: a canopy tells how it stands ---------- */
const USE = { copied: "stays as it is (copied)", "comes back": "comes back", "used up": "is used up" } // when it is used
const SO_FAR = { asked: "Asked", promised: "Promised", "not promised": "Not promised", "sent back": "Times sent back", open: "Not answered yet", "at work": "Not finished yet", finished: "Waits for a yes", accepted: "Accepted", ended: "Ended" }
let allKept = false // the whole list of what was kept
function headline(p) { // [how it stands, in one sentence]
  if (!p) return ["Nothing to do", "Nobody has asked me for anything yet."]
  const w = p.worked_out, it = quoted(p), you = p.to === ME ? "you" : p.to, a = w.answer
  if (!isOpen(p)) return ["Nothing is open", `The last ask was ${it}. ${{ done: "It is accepted.", failed: "I could not keep it.", "answered with no": "I said no." }[w.closed_as] || "It was ended."}`]
  if (w.stuck) return ["I am stuck", w.stuck]
  if (w.standing === "handed over") return ["I am finished", `${it} waits for ${you === "you" ? "your yes" : `the yes of ${you}`}.`]
  if (asks(p)) return ["I have a question", a.words]
  if (w.turn === "to") return [w.standing === "agreed" ? "I can't keep what I promised" : a.answer === "part" ? "I can promise a part" : "I can promise it if I get more", a.words]
  if (!w.awake) return [w.failures ? "I failed and try again" : "I start soon", `${it} is next.`]
  return w.awake.to === "answer" ? ["I think about it", `${you === "you" ? "You" : you} asked for ${it}.`] : ["I am at work", `On ${it}, promised to ${you}.`]
}
function overview(c) {
  const all = Object.entries(c.promises), open = all.filter(([, p]) => isOpen(p)).sort(([, a], [, b]) => a.worked_out.place - b.worked_out.place), now = open.find(([, p]) => !p.worked_out.waits_for_its_turn) || all.at(-1), did = now && isOpen(now[1]) ? now[1].worked_out.did : {}
  const kept = all.filter(([, p]) => p.worked_out.closed_as === "done").reverse(), sum = c.worked_out.so_far, things = Object.values(c.resources), made = things.filter(r => r.worked_out.made_by)
  const part = (title, number, ...kids) => h("section", {}, h("h3", {}, title, h("span", {}, number)), kids), rows = xs => h("dl.rows", {}, xs.map(([t, n]) => h("div", {}, h("dt", {}, t), h("dd", {}, String(n)))))
  const promise = (id, p, says) => h("li.who", {}, h("button", { type: "button", "data-of": "p" + id, onclick: () => show(["promise", +id]) }, mark(p), h("b", {}, brief(p.will_be_true)), h("small." + tone(p), {}, says)))
  const spent = p => p.worked_out.used[INTELLIGENCE] ? `, ${phases(p).all.some(a => a.about) ? "about " : ""}${usd(p.worked_out.used[INTELLIGENCE])}` : ""
  const thing = (n, r, small, number) => h("li", {}, h("button.thing", { type: "button", "data-of": "r" + n, onclick: () => show(r ? ["resource", n] : ["resources"]) }, sign(n, r || made[0]), h("b", {}, n), number && h("span.much", {}, number), h("small", {}, small)))
  const number = (n, r) => r.how_much == null ? did[n] && (did[n].times > 1 ? `${did[n].times} times in this promise` : "once in this promise")
    : r.use_counts === "comes back" ? `${amount(n, r.worked_out.free)} of ${amount(n, r.how_much)} free` : `${n === INTELLIGENCE && open.some(([, p]) => p.worked_out.awake) ? "about " : ""}${amount(n, r.worked_out.used)} of ${amount(n, r.how_much)} used`
  const [head, says] = headline(now?.[1])
  return [h("div.head", {}, h("h2" + (now ? "." + tone(now[1]) : ""), {}, head), h("p.soft.words", {}, says)),
    sum.asked > 0 && part("So far", null, rows(Object.entries(SO_FAR).filter(([k]) => sum[k] || ["asked", "promised", "accepted"].includes(k)).map(([k, t]) => [t, sum[k]]))),
    open.length > 0 && part("Open now", open.length, h("ul", {}, open.map(([id, p]) => { const at = PHASES[phases(p).now], is = standing(p); return promise(id, p, at + (is === at ? "" : `: ${is[0].toLowerCase()}${is.slice(1)}`) + spent(p)) }))),
    kept.length > 0 && part("Kept", sum.accepted, h("ul", {}, (allKept ? kept : kept.slice(0, 3)).map(([id, p]) => promise(id, p, when(p.worked_out.way.findLast(w => w.what === "closed").at) + spent(p)))), allKept && older.promises && h("button.add", { type: "button", onclick: showOlder }, "Show older"),
      (kept.length > 3 || older.promises) && h("button.link", { type: "button", onclick: () => { allKept = !allKept; panel() } }, allKept ? "Show fewer" : older.promises ? "Show more" : "Show all")),
    part("What I hold", null, h("ul", {}, things.filter(r => !r.worked_out.made_by).map(r => { const n = handle(r.what_it_is); return thing(n, r, USE[r.use_counts], number(n, r)) }), made.length > 0 && thing("Finished files", null, USE.copied, `${c.worked_out.on_the_shelf} on my shelf`))),
    part("My constraints", null, rows(c.worked_out.constraints))]
}

/* ---------- the panel: everything, one click away ---------- */
let trail = [] // the views of the panel before this one, each with how far it was scrolled
function goBack() { const [to, down] = trail.pop() || [null, 0]; show(to, true); $("#side").scrollTop = down }
function show(what, back) {
  if (!what) trail = []; else if (side && !back && side.join() !== what.join()) trail.push([side, $("#side").scrollTop])
  if (what && !side) show.back = document.activeElement
  side = what; document.body.classList.toggle("side", !!what); $("#side").hidden = !what
  for (const b of document.querySelectorAll("#parts button")) b.ariaPressed = b.dataset.show === what?.[0]
  if (canopy) { draw(); panel(true) }
  if (what) { $("#side").scrollTop = 0; $("#side").focus({ preventScroll: true }) } else if (show.back?.isConnected) { show.back.focus(); show.back = null }
}
const covers = () => !!side && innerWidth < 700 // the panel fills the window
const uncover = () => covers() && show(null) // what comes now is at the bottom, behind it
const SIGNS = {
  back: "M19 12H5M11 6l-6 6 6 6", open: "M10 5H5v14h14v-5M13 5h6v6M19 5l-9 9", add: "M12 5v14M5 12h14",
  Intelligence: "M12 3l2.2 6.8L21 12l-6.8 2.2L12 21l-2.2-6.8L3 12l6.8-2.2Z", "File tool": "M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z", "Web tool": "M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0M3.5 12h17M12 3c2.6 2.6 3.7 5.7 3.7 9s-1.1 6.4-3.7 9c-2.6-2.6-3.7-5.7-3.7-9s1.1-6.4 3.7-9", Record: "M6 4h12v16H6ZM9.5 9h5M9.5 12.5h5M9.5 16h2.5",
  made: "M12 4l8 8-8 8-8-8Z", given: "M4 8l8-4 8 4v8l-8 4-8-4ZM4 8l8 4 8-4M12 12v8" }
const sign = (n, r) => h("svg.sign", { viewBox: "0 0 24 24", "aria-hidden": "true" }, h("path", { d: r?.worked_out.made_by ? SIGNS.made : Object.hasOwn(SIGNS, n) && (!r || /^[A-Z]/.test(n)) ? SIGNS[n] : SIGNS.given }))
function purse(r) { // what is left of the intelligence; the lighter part of the bar is held for a promise
  const l = r.worked_out, all = r.how_much || 1, part = n => `width:${Math.max(0, Math.min(100, n / all * 100))}%`
  return h("div.purse", {}, h("div", {}, sign(INTELLIGENCE), h("span", {}, INTELLIGENCE), h("button", { type: "button", onclick: () => openGive() }, "Give more")), h("p", {}, h("b", {}, usd(r.how_much - l.used)), ` left of ${usd(r.how_much)}`),
    h("div.bar", { "aria-hidden": "true" }, h("i", { style: part(l.free) }), h("i.held", { style: part(l.held) })), h("small", {}, `${usd(l.used)} used` + (l.held > .005 ? `, ${usd(l.held)} held for a promise` : "")))
}
const when = at => new Date(at * 1000).toLocaleString([], { dateStyle: "short", timeStyle: "short" })
const opened = new Set() // the long texts and the steps that are open
function long(text, key, of = "") { // short first
  const open = opened.has(key) || text.length < 260 && text.split("\n").length < 5, p = h("p.words" + of + (open ? "" : ".short"), {}, text)
  return open ? p : [p, h("button.link", { type: "button", onclick: e => { opened.add(key); p.classList.remove("short"); e.target.remove() } }, "Show all")]
}
const PERSON = "M12 4.5a3.7 3.7 0 1 0 0 7.4a3.7 3.7 0 1 0 0-7.4M5 20a7 7 0 0 1 14 0", CANOPY = "M4 12a8 8 0 1 0 16 0a8 8 0 1 0-16 0"
function said(r) { // [what one of the two sides did, its words, more]
  const d = r.d, rests = d.rests_on?.length > 0 && h("p.dim", {}, "Rests on " + uses(d.rests_on))
  switch (r.what) {
    case "asked": return [d.replaces ? "changed the promise" : "asked", d.will_be_true]
    case "given": return ["gave", d.what_it_is + (d.how_much ? `, ${amount(handle(d.what_it_is), d.how_much)}` : "")]
    case "answered": return [d.needs.some(n => n.resource === "Reply") ? "asked back" : { yes: "promised", part: "offered a part", more: "needs more", no: "said no" }[d.answer], d.words, d.answer === "part" && h("p.words", {}, d.will_be_true), d.needs.some(n => n.resource !== "Reply") && h("p.dim", {}, "Needs " + uses(d.needs)), rests]
    case "told": return ["replied", d.words]
    case "said yes": return ["said yes to the offer"]
    case "go on": return ["said: go on"]
    case "sent back": return ["sent it back", d.words]
    case "handed over": return ["handed over", d.words, h("div.does", {}, canopy.promises[r.promise] ? works(r.promise, d) : d.made.map(handle).join(", ")), d.checked && long("Checked: " + d.checked, r.id + "c", ".dim"), unseen(d) || looked(r), d.used?.length > 0 && h("p.dim", {}, "Used " + uses(d.used))]
    case "closed": return [{ done: "accepted", "let go": "ended it", failed: "could not keep it", "answered with no": "closed it", "replaced by another promise": "replaced it" }[d.as] || "closed it"]
    case "started": return ["started the canopy"]
  }
  return ["", r.words]
}
function chronicle(rows, was, of) { // what happened, the latest first: what an agent did stands together, between what the two sides said
  const all = agents(rows), items = [], mine = new Set()
  for (const r of rows) if (!r.run || ["answered", "handed over"].includes(r.what)) items.push({ key: "e" + r.id, n: 1, at: r.at, draw: () => {
    const [does, text, ...kids] = said(r), me = r.by !== name
    return [h("svg.side" + (r.what === "closed" && r.d.as === "done" ? ".done" : ""), { viewBox: "0 0 24 24", "aria-hidden": "true" }, h("path", { d: me ? PERSON : CANOPY })), h("b", {}, me ? `${who(r.by)} ${does}` : does && does[0].toUpperCase() + does.slice(1)), h("time", {}, clockTime(r.at)), h("div", {}, text && long(text, r.id), kids)]
  } })
  else if (!mine.has(r.run)) { mine.add(r.run); const a = all[r.run]; items.push({ key: "a" + a.id, n: a.size + (awake(a) ? "+" + JSON.stringify(goes(a) || "") : ""), at: a.at, run: a.id, draw: () => [portrait(a), h("b", {}, `${title(a)} ${role(a)}`, facts_of(a)), h("time", {}, clockTime(a.at)), h("div", {}, story(a), a.note && h("p" + (a.failed ? ".failed" : ".dim"), {}, a.note))] }) }
  const held = document.activeElement?.closest(".story button.sum") && document.activeElement.closest("li").dataset.key
  const ol = was || h("ol.story", { "data-of": of }), old = new Map([...ol.children].map(e => [e.dataset.key, e])), day = at => new Date(at * 1000).toLocaleDateString([], { dateStyle: "medium" })
  const next = items.reverse().flatMap((x, i, xs) => {
    const kept = old.get(x.key), e = kept?.dataset.n === String(x.n) ? kept : h("li" + (x.run ? ".run" : ""), { "data-key": x.key, "data-n": x.n, "data-run": x.run }, x.draw()), today = day(x.at)
    return i && day(xs[i - 1].at) === today ? [e] : [old.get(today) || h("li.day", { "data-key": today }, today === day(Date.now() / 1000) ? "Today" : today), e]
  })
  const stay = new Set(next); for (const e of old.values()) if (!stay.has(e)) e.remove()
  let at = ol.firstChild; for (const e of next) e === at ? at = at.nextSibling : ol.insertBefore(e, at) // what one reads doesn't move
  if (held && !document.activeElement?.closest(".story")) ol.querySelector(`[data-key="${held}"] .sum`)?.focus({ preventScroll: true })
  return ol
}
function panel(fresh) {
  if (!side) return
  const e = $("#side"), [kind, key] = side, at = e.scrollTop, down = e.querySelector(".all")?.scrollTop || 0, held = e.contains(document.activeElement) && document.activeElement, focus = held && held.textContent
  const top = t => [h("button.back", { type: "button", onclick: goBack }, sign("back"), "Back"), h("h2.off", {}, t)]
  const facts = rows => h("dl", {}, rows.filter(r => r && r[1] != null && r[1] !== "" && r[1].length !== 0).map(([t, d]) => h("div", {}, h("dt", {}, t), h("dd", {}, d))))
  const link = (t, to) => h("button.link", { type: "button", onclick: () => show(to) }, t)
  const further = what => older[what] && h("button.add", { type: "button", onclick: showOlder }, "Show older")
  const list = (rows, none) => rows.length ? h("ul", {}, rows) : h("p.dim", {}, none)
  let kids
  if (kind === "record") {
    const was = e.querySelector("ol"), ours = was?.dataset.of === name && !fresh, all = chronicle(record, ours && was, name)
    fit(e); if (ours) return // it is in its place, and stays where one reads
    kids = [top("Record"), all, further("record")]
  } else if (kind === "overview") kids = [top("Overview"), overview(canopy)]
  else if (kind === "promises") kids = [top("Promises"), list(Object.entries(canopy.promises).reverse().map(([i, p]) => h("li.who", {}, h("button", { type: "button", onclick: () => show(["promise", +i]) }, mark(p), h("b", {}, brief(p.will_be_true)), h("small." + tone(p), {}, standing(p))))), "Nothing promised yet."), further("promises")]
  else if (kind === "resources") {
    const all = Object.values(canopy.resources), money = canopy.resources[INTELLIGENCE], made = all.filter(r => r.worked_out.made_by).reverse(), can = all.filter(r => r !== money && !r.worked_out.made_by)
    const row = r => { const n = handle(r.what_it_is), says = more(r.what_it_is); return h("li", {}, h("button.thing", { type: "button", onclick: () => show(["resource", n]) }, sign(n, r), h("b", {}, n), r.how_much != null && h("span.much", {}, `${amount(n, r.how_much - r.worked_out.used)} left`), says && h("small", {}, says), r.worked_out.changed && h("small", {}, "Changed since you accepted it")),
      (r.worked_out.file || r.worked_out.changed) && r.worked_out.file ? fileLink(n, "open", { "aria-label": `Open ${n}`, title: "Open" }, sign("open")) : h("a.open", { href: keptURL(r.worked_out.kept, n), target: "_blank", rel: "noopener", "aria-label": `Open ${n}`, title: "Open what you accepted" }, sign("open"))) }
    kids = [top("Resources"), money && purse(money), can.length && [h("h3", {}, "It can use"), h("ul", {}, can.map(row))], made.length && [h("h3", {}, "It made"), h("ul", {}, made.map(row))], further("resources"),
      h("button.add", { type: "button", onclick: () => openGive({ resource: "" }) }, sign("add"), "Give it something else")]
  }
  else if (kind === "promise" && !canopy.promises[key]) kids = [top("Promise"), h("p.dim", {}, "This one is older than what is shown here."), further("promises")]
  else if (kind === "promise") {
    const p = canopy.promises[key], [head, ...rest] = p.will_be_true.split("\n"), w = p.worked_out, a = w.answer, d = w.handover, far = w.standing !== "handed over" && w.closed_as !== "done" && [...filesOf(key).values()], asked = record.find(r => r.id === key)?.words.replace(/^Asked[^:]*: /, ""), next = Object.entries(canopy.promises).find(([, q]) => q.worked_out.replaces === key)
    kids = [top("Promise"), h("div.who", {}, mark(p), h("h2.words", {}, head)), rest.length && h("p.words.soft", {}, rest.join("\n").trim()), h("div.life", {}, life(key, p)), facts([
      ["Asked", asked && p.will_be_true.startsWith(asked) ? null : asked], next && ["It was changed to", link(cut(brief(next[1].will_be_true), 160), ["promise", +next[0]])], ["Who to whom", `${p.from} to ${p.to === ME ? "you" : p.to}`],
      a && [asks(p) ? "It asks" : "Answer", a.words], a?.answer === "part" && a.will_be_true !== p.will_be_true && ["Offers", a.will_be_true], a?.needs?.length && !asks(p) && ["Needs", uses(a.needs)],
      d && ["Handed over", d.words], far ? far.length > 0 && ["Files so far", h("div.does.all", {}, far.map(f => fileLink(f, "file", {}, h("span", {}, f))))] : d && ["Made", h("div.does.all", {}, works(key, d))], d && ["Checked", [d.checked, unseen(d)].filter(Boolean)]]),
      buttons(key, p), h("p.dim", { style: "margin:1.6rem 0 .6rem" }, "What happened"), chronicle(record.filter(r => r.promise === key), e.querySelector(`ol[data-of="p${key}"]`), "p" + key), asked == null && further("record")]
  } else {
    const r = canopy.resources[key], l = r?.worked_out, by = l?.made_by && canopy.promises[l.made_by]
    kids = !r ? [top("Resource"), h("p", {}, `${key} is not there any more.`)] : [top("Resource"), h("div.who", {}, sign(key, r), h("h2.words", {}, key)), r === canopy.resources[INTELLIGENCE] && purse(r), facts([
      ["What it is", more(r.what_it_is)], ["Belongs to", r.owner], ["When it is used, it", USE[r.use_counts]],
      r.how_much != null && key !== INTELLIGENCE && ["How much", `${amount(key, r.how_much)} given, ${amount(key, l.used)} used, ${amount(key, l.held)} held, ${amount(key, Math.max(0, l.free))} free`],
      l.made_by && ["Made for", link(by ? cut(brief(by.will_be_true), 160) : "an older promise", ["promise", +l.made_by])], l.changed && ["Since you accepted it", l.file ? "It was changed. What you accepted is kept." : "It was taken away. What you accepted is kept."]]),
      h("div.row", {}, l.file && fileLink(key, "main", {}, sign("open"), l.changed ? "Open as it is now" : "Open"), l.changed && h("a", { href: keptURL(l.kept, key), target: "_blank", rel: "noopener" }, sign("open"), "Open what you accepted"), r.how_much != null && key !== INTELLIGENCE && h("button", { type: "button", onclick: () => openGive({ resource: r.what_it_is, use_counts: r.use_counts }) }, "Give more"))]
  }
  e.replaceChildren(...kids.flat(Infinity).filter(Boolean)); fit(e); e.scrollTop = fresh ? 0 : at; if (!fresh && down) e.querySelector(".all")?.scrollTo(0, down)
  if (focus && !fresh) ([...e.querySelectorAll("button, a")].find(b => held.dataset.of ? b.dataset.of === held.dataset.of : b.textContent === focus) || e).focus({ preventScroll: true })
}

/* ---------- what the person does ---------- */
const field = $("#ask textarea")
let draft = "" // a half-typed ask, while the field is used for something else
let seen = null // the promise whose question the field was turned to
function setMode(m, quiet) { // quiet: without taking the focus
  if (m && !mode) draft = field.value
  const back = mode && !m ? draft : "", same = m && mode && m.of === mode.of && m.verb === mode.verb // what is half typed stays
  mode = m; if (!same) field.value = m ? m.text || "" : back; aim()
  if (m && !quiet) { uncover(); field.focus(); field.setSelectionRange(field.value.length, field.value.length) }
}
function aim() { // says where the words go, before they are sent
  const p = canopy && current()[1], open = !!p && isOpen(p), line = $("#mode"), [says, away] = line.children
  line.hidden = !mode && !open; line.className = mode ? "aimed" : ""
  says.textContent = mode ? mode.label : "New ask. It starts when the present promise is closed."
  away.hidden = !mode; away.textContent = mode?.verb === "Reply" ? "New ask instead" : "Cancel"
  field.placeholder = mode?.hint || (p || !canopy ? "Ask for the next thing" : `Ask ${cut(name, 30)} for anything`); field.ariaLabel = mode?.label || "New ask"
  const send = $("#ask .main"); send.firstChild.textContent = mode?.verb || (open ? "Ask next" : ""); send.ariaLabel = mode?.verb || "Ask"
}
const newAsk = () => { setMode(null); if (canopy) draw() }
$("#mode button").onclick = () => { newAsk(); field.focus() }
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
  await press
  if (has === $("#find").value.trim()) list(got.canopies, got.more, has)
}
$("#find").oninput = () => { most = 50; lookAtAll().catch(() => {}) }
function list(rows, more, has) {
  const box = $("#list div"), now = JSON.stringify([rows, more, has, name]), held = box.contains(document.activeElement) ? document.activeElement.textContent : null
  if (list.now === now) return
  list.now = now; $("#find").hidden = !has && !more && rows.length < 9
  box.replaceChildren(...[["waits", "Wait for you"], ["works", "At work"], ["sleeps", "Ready"]].flatMap(([state, title]) => {
    const some = rows.filter(r => r.state === state)
    return some.length ? [h("h2." + state, {}, title), h("ul", {}, some.map(r => h("li", {}, h("button." + state, { type: "button", title: r.name, "aria-current": r.name === name && "true", onclick: () => r.name !== name && choose(r.name) }, h("span", {}, r.name)))))] : []
  }), more ? h("button", { type: "button", onclick: () => { most += 50; lookAtAll().catch(() => {}) } }, "Show more") : "", rows.length || !has ? "" : h("p.dim", {}, "No canopy has this in its name."))
  if (held) [...box.querySelectorAll("button")].find(b => b.textContent === held)?.focus()
}
addEventListener("keydown", e => {
  if ((e.ctrlKey || e.metaKey) && !e.altKey && canopy && !give.open && "+=-0".includes(e.key)) { e.preventDefault(); e.key === "0" ? whole() : nearer(e.key === "-" ? 1 / 1.4 : 1.4) }
  if (e.key === "Escape" && !give.open) mode ? newAsk() : side && show(null)
  if (e.key === "/" && !e.target.closest("input, textarea, select") && name) { e.preventDefault(); uncover(); field.focus() }
})
const tip = $("#tip")
function tell(e) {
  const t = e.target.closest?.("[data-tip]"); tip.hidden = !t; if (!t) return
  tip.className = t.card ? "card" : ""; if (t.card) { tip.replaceChildren(...t.card()); clock(); fit(tip) } else tip.textContent = t.dataset.tip
  const b = e.clientX ? { x: e.clientX, y: e.clientY } : (r => ({ x: r.x + r.width / 2, y: r.y + r.height / 2 }))(t.getBoundingClientRect())
  tip.style.left = Math.min(b.x + 14, innerWidth - tip.offsetWidth - 12) + "px"; tip.style.top = Math.min(b.y + 16, innerHeight - tip.offsetHeight - 12) + "px"
}
const board = $("#stage"), zooms = $("#zoom").children
zooms[0].onclick = () => nearer(1 / 1.4); zooms[1].onclick = () => nearer(1.4); zooms[2].onclick = whole
addEventListener("wheel", e => { // Ctrl and the wheel, or two fingers, zoom the canopy too, not the page
  const on = board.contains(e.target); if (!canopy || give.open || !on && !e.ctrlKey) return
  e.preventDefault(); stop(); tip.hidden = true
  const far = between(e.deltaY * (e.deltaMode ? 33 : 1), -120, 120), by = Math.exp(-far * (e.ctrlKey && Math.abs(far) < 50 ? .01 : .0018))
  view = on ? zoomed(by, e.clientX, e.clientY) : zoomed(by); frame()
}, { passive: false })
let grip = null, dragged = false
function letGo() { grip = null; board.classList.remove("held") }
board.onpointerdown = e => { dragged = false; if (canopy && e.button === 0) { stop(); grip = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y } } }
board.onpointermove = e => {
  if (grip && !(e.buttons & 1)) letGo() // the button came up outside the window
  if (grip && !dragged && Math.hypot(e.clientX - grip.x, e.clientY - grip.y) > 4) { dragged = true; board.setPointerCapture(e.pointerId); board.classList.add("held"); tip.hidden = true }
  if (!grip || !dragged) return tell(e)
  view.x = grip.vx - (e.clientX - grip.x) * view.k; view.y = grip.vy - (e.clientY - grip.y) * view.k; frame()
}
board.onpointerup = board.onpointercancel = letGo
board.addEventListener("click", e => { if (dragged) e.stopPropagation() }, true) // the end of a drag is no click
board.addEventListener("focusin", e => { // what the keyboard reaches must be seen
  if (!e.target.matches(":focus-visible")) return
  const r = e.target.getBoundingClientRect(), x = r.x + r.width / 2, y = r.y + r.height / 2, low = $("footer").getBoundingClientRect().top
  if (Math.abs(x - mid.x) > mid.x - mid.left - 20 || y < 60 || y > low) { stop(); view.x += (x - mid.x) * view.k; view.y += (y - mid.y) * view.k; frame() }
})
board.onpointerleave = () => tip.hidden = true
$("#stage").addEventListener("focusin", e => e.target.matches(":focus-visible") && tell(e)); $("#stage").addEventListener("focusout", () => tip.hidden = true)
addEventListener("resize", () => { stage(); fit($("#side")) })

;(async () => {
  let first; for (;;) { try { first = await latest(); break } catch { $("#lost").hidden = false; await new Promise(r => setTimeout(r, 1000)) } }
  $("#lost").hidden = true
  let wanted = null; try { wanted = decodeURIComponent(location.hash.slice(1)) } catch { /* not one of our links */ }
  fold(); await choose(wanted || first || null)
  setInterval(() => lookAtAll().catch(() => {}), 2000)
  setInterval(clock, 1000)
  for (;;) { await new Promise(r => setTimeout(r, canopy && current()[1]?.worked_out.awake ? 400 : 1000)); await look().catch(console.error) }
})()
