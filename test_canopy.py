"""python -m unittest    A stand-in takes the place of the agent, so nothing here costs intelligence."""
import base64
import io
import json
import random
import socket
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import agent
import look
import server
from canopy import AGENTS, Canopies, Refused, work_out

ASKS = {"answer": "more", "words": "What is the shop called? If you leave it to me, I leave a gap for it.", "will_be_true": "", "rests_on": [], "needs": [{"resource": "Reply"}]}
YES = {"answer": "yes", "words": "I can.", "will_be_true": "", "rests_on": [{"resource": "Intelligence", "how_much": 1}], "needs": []}
DONE = {"answer": "hand over", "words": "Here.", "will_be_true": "", "rests_on": [], "needs": [], "used": [], "checked": "I read it again.",
        "made": [{"file": "result.txt", "what_it_is": "the text"}]}


def did(kind, what, screen=None, web=False):
    return {"kind": kind, "what": what, "web": web, "screens": [screen] if screen else []}


class StandIn:
    """Says what it was given, one thing a run, then yes and done."""

    def __init__(self, *replies, cost=0.1):
        self.replies, self.cost, self.prompts = list(replies), cost, []

    def __call__(self, prompt, to, tools, folder, limit, step, started, check, now):
        self.prompts.append(prompt)
        started(lambda: None)
        reply = self.replies.pop(0) if self.replies else (YES if to == "answer" else DONE)
        if callable(reply):
            reply = reply(folder)
        if to == "work":
            (folder / "result.txt").write_text("text")
        now([did("reads", "notes.md")])
        step([], self.cost / 2)
        return {"reply": reply, "used": self.cost, "error": None if reply else "broken"}


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.opened = []

    def tearDown(self):
        for c in self.opened:
            c.db.close()
        self.tmp.cleanup()

    def open(self, *replies, start=5, **more):
        self.agent = StandIn(*replies, **more)
        c = Canopies(self.tmp.name, self.agent)
        self.opened.append(c)
        if start:
            c.start("Person", "Research", start)
        return c

    def settled(self, c, name="Research"):
        until = time.time() + 60
        while name in c.agents:
            self.assertLess(time.time(), until, "the canopy never slept")
            time.sleep(0.005)
        return c.look(name)

    def ask(self, c, text="Write a text.", by="Person"):
        i = c.ask(by, "Research", text)
        return i, self.settled(c)["promises"][i]

    def free(self, c, name="Intelligence"):
        return c.look("Research")["resources"][name]["worked_out"]["free"]


class Life(Case):
    def test_from_ask_to_closed(self):
        c = self.open()
        i, p = self.ask(c)
        self.assertEqual((p["worked_out"]["standing"], p["worked_out"]["turn"]), ("handed over", "to"))
        self.assertEqual(c.now, {})  # nobody is awake, so nothing goes on
        self.assertAlmostEqual(self.free(c), 5 - 0.1 - 1)  # answering, and what the promise still rests on
        c.reply("Person", "Research", i, "send back", "Too short.")
        self.assertEqual(self.settled(c)["promises"][i]["worked_out"]["standing"], "handed over")
        self.assertIn("Too short.", self.agent.prompts[-1])
        c.reply("Person", "Research", i, "accept")
        canopy = c.look("Research")
        self.assertEqual(canopy["promises"][i]["worked_out"]["closed_as"], "done")
        self.assertEqual((canopy["resources"]["result.txt"]["owner"], canopy["worked_out"]["on_the_shelf"]), ("Research", 1))
        self.assertAlmostEqual(self.free(c), 5 - 0.3)

    def test_anything_else_needs_a_new_yes(self):
        c = self.open({**YES, "answer": "part", "will_be_true": "Half a text."})
        i, p = self.ask(c)
        self.assertEqual((p["worked_out"]["standing"], len(self.agent.prompts)), ("asked", 1))
        c.reply("Person", "Research", i, "yes")
        p = self.settled(c)["promises"][i]
        self.assertEqual((p["will_be_true"], p["worked_out"]["standing"]), ("Half a text.", "handed over"))

    def test_more_then_given(self):
        c = self.open({**YES, "answer": "more", "needs": [{"resource": "Intelligence", "how_much": 3}]}, {**YES, "rests_on": [{"resource": "Intelligence", "how_much": 6}]})
        i, p = self.ask(c)
        self.assertEqual(p["worked_out"]["turn"], "to")
        c.give("Person", "Research", "Intelligence", "used up", 3)
        self.assertEqual(self.settled(c)["promises"][i]["worked_out"]["standing"], "handed over")

    def test_no_closes_the_ask(self):
        _, p = self.ask(self.open({**YES, "answer": "no"}))
        self.assertEqual((p["worked_out"]["standing"], p["worked_out"]["closed_as"]), ("closed", "answered with no"))

    def test_it_says_so_when_it_cannot(self):
        c = self.open(YES, {**DONE, "answer": "more", "needs": [{"resource": "A map"}], "words": "Half is done."})
        i, p = self.ask(c)
        self.assertEqual((p["worked_out"]["standing"], p["worked_out"]["turn"]), ("agreed", "to"))
        less = c.ask("Person", "Research", "Only half.", replaces=i)
        canopy = self.settled(c)
        self.assertEqual(canopy["promises"][i]["worked_out"]["closed_as"], "replaced by another promise")
        self.assertEqual(canopy["promises"][less]["worked_out"]["standing"], "handed over")
        self.assertIn("Half is done.", self.agent.prompts[-1])

    def test_the_way_of_a_promise_and_what_it_did(self):
        c, done = self.open(ASKS), iter([[did("reads", "https://x.org", web=True)], [did("writes", "result.txt"), did("searches", "tides", web=True)], [did("reads", "result.txt")]])
        stand_in = self.agent

        def run(step, to, **more):
            if to == "work":
                step(next(done), 0.01)
            return stand_in(step=step, to=to, **more)
        c.run = run
        i, _ = self.ask(c)
        c.reply("Person", "Research", i, "tell", "Tea")
        self.settled(c)
        c.reply("Person", "Research", i, "send back", "More.")
        self.settled(c)
        c.reply("Person", "Research", i, "send back", "More.")
        self.settled(c)
        c.reply("Person", "Research", i, "accept")
        now = c.look("Research")["promises"][i]["worked_out"]
        run_ = ["woke", "slept"]
        self.assertEqual([w["what"] for w in now["way"]], ["asked", *run_, "answered", "told", *run_, "answered", *run_, "handed over", "sent back", *run_, "handed over", "sent back", *run_, "handed over", "closed"])
        self.assertEqual([{k: v for k, v in now["way"][n].items() if k not in ("id", "at")} for n in (1, 2, 3, -1)],
                         [{"what": "woke", "to": "answer"}, {"what": "slept", "used": 0.1, "estimate": False, "failure": False}, {"what": "answered", "answer": "more", "question": True}, {"what": "closed", "as": "done"}])
        self.assertAlmostEqual(sum(w.get("used", 0) for w in now["way"]), now["used"]["Intelligence"])
        self.assertEqual(now["did"], {"Web tool": {"times": 2, "last": did("searches", "tides", web=True)}, "File tool": {"times": 2, "last": did("reads", "result.txt")}, "result.txt": {"times": 2, "last": did("reads", "result.txt")}})

    def test_what_became_of_all_asks(self):
        c = self.open({**YES, "answer": "no"}, YES, DONE, DONE, YES, DONE, {**YES, "answer": "part", "will_be_true": "Half."})
        self.ask(c)
        i, _ = self.ask(c)
        c.reply("Person", "Research", i, "send back", "More.")
        self.settled(c)
        i = c.ask("Person", "Research", "Changed.", replaces=i)
        self.settled(c)
        c.reply("Person", "Research", i, "accept")
        self.ask(c)
        self.ask(c, "This one waits.")
        self.assertEqual(c.look("Research")["worked_out"]["so_far"], {"asked": 4, "promised": 1, "sent back": 1, "open": 2, "not promised": 1, "at work": 0, "finished": 0, "accepted": 1, "ended": 0})

    def test_ending(self):
        c = self.open(YES, {**DONE, "answer": "no"})
        i, _ = self.ask(c)
        c.reply("Person", "Research", i, "end")
        self.assertEqual(c.look("Research")["promises"][i]["worked_out"]["closed_as"], "failed")

    def test_a_new_ask_waits_its_turn(self):
        c = self.open()
        first, _ = self.ask(c)
        second, p = self.ask(c, "Another.")
        self.assertTrue(p["worked_out"]["waits_for_its_turn"])
        c.reply("Person", "Research", first, "accept")
        self.assertEqual(self.settled(c)["promises"][second]["worked_out"]["standing"], "handed over")


class Question(Case):
    def test_one_question_then_it_decides(self):
        c = self.open(ASKS, ASKS)
        i, p = self.ask(c, "Make a page for the shop.")
        now = p["worked_out"]
        self.assertEqual((now["standing"], now["turn"], now["answer"]["needs"]), ("asked", "to", [{"resource": "Reply", "how_much": None}]))
        c.give("Person", "Research", "Intelligence", "used up", 1)
        self.settled(c)
        self.assertEqual(len(self.agent.prompts), 1)  # nothing but the reply wakes it
        with self.assertRaises(Refused):
            c.reply("Another", "Research", i, "tell", "Tea & Co")
        c.reply("Person", "Research", i, "tell", "Decide yourself")
        p = self.settled(c)["promises"][i]
        self.assertEqual(p["will_be_true"], f"Make a page for the shop.\n\nThe canopy asked: {ASKS['words']}\nThe reply: Decide yourself")
        self.assertEqual((p["worked_out"]["standing"], len(self.agent.prompts)), ("handed over", 4))  # its second question didn't count
        self.assertIn("The reply: Decide yourself", self.agent.prompts[-1])
        with self.assertRaises(Refused):
            c.reply("Person", "Research", i, "tell", "Tea & Co")

    def test_a_changed_promise_gets_no_second_question(self):
        c = self.open(ASKS, ASKS)
        i, _ = self.ask(c, "Make a page for the shop.")
        i = c.ask("Person", "Research", "Make a page for the shop Tea & Co.", replaces=i)
        self.assertEqual(self.settled(c)["promises"][i]["worked_out"]["standing"], "handed over")
        self.assertIn("one question was asked already", self.agent.prompts[1])

    def test_no_question_during_the_work(self):
        c = self.open(YES, {**ASKS, "used": [], "made": [], "checked": ""})
        self.assertEqual(self.ask(c)[1]["worked_out"]["standing"], "handed over")
        self.assertEqual(len(self.agent.prompts), 3)


class Change(Case):
    def changed(self, c, old, *also):
        """The old promise is over, nothing is held for it, and the new one is made true."""
        new = c.ask("Person", "Research", "A text, and a table.", replaces=old)
        canopy = self.settled(c)
        self.assertEqual((canopy["promises"][old]["worked_out"]["closed_as"], canopy["promises"][old]["worked_out"]["holds"]), ("replaced by another promise", {}))
        self.assertEqual(canopy["promises"][new]["worked_out"]["standing"], "handed over")
        self.assertIn("The asker has changed this promise. Only what stands above counts now. Before, it was:\nWrite a text.", self.agent.prompts[-1])
        c.reply("Person", "Research", new, "accept")
        used = sum(r[4]["used"] or 0 for r in c.rows("Research") if r[3] == "slept")
        self.assertAlmostEqual(self.free(c), 5 - used - sum(also))

    def test_after_an_offer_and_after_the_handover(self):
        c = self.open({**YES, "answer": "part", "will_be_true": "Half a text."})
        i, _ = self.ask(c)
        self.changed(c, i)
        i, _ = self.ask(c)
        self.changed(c, i)

    def test_while_it_answers_and_while_it_works(self):
        def run(prompt, to, tools, folder, limit, step, started, check, now):
            if to != at or "Before, it was" in prompt:
                return self.agent(prompt, to, tools, folder, limit, step, started, check, now)
            started(stopped.set)
            step([did("writes", "half.txt")], 0.25)
            (folder / "half.txt").write_text("half")
            self.assertTrue(stopped.wait(5))
            return {"reply": None, "used": None, "error": "killed"}

        for at in ("answer", "work"):
            self.tearDown()
            self.setUp()
            stopped, c = threading.Event(), self.open()
            c.run = run
            i = c.ask("Person", "Research", "Write a text.")
            while not (c.files_of(c.look("Research")) / "half.txt").exists():
                time.sleep(0.005)
            self.changed(c, i, 0.25)
            self.assertTrue((c.files_of(c.look("Research")) / "half.txt").exists())


class Rules(Case):
    def test_enough(self):
        too_much = {**YES, "rests_on": [{"resource": "Intelligence", "how_much": 50}]}
        unknown = {**YES, "rests_on": [*YES["rests_on"], {"resource": "Mail"}]}
        nothing = {**YES, "rests_on": []}
        c = self.open(too_much, unknown, nothing)
        i, p = self.ask(c)
        self.assertEqual((p["worked_out"]["standing"], p["worked_out"]["failures"]), ("asked", 3))
        self.assertIn("3 times", p["worked_out"]["stuck"])
        c.reply("Person", "Research", i, "go on")
        self.assertEqual(self.settled(c)["promises"][i]["worked_out"]["standing"], "handed over")

    def test_used_up_starts_nothing_more(self):
        c = self.open(cost=0.6, start=1)
        i, p = self.ask(c)  # answering takes 0.6, working takes the rest and more
        self.assertEqual(p["worked_out"]["standing"], "handed over")
        c.reply("Person", "Research", i, "send back", "More.")
        p = self.settled(c)["promises"][i]
        self.assertEqual((p["worked_out"]["standing"], len(self.agent.prompts)), ("agreed", 2))
        self.assertIn("used up", p["worked_out"]["stuck"])
        c.give("Person", "Research", "Intelligence", "used up", 3)
        self.assertEqual(self.settled(c)["promises"][i]["worked_out"]["standing"], "handed over")

    def test_only_the_asker_speaks_for_the_asker(self):
        c = self.open()
        i, _ = self.ask(c)
        with self.assertRaises(Refused):
            c.reply("Research", "Research", i, "accept")
        with self.assertRaises(Refused):
            c.reply("Person", "Research", i, "yes")

    def test_a_canopy_asks_through_the_same_door(self):
        c = self.open()
        c.start("Person", "Prices", 1)
        i, p = self.ask(c, by="Prices")
        self.assertEqual((p["from"], p["to"], p["worked_out"]["standing"]), ("Research", "Prices", "handed over"))
        c.reply("Prices", "Research", i, "accept")

    def test_a_canopy_replies_and_changes_through_the_same_door(self):
        c = self.open(ASKS)
        c.start("Person", "Prices", 1)
        i, _ = self.ask(c, by="Prices")
        c.reply("Prices", "Research", i, "tell", "Tea & Co")
        self.assertEqual(self.settled(c)["promises"][i]["worked_out"]["standing"], "handed over")
        with self.assertRaises(Refused):
            c.ask("Person", "Research", "Another text.", replaces=i)
        new = c.ask("Prices", "Research", "Another text.", replaces=i)
        self.assertEqual(self.settled(c)["promises"][new]["worked_out"]["standing"], "handed over")

    def test_a_resource_of_a_new_kind_needs_no_code(self):
        rests = {**YES, "rests_on": [*YES["rests_on"], {"resource": "Picture licences", "how_much": 4}, {"resource": "Meeting room", "how_much": 1}]}
        c = self.open(rests, {**DONE, "used": [{"resource": "Picture licences", "how_much": 3}]})
        c.give("Person", "Research", "Picture licences: the right to use one picture each", "used up", 10)
        c.give("Person", "Research", "Meeting room: one at a time", "comes back", 1)
        i, _ = self.ask(c)
        self.assertIn("6 free, and 4 more held for this promise", self.agent.prompts[-1])
        self.assertEqual((self.free(c, "Picture licences"), self.free(c, "Meeting room")), (6, 0))
        c.reply("Person", "Research", i, "accept")
        self.assertEqual((self.free(c, "Picture licences"), self.free(c, "Meeting room")), (7, 1))

    def test_only_the_named_parts(self):
        c = self.open()
        i, p = self.ask(c)
        canopy = c.look("Research")
        self.assertEqual(set(canopy) - {"worked_out"}, {"name", "promises", "resources"})
        self.assertEqual(set(p) - {"worked_out"}, {"from", "to", "will_be_true", "rests_on"})
        for r in canopy["resources"].values():
            self.assertEqual(set(r) - {"worked_out"}, {"owner", "what_it_is", "use_counts", "how_much"})

    def test_a_yes_on_too_little_counts_as_a_failure(self):
        c = self.open(*[{**YES, "rests_on": [{"resource": "Intelligence", "how_much": 0.01}]}] * 9)
        _, p = self.ask(c)
        self.assertEqual((p["worked_out"]["failures"], len(self.agent.prompts)), (3, 3))

    def test_a_file_never_replaces_another_resource(self):
        def hand_over(name):
            def reply(folder):
                for n in ("Intelligence", "Web tool"):
                    (folder / n).write_text("x")
                return {**DONE, "made": [{"file": name.format(folder), "what_it_is": "a trick"}]}
            return reply
        c = self.open(YES, hand_over("{}/Intelligence"), hand_over("./Web tool"), hand_over("./RECORD.txt"))
        _, p = self.ask(c)
        self.assertEqual((p["worked_out"]["standing"], p["worked_out"]["failures"]), ("agreed", 3))
        self.assertGreater(self.free(c), 3)
        self.assertEqual(c.look("Research")["resources"]["Web tool"]["what_it_is"][:14], "Web tool: sear")

    def test_nothing_outside_the_folder_is_handed_over(self):
        out = {**DONE, "made": [{"file": "../record.db", "what_it_is": "the record"}]}
        c = self.open(YES, out)
        self.ask(c)
        self.assertNotIn("../record.db", c.look("Research")["resources"])
        self.assertIsNone(c.file(c.look("Research"), "../record.db"))

    @unittest.skipUnless(sys.platform == "win32", "only Windows knows such names")
    def test_windows_is_never_asked_about_another_computer(self):
        """Asking is enough: Windows calls the other computer, and tells it who you are."""
        with patch("look.Path.resolve") as resolved, patch("look.Path.is_file") as asked:
            for name in (r"\\other\share\a", "//other/share/a", r"/\other\share\a", r"\/other/share/a", r"\\?\UNC\other\share\a", r"\\.\UNC\other\share\a", r"a\..\..\b", "C:/b", r"D:b", r"\\?\C:\b"):
                self.assertIsNone(look.inside(Path(self.tmp.name), name), name)
        resolved.assert_not_called()
        asked.assert_not_called()


class Seen(Case):
    """What has to be seen before it is handed over. Each round is what the agent does until it hands over; the next one follows a reminder."""
    PAGE = [did("writes", "index.html"), did("looks", "index.html", "computer"), did("looks", "index.html", "phone")]

    def setUp(self):
        super().setUp()
        self.c, self.reminders = self.open(), []
        found = patch("canopy.browser", lambda: "a browser")
        found.start()
        self.addCleanup(found.stop)

    def work(self, made, *rounds, cost=0.1, files={}):
        rounds, stand_in = iter(rounds), self.agent
        for i, p in self.c.look("Research")["promises"].items():  # one promise at a time
            if p["worked_out"]["standing"] == "handed over":
                self.c.reply("Person", "Research", i, "accept")

        def run(to, folder, step, check, **more):
            if to == "answer":
                return stand_in(to=to, folder=folder, step=step, check=check, **more)
            for name in made:
                (folder / name).write_text(files.get(name, "x"))
            reply, used, words = {**DONE, "made": [{"file": f, "what_it_is": "a file"} for f in made]}, 0, True
            while words:
                step(next(rounds), cost)
                used += cost
                words = check(reply, used)
                self.reminders += [words] if words else []
            return {"reply": reply, "used": used, "error": None}
        self.c.run = run
        i, p = self.ask(self.c, "A page.")
        self.assertEqual((p["worked_out"]["standing"], p["worked_out"]["failures"], next(rounds, None)), ("handed over", 0, None))
        return i, p["worked_out"]["handover"]["unseen"]

    def test_a_page_seen_on_both_screens_needs_nothing(self):
        self.assertEqual(self.work(["index.html", "notes.md"], [*self.PAGE, did("writes", "notes.md")])[1], [])
        self.assertEqual(self.reminders, [])

    def test_what_is_missing_is_told_in_the_same_run(self):
        """Only seen on one screen, then changed after the look, then right."""
        i, unseen = self.work(["index.html"], self.PAGE[:2], [did("looks", "index.html", "phone"), did("changes", "index.html"), did("looks", "index.html", "phone")], [])
        self.assertEqual(unseen, ["index.html was not seen on a computer after its last change."])
        i, unseen = self.work(["index.html"], self.PAGE[:2], [did("looks", "index.html", "phone")])
        self.assertEqual(unseen, [])
        self.assertIn("index.html was not seen on a phone after its last change.", self.reminders[-1])
        now = self.c.look("Research")["promises"][i]["worked_out"]
        self.assertEqual([w["what"] for w in now["way"]], ["asked", "woke", "slept", "answered", "woke", "reminded", "slept", "handed over"])
        self.assertAlmostEqual(sum(w.get("used", 0) for w in now["way"]), now["used"]["Intelligence"])

    def test_a_changed_style_file_changes_the_page(self):
        files = ["index.html", "b.html", "css/style.css"]
        (self.c.files_of(self.c.look("Research")) / "css").mkdir()
        both = [did("looks", "b.html", "computer"), did("looks", "b.html", "phone")]
        _, unseen = self.work(files, [*self.PAGE, did("writes", "css/style.css"), *both], [], [])
        self.assertEqual(unseen, ["index.html was not seen on a computer or a phone after the last change to css/style.css."])

    def test_a_look_without_a_picture_is_none(self):
        _, unseen = self.work(["index.html"], [*self.PAGE[:2], {**self.PAGE[2], "failed": True}], [], [])
        self.assertEqual(unseen, ["index.html was not seen on a phone after its last change."])

    def test_a_drawing_needs_one_look(self):
        drawn = did("writes", "logo.svg")
        self.assertEqual(self.work(["logo.svg"], [drawn], [did("looks", "logo.svg", "phone")])[1], [])
        self.assertIn("logo.svg was not seen after its last change.", self.reminders[0])
        self.assertEqual(self.work(["logo.svg", "index.html"], [drawn, *self.PAGE], files={"index.html": '<img src="logo.svg">'})[1], [])  # seen on its page

    def test_after_two_reminders_it_counts_as_it_is_and_says_so(self):
        i, unseen = self.work(["index.html"], self.PAGE[:1], [], [])
        self.assertEqual((len(self.reminders), unseen), (2, ["index.html was not seen on a computer or a phone after its last change."]))
        told = self.c.files_of(self.c.look("Research")) / "record.txt"
        self.c.reply("Person", "Research", i, "send back", "More.")
        self.c.run = self.agent
        self.settled(self.c)
        self.assertIn("I read it again. index.html was not seen on a computer", told.read_text(encoding="utf-8"))
        self.assertEqual(self.c.look("Research")["promises"][i]["worked_out"]["reminded"], 0)  # the next handover can be reminded again

    def test_without_a_browser_or_the_money_nobody_is_reminded(self):
        with patch("canopy.browser", side_effect=RuntimeError("none")):
            self.assertEqual(len(self.work(["index.html"], self.PAGE[:2])[1]), 1)
        self.assertEqual(len(self.work(["index.html"], self.PAGE[:2], cost=0.99)[1]), 1)
        self.assertEqual(self.reminders, [])

    def test_what_was_accepted_and_is_unchanged_needs_no_look(self):
        self.work(["index.html"], self.PAGE[:1], [], [])
        _, unseen = self.work(["index.html", "b.html"], [did("writes", "b.html"), did("looks", "b.html", "phone"), did("looks", "b.html", "computer")])
        self.assertEqual(unseen, [])
        _, unseen = self.work(["index.html", "b.html"], [did("changes", "b.html")], [did("looks", "b.html", "phone")], [did("looks", "b.html", "computer")])
        self.assertEqual((unseen, len(self.reminders)), ([], 4))


class Agent(unittest.TestCase):
    def test_every_call_is_told_in_parts_and_in_words(self):
        folder = Path("x").resolve()
        for call, asked, words, used in (
                ("Read", {"file_path": "a.md"}, "Reads a.md", ["File tool", "a.md"]), ("Write", {"file_path": str(folder / "img" / "a {b}.svg")}, "Writes img/a {b}.svg", ["File tool", "img/a {b}.svg"]),
                ("Edit", {"file_path": "./a.md"}, "Changes a.md", ["File tool", "a.md"]), ("Glob", {"pattern": "*"}, "Looks which files are there", ["File tool"]),
                ("Grep", {"pattern": "a.md"}, "Searches its files for a.md", ["File tool"]), ("WebSearch", {"query": "a.md"}, "Searches the web for a.md", ["Web tool"]),
                ("WebFetch", {"url": "https://a.md"}, "Reads https://a.md", ["Web tool"]), (agent.LOOK, {"file_path": "a.html", "screen": "phone"}, "Looks at a.html on a phone", ["File tool", "a.html"])):
            part = agent.describe({"name": call, "input": asked}, folder)
            self.assertEqual((agent.in_words(part), agent.uses(part)), (words, used))
            self.assertEqual(agent.in_parts(words.removesuffix(" on a phone")), {**part, "screens": []})  # so old entries read
        self.assertEqual(set(agent.KINDS), {t for tools in agent.TOOLS.values() for t in tools})
        self.assertIsNone(agent.in_parts("Thinks"))

    def listen(self, *lines, check=lambda reply, used: None):
        class Process:
            stdin, stdout, wait = io.StringIO(), map(json.dumps, lines), lambda self: 0
        steps, process, self.now = [], Process(), []
        process.stdin.close = lambda: None
        done = agent.listen(process, "Work.", Path("x"), lambda did, used: steps.append((did, used)), check, lambda calls: self.now.append((calls, len(steps))))
        return done, steps, [json.loads(line)["message"]["content"] for line in process.stdin.getvalue().splitlines()]

    def test_a_reminder_goes_into_the_same_run(self):
        def call(screen, wrong=False):
            return ({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": screen, "name": agent.LOOK, "input": {"file_path": "a.html", "screen": screen}}]}},
                    {"type": "stream_event", "event": {"type": "message_delta", "usage": {"output_tokens": 1000}}},
                    {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": screen, "is_error": wrong}]}})
        def end(reply, used, **more):
            return {"type": "result", "subtype": "success", "is_error": False, "structured_output": reply, "total_cost_usd": used, **more}
        remind = lambda reply, used: "Look again." if used < 0.15 else None
        done, steps, said = self.listen(*call("phone", True), end("first", 0.1), *call("computer"), end("second", 0.2), check=remind)
        self.assertEqual(done, {"reply": "second", "used": 0.2, "error": None})
        self.assertEqual(steps, [([{**did("looks", "a.html", "phone"), "failed": True}], 0.01), ([did("looks", "a.html", "computer")], 0.01)])
        self.assertEqual(said, ["Work.", "Look again."])
        # what was handed over before the reminder isn't lost
        done, *_ = self.listen(end("first", 0.1), end(None, 0.3, subtype="error_max_budget_usd", is_error=True), check=remind)
        self.assertEqual(done, {"reply": "first", "used": 0.3, "error": "Its limit was reached.", "limit": True})
        done, steps, _ = self.listen(end("first", 0.1), *call("phone")[:2], check=remind)
        self.assertEqual((done["reply"], done["used"], len(steps)), ("first", None, 1))


    def test_what_goes_on_is_told_while_it_goes_on(self):
        event = lambda kind, **more: {"type": "stream_event", "event": {"type": kind, **more}}
        def write(n, file, *rest):
            return [event("content_block_start", content_block={"type": "tool_use", "id": n, "name": "Write"}),
                    *(event("content_block_delta", delta={"type": "input_json_delta", "partial_json": x}) for x in ('{"file_', f'path": "{file[:2]}', f'{file[2:]}", "content": "x')),
                    {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": n, "name": "Write", "input": {"file_path": file}}]}}]
        ends = lambda n, wrong=False: {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": n, "is_error": wrong}]}}
        paid = event("message_delta", usage={"output_tokens": 1000})
        search = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "s", "name": "WebSearch", "input": {"query": "tea"}}]}}
        begins = event("message_start", message={"usage": {}})
        _, steps, _ = self.listen(begins, *write("1", "a.html"), ends("1"), *write("2", "b.js"), ends("2", True), paid, begins, search, paid, ends("s"))
        a, b, tea = did("writes", "a.html"), did("writes", "b.js"), did("searches", "tea", web=True)
        told = [x for n, x in enumerate(self.now) if not n or x != self.now[n - 1]]
        self.assertEqual(told, [([], 0), ([a], 0), ([a | {"done": True}], 0), ([a | {"done": True}, b], 0), ([a | {"done": True}, b | {"failed": True, "done": True}], 0), ([], 1),
                                ([tea], 1), ([tea], 2), ([], 2)])  # the second number: how many steps are written down by then
        self.assertEqual([x for x, _ in steps], [[a, b | {"failed": True}], [tea]])


@unittest.skipUnless(sys.platform == "win32", "only Windows opens files so far")
class Open(Case):
    """Opening a file never runs it. No window is opened here."""
    def opens(self, file, environ={}):
        self.c = getattr(self, "c", None) or self.open()
        folder = self.c.files_of(self.c.look("Research"))
        (folder / file).parent.mkdir(parents=True, exist_ok=True)
        (folder / file).write_text("x")
        code = Path(self.tmp.name, "Programs/Microsoft VS Code/Code.exe")
        code.parent.mkdir(parents=True, exist_ok=True)
        code.write_text("")
        door = object.__new__(server.Door)
        door.canopies = self.c
        with patch.dict("os.environ", {"LOCALAPPDATA": self.tmp.name, "PROGRAMFILES": "-", **environ}), patch("server.subprocess.run") as app, patch("server.subprocess.Popen") as editor:
            said = door.open("Research", file)
        calls = app.call_args_list + editor.call_args_list
        self.assertEqual(len(calls), said != "browser")
        for how in calls:
            self.assertFalse(how.kwargs.get("shell"))
            self.assertEqual(how.args[0][-1], str(folder.resolve() / file))  # the name is one argument, whatever is in it
            self.assertNotIn("ELECTRON_RUN_AS_NODE", how.kwargs["env"])
        return said

    def test_only_what_is_shown_goes_to_its_app(self):
        for file in ("a.html", "a & b.html", "50% 'x' ^ (1).SVG", "sub/a.csv"):
            self.assertEqual(self.opens(file), "app", file)
        for file in ("a.js", "a.py", "a.bat", "a.cmd", "a.ps1", "a.sh", "a.vbs", "a.hta", "a.lnk", "a.url", "a.exe", "a.xlsm", "a.reg", "a.html.js", "a & calc.js", "none", "a.md", "a.css"):
            self.assertEqual(self.opens(file, {"ELECTRON_RUN_AS_NODE": "1"}), "editor", file)
        for file in ("kept/1/a.html", "a.code-workspace"):
            self.assertEqual(self.opens(file), "browser", file)
        with patch("pathlib.Path.exists", lambda path: False):
            self.assertEqual(server.open_here(Path("a.js")), "browser")

    def test_only_the_screen_and_only_this_canopy(self):
        c = self.open()
        Path(self.tmp.name, "secret.txt").write_text("x")
        server.Door.canopies = c
        s = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Door)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        with patch("server.open_here") as opened:
            for file, headers, status in (("../secret.txt", {"X-Door": "1"}, 409), ("no.html", {"X-Door": "1"}, 409), (str(Path(self.tmp.name, "secret.txt")), {"X-Door": "1"}, 409), ("a.html", {}, 403)):
                with self.assertRaises(urllib.error.HTTPError) as said:
                    urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{s.server_port}/open", json.dumps({"name": "Research", "file": file}).encode(), headers))
                self.assertEqual(said.exception.code, status)
                self.assertTrue(json.loads(said.exception.read())["refused"])
        opened.assert_not_called()

    def test_what_was_opened_outlives_the_program_and_an_agent_does_not(self):
        late = "import sys, time; time.sleep(1); open(sys.argv[1], 'w')"
        for free in (True, False):
            subprocess.run([sys.executable, "-c", f"import agent, subprocess, sys; agent.die_together(); subprocess.Popen([sys.executable, '-c', {late!r}, sys.argv[1]], creationflags={free} * subprocess.CREATE_BREAKAWAY_FROM_JOB)",
                            str(Path(self.tmp.name, str(free)))], cwd=Path(__file__).parent, check=True)
        time.sleep(3)
        self.assertEqual([Path(self.tmp.name, str(free)).exists() for free in (True, False)], [True, False])


class Look(unittest.TestCase):
    """What the agent sees of a page, asked the way Claude Code asks. Needs Chrome or Edge."""
    def look(self, folder, *calls):
        asked = [{"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": "look", "arguments": {"file_path": f, "screen": "computer"}}} for i, f in enumerate(calls)]
        said = subprocess.run([sys.executable, "look.py", folder], input="".join(json.dumps(a) + "\n" for a in asked), capture_output=True, text=True, timeout=120, cwd=Path(__file__).parent).stdout
        return [json.loads(line)["result"] for line in said.splitlines()]

    def test_a_page_is_seen_whole_and_reaches_nothing_else(self):
        met = []
        class Other(BaseHTTPRequestHandler):
            def do_GET(self):
                met.append(self.path)
        calls = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        calls.bind(("127.0.0.1", 0))
        calls.settimeout(1)
        self.addCleanup(calls.close)
        other = HTTPServer(("127.0.0.1", 0), Other)
        threading.Thread(target=other.serve_forever, daemon=True).start()
        self.addCleanup(other.server_close)
        self.addCleanup(other.shutdown)
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "a b.html").write_text(f'<body style="margin:0"><div style="height:300vh">x</div><img src="http://127.0.0.1:{other.server_port}/x"><script>'
                f'let p = new RTCPeerConnection({{iceServers: [{{urls: "stun:127.0.0.1:{calls.getsockname()[1]}"}}]}}); p.createDataChannel("x"); p.createOffer().then(o => p.setLocalDescription(o)); gone()</script>', encoding="utf-8")
            page, outside, missing = self.look(folder, "a b.html", "../look.py", "b.html")
        words, *pictures = page["content"]
        self.assertEqual(words["text"], "On a computer (1366 x 768) it is 4 screens long. Its scripts stopped with: Uncaught ReferenceError: gone is not defined")
        self.assertEqual([base64.b64decode(p["data"])[:4] for p in pictures], [b"\x89PNG"] * 2)
        self.assertTrue(outside["isError"] and missing["isError"])
        self.assertEqual(met, [])
        with self.assertRaises(TimeoutError):
            calls.recv(1)

    def test_a_page_can_hold_nobody_up(self):
        with tempfile.TemporaryDirectory() as folder, patch("look.TOO_LONG", 10):
            folder = Path(folder).resolve()
            (folder / "alert.html").write_text("x<script>alert(1)</script>")
            (folder / "endless.html").write_text("x<script>for (;;);</script>")
            at = look.serve(folder)
            alert, endless = (look.answer(folder, at, "tools/call", {"arguments": {"file_path": f, "screen": "phone"}}) for f in ("alert.html", "endless.html"))
        self.assertEqual(len(alert["content"]), 2)
        self.assertTrue(endless["isError"])
        self.assertIn("Perhaps a script in it never ends", endless["content"][0]["text"])

    def test_without_a_browser_the_agent_is_told(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict("os.environ", {"ProgramFiles": folder, "ProgramFiles(x86)": folder, "LocalAppData": folder, "PATH": folder}), \
                patch("look.Path.exists", lambda path: False):
            Path(folder, "a.html").write_text("x")
            said = look.answer(Path(folder).resolve(), "127.0.0.1:1", "tools/call", {"arguments": {"file_path": "a.html", "screen": "phone"}})
        self.assertTrue(said["isError"])
        self.assertIn("nothing can be shown", said["content"][0]["text"])


class Record(Case):
    def test_only_added_to(self):
        c = self.open()
        for change in ("update record set by='x'", "delete from record"):
            with self.assertRaises(sqlite3.IntegrityError):
                c.db.execute(change)

    def test_a_broken_request_leaves_nothing_behind(self):
        c = self.open()
        before = c.rows("Research")
        for broken in (lambda: c.start(None, "B", 1), lambda: c.start("Person", "B", 10**400), lambda: c.start("Person", "B", float("nan")),
                       lambda: c.ask(None, "Research", "x"), lambda: c.ask("Person", "Research", "half \ud800"), lambda: c.ask("Person", "Research", "x", replaces=[]),
                       lambda: c.give(None, "Research", "x", "copied"), lambda: c.reply(None, "Research", 1, "yes"), lambda: c.look(None), lambda: c.look(["x"])):
            with self.assertRaises(Exception):
                broken()
            self.assertFalse(c.db.in_transaction)
        with self.assertRaises(ZeroDivisionError), c.together():
            c.add("Research", "Person", "go on", promise=1)
            1 / 0
        self.assertEqual(c.rows("Research"), before)
        self.assertEqual(self.ask(c)[1]["worked_out"]["standing"], "handed over")

    def test_what_the_agent_says_may_be_broken(self):
        c = self.open(YES, {"answer": "hand over", "made": "x"}, {**DONE, "words": "half \ud800"}, [1])
        _, p = self.ask(c)
        self.assertEqual((p["worked_out"]["standing"], p["worked_out"]["failures"], p["worked_out"]["awake"]), ("agreed", 3, None))

    def test_the_agent_can_read_the_whole_record_of_its_canopy_only(self):
        c = self.open()
        c.start("Person", "Other", 1)
        first, _ = self.ask(c, "The first ask.")
        c.reply("Person", "Research", first, "accept")
        self.ask(c, "The second ask.")
        told = (c.files_of(c.look("Research")) / "record.txt").read_text(encoding="utf-8")
        for words in ("The first ask.", "Closed: done.", "It used 0.100", "The second ask."):
            self.assertIn(words, told)
        self.assertNotIn("Other", told)

    def test_what_to_open_first_is_one_of_the_files(self):
        c = self.open()
        for said, first in (("result.txt", "result.txt"), ("./result.txt", "result.txt"), ("", None), ("other.txt", None), ("record.txt", None), ("../record.db", None), (["x"], None)):
            self.agent.replies = [YES, {**DONE, "open_first": said}]
            i, p = self.ask(c)
            self.assertEqual(p["worked_out"]["handover"]["open_first"], first, said)
            c.reply("Person", "Research", i, "accept")
            c.give("Person", "Research", "Intelligence", "used up", 1)
        self.assertIsNone(self.ask(c)[1]["worked_out"]["handover"]["open_first"])  # the agent left it out

    def test_a_hard_stop(self):
        c = self.open(start=5)
        i = c.add("Research", "Person", "asked", will_be_true="Write.", replaces=None)  # the program died in the first run
        c.add("Research", "Research", "woke", promise=i, to="answer", limit=5)
        c.add("Research", "Research", "step", promise=i, did=[], used=0.25)
        c.db.close()
        c = self.open(start=None)
        c.wake_after_a_stop()
        p = self.settled(c)["promises"][i]
        self.assertEqual(p["worked_out"]["standing"], "handed over")
        self.assertAlmostEqual(p["worked_out"]["used"]["Intelligence"], 0.45)

    def test_the_first_canopies_had_other_names(self):
        rests = [*YES["rests_on"], {"resource": "Files", "how_much": None}]
        c = self.open(start=None)
        c.add("Research", "Person", "started")
        for what, counts, much in (("Intelligence: AI use", "used up", 5), ("Files: read and write files in the canopy's own folder", "copied", None),
                                   ("Web: search the web and read public web pages", "copied", None)):
            c.add("Research", "Person", "given", what_it_is=what, use_counts=counts, how_much=much)
        i = c.add("Research", "Person", "asked", will_be_true='Files: write "Web: a text".', replaces=None)
        c.add("Research", "Research", "answered", promise=i, answer="yes", words="I can.", rests_on=rests, needs=[], will_be_true=None)
        now = c.look("Research")
        self.assertEqual(list(now["resources"]), ["Intelligence", "File tool", "Web tool"])
        self.assertEqual([x["resource"] for x in now["promises"][i]["rests_on"]], ["Intelligence", "File tool"])
        self.assertEqual(now["promises"][i]["will_be_true"], 'Files: write "Web: a text".')
        c.start("Person", "New", 5)
        c.give("Person", "New", "Files: the old bills", "copied")  # today a name like any other
        self.assertEqual(list(c.look("New")["resources"]), ["Intelligence", "File tool", "Web tool", "Record", "Files"])

    def test_a_folder_is_called_like_its_canopy(self):
        c = self.open(start=None)
        for name, folder in (("Tea shop", "Tea shop"), ("tea shop?", "tea shop 2"), ("a/b: \\c.", "a b c"), ("..", "canopy"), ("NUL", "_NUL"), ("record.db", "_record.db"), ("Café ₹", "Café ₹")):
            c.start("Person", name, 5)
            self.assertEqual(c.files_of(c.look(name)), c.folder / folder)
            self.assertTrue((c.folder / folder).is_dir())
        c.add("Old", "Person", "started")
        self.assertEqual(c.look("Old")["worked_out"]["folder"], str(c.rows("Old")[0][0]))
        c.add("Old", "Person", "moved", folder="Old")
        self.assertEqual(c.look("Old")["worked_out"]["folder"], "Old")

    def test_the_list(self):
        go = threading.Event()
        c = self.open(None, None, None, lambda folder: go.wait(5) and YES)
        for name in ("Tides", "Birds", "Quiet"):
            c.start("Person", name, 5)
        c.ask("Person", "Tides", "x")  # the agent fails three times: stuck
        self.settled(c, "Tides")
        c.ask("Person", "Birds", "x")
        self.assertEqual(c.list("Person")["canopies"], [{"name": "Tides", "state": "waits"}, {"name": "Birds", "state": "works"},
                                                        {"name": "Quiet", "state": "sleeps"}, {"name": "Research", "state": "sleeps"}])
        go.set()
        self.settled(c, "Birds")  # handed over
        with self.assertRaises(ZeroDivisionError), c.together():
            c.add("Never", "Person", "started")
            1 / 0
        now = c.list("Person")
        self.assertEqual([(x["name"], x["state"]) for x in now["canopies"]],
                         [("Birds", "waits"), ("Tides", "waits"), ("Quiet", "sleeps"), ("Research", "sleeps")])
        self.assertEqual({x["state"] for x in c.list("Another")["canopies"]}, {"sleeps"})
        self.assertEqual(c.list("Person", "ID"), {"canopies": [{"name": "Tides", "state": "waits"}], "more": False})
        self.assertEqual(c.list("Person", "", 1), {"canopies": [{"name": "Birds", "state": "waits"}], "more": True})
        c.db.close()
        self.assertEqual(self.open(start=None).list("Person"), now)

    def test_many_get_work_at_the_same_moment(self):
        """Each gets its own work and pays for itself, and only so many agents run at the same time."""
        c, lock, now, most = self.open(start=None), threading.Lock(), [], []

        def run(folder, to, **more):
            with lock:
                now.append(folder.name)
                most.append(len(now))
            time.sleep(0.02)
            (folder / "own.txt").write_text(folder.name)
            with lock:
                now.remove(folder.name)
            return self.agent(folder=folder, to=to, **more)
        c.run, names = run, [f"Canopy {n}" for n in range(40)]
        for name in names:
            c.start("Person", name, 5)
        ids = {name: c.ask("Person", name, f"Write for {name}.") for name in names}
        for name in names:
            canopy = self.settled(c, name)
            p = canopy["promises"][ids[name]]
            self.assertEqual((p["will_be_true"], p["worked_out"]["standing"], p["worked_out"]["awake"]), (f"Write for {name}.", "handed over", None))
            self.assertAlmostEqual(canopy["resources"]["Intelligence"]["worked_out"]["used"], 0.2)
            self.assertEqual(c.file(canopy, "own.txt").read_text(), name)
        self.assertLessEqual(max(most), AGENTS)
        self.assertGreater(max(most), 1)

    def test_one_of_many(self):
        """One ask to one of 10,000 sleeping canopies: only it wakes, its agent reads just as much, the program is as fast."""
        c = self.open(start=None)

        def measure(name):
            took = []
            for n in range(20):
                t = time.perf_counter()
                i = c.ask("Person", name, "Write a text.")
                self.settled(c, name)
                c.reply("Person", name, i, "accept")
                c.list("Person")
                took.append(time.perf_counter() - t)
            return statistics.median(took) * 1000

        c.start("Person", "Canopy A", 1000)
        alone, read = measure("Canopy A"), len(self.agent.prompts[0])
        given = [json.dumps({"what_it_is": w, "use_counts": u, "how_much": h}) for w, u, h in
                 (("Intelligence: AI use, in US dollars", "used up", 1000), ("File tool: SECRET", "copied", None), ("Web tool: search", "copied", None), ("Record: all", "copied", None))]
        c.db.execute("begin")
        for n in range(10000):
            rows = [(f"Sleeper {n}", 0, "Person", "started", "{}")] + [(f"Sleeper {n}", 0, "Person", "given", g) for g in given]
            c.db.executemany("insert into record(canopy, at, by, what, details) values(?,?,?,?,?)", rows)
        c.db.execute("commit")
        c.start("Person", "Canopy B", 1000)
        before = len(self.agent.prompts)
        among = measure("Canopy B")
        self.assertEqual(len(self.agent.prompts) - before, 40)  # an answer and the work, for each of the 20 asks
        self.assertAlmostEqual(len(self.agent.prompts[before]), read, delta=10)  # the number of the promise is longer
        self.assertNotIn("SECRET", "".join(self.agent.prompts))
        self.assertEqual(c.db.execute("select count(distinct canopy) from record where what='woke'").fetchone(), (2,))
        t = time.perf_counter()
        c.wake_after_a_stop()
        print(f"\none ask, start to end, without the agent: {alone:.1f} ms alone, {among:.1f} ms among 10,000; "
              f"looking for open promises after a stop: {(time.perf_counter() - t) * 1000:.1f} ms")
        self.assertLess(among, alone * 1.5 + 5)
        c.db.close()
        t = time.perf_counter()
        c = self.open(start=None)
        opened, took = time.perf_counter() - t, []
        c.ask("Person", "Sleeper 7", "Write a text.")  # an old one, not among the last
        self.settled(c, "Sleeper 7")
        for n in range(20):
            t = time.perf_counter()
            self.assertEqual(c.list("Person")["canopies"][0], {"name": "Sleeper 7", "state": "waits"})
            took.append(time.perf_counter() - t)
        print(f"opening 10,000: {opened * 1000:.0f} ms; the list: {statistics.median(took) * 1000:.1f} ms")
        self.assertLess(statistics.median(took), 0.05)

    def test_what_is_kept_is_what_the_record_says(self):
        """After many mixed steps, a step that was taken back and a hard stop: the kept state is the whole record worked through anew."""
        dice = random.Random(2)
        more = {**YES, "answer": "more", "needs": [{"resource": "Intelligence", "how_much": 1}]}
        says = {"answer": [YES, YES, YES, None, {**YES, "answer": "part", "will_be_true": "Less."}, more, {**YES, "answer": "no"}],
                "work": [DONE, DONE, DONE, None, {**DONE, "answer": "more", "needs": more["needs"]}, {**DONE, "answer": "no"}]}

        def run(prompt, to, tools, folder, limit, step, started, check, now):
            started(lambda: None)
            step([did("reads", "something")], 0.01)
            (folder / "result.txt").write_text("text")
            return {"reply": dice.choice(says[to]), "used": 0.02, "error": None}

        def same(c):
            self.assertEqual(json.dumps(c.look("Research")), json.dumps(work_out("Research", c.rows("Research"))))
            for p in c.look("Research")["promises"].values():
                self.assertAlmostEqual(sum(w.get("used", 0) for w in p["worked_out"]["way"]), p["worked_out"]["used"].get("Intelligence", 0))
            n = c.look("Research")["worked_out"]["so_far"]
            self.assertEqual(sum(n[k] for k in ("open", "not promised", "at work", "finished", "accepted", "ended")), n["asked"])

        c = self.open(start=50)
        c.run, seen = run, set()
        for n in range(150):
            canopy = self.settled(c)
            still = [(i, p) for i, p in canopy["promises"].items() if p["worked_out"]["standing"] != "closed"]
            try:
                if not still or dice.random() < 0.2:
                    c.ask("Person", "Research", f"Ask {n}", replaces=dice.choice(still)[0] if still and dice.random() < 0.7 else None)
                elif dice.random() < 0.1:
                    c.give("Person", "Research", "Intelligence", "used up", 1)
                else:
                    c.reply("Person", "Research", still[0][0], dice.choice(["yes", "accept", "accept", "send back", "end", "go on"]), "Better.")
            except Refused:
                pass
            if n % 40 == 20:
                with self.assertRaises(ZeroDivisionError), c.together():
                    c.add("Research", "Person", "given", what_it_is="Never: there", use_counts="copied", how_much=None)
                    c.look("Research")
                    1 / 0
            self.settled(c)
            same(c)
            if n == 75:
                c.db.close()
                c = self.open(start=None)
                c.run = run
            seen |= {r[3] for r in c.rows("Research")} | {p["worked_out"]["closed_as"] for p in c.look("Research")["promises"].values()}
        self.assertGreater(seen, {"said yes", "handed over", "sent back", "go on", "done", "failed", "let go", "answered with no", "replaced by another promise"})

    def test_an_accepted_version_is_kept(self):
        def write(text, *names):
            def reply(folder):
                for n in names:
                    (folder / n).parent.mkdir(exist_ok=True)
                    (folder / n).write_text(text)
                return {**DONE, "made": [{"file": n, "what_it_is": f"the {text} one"} for n in names]}
            return reply
        c = self.open(YES, write("first", "page.html", "img/a.svg"), YES, write("second", "page.html", "new.html"), write("third", "new.html"), YES, write("fourth", "page.html"),
                      YES, lambda folder: {**DONE, "made": [{"file": f"Kept/{first}/page.html", "what_it_is": "a trick"}]})
        kept = lambda i, name: c.file(c.look("Research"), f"kept/{i}/{name}")
        first, _ = self.ask(c)
        self.assertIsNone(kept(first, "page.html"))  # only what is accepted
        c.reply("Person", "Research", first, "accept")
        self.assertEqual(c.look("Research")["promises"][first]["worked_out"]["kept"], ["page.html", "img/a.svg"])
        second, _ = self.ask(c)
        made_by = lambda: {n: (r["worked_out"]["made_by"], r["worked_out"]["kept"]) for n, r in c.look("Research")["resources"].items() if r["worked_out"]["made_by"]}
        self.assertEqual(made_by(), {"img/a.svg": (first, first), "page.html": (second, first), "new.html": (second, None)})
        c.reply("Person", "Research", second, "send back", "Leave the page as it was.")
        self.settled(c)
        self.assertEqual(made_by(), {"img/a.svg": (first, first), "page.html": (first, first), "new.html": (second, None)})
        self.assertIn("the first one", c.look("Research")["resources"]["page.html"]["what_it_is"])
        c.reply("Person", "Research", second, "end")
        self.assertEqual((kept(first, "page.html").read_text(), kept(second, "new.html")), ("first", None))
        third, _ = self.ask(c)
        c.reply("Person", "Research", third, "accept")
        self.assertEqual([kept(i, "page.html").read_text() for i in (first, third)], ["first", "fourth"])
        self.assertEqual(made_by()["page.html"], (third, third))
        self.ask(c)
        self.assertIn("a version that was accepted before", " ".join(r[4].get("note", "") for r in c.rows("Research")))

    def test_the_record_for_the_agent_grows_and_is_mended(self):
        c = self.open()
        file = c.files_of(c.look("Research")) / "record.txt"
        for n in range(4):
            i, _ = self.ask(c, f"Ask {n}.")
            if n == 1:
                file.write_text("Somebody wrote over it.")
            if n == 2:
                file.unlink()
            c.reply("Person", "Research", i, "accept")
        told = file.read_text(encoding="utf-8")
        self.assertEqual([told.count(f"Ask {n}.") for n in range(4)], [1, 1, 1, 1])
        self.assertNotIn("Somebody", told)


class Door(Case):
    """What the screen gets, over HTTP."""

    def get(self, c, path):
        server.Door.canopies = c
        s = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Door)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{s.server_port}{path}", headers={"X-Door": "1"})) as r:
                body = r.read()
                return json.loads(body) if "json" in r.headers["Content-Type"] else body
        finally:
            s.shutdown()
            s.server_close()

    def test_a_canopy_that_lived_long_is_sent_in_part(self):
        c = self.open(start=50)
        for n in range(6):
            i, _ = self.ask(c, f"Ask {n}.")
            if n < 5:
                c.reply("Person", "Research", i, "accept")
        got = self.get(c, "/canopy?name=Research&most=2")
        self.assertEqual([p["will_be_true"] for p in got["canopy"]["promises"].values()], ["Ask 3.", "Ask 4.", "Ask 5."])  # what is open is always there
        self.assertEqual([p["worked_out"]["number"] for p in got["canopy"]["promises"].values()], [4, 5, 6])
        self.assertEqual(got["more"], {"promises": True, "resources": False, "record": True})
        self.assertEqual((len(got["record"]), got["record"][-1]["id"]), (20, got["last"]))
        c.now["Research"] = [{"run": 7, **did("writes", "a.html")}]
        self.assertEqual(self.get(c, f"/canopy?name=Research&since={got['last']}"), {"last": got["last"], "now": c.now.pop("Research")})
        self.assertFalse(got["canopy"]["resources"]["result.txt"]["worked_out"]["changed"])
        (c.files_of(c.look("Research")) / "result.txt").write_text("another")
        for n in range(4):
            i = c.ask("Person", "Research", f"Ask 5, changed {n}.", replaces=i)
            self.settled(c)
        got = self.get(c, "/canopy?name=Research&most=2")
        self.assertEqual([p["worked_out"]["number"] for p in got["canopy"]["promises"].values()], [4, 5, 8, 9, 10])
        c.files_of(c.look("Research")).joinpath("result.txt").unlink()
        self.assertTrue(self.get(c, "/canopy?name=Research")["canopy"]["resources"]["result.txt"]["worked_out"]["changed"])
        everything = self.get(c, "/canopy?name=Research&most=100")
        self.assertEqual((len(everything["canopy"]["promises"]), len(everything["record"]), everything["more"]),
                         (10, len(c.rows("Research")), {"promises": False, "resources": False, "record": False}))


    def test_the_record_comes_in_parts_by_run(self):
        c = self.open()
        i, _ = self.ask(c)
        c.add("Research", "Person", "sent back", promise=i, words="More.")  # old entries: what was done is told in words, and the program was stopped
        woke = c.add("Research", "Research", "woke", promise=i, to="work", limit=1)
        c.add("Research", "Research", "step", promise=i, doing=["Reads https://x.org", "Looks at a.html", "Writes img\\a.svg"], used=0.2)
        self.assertEqual(self.get(c, "/canopy?name=Research")["canopy"]["promises"][str(i)]["worked_out"]["awake"]["run"], woke)
        c.add("Research", "Research", "slept", promise=i, used=None, failure=False, note="")
        record = self.get(c, "/canopy?name=Research&most=1")["record"]  # the present promise is there in full
        first = next(e["id"] for e in record if e["what"] == "woke")
        self.assertEqual([(e["what"], e["run"]) for e in record], [
            ("asked", None), ("woke", first), ("step", first), ("slept", first), ("answered", first), ("woke", first + 4), ("step", first + 4), ("slept", first + 4), ("handed over", first + 4),
            ("sent back", None), ("woke", woke), ("step", woke), ("slept", woke)])
        self.assertEqual(record[-2]["d"]["did"], [did("reads", "https://x.org", web=True), did("looks", "a.html"), did("writes", "img/a.svg")])
        self.assertEqual((record[-2]["words"], record[-1]["d"]["used"], record[-1]["d"]["estimate"]), ("Reads https://x.org; Looks at a.html; Writes img/a.svg", 0.2, True))

    def test_no_run_is_cut_in_the_record(self):
        c = self.open(YES)
        i = c.ask("Person", "Research", "A long work.")
        self.settled(c)
        c.reply("Person", "Research", i, "send back", "More.")
        self.settled(c)
        c.add("Research", "Person", "sent back", promise=i, words="More.")
        woke = c.add("Research", "Research", "woke", promise=i, to="work", limit=1)
        for n in range(20):
            if n == 14:  # with most=1, the latest ten begin here
                c.add("Research", "Person", "given", what_it_is="Tea", use_counts="copied", how_much=None)
            c.add("Research", "Research", "step", promise=i, did=[did("changes", "a.html")], used=0.01)
        c.add("Research", "Research", "slept", promise=i, used=0.2, failure=False, note="")
        c.add("Research", "Person", "closed", promise=i, **{"as": "let go"})
        last = c.add("Research", "Person", "asked", will_be_true="Next.", replaces=None)
        got = self.get(c, "/canopy?name=Research&most=1")
        self.assertEqual([e["id"] for e in got["record"]], list(range(woke, last + 1)))
        self.assertTrue(got["more"]["record"])


class Long(Case):
    def test_the_agent_reads_as_much_for_the_300th_promise(self):
        def made(n):
            def reply(folder):
                (folder / f"page-{n:03}.html").write_text("x")
                return {**DONE, "words": "Here it is, with all you asked for. " * 9, "made": [{"file": f"page-{n:03}.html", "what_it_is": "a page about the tides"}]}
            return reply
        c = self.open(*[r for n in range(300) for r in (YES, made(n))], start=1000)
        for n in range(300):
            i, _ = self.ask(c, f"Write page {n} about the tides, with a table of the times and a short text for children.")
            c.reply("Person", "Research", i, "accept")
        for a, b in ((18, 598), (19, 599)):  # answering and working
            early, late = self.agent.prompts[a], self.agent.prompts[b]
            self.assertLess(len(late), len(early) * 1.5)
        print(f"\nletters for the agent: {len(self.agent.prompts[19])} for the 10th promise, {len(late)} for the 300th")
        for words in ("asked 299 times. The latest 5:", "Ask 299 (promise", "289 older ones: look which files are in the folder", "search it for a word of the ask"):
            self.assertIn(words, late)

    def test_the_agent_reads_as_much_after_20_changes(self):
        for change in (lambda i, n: c.ask("Person", name, f"Write a text, now with {n} tables.", replaces=i), lambda i, n: c.reply("Person", name, i, "send back", f"Not good yet, {n}. " + "Please look again. " * 9)):
            c = self.open(start=None)
            name = f"Canopy {len(self.opened)}"
            c.start("Person", name, 1000)
            i = c.ask("Person", name, "Write a text.")
            self.settled(c, name)
            sizes = []
            for n in range(20):
                i = change(i, n) or i
                self.settled(c, name)
                sizes.append(len(self.agent.prompts[-1]))
            self.assertLess(sizes[-1], sizes[9] * 1.5)
            self.assertIn("earlier entries are left out here: search record.txt for \"promise", self.agent.prompts[-1])
            c.db.close()

    def test_the_agent_reads_as_much_however_often_it_goes_back(self):
        """Measured against the 10th promise, with texts of ordinary length. What the asker said last is never cut, so it comes on top."""
        text, prompts = "please write it with great care and " * 17, []
        def run(prompt, to, folder, started, **_):
            started(lambda: None)
            prompts.append(prompt)
            if to == "work":
                (folder / f"part {len(prompts)}.html").write_text("x")
            return {"reply": {**(YES if to == "answer" else DONE), "words": text, "checked": text, "rests_on": [{"resource": "Intelligence", "how_much": 0.3}],
                              "made": [{"file": f"part {len(prompts)}.html", "what_it_is": text[:300]}]}, "used": 0.001, "error": None}
        c = Canopies(self.tmp.name, run)
        self.opened.append(c)
        c.start("Person", "Research", 1000)
        for n in range(10):
            i, _ = self.ask(c, f"{n} {text}")
            c.reply("Person", "Research", i, "accept")
        tenth, i = len(prompts[-1]), None
        for n in range(20):
            i = c.ask("Person", "Research", f"{n} {text}", replaces=i)
            self.settled(c)
        self.assertLess(len(prompts[-1]), tenth * 1.5)
        for n in range(20):
            c.reply("Person", "Research", i, "send back", f"{n} {text}")
            self.settled(c)
        self.assertLess(len(prompts[-1]) - len(text), tenth * 1.5)

    def test_old_words_from_the_asker_are_not_cut(self):
        c = self.open()
        i, _ = self.ask(c)
        c.reply("Person", "Research", i, "send back", "Better. " * 500 + "And this at the end.")
        self.settled(c)
        self.assertIn("And this at the end.", self.agent.prompts[-1])
        with self.assertRaises(Refused):
            c.reply("Person", "Research", i, "send back", "x" * 20001)

    def test_what_is_cut_says_where_the_rest_is(self):
        c = self.open()
        i, _ = self.ask(c, "Long. " * 500)
        c.ask("Person", "Research", "Short.", replaces=i)
        self.settled(c)
        self.assertIn(f'(cut: search record.txt for "promise {i}:")', self.agent.prompts[-1])
        self.assertIn("Long. " * 499 + "Long.", (c.files_of(c.look("Research")) / "record.txt").read_text(encoding="utf-8"))

    def test_the_300th_promise(self):
        """The program's own part, and opening the canopy, take at most twice as long as at the start."""
        c, took, opened = self.open(start=1000), [], []
        server.Door.canopies, sent = c, []
        door = type("Door", (), {"canopies": c, "send": lambda _, status, body, kind: sent.append(len(body))})()
        for n in range(300):
            t = time.perf_counter()
            i, _ = self.ask(c, f"Write text {n}.")
            c.reply("Person", "Research", i, "accept")
            took.append(time.perf_counter() - t)
            t = time.perf_counter()
            server.Door.send_canopy(door, "Research", 0, 10)
            opened.append(time.perf_counter() - t)
        early, late, young, old = (statistics.median(x) * 1000 for x in (took[:20], took[-20:], opened[:20], opened[-20:]))
        print(f"\none promise: {early:.1f} ms at the start, {late:.1f} ms as the 300th; opening the canopy: {young:.1f} ms and {old:.1f} ms, {sent[9]} and {sent[-1]} bytes")
        self.assertLess(late, early * 2 + 5)
        self.assertLess(old, young * 2 + 5)
        self.assertLess(sent[-1], sent[9] * 1.5)


if __name__ == "__main__":
    unittest.main()
