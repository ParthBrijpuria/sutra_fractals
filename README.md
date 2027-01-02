# Canopy

A canopy is a boundary that can promise and own. You ask it for something in your own words; a real agent in it (Claude Sonnet, through Claude Code) answers with a promise, does the work, checks it and hands it over. The promise closes when you accept.

The whole model is three things:

| | What it consists of |
|---|---|
| **Canopy** | a name, its promises, its resources |
| **Promise** | from whom, to whom, what will be true, what it rests on |
| **Resource** | its owner, what it is, how use counts (used up, comes back, copied), how much |

Only the **record** of each canopy is stored, and it is only added to. Everything else is worked out from it.
What was worked out is kept in memory and goes on from there with each new entry, so a canopy stays fast however long it lives; after a start of the program it is worked out again.
The agent finds a copy of its canopy's record in `record.txt` in its folder, brought up to date before every run.
When a handover is accepted, its files are copied to `kept/<promise>/` in that folder. The agent can read there but not write, so no later work can harm an accepted version.
An agent remembers nothing. It is told its promise, what happened with it last, the latest resources and the latest five asks in short; what is older it looks up in the folder and in `record.txt`. So it reads about as much for the 300th promise as for the 10th.

A page is handed over only when the agent has seen it on a computer and on a phone after its last change; a drawing needs one look. The program checks this in the record. If a look is missing, it says so and the same run goes on, at most twice. Then, or without money or a browser, the work is handed over as it is and the program writes beside it what wasn't seen.

## Start

You need Windows, Python 3.12 or newer, and [Claude Code](https://claude.com/claude-code), signed in. With Chrome or Edge, the agent also sees the pages it makes. Nothing else is installed.

    python server.py            # then open http://127.0.0.1:8400
    python -m unittest          # the tests; a stand-in takes the place of the agent, so they cost nothing

`--port` and `--data` choose another port and another folder. The account is the one Claude Code uses in your environment (`CLAUDE_CONFIG_DIR`).

## Files

| File | What |
|---|---|
| `canopy.py` | the model, the record, the rules, the door |
| `agent.py` | one run of the agent: what it reads, what it may do, what it costs |
| `look.py` | shows the agent a page it made, as it looks on a computer and on a phone |
| `server.py` | the door over HTTP, for the screen |
| `screen/` | the screen: `index.html` is shown at `/`, everything else in the folder at `/screen/...` |

## What the screen gets and can do

Every request carries the header `X-Door: 1`. A refusal has a status of 400 or more and `{"refused": "why, in words"}`.

| Request | What |
|---|---|
| `GET /list?for=Person&has=tide&most=50` | `{canopies: [{name, state}], more}`: the canopies whose name contains `has` (empty: all). `state` is `waits` (for the side named in `for`: its turn, or the promise is stuck), `works` (an agent is awake) or `sleeps`; in this order, in each the one in which something happened last first. `more`: there are more than `most` |
| `GET /canopy?name=N&since=ID&most=10` | `{canopy, last, now, record, more}`, or only `{last, now}` if nothing happened after entry `ID`. `last` is the next `since`; `now` is what the agent does at this moment (see below); `record` holds only the new entries. Ask about once a second. Everything open is in it, but only the latest `most` closed promises (those that were replaced are counted apart), the latest `most` resources that a promise made and, with `since=0`, the latest 10 × `most` entries, from the start of the earliest run among them, so that no run is cut, and every entry of the present promise (those that are open, else the latest), so there can be a gap between the two; `more: {promises, resources, record}` says what there is more of: ask with a larger `most` |
| `GET /files/N/path` | a file of the canopy, shown as a stranger's page (it can't use the door). Needs no header |
| `POST /start` | `{by, name, how_much}` |
| `POST /ask` | `{by, of, will_be_true, replaces?}` gives `{promise: id}`. With `replaces`, the old promise is closed, its agent is stopped and this one takes its place, with the files as they are: that is how one changes a promise, at any time until it is closed. `will_be_true` is then the whole promise as it should be now |
| `POST /reply` | `{by, canopy, promise, says, reason?}`; `says` is `yes`, `tell` (the reply to the canopy's question, in `reason`), `accept`, `send back` (with a reason), `end` or `go on` |
| `POST /give` | `{by, canopy, what_it_is, use_counts, how_much?}`; giving `Intelligence` again adds to it |
| `POST /open` | `{name, file}` opens a file of a canopy in an app of this computer and gives `{opened}`: `app` (the usual one, only for kinds that it just shows, such as pages, pictures, PDF, text and tables), `editor` (VS Code, for everything else, because the usual app of a `.js` or `.py` file would run what an agent wrote) or `browser`: open it with `GET /files` (an accepted version, or there is no VS Code) |

`by` is the side that acts; the person on the screen is `Person`.

`canopy` is `{name, promises: {id: promise}, resources: {name: resource}, worked_out: {folder, so_far, on_the_shelf, constraints}}`. `on_the_shelf` counts all resources that a promise made, also those that are not sent. `constraints`: `[[what, how much]]`.
`so_far` counts all asks, also those that are not sent: `asked`, `promised` (it said yes at some time), `sent back` (how often), and where each ask stands now, which adds up to `asked`: `open` (not promised yet), `not promised`, `at work`, `finished` (waits for the asker's yes), `accepted`, `ended` (after a promise). A changed promise is the same ask.

- **promise**: `from`, `to`, `will_be_true`, `rests_on: [{resource, how_much}]`, and in `worked_out`:
  - `standing`: `asked`, `agreed`, `handed over` or `closed`; `closed_as`: `done`, `failed`, `let go`, `answered with no` or `replaced by another promise`
  - `turn`: `from` (the canopy), `to` (the asker) or null. `waits_for_its_turn`: an earlier promise is still open. `stuck`: why nothing more is started, or null
  - `answer`: `{answer: yes | part | more | no, words, will_be_true, rests_on, needs}`. `handover`: `{words, checked, made, open_first, used, unseen}`; `open_first`: the file in `made` that the agent says to open first, or null (old ones don't have it); `unseen`: what the agent hasn't seen since its last change, one sentence each (old ones don't have it)
  - `has_asked`: it has asked its one question; the question and the reply are added to `will_be_true`
  - `failures`: how often in a row the agent failed; after three the promise is `stuck` until somebody says `go on`
  - `awake`: null, or `{run, since, to, used}` while an agent is awake for it: `run` is the number of its entry `woke`, `to` is `answer` or `work`, `used` what this run has used so far (an estimate). With `turn: from` and no agent it starts as soon as there is room: at most 8 agents run at the same time, over all canopies
  - `way`: what happened with it, in order and without the steps: `[{id, at, what, …}]`; `woke` has `to`, `slept` has `used` (intelligence), `estimate` and `failure`, `answered` has `answer` and `question`, `closed` has `as`. When an agent is stopped by a change or an end, its `slept` comes after `closed`. All `used`, and `used` of `awake`, add up to `used` of Intelligence
  - `did`: `{resource: {times, last}}`, how often it used a tool or a file that is a resource already, and the last time as a part of a step (see `did` below)
  - `reminded`: how often the agent was told, for the next handover, what it hasn't seen yet
  - `number`: the how-manieth promise of its canopy it is, replaced ones included
  - `kept`: the files of the accepted version; each opens under `/files/N/kept/<promise>/<file>`
  - `used`: `{resource: amount}`, answering included. `holds`: `{resource: amount}`, what it still has of what it rests on
- **resource**: `owner`, `what_it_is` (`"Name: more about it"`), `use_counts`, `how_much`, and in `worked_out`: `used`, `held` (open promises rest on it), `free`, `made_by` (the promise that made it), `kept` (the promise with the version accepted last, or null), `file` (true if it can be opened under `/files`), `changed` (true if the file is another one now than that accepted version)
- **record entry**: `id`, `at` (seconds), `by`, `what`, `promise`, `run`, `words`, `d`. What happens now is in the newest entry with `what: "step"`
  - `run`: the number of the entry `woke` of the agent that it belongs to, for `woke`, `step`, `reminded`, `slept`, `answered` and `handed over`; else null. So every run of an agent is the entries with its number
  - `words`: the entry as a sentence. `d`: the same in parts, as it is stored: `woke` has `to` and `limit`, `slept` has `used`, `estimate`, `failure` and `note`, `reminded` has `missing` (sentences as in `unseen`), `answered` and `handed over` have what the promise shows in `answer` and `handover`, `closed` has `as`
  - a `step` has `did`, in order; empty when the agent only thought: `[{kind, what, web, screens, failed?}]`. `kind`: `reads`, `searches`, `writes`, `changes`, `looks` or `lists` (which files are there). `what`: the file, the address or the words it searched for; empty for `lists`. `web`: it was on the web. `screens`: for a look `["computer"]` or `["phone"]`, empty in old entries. `failed: true`: it went wrong, so a look showed nothing
- **now**: `[{run, kind, what, web, screens, done?, failed?}]`, the calls of the agent that is awake, in parts as in `did`; empty when nothing goes on. It isn't stored. A call is in it as soon as it starts; a file that is written or changed as soon as its name is known, long before its text is complete. `done: true`: it has ended, but its step isn't in the record yet; then it leaves the list. So a call is always in one of the two, for a moment in both

What the asker can do, by where the promise stands (`end` always works while it is open):

| `standing`, `turn` | It means | The asker can |
|---|---|---|
| asked, to, answer `part` | it offers something else | `yes`, ask with `replaces`, give |
| asked, to, answer `more`, `needs` is `Reply` | it has one question; `words` has it, and what it does if the asker leaves it to the canopy | `tell`, ask with `replaces` |
| asked, to, any other `more` | yes, if it gets more: `needs` | give, ask with `replaces` |
| agreed, to | it noticed that it can't keep the promise; `answer` says what is done and what is missing | give, ask with `replaces` |
| any, from, `stuck` | the intelligence is used up, or the agent failed three times | give, `go on`, ask with `replaces` |
| handed over, to | the finished work is there | `accept`, `send back` |
