# Canopy

A canopy is a boundary that can promise and own. You ask it for something in your own words; a real agent in it (Claude Sonnet, through Claude Code) answers with a promise, does the work, checks it and hands it over. The promise closes when you accept.

The whole model is three things:

| | What it consists of |
|---|---|
| **Canopy** | a name, its promises, its resources |
| **Promise** | from whom, to whom, what will be true, what it rests on |
| **Resource** | its owner, what it is, how use counts (used up, comes back, copied), how much |

Only the **record** of each canopy is stored, and it is only added to. Everything else is worked out from it.
The agent finds a copy of its canopy's record in `record.txt` in its folder, written anew for every run.

## Start

You need Windows, Python 3.12 or newer, and [Claude Code](https://claude.com/claude-code), signed in. Nothing else is installed.

    python server.py            # then open http://127.0.0.1:8400
    python -m unittest          # the tests; a stand-in takes the place of the agent, so they cost nothing

`--port` and `--data` choose another port and another folder. The account is the one Claude Code uses in your environment (`CLAUDE_CONFIG_DIR`).

## Files

| File | What |
|---|---|
| `canopy.py` | the model, the record, the rules, the door |
| `agent.py` | one run of the agent: what it reads, what it may do, what it costs |
| `server.py` | the door over HTTP, for the screen |
| `screen/` | the screen: `index.html` is shown at `/`, everything else in the folder at `/screen/...` |

## What the screen gets and can do

Every request carries the header `X-Door: 1`. A refusal has a status of 400 or more and `{"refused": "why, in words"}`.

| Request | What |
|---|---|
| `GET /canopies` | names of the canopies in which something happened last, 20 at most |
| `GET /list?for=Person&has=tide&most=50` | `{canopies: [{name, state}], more}`: the canopies whose name contains `has` (empty: all). `state` is `waits` (for the side named in `for`: its turn, or the promise is stuck), `works` (an agent is awake) or `sleeps`; in this order, in each the one in which something happened last first. `more`: there are more than `most` |
| `GET /canopy?name=N&since=ID` | `null` if nothing happened after entry `ID`; else `{canopy, last, record}`. `last` is the next `since`; `record` holds only the new entries. Ask about once a second |
| `GET /files/N/path` | a file of the canopy, shown as a stranger's page (it can't use the door). Needs no header |
| `POST /start` | `{by, name, how_much}` |
| `POST /ask` | `{by, of, will_be_true, replaces?}` gives `{promise: id}`. With `replaces`, the old promise is closed and this one takes its place: that is how one asks for less |
| `POST /reply` | `{by, canopy, promise, says, reason?}`; `says` is `yes`, `accept`, `send back` (with a reason), `end` or `go on` |
| `POST /give` | `{by, canopy, what_it_is, use_counts, how_much?}`; giving `Intelligence` again adds to it |

`by` is the side that acts; the person on the screen is `Person`.

`canopy` is `{name, promises: {id: promise}, resources: {name: resource}, worked_out: {awake, folder}}`; `awake` is the id of the promise an agent works on now, or null.

- **promise**: `from`, `to`, `will_be_true`, `rests_on: [{resource, how_much}]`, and in `worked_out`:
  - `standing`: `asked`, `agreed`, `handed over` or `closed`; `closed_as`: `done`, `failed`, `let go`, `answered with no` or `replaced by another promise`
  - `turn`: `from` (the canopy), `to` (the asker) or null. `waits_for_its_turn`: an earlier promise is still open. `stuck`: why nothing more is started, or null
  - `answer`: `{answer: yes | part | more | no, words, will_be_true, rests_on, needs}`. `handover`: `{words, checked, made, used}`
  - `failures`: how often in a row the agent failed; after three the promise is `stuck` until somebody says `go on`
  - `used`: `{resource: amount}`, answering included. `holds`: `{resource: amount}`, what it still has of what it rests on
- **resource**: `owner`, `what_it_is` (`"Name: more about it"`), `use_counts`, `how_much`, and in `worked_out`: `used`, `held` (open promises rest on it), `free`, `made_by` (the promise that made it), `file` (true if it can be opened under `/files`)
- **record entry**: `id`, `at` (seconds), `by`, `what`, `promise`, `words`. What happens now is in the newest entry with `what: "step"`

What the asker can do, by where the promise stands (`end` always works while it is open):

| `standing`, `turn` | It means | The asker can |
|---|---|---|
| asked, to, answer `part` | it offers something else | `yes`, ask with `replaces`, give |
| asked, to, answer `more` | yes, if it gets more: `needs` | give, ask with `replaces` |
| agreed, to | it noticed that it can't keep the promise; `answer` says what is done and what is missing | give, ask with `replaces` |
| any, from, `stuck` | the intelligence is used up, or the agent failed three times | give, `go on`, ask with `replaces` |
| handed over, to | the finished work is there | `accept`, `send back` |
