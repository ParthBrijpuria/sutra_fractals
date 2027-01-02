"""Canopy, promise, resource: the model, its record, and the door through which every side acts.

Only the record is stored, and it is only added to. Everything else is worked out from it.
"""
import filecmp
import heapq
import json
import re
import shutil
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import agent
from look import SCREENS, browser, inside

INTELLIGENCE = "Intelligence"
USE_COUNTS = ("used up", "comes back", "copied")
AT_THE_START = [
    "File tool: read and write files in the canopy's own folder",
    "Web tool: search the web and read public web pages",
    "Record: everything that happened in this canopy, in order, in the file record.txt",
]
OLD_NAMES = {"Files": "File tool", "Web": "Web tool"}  # so the first canopies have them in their record
IN_MEMORY = 1000  # canopies whose state is kept; any other is worked out from its record when it is needed
RECORD = "record.txt"  # the record in words, for the agent
KEPT = agent.KEPT  # the folder with the accepted versions, one folder for each promise
SMALLEST = 0.02  # less intelligence than one step of an agent usually takes; no agent is started on it
REPLY = agent.REPLY  # what the canopy needs when it has a question: an answer "more" with this need
LATEST = 5  # promises that an agent is told about; older ones it looks up
FILES = 10  # resources made by promises that it is told about, and the same for those that were given and can be copied
ENTRIES = 5  # of what happened with its own promise: two full rounds
ENTRY = 500  # letters of one of these; what is longer is cut and can be looked up
LONG = 1000  # letters of what a resource is
AGENTS = 8  # at the same time, over all canopies: each is a program of its own on this computer; the others wait
TRIES = 3  # so many failures in a row, then the canopy waits until somebody says "go on"
REMINDERS = 2  # for one handover: so often the agent is told what it hasn't seen, then it counts as it is and says so
PAGES = (".html", ".htm")
NO_PART_OF_A_PAGE = (*PAGES, ".md", ".txt")  # any other file of a handover can change how its pages look


class Refused(Exception):
    """The door says no; the text is for whoever knocked."""


def handle(what_it_is):
    """A resource is called by the words before its first colon: "Web tool: search the web" is "Web tool"."""
    return what_it_is.split(": ")[0].strip()


def cut(text, most=LONG):
    return text if len(text) <= most else text[:most].rstrip() + f" … (cut: the rest is in {RECORD})"


def words(text, most=20000):
    if not isinstance(text, str) or not text.strip():
        raise Refused("Some words are needed here.")
    if len(text) > most:
        raise Refused(f"That is too long: {len(text)} characters, {most} at most.")
    text.encode()  # half a character can't be stored or sent: a ValueError
    return text.strip()


def amount(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value <= 1e12:
        raise Refused("The amount has to be a number above 0, and not above 1e12.")
    return value


# ---------- what is worked out from the record ----------

def work_out(name, rows, canopy=None):
    """The canopy as its record leaves it. The parts of the model are plain keys; the rest is under worked_out.
    With a canopy worked out before, only what happened since then is needed: the same canopy is brought up to date."""
    canopy = canopy or {"name": name, "promises": {}, "resources": {}, "worked_out": {"folder": None}}
    promises, resources = canopy["promises"], canopy["resources"]

    def spend(p, name_, much):
        if name_ in resources:
            resources[name_]["worked_out"]["used"] += much
        if p:
            now = p["worked_out"]
            now["used"][name_] = now["used"].get(name_, 0) + much
            now["used_since_yes"][name_] = now["used_since_yes"].get(name_, 0) + much

    def own(what_it_is, use_counts, how_much, made_by=None):
        r = resources.setdefault(handle(what_it_is), {
            "owner": name, "what_it_is": what_it_is, "use_counts": use_counts, "how_much": None,
            "worked_out": {"used": 0, "held": 0, "free": None, "made_by": made_by, "kept": None}})
        if how_much is not None:
            r["how_much"] = (r["how_much"] or 0) + how_much

    run = None  # of the agent that just fell asleep
    for id_, at, by, what, d in rows:
        p = promises.get(d.get("promise"))
        now = p and p["worked_out"]
        if what in ("started", "moved"):
            canopy["worked_out"]["folder"] = d.get("folder") or str(id_)  # the first canopies had a number
        elif what == "given":
            old = handle(d["what_it_is"])
            new = d["what_it_is"].replace(old, OLD_NAMES.get(old, old), 1)
            d["what_it_is"] = new if new in AT_THE_START else d["what_it_is"]
            own(d["what_it_is"], d["use_counts"], d["how_much"])
            if ": " in d["what_it_is"]:  # the last words about a resource count
                resources[handle(d["what_it_is"])]["what_it_is"] = d["what_it_is"]
            for q in promises.values():  # there is more now, so a canopy that lacked something answers again
                n = q["worked_out"]
                if n["standing"] in ("asked", "agreed") and n["turn"] == "to" and not waits_for_a_reply(q):
                    n.update(turn="from", answer=None)
        elif what == "asked":
            old = promises.get(d.get("replaces"))
            promises[id_] = {"from": name, "to": by, "will_be_true": d["will_be_true"], "rests_on": [], "worked_out": {
                "standing": "asked", "closed_as": None, "turn": "from", "answer": None, "handover": None,
                "used": {}, "used_since_yes": {}, "failures": 0, "waits_for_its_turn": False, "stuck": None, "awake": None, "way": [], "did": {}, "replaces": d.get("replaces"), "kept": [], "reminded": 0, "number": len(promises) + 1,
                "has_asked": bool(old and old["worked_out"]["has_asked"]),
                "place": old["worked_out"]["place"] if old else id_}}
        elif what == "woke":
            now["awake"] = {"run": id_, "since": at, "to": d["to"], "used": 0}
        elif what == "step":
            now["awake"]["used"] += d["used"]  # an estimate, put right when the agent sleeps
            spend(p, INTELLIGENCE, d["used"])
            for part in d["did"]:
                for name_ in agent.uses(part):
                    if name_ in resources:
                        now["did"][name_] = {"times": now["did"].get(name_, {"times": 0})["times"] + 1, "last": part}
        elif what == "reminded":
            now["reminded"] += 1
        elif what == "slept":
            run, now["awake"] = now["awake"], None
            if d["used"] is not None:
                spend(p, INTELLIGENCE, d["used"] - run["used"])
            now["failures"] = now["failures"] + 1 if d["failure"] else 0
        elif what == "answered":
            now["answer"] = d
            now["turn"] = "to"
            for x in d["rests_on"]:
                if x["resource"] not in resources:
                    x["resource"] = OLD_NAMES.get(x["resource"], x["resource"])
            if d["answer"] in ("yes", "part"):
                p["rests_on"], now["used_since_yes"] = d["rests_on"], {}
            if d["answer"] == "yes":
                now.update(standing="agreed", turn="from")
            now["has_asked"] = now["has_asked"] or waits_for_a_reply(p)
        elif what == "told":  # the question and the reply are part of what was asked from now on
            p["will_be_true"] += f"\n\nThe canopy asked: {now['answer']['words']}\nThe reply: {d['words']}"
            now.update(turn="from", answer=None)
        elif what == "said yes":
            p["will_be_true"] = now["answer"]["will_be_true"]
            now.update(standing="agreed", turn="from")
        elif what == "handed over":
            now.update(standing="handed over", turn="to", handover=d, reminded=0)
            for u in d["used"]:
                spend(p, u["resource"], u["how_much"])
            was = {k: r["worked_out"]["kept"] for k, r in resources.items() if r["worked_out"]["made_by"] == d["promise"] or k in map(handle, d["made"])}
            for key in was:
                del resources[key]
            for m in d["made"]:
                own(m, "copied", None, d["promise"])
            for key, kept in was.items():  # what was accepted stays, also when this promise leaves it out again
                if kept:
                    own(next(m for m in promises[kept]["worked_out"]["handover"]["made"] if handle(m) == key), "copied", None, kept)
                    resources[key]["worked_out"]["kept"] = kept
        elif what == "sent back":
            now.update(standing="agreed", turn="from", failures=0)
        elif what == "go on":
            now["failures"] = 0
        elif what == "closed":
            now.update(standing="closed", turn=None, closed_as=d["as"], waits_for_its_turn=False, stuck=None, kept=d.get("kept", []))
            for name_ in now["kept"]:
                resources[name_]["worked_out"]["kept"] = d["promise"]
        if what != "step" and d.get("promise", id_) in promises:
            promises[d.get("promise", id_)]["worked_out"]["way"].append({"id": id_, "at": at, "what": what, **in_short(what, d, run)})

    for r in resources.values():
        r["worked_out"]["held"] = 0
    for p in promises.values():
        p["worked_out"]["holds"] = holds = {}
        if p["worked_out"]["standing"] != "closed":
            for name_ in [x["resource"] for x in p["rests_on"] if x["how_much"]]:
                holds[name_] = left_of(p, name_)
                resources[name_]["worked_out"]["held"] += holds[name_]
    for r in resources.values():
        if r["how_much"] is not None:
            r["worked_out"]["free"] = r["how_much"] - r["worked_out"]["used"] - r["worked_out"]["held"]
    canopy["worked_out"]["so_far"] = so_far(promises)
    canopy["worked_out"]["on_the_shelf"] = sum(r["worked_out"]["made_by"] is not None for r in resources.values())
    waiting = sorted((p["worked_out"]["place"], i) for i, p in promises.items() if p["worked_out"]["standing"] != "closed")
    for n, (_, i) in enumerate(waiting):
        now = promises[i]["worked_out"]
        now["waits_for_its_turn"] = n > 0
        now["stuck"] = None if n or now["turn"] != "from" else why_stuck(canopy, promises[i])
    return canopy


def so_far(promises):
    """How many asks there were and what became of them. A promise that took the place of another is the same ask."""
    asks, agreed, sent_back = {}, set(), 0
    for p in promises.values():
        now = p["worked_out"]
        asks[now["place"]] = now
        for w in now["way"]:
            sent_back += w["what"] == "sent back"
            if w["what"] == "said yes" or w.get("answer") == "yes":
                agreed.add(now["place"])
    ends = [("not promised" if place not in agreed else "accepted" if now["closed_as"] == "done" else "ended") if now["standing"] == "closed"
            else {"asked": "open", "agreed": "at work", "handed over": "finished"}[now["standing"]] for place, now in asks.items()]
    return {"asked": len(asks), "promised": len(agreed), "sent back": sent_back, **{e: ends.count(e) for e in ("open", "not promised", "at work", "finished", "accepted", "ended")}}


def in_short(what, d, run):
    """What the way of a promise tells about an entry, besides when and what."""
    if what == "woke":
        return {"to": d["to"]}
    if what == "slept":  # without the true cost, what its steps used is an estimate
        return {"used": run["used"] if d["used"] is None else d["used"], "estimate": d["used"] is None, "failure": d["failure"]}
    if what == "answered":
        return {"answer": d["answer"], "question": any(n["resource"] == REPLY for n in d["needs"])}
    return {"as": d["as"]} if what == "closed" else {}


def waits_for_a_reply(p):
    a = p["worked_out"]["answer"]
    return bool(a) and any(n["resource"] == REPLY for n in a["needs"])


def left_of(p, name):
    """What the promise still has of a resource it rests on."""
    held = sum(x["how_much"] or 0 for x in p["rests_on"] if x["resource"] == name)
    return max(0, held - p["worked_out"]["used_since_yes"].get(name, 0))


def intelligence_for(canopy, p):
    r = canopy["resources"].get(INTELLIGENCE)
    return left_of(p, INTELLIGENCE), (r["worked_out"]["free"] if r else 0)


def why_stuck(canopy, p):
    own, free = intelligence_for(canopy, p)
    if p["worked_out"]["awake"]:
        return None
    if own + free < SMALLEST:
        return "The intelligence is used up: too little is left for one more step."
    if p["worked_out"]["failures"] >= TRIES:
        return f"The agent failed {TRIES} times in a row."
    return None


def what_is_due(canopy):
    """(promise, "answer" or "work", limit), or None when it is nobody's or the other side's turn."""
    for i, p in canopy["promises"].items():
        now = p["worked_out"]
        if now["standing"] == "closed" or now["waits_for_its_turn"]:
            continue
        if now["turn"] != "from" or now["stuck"]:
            return None
        own, free = intelligence_for(canopy, p)
        if now["standing"] == "agreed" and now["answer"] and own >= SMALLEST:
            return i, "work", own
        return i, "answer", own + free  # not answered yet, or what it rests on is used up or has changed
    return None


# ---------- the record in words, for the screen and for the agent ----------

def much(x):
    return x["resource"] + (f" ({x['how_much']:g})" if x.get("how_much") else "")


def tell(what, d):
    if what == "started":
        return "The canopy was started."
    if what == "moved":
        return f"Its files are in the folder {d['folder']} now."
    if what == "given":
        return "Resource given: " + d["what_it_is"] + (f" ({d['how_much']:g})" if d["how_much"] else "")
    if what == "asked":
        return "Asked" + (f", in place of promise {d['replaces']}" if d.get("replaces") else "") + ": " + d["will_be_true"]
    if what == "woke":
        return f"An agent woke to {d['to']}, with {d['limit']:.2f} of intelligence at most."
    if what == "step":
        return "; ".join(map(agent.in_words, d["did"])) or "Thinks"
    if what == "reminded":
        return "The program asked for another look: " + " ".join(d["missing"])
    if what == "slept":
        used = f"It used {d['used']:.3f} of intelligence." if d["used"] is not None else "What it used is an estimate."
        return "The agent sleeps. " + used + (f" {d['note']}" if d["note"] else "")
    if what == "answered" and any(n["resource"] == REPLY for n in d["needs"]):
        return "A question: " + d["words"]
    if what == "told":
        return "The reply: " + d["words"]
    if what == "answered":
        head = {"yes": "Yes.", "part": "Yes to this: " + (d["will_be_true"] or ""), "no": "No.",
                "more": "Yes, if I get more: " + ", ".join(much(n) for n in d["needs"])}[d["answer"]]
        rests = " It rests on " + ", ".join(much(r) for r in d["rests_on"]) + "." if d["rests_on"] else ""
        return (d["words"] if d["words"].lower().startswith(head.lower()) else f"{head} {d['words']}") + rests
    if what == "said yes":
        return "Yes to what the canopy offered."
    if what == "handed over":
        used = " Used: " + ", ".join(much(u) for u in d["used"]) + "." if d["used"] else ""
        return f"Handed over: {'; '.join(d['made'])}. {d['words']} Checked: {d['checked']}{used}{''.join(f' {x}' for x in d.get('unseen', []))}"
    if what == "sent back":
        return "Sent back: " + d["words"]
    if what == "go on":
        return "Go on."
    if what == "closed":
        return f"Closed: {d['as']}."


def earlier(canopy, promise):
    """What was asked before, the latest of it and in short: the memory of a canopy, for its agent."""
    asks = {}
    for i, p in canopy["promises"].items():
        asks[p["worked_out"]["place"]] = i  # a promise that took the place of another is the same ask
    place = canopy["promises"][promise]["worked_out"]["place"]
    before = [(n, i) for n, (at, i) in enumerate(sorted(asks.items()), 1) if at < place]
    if not before:
        return []
    lines = [f"Before this one, the canopy was asked {len(before)} times." + (f" The latest {LATEST}:" if len(before) > LATEST else "")]
    for n, i in before[-LATEST:]:
        p = canopy["promises"][i]
        now = p["worked_out"]
        end = now["handover"] or now["answer"]
        lines.append(f'- Ask {n} (promise {i}), from {p["to"]}: "{cut(p["will_be_true"], 300)}" It ended: {now["closed_as"]}.'
                     + (f" Made: {', '.join(map(handle, now['handover']['made'][:10]))}." if now["handover"] else "") + (f' It said: "{cut(end["words"], 200)}"' if end else ""))
    return lines + [f"What is cut or older is in {RECORD}: search it for a word of the ask, or for \"promise {before[-1][1]}:\"."]


# ---------- the store and the door ----------

class Canopies:
    """All canopies in one folder. Every method that takes `by` is the door: a person and a canopy knock the same way."""

    def __init__(self, folder, run=agent.run):
        self.folder = Path(folder).resolve()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.run = run
        self.lock = threading.RLock()
        self.room = threading.Semaphore(AGENTS)
        self.agents = {}  # canopy that is awake: how to stop its agent, once that is known
        self.now = {}  # canopy that is awake: what its agent does at this moment. Only what is over stands in the record
        self.db = sqlite3.connect(self.folder / "record.db", check_same_thread=False, isolation_level=None)
        # one program at a time: a second one on the same folder gets "database is locked"
        self.db.executescript("""
            pragma locking_mode = exclusive; begin exclusive; commit;
            create table if not exists record(id integer primary key autoincrement, canopy text not null, at real not null,
                                              by text not null, what text not null, details text not null);
            create index if not exists of_canopy on record(canopy, id);
            create index if not exists open_promises on record(canopy, what) where what in ('asked', 'closed');
            create trigger if not exists never_changed before update on record begin select raise(abort, 'only added to'); end;
            create trigger if not exists never_erased before delete on record begin select raise(abort, 'only added to'); end;
        """)
        # for the list: each canopy's last entry and whose turn it is; only the changed ones are looked at again
        self.listed = {c: (last, ()) for c, last in self.db.execute("select canopy, max(id) from record group by canopy")}
        self.changed = set(self.with_an_open_promise())
        self.known = {}  # canopy: its last entry and its state up to there, the one used last at the end
        self.told_up_to = {}  # canopy: the last entry in its record.txt, and how that file looked then

    def add(self, canopy, by, what, **details):
        self.changed.add(canopy)
        return self.db.execute("insert into record(canopy, at, by, what, details) values(?,?,?,?,?)",
                               (canopy, time.time(), by, what, json.dumps(details))).lastrowid

    @contextmanager
    def together(self):
        """All entries inside are written, or none."""
        with self.lock:
            self.db.execute("begin")
            try:
                yield
                self.db.execute("commit")
            except BaseException:
                self.db.execute("rollback")
                self.known.clear()  # it may hold what was just taken back
                raise

    def rows(self, canopy, since=0, most=-1):
        """What happened in a canopy after an entry, in order; the latest `most` of it."""
        with self.lock:
            found = self.db.execute("select id, at, by, what, details from record where canopy=? and id>? order by id desc limit ?", (canopy, since, most)).fetchall()
        found = [(i, at, by, what, json.loads(d)) for i, at, by, what, d in reversed(found)]
        for *_, what, d in found:
            if what == "step" and "doing" in d:  # an old entry: what the agent did stands there in words
                d["did"] = [x for x in map(agent.in_parts, d.pop("doing")) if x]
        return found

    def look(self, canopy):
        """The canopy as it is now. It is kept and goes on changing: use it only while you hold the lock."""
        with self.lock:
            last, known = self.known.pop(canopy, (0, None))
            new = self.rows(canopy, last)
            if new:
                last, known = new[-1][0], work_out(canopy, new, known)
            if not known:
                raise Refused(f"There is no canopy called {canopy}.")
            self.known[canopy] = last, known
            if len(self.known) > IN_MEMORY:
                del self.known[next(iter(self.known))]
            return known

    def list(self, by, has="", most=50):
        """Name and state of the canopies whose name has these letters: those that wait for `by` first, then those that work; the latest first."""
        with self.lock:
            for name in self.changed:
                try:
                    promises = self.look(name)["promises"].values()
                except Refused:  # its start was taken back
                    continue
                self.listed[name] = self.known[name][0], {p["to"] for p in promises if p["worked_out"]["turn"] == "to" or p["worked_out"]["stuck"]}
            self.changed.clear()
            has = has.lower()
            found = heapq.nsmallest(most + 1, ((0 if by in turns else 1 if name in self.agents else 2, -last, name)
                                               for name, (last, turns) in self.listed.items() if has in name.lower()))
        return {"canopies": [{"name": name, "state": ("waits", "works", "sleeps")[state]} for state, _, name in found[:most]], "more": len(found) > most}

    def folder_for(self, name):
        """A folder of its own, called like the canopy as far as every computer allows it."""
        plain = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name).split()).strip(". ") or "canopy"
        if re.match(r"(con|prn|aux|nul|com\d|lpt\d|record\.db.*)(\.|$)", plain, re.I):  # Windows and the store need these themselves
            plain = "_" + plain
        folder, n = plain, 2
        while (self.folder / folder).exists():
            folder, n = f"{plain} {n}", n + 1
        return folder

    def files_of(self, canopy):
        return self.folder / canopy["worked_out"]["folder"]

    def file(self, canopy, name):
        """The path of a file of this canopy, or None. Nothing outside its folder counts."""
        return inside(self.files_of(canopy), name)

    def changed_since(self, canopy, name):
        """Whether the file of a resource is another one now than the version that was accepted last."""
        promise = canopy["resources"][name]["worked_out"]["kept"]
        kept, path = promise and self.file(canopy, f"{KEPT}/{promise}/{name}"), self.file(canopy, name)
        return bool(kept) and not (path and filecmp.cmp(path, kept))

    def start(self, by, name, how_much):
        by, name = words(by, 60), words(name, 60)
        amount(how_much)
        with self.together():
            if self.db.execute("select 1 from record where canopy=? limit 1", (name,)).fetchone():
                raise Refused(f"There is a canopy called {name} already.")
            folder = self.folder_for(name)
            self.add(name, by, "started", folder=folder)
            self.add(name, by, "given", what_it_is=f"{INTELLIGENCE}: AI use, in US dollars", use_counts="used up", how_much=how_much)
            for tool in AT_THE_START:
                self.add(name, by, "given", what_it_is=tool, use_counts="copied", how_much=None)
            (self.folder / folder).mkdir()

    def give(self, by, canopy, what_it_is, use_counts, how_much=None):
        by, what_it_is = words(by, 60), words(what_it_is)
        if use_counts not in USE_COUNTS:
            raise Refused("How use counts is one of: " + ", ".join(USE_COUNTS))
        how_much = None if use_counts == "copied" else amount(how_much)
        with self.lock:
            has = self.look(canopy)["resources"].get(handle(what_it_is))
            if has and has["use_counts"] != use_counts:
                raise Refused(f"{handle(what_it_is)} is there already, and its use counts as: {has['use_counts']}.")
            self.add(canopy, by, "given", what_it_is=what_it_is, use_counts=use_counts, how_much=how_much)
        self.wake(canopy)

    def ask(self, by, of, will_be_true, replaces=None):
        by, will_be_true = words(by, 60), words(will_be_true)
        with self.lock:
            if by == of:
                raise Refused("A promise needs two sides.")
            canopy = self.look(of)
            if replaces is not None:
                self.of_asker(canopy, by, replaces, "asked", "agreed", "handed over")
            with self.together():
                promise = self.add(of, by, "asked", will_be_true=will_be_true, replaces=replaces)
                if replaces is not None:
                    self.add(of, by, "closed", promise=replaces, **{"as": "replaced by another promise"})
            if replaces is not None:
                self.stop_agent(canopy, replaces)
        self.wake(of)
        return promise

    def of_asker(self, canopy, by, promise, *standings):
        p = canopy["promises"].get(promise)
        if not p or p["to"] != by:
            raise Refused("Only the one who asked for this promise can do that.")
        if p["worked_out"]["standing"] not in standings:
            raise Refused(f"That doesn't fit any more: the promise is {p['worked_out']['standing']}.")
        return p

    def reply(self, by, canopy, promise, says, reason=None):
        """What the asker says about a promise: yes, tell (the reply to its question), accept, send back, end, go on."""
        with self.lock:
            c = self.look(canopy)
            if says == "yes":
                p = self.of_asker(c, by, promise, "asked")
                if not p["worked_out"]["answer"] or p["worked_out"]["answer"]["answer"] != "part":
                    raise Refused("The canopy has offered nothing to say yes to.")
                self.add(canopy, by, "said yes", promise=promise)
            elif says == "tell":
                p = self.of_asker(c, by, promise, "asked")
                if not waits_for_a_reply(p):
                    raise Refused("The canopy has no open question.")
                self.add(canopy, by, "told", promise=promise, words=words(reason))
            elif says == "accept":
                p = self.of_asker(c, by, promise, "handed over")
                self.add(canopy, by, "closed", promise=promise, kept=self.keep(c, promise, p), **{"as": "done"})
            elif says == "send back":
                self.of_asker(c, by, promise, "handed over")
                self.add(canopy, by, "sent back", promise=promise, words=words(reason))
            elif says == "end":
                p = self.of_asker(c, by, promise, "asked", "agreed", "handed over")
                now = p["worked_out"]
                failed = now["standing"] == "agreed" and (now["stuck"] or now["turn"] == "to")
                self.add(canopy, by, "closed", promise=promise, **{"as": "failed" if failed else "let go"})
                self.stop_agent(c, promise)
            elif says == "go on":
                self.of_asker(c, by, promise, "asked", "agreed")
                self.add(canopy, by, "go on", promise=promise)
            else:
                raise Refused(f"The door doesn't know '{says}'.")
        self.wake(canopy)

    def keep(self, canopy, promise, p):
        """Copies what is accepted to a place where no later work can change it. Gives the names of the files."""
        kept = []
        for name in map(handle, p["worked_out"]["handover"]["made"]):
            path = self.file(canopy, name)
            if path:  # it may have been taken out of the folder by hand
                copy = self.files_of(canopy) / KEPT / str(promise) / name
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, copy)
                kept.append(name)
        return kept

    # ---------- the canopy's own side ----------

    def stop_agent(self, canopy, promise):
        if canopy["promises"][promise]["worked_out"]["awake"] and self.agents.get(canopy["name"]):
            self.agents[canopy["name"]]()

    def wake(self, canopy):
        with self.lock:
            if canopy in self.agents or not what_is_due(self.look(canopy)):
                return
            self.agents[canopy] = None
        threading.Thread(target=self.live, args=(canopy,), daemon=True).start()

    def with_an_open_promise(self):
        return [c for c, in self.db.execute("select canopy from record where what in ('asked', 'closed') group by canopy "
                                            "having sum(what='asked') > sum(what='closed')")]

    def wake_after_a_stop(self):
        """After the program was stopped: only canopies with an open promise are looked at."""
        with self.lock:
            found = self.with_an_open_promise()
            for name in found:
                for promise in [i for i, p in self.look(name)["promises"].items() if p["worked_out"]["awake"]]:
                    self.add(name, name, "slept", promise=promise, used=None, failure=False, note="The program was stopped while it worked.")
        for name in found:
            self.wake(name)

    def live(self, name):
        """An agent wakes as long as it is the canopy's turn, then the canopy sleeps again."""
        try:
            while True:
                with self.room:  # a canopy that sleeps takes none of it, so one that waits for another can't block it
                    with self.lock:
                        canopy = self.look(name)
                        due = what_is_due(canopy)
                        if not due:
                            del self.agents[name]
                            return
                        promise, to, limit = due
                        prompt = agent.prompt(canopy, promise, to, limit, self.shelf(canopy, promise), earlier(canopy, promise), self.told(name, canopy, promise))
                        tools, folder = list(canopy["resources"]), self.files_of(canopy)
                        self.agents[name] = None
                        woke = self.add(name, name, "woke", promise=promise, to=to, limit=limit)
                    try:
                        self.write_record(name, folder / RECORD)
                        done = self.run(prompt=prompt, to=to, tools=tools, folder=folder, limit=limit,
                                        step=lambda did, used: self.step(name, promise, did, used),
                                        started=lambda stop: self.started(name, promise, stop),
                                        check=lambda reply, used: self.remind(name, promise, to, limit - used, reply),
                                        now=lambda calls: self.now.update({name: [{"run": woke, **x} for x in calls]}))
                    except Exception as e:  # whatever breaks in a run has to show in the record
                        done = {"reply": None, "used": None, "error": f"{type(e).__name__}: {e}"}
                    with self.lock:
                        self.now.pop(name, None)
                        try:
                            self.take(name, promise, to, limit, done)
                        except Exception as e:  # without this entry the canopy would look awake for ever
                            self.add(name, name, "slept", promise=promise, used=done["used"], failure=True, note=f"What it said broke: {type(e).__name__}: {e}")
        except BaseException:
            self.agents.pop(name, None)
            raise

    def write_record(self, name, file):
        """The record in words, for the agent. Only what is new is added, unless somebody else has changed the file."""
        last, looked = self.told_up_to.get(name, (0, None))
        looks = lambda: (file.stat().st_size, file.stat().st_mtime_ns)
        if not looked or not file.exists() or looks() != looked:
            last = 0
        new = self.rows(name, last)
        with file.open("a" if last else "w", encoding="utf-8") as f:
            for id_, at, by, what, d in new:  # one line for each entry, so that a search finds all of it
                of = id_ if what == "asked" else d.get("promise")
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(at))} {by}{f', promise {of}' if of else ''}: {' / '.join(tell(what, d).splitlines())}\n")
        self.told_up_to[name] = new[-1][0], looks()

    def told(self, name, canopy, promise):
        """What happened with a promise and those it replaced, the latest of it, for the agent."""
        chain, p = [promise], canopy["promises"][promise]
        while canopy["promises"][chain[-1]]["worked_out"]["replaces"]:
            chain.append(canopy["promises"][chain[-1]]["worked_out"]["replaces"])
        found = [(by, what, d) for i, _, by, what, d in self.rows(name, chain[-1] - 1)
                 if d.get("promise") in chain and what not in ("woke", "step", "reminded", "closed") and (what != "slept" or d["note"])
                 or i == promise and not p["will_be_true"].startswith(d["will_be_true"])]  # it stands above already
        last = next((n for n in reversed(range(len(found))) if found[n][1] == "sent back"), None)
        lines = [f"{by}: {tell(what, d) if n == last else cut(tell(what, d), ENTRY)}" for n, (by, what, d) in enumerate(found)]
        if len(lines) > ENTRIES:
            shown = sorted({*range(len(lines) - ENTRIES, len(lines)), *([last] if last is not None else [])})
            return [f"({len(lines) - len(shown)} earlier entries are left out here: search {RECORD} for " + " or ".join(f'"promise {i}:"' for i in chain[:3]) + ")"] + [lines[n] for n in shown]
        return lines

    def shelf(self, canopy, promise):
        """The resources in words, for the agent: all that are counted, the latest of those that are only copied."""
        holds, lines, resources = canopy["promises"][promise]["worked_out"]["holds"], [], canopy["resources"]
        made = [n for n, r in resources.items() if r["worked_out"]["made_by"]]
        given = [n for n, r in resources.items() if r["how_much"] is None and not r["worked_out"]["made_by"] and n not in map(handle, AT_THE_START)]
        left_out = {*made[:-FILES], *given[:-FILES]}
        for name, r in resources.items():
            if name in left_out:
                continue
            counts, now = r["use_counts"], r["worked_out"]
            if r["how_much"] is not None:
                counts += f"; {round(now['free'], 3):g} free" + (f", and {round(holds[name], 3):g} more held for this promise" if holds.get(name) else "")
            line = f"- {cut(r['what_it_is'])} [{counts}]"
            if self.changed_since(canopy, name):
                line += f" It was changed after it was accepted. The accepted version is {KEPT}/{now['kept']}/{name}"
            lines.append(line)
        if left_out:
            lines.append(f"- {len(left_out)} older ones: " + " and ".join(x for x in (made[:-FILES] and "look which files are in the folder", given[:-FILES] and f'search {RECORD} for "Resource given"') if x))
        return lines

    def step(self, name, promise, did, used):
        with self.lock:
            self.add(name, name, "step", promise=promise, did=did, used=used)

    def started(self, name, promise, stop):
        with self.lock:
            self.agents[name] = stop
            if self.look(name)["promises"][promise]["worked_out"]["standing"] == "closed":  # ended before the agent was up
                stop()

    def remind(self, name, promise, to, left, reply):
        """What the agent is told when it hands over what it hasn't seen. None: what it says counts as it is, or take() tells why not."""
        with self.lock:
            canopy = self.look(name)
            p = canopy["promises"][promise]
            try:
                if to != "work" or reply["answer"] != "hand over" or p["worked_out"]["standing"] == "closed" or p["worked_out"]["reminded"] == REMINDERS or left < SMALLEST:
                    return None
                missing = self.hand_over(canopy, p, reply)[1]["unseen"]
                if not missing or not browser():
                    return None
            except (Refused, KeyError, TypeError, ValueError, AttributeError, RuntimeError):
                return None
            self.add(name, name, "reminded", promise=promise, missing=missing)
        return ("The program has checked your handover; it doesn't count yet. " + " ".join(missing) + " Look at that now, everything that is missing in one step. "
                "If it is good, hand over again with the same content. If you have to mend something, look again after the last change.")

    def unseen(self, canopy, made):
        """In words, what the agent hasn't seen as it is now. What was accepted and hasn't changed since needs no new look."""
        changed, seen, accepted = {}, {}, {}
        for i, _, _, what, d in self.rows(canopy["name"]):
            for n, x in enumerate(d["did"] if what == "step" else []):
                if x["kind"] in ("writes", "changes") and not x.get("failed"):
                    changed[x["what"].casefold()] = i, n
                elif x["kind"] == "looks" and not x.get("failed"):
                    seen.update({(x["what"].casefold(), screen): (i, n) for screen in x["screens"]})
            accepted.update({name.casefold(): (i, 0) for name in d.get("kept", [])})
        when = lambda name: changed.get(name.casefold(), (0, 0))
        in_words = lambda name: self.file(canopy, name).read_text("utf-8", "replace")
        said = []
        for name in made:
            page = name.lower().endswith(PAGES)
            if not page and not name.lower().endswith(".svg"):
                continue
            last = max([name, *(m for m in made if page and not m.lower().endswith(NO_PART_OF_A_PAGE))], key=when)
            if accepted.get(name.casefold(), (0, 0)) > when(last):
                continue
            missing = [s for s in SCREENS if seen.get((name.casefold(), s), (0, 0)) <= when(last)]
            after = "after its last change." if last == name else f"after the last change to {last}."
            if page and missing:
                said.append(f"{name} was not seen on a {' or a '.join(missing)} {after}")
            elif not page and len(missing) == len(SCREENS) and not any(Path(name).name in in_words(m) for m in made if m.lower().endswith((*PAGES, ".css", ".js"))):
                said.append(f"{name} was not seen {after}")  # a drawing that a page shows is seen there
        return said

    def take(self, name, promise, to, limit, done):
        """Writes down what the agent said, if it fits the rules; if not, why it didn't count."""
        canopy = self.look(name)
        p, reply = canopy["promises"][promise], done["reply"]
        note, failure, entry = done["error"] or "", bool(done["error"]) and not done.get("limit") and not reply, None
        if p["worked_out"]["standing"] == "closed":
            note, failure = "The promise was closed meanwhile.", False
        elif reply:
            try:
                entry = self.hand_over(canopy, p, reply) if reply["answer"] == "hand over" and to == "work" else self.answer(canopy, p, reply, to, limit, done["used"])
            except (Refused, KeyError, TypeError, ValueError, AttributeError) as e:
                note, failure = f"What it said didn't count: {e}", True
        with self.together():
            self.add(name, name, "slept", promise=promise, used=done["used"], failure=failure, note=note)
            if entry:
                self.add(name, name, entry[0], promise=promise, **entry[1])
                if entry[1].get("answer") == "no" and p["worked_out"]["standing"] == "asked":
                    self.add(name, name, "closed", promise=promise, **{"as": "answered with no"})

    def answer(self, canopy, p, reply, to, limit, used):
        kind = reply["answer"]
        if kind not in ("yes", "part", "more", "no") or (kind == "yes" and to == "work"):
            raise Refused(f"'{kind}' is no answer at this moment.")
        rests_on = []
        if kind in ("yes", "part"):
            own = {x["resource"]: left_of(p, x["resource"]) for x in p["rests_on"]}  # what it holds already is there for the new yes
            for x in reply["rests_on"]:
                r = canopy["resources"].get(handle(x["resource"]))
                if not r:
                    raise Refused(f"The canopy has no resource called {x['resource']}.")
                name, asks = handle(r["what_it_is"]), None
                if name in [y["resource"] for y in rests_on]:
                    raise Refused(f"{name} is named twice.")
                if r["how_much"] is not None:
                    asks, free = amount(x.get("how_much")), r["worked_out"]["free"] + own.get(name, 0)
                    if name == INTELLIGENCE and to == "answer":  # answering has used some of what the agent saw as free
                        free -= used - p["worked_out"]["awake"]["used"] if used is not None else 0
                        asks = min(asks, free) if asks <= limit else asks
                    if asks > free + 1e-9:
                        raise Refused(f"It can't rest on {asks:g} of {name}: only {free:.3f} is free.")
                rests_on.append({"resource": name, "how_much": asks})
            if not any(x["resource"] == INTELLIGENCE and x["how_much"] >= SMALLEST for x in rests_on):
                raise Refused(f"The promise has to rest on at least {SMALLEST} of {INTELLIGENCE}, or nobody can work on it.")
        needs = [{"resource": words(x["resource"], 500), "how_much": amount(x["how_much"]) if x.get("how_much") else None} for x in reply["needs"]] if kind == "more" else []
        if kind == "more" and not needs:
            raise Refused("It has to say what it needs.")
        if REPLY in [n["resource"] for n in needs]:
            if to == "work" or p["worked_out"]["standing"] != "asked" or p["worked_out"]["has_asked"]:
                raise Refused("It can ask one question, and only before its first yes. Now it has to decide itself.")
            needs = [{"resource": REPLY, "how_much": None}]  # whatever else it needs comes after the reply
        return "answered", {"answer": kind, "words": words(reply["words"]), "rests_on": rests_on, "needs": needs,
                            "will_be_true": words(reply["will_be_true"]) if kind == "part" else None}

    def hand_over(self, canopy, p, reply):
        made, names, used = [], [], []
        for m in reply["made"]:
            path = self.file(canopy, m["file"])
            if not path:
                raise Refused(f"There is no file {m['file']} in the folder.")
            name = path.relative_to(self.files_of(canopy).resolve()).as_posix()
            has = canopy["resources"].get(name)
            if name.lower().startswith(KEPT + "/"):
                raise Refused(f"{name} is a version that was accepted before; the finished work has to be outside of {KEPT}.")
            if name.lower() == RECORD or has and not has["worked_out"]["made_by"]:
                raise Refused(f"{name} is the name of another resource; the file needs another one.")
            names.append(name)
            made.append(f"{name}: {words(m['what_it_is'], 500)}")
        if not made:
            raise Refused("Nothing was handed over: the finished work has to be in a file.")
        for x in reply["used"]:
            name = handle(x["resource"])
            r = canopy["resources"].get(name)
            if name == INTELLIGENCE or not r or r["use_counts"] != "used up" or not x.get("how_much"):
                continue  # the program counts intelligence itself, and only what is used up is counted
            if amount(x["how_much"]) > left_of(p, name) + 1e-9:
                raise Refused(f"It used {x['how_much']:g} of {name}, but the promise rests on {left_of(p, name):g}.")
            used.append({"resource": name, "how_much": x["how_much"]})
        first = self.file(canopy, str(reply.get("open_first") or "."))
        first = first and first.relative_to(self.files_of(canopy).resolve()).as_posix()
        return "handed over", {"words": words(reply["words"]), "made": made, "open_first": first if first in names else None, "checked": words(reply["checked"]), "used": used, "unseen": self.unseen(canopy, names)}
