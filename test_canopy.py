"""python -m unittest    A stand-in takes the place of the agent, so nothing here costs intelligence."""
import json
import sqlite3
import statistics
import tempfile
import time
import unittest
from pathlib import Path

from canopy import Canopies, Refused

YES = {"answer": "yes", "words": "I can.", "will_be_true": "", "rests_on": [{"resource": "Intelligence", "how_much": 1}], "needs": []}
DONE = {"answer": "hand over", "words": "Here.", "will_be_true": "", "rests_on": [], "needs": [], "used": [], "checked": "I read it again.",
        "made": [{"file": "result.txt", "what_it_is": "the text"}]}


class StandIn:
    """Says what it was given, one thing a run, then yes and done."""

    def __init__(self, *replies, cost=0.1):
        self.replies, self.cost, self.prompts = list(replies), cost, []

    def __call__(self, prompt, to, tools, folder, limit, step, started):
        self.prompts.append(prompt)
        started(lambda: None)
        reply = self.replies.pop(0) if self.replies else (YES if to == "answer" else DONE)
        if callable(reply):
            reply = reply(folder)
        if to == "work":
            (folder / "result.txt").write_text("text")
        step(["Read: something"], self.cost / 2)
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
        until = time.time() + 10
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
        self.assertAlmostEqual(self.free(c), 5 - 0.1 - 1)  # answering, and what the promise still rests on
        c.reply("Person", "Research", i, "send back", "Too short.")
        self.assertEqual(self.settled(c)["promises"][i]["worked_out"]["standing"], "handed over")
        self.assertIn("Too short.", self.agent.prompts[-1])
        c.reply("Person", "Research", i, "accept")
        canopy = c.look("Research")
        self.assertEqual(canopy["promises"][i]["worked_out"]["closed_as"], "done")
        self.assertEqual(canopy["resources"]["result.txt"]["owner"], "Research")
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

    def test_nothing_outside_the_folder_is_handed_over(self):
        out = {**DONE, "made": [{"file": "../record.db", "what_it_is": "the record"}]}
        c = self.open(YES, out)
        self.ask(c)
        self.assertNotIn("../record.db", c.look("Research")["resources"])
        self.assertIsNone(c.file(c.look("Research"), "../record.db"))


class Record(Case):
    def test_only_added_to(self):
        c = self.open()
        for change in ("update record set by='x'", "delete from record"):
            with self.assertRaises(sqlite3.IntegrityError):
                c.db.execute(change)

    def test_a_hard_stop(self):
        c = self.open(start=5)
        i = c.add("Research", "Person", "asked", will_be_true="Write.", replaces=None)  # the program died in the first run
        c.add("Research", "Research", "woke", promise=i, to="answer", limit=5)
        c.add("Research", "Research", "step", promise=i, doing=[], used=0.25)
        c.db.close()
        c = self.open(start=None)
        c.wake_after_a_stop()
        p = self.settled(c)["promises"][i]
        self.assertEqual(p["worked_out"]["standing"], "handed over")
        self.assertAlmostEqual(p["worked_out"]["used"]["Intelligence"], 0.45)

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
                c.recent()
                took.append(time.perf_counter() - t)
            return statistics.median(took) * 1000

        c.start("Person", "Canopy A", 1000)
        alone, read = measure("Canopy A"), len(self.agent.prompts[0])
        given = [json.dumps({"what_it_is": w, "use_counts": u, "how_much": h}) for w, u, h in
                 (("Intelligence: AI use, in US dollars", "used up", 1000), ("Files: SECRET", "copied", None), ("Web: search", "copied", None), ("Record: all", "copied", None))]
        c.db.execute("begin")
        for n in range(10000):
            rows = [(f"Sleeper {n}", 0, "Person", "started", "{}")] + [(f"Sleeper {n}", 0, "Person", "given", g) for g in given]
            c.db.executemany("insert into record(canopy, at, by, what, details) values(?,?,?,?,?)", rows)
        c.db.execute("commit")
        c.start("Person", "Canopy B", 1000)
        before = len(self.agent.prompts)
        among = measure("Canopy B")
        self.assertEqual(len(self.agent.prompts) - before, 40)  # an answer and the work, for each of the 20 asks
        self.assertEqual(len(self.agent.prompts[before]), read)
        self.assertNotIn("SECRET", "".join(self.agent.prompts))
        self.assertEqual(c.db.execute("select count(distinct canopy) from record where what='woke'").fetchone(), (2,))
        t = time.perf_counter()
        c.wake_after_a_stop()
        print(f"\none ask, start to end, without the agent: {alone:.1f} ms alone, {among:.1f} ms among 10,000; "
              f"looking for open promises after a stop: {(time.perf_counter() - t) * 1000:.1f} ms")
        self.assertLess(among, alone * 1.5 + 5)


if __name__ == "__main__":
    unittest.main()
