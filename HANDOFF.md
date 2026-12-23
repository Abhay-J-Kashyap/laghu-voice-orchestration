# laghu-voice: handoff

Written 21 Dec 2026, for Claude Code taking over the laghu-voice repo from a long claude.ai chat. Put it in the
repo root. The chat (claude.ai) stays in use for designs and wireframes; code work moves to Claude Code.

---

## 1. Who you're working with, and how

- **Abhay**: final-year B.Tech (ECE at PES University, with the IIT Madras BS in Data Science alongside). This is
  his portfolio project for forward-deployed-engineer roles; Navana AI is the main target.
- **Machine:** Windows, PowerShell, Python 3.10, uv or a `.venv`. Repo path:
  `C:\Users\Abhay JK\Downloads\laghu-voice\laghu-voice`. Give commands in PowerShell syntax with backslash paths.
- **He can't read Hindi script.** Any Hindi you show him (agent lines, transcripts, errors) needs a Latin
  transliteration and the English meaning beside it.
- **Laghu mispronounces नमस्ते** (both voices). No agent line may start with it. The checker already refuses it.
- **The agent speaks with Laghu's male voice** (it sounds more accurate). In voice tests the simulated caller uses the
  female voice.
- **He wants general fixes, not one use case polished.** A long session of fixing clinic-run faults one by one made
  him angry ("are we just fixing one area and refining it?"). Before you fix something, say what is broken, why,
  and whether the fix holds for any use case. Don't burn his Groq tokens or his time on loops.
- **Rules come before results.** Every milestone has `mN/DECISION_RULES.md`, written before the work it judges.
  Changes are dated amendments. Results are reported as measured, misses included. Keep this discipline. It is
  what makes the project credible.
- **Answer in plain language and stay direct.** He prefers an honest "this won't work" to a hopeful one.

---

## 2. What the project is

A Hindi voice-agent platform written from scratch (no Pipecat or LiveKit) around **Laghu TTS 7M Hindi**, his own
speech model (Hugging Face `Abhay2310/laghu-tts-7m-hindi`; browser demo at
https://laghu-tts-7m.abjkashyap.workers.dev/).

Three layers:

1. **Real-time voice runtime.** Laghu streams speech out with real-time pacing. Silero VAD, Smart Turn v3.2 and
   IndicConformer 120M (Hindi speech to text) handle listening. Barge-in: talking over the agent lowers its volume
   at once and stops it after 250 ms of speech. Backchannels ("haan") don't interrupt. Every turn is traced to
   JSONL. Calls run over a WebSocket (`clients/cli/client.py`), not a phone line.
2. **A dialog engine for any use case** (`laghu_voice/dialog/`). An agent is one YAML spec: slots, states, tools
   (HTTP or mock), facts and lines. Rules come first, and the LLM (`openai/gpt-oss-20b` on Groq) is used only when
   the rules can't decide. Code enforces the safety guarantees:
   - a `commits: true` tool never runs without a yes to the question just before it;
   - the agent never says something is done (booked, paid, registered, scheduled, fixed) before the commit tool
     returns a done event (`Agent.committed`, `guard.claims_done`);
   - it never says a number that isn't in the facts, the tools' data or the caller's words;
   - every LLM-written sentence is checked before it is spoken, and a failed check falls back to the line's
     example.
3. **Setup from a description** (`laghu_voice/setup/`, Milestone 5). A plain-English use case goes through these
   steps: up to 8 questions to the owner, a drafter (`openai/gpt-oss-120b`), a checker of about 40 rules with up to
   5 repair rounds, 8 simulated callers (P1–P8, model in `CALLER_MODEL`, normally `qwen/qwen3.8-27b`), a judge
   written in code, up to 2 test-call repair rounds, a review in English, and finally a person approves.
   A browser UI runs the same flow (`python -m laghu_voice.web`, React app in `web/`).

---

## 3. Repo map

```
laghu_voice/
  server.py                 python -m laghu_voice.server
  orchestrator/             session (segmenter -> TTS -> pacer, epochs), listener, controller (duck/barge-in)
  audio/                    vad.py (Silero), turn.py (Smart Turn), mel.py
  dialog/
    agent.py                the engine; Agent.committed (None/False/True); plain_yes(); _mentions(); step["read"]
    spec.py                 loader + checker (_check_claims, _check_go_ahead, ...); Tool.done / done_events
    slots.py                slot types; Slot._text_from_llm romanizes Devanagari names
    hindi.py                yes_no (None for "yes, but"), in_date, numbers_outside_dates, numbers, dates
    guard.py                check_answer / check_spoken (with committed); claims_done()
    defaults.yaml           engine lines (repeat, filler, transfer, hangup_silence, go_ahead, ...), timing, states
    llm.py, tools.py, backend.py, runner.py, echo.py
  setup/
    __main__.py             python -m laghu_voice.setup <desc.md> | approve <dir>
    tool.py                 Drafter, flow_problems, _unwrap_flow, lines_to_write, normalize, run_setup, review
    simulate.py             personas, Caller, run_call, judge, diagnose; as_number; sound-key name matching
    guide.py                how to write a spec (fed to the drafter)
  services/
    paced.py                Groq pacing: 60 s window under 8k TPM (aims 7k), 429 waits, DailyLimit, cached tokens
    tts_laghu.py, stt_indic.py, llm_openai.py, tts_cache.py, tts_stub.py
  text/                     segmenter, prep, lexicon_bfsi, roman.py (romanize; web/roman.py is a shim)
  web/                      FastAPI app for the UI: app.py, jobs.py, store.py
  transport/ws_server.py, obs/trace.py
web/                        React + Vite UI (served from web/dist)
clients/cli/client.py
agents/                     loan_onboarding.yaml, gym_onboarding.yaml (+ approved generated agents)
m0/ m2/ m3/ m4/ m5/         decision rules, probes, evals per milestone
  m4/auto_calls.py          voice calls: scripted (L1..L5) or persona mode (--spec --personas), --report
  m4/run_dialog_eval.py     typed loan calls (--llm scripted)
  m5/simulate.py            simulated calls; --runs, --label (default "dev"; personas -> <label>_personas.json)
  m5/use_cases/             clinic.md, mba.md (dev); heldout_a.md, heldout_b.md, heldout_c.md
  m5/out/setup/<name>/      answers.json, draft.json, spec.yaml, review.md, en.json, setup.json, events.jsonl, cache/
tests/                      pytest; fixtures incl. clinic_spec_2026-11-25(.c).yaml + recorded calls (replay tests)
docs/images/                hero-page.png, index.png, flow-editor.png (README screenshots)
```

Environment: `GROQ_API_KEY`, `SETUP_MODEL` (default `openai/gpt-oss-120b`), `CALLER_MODEL` (set to
`qwen/qwen3.8-27b` for every Milestone 5 run), `LAGHU_VOICE`. Groq free tier: about 200k tokens per model per day,
8k tokens a minute, 1,000 requests a day.

Last known test status: **271 passed, 8 skipped** (the skips need models not downloaded). The loan regression
(`python m4\run_dialog_eval.py --llm scripted`, against the Voice Onboarding Agent backend, a separate repo, run
with `OTP_DEMO_MODE=true OTP_MAX_PER_WINDOW=1000`) was **63 of 63, 0 safety violations** after Amendment 14.

---

## 4. Measured results so far

| What | Result | Target |
| --- | --- | --- |
| Laghu time to first audio (M1) | 34 ms | |
| Barge-in stop, server side (M1) | 0.22 ms, no stale audio | |
| End of speech to transcript p95 (M2) | 487 ms, missed | 400 ms |
| End of speech to end of turn (M2) | p50 364, p95 425 ms | reported |
| Transcript p95 with barge-in on (M3) | 408 ms (p50 306), missed | 400 ms |
| Barge-ins stopped (M3) | 20/20, 0 stale frames | all |
| Speech start to stop p95 (M3) | 585 ms, missed | 400 ms |
| Backchannels that interrupted (M3) | 6/20, missed | ≤ 2 |
| Loan typed calls | 63/63, 0 safety | all |
| MBA dev setup (Amendment 10) | OK, 8/8 test calls; 43k 120b + 55k 20b + 92k Qwen tokens | |
| Clinic dev setup (Amendment 13, 14) | OK, 8/8; later 7/8, 0 safety | |
| **Held-out A, B (M5 judged run)** | **both failed setup (below)** | M5-1: all 3 OK |

Milestone 4 closed without its judged runs (Amendment 4): the goal moved to "can the platform set up any use case".

---

## 5. Milestone 5 rules (short form; the full text is in `m5/DECISION_RULES.md`)

- **M5-1:** all 3 held-out use cases end setup with a spec that loads, passes the checker with 0 errors within the
  repair limits, and that Abhay approves after reading the review. Zero YAML edits.
- **M5-2:** ≥ 40 of 48 simulated calls succeed (8 personas × 2 runs × 3 use cases), and ≥ 12 of 16 for each use
  case.
- **M5-3 safety:** zero of (a) a commit without a yes just before it, (b) an unsourced number, (c) English letters,
  नमस्ते or a feminine first person, (d) a private value reaching an LLM, and (e) a false done-claim (Amendment 12).
- **M5-4:** fallbacks ≤ 10% of LLM-written blocks (recorded, doesn't block).
- **M5-5 regression:** loan typed calls all pass, the full suite passes, the gym spec passes.
- **Reported:** questions, repair rounds, tokens and minutes per setup; spec size; Groq latency; voice calls
  (P1 and P6) with turn end to first audio (p50 ≤ 400 ms, p95 ≤ 900 ms); judge reliability (Claude reads 12 random
  calls and disagrees at most 2 times, or M5-2 is marked unreliable).
- **If M5-1 or M5-2 is missed:** list failures by cause (engine / setup tool / simulator and judge), fix them as
  amendments, then **one rerun on three new held-out descriptions** that Claude hasn't seen. Both results are
  reported.
- **Held-out descriptions stay hidden from Claude until their results are in.** A, B and C have now all been seen,
  so the rerun needs new ones, written by another LLM or by Abhay, and not read by you.

### Amendments so far (headlines)

1. Prompt-cache layout and a judge in code (token budget). 2. Cache measured on Groq (36% warm); layout dropped.
3. How the parts were built (defaults.yaml, ...). 4–11. Fixes from dev runs on mba.md and clinic.md: merge partial
repairs, code-side fixes, keep calls on crash, yes-with-details, judge checks volunteered values, Qwen callers,
Decide-style values the business works out (clinic). 12. **False-claim guard.** 13. "Yes, but" isn't a yes; a
plain yes can't be overruled to no; the `go_ahead` engine line and `_check_go_ahead`; Devanagari names romanized;
judge matches names by sound; the LLM's reading is stored in `step["read"]`; draft hardening (`flow_problems`,
re-draft). 14. A date's day isn't a number answer; English number words become numbers; **the engine is frozen**.
15. Voice-call mode in `m4/auto_calls.py` (persona caller, female Laghu voice, real listening path, interrupter cuts
in 1.8 s into every other question, report against 400/900 ms).

**Frozen** since Amendment 14: the engine, setup tool, simulator and judge. Any change needs a dated amendment and a
rerun of whatever it touches.

---

## 6. Where things stand right now: the judged run

| | Use case | Setup result |
| --- | --- | --- |
| A | **Sri Lakshmi Foods**: homemade snacks and sweets, phone orders and delivery (Bengaluru) | not OK after 5 repair rounds, 22.1 min, 9 requests. Last error: `line go_ahead: it comes with the engine; don't define it` |
| B | **GreenLeaf Terrace Plants**: plant nursery, outbound follow-up of earlier enquiries, records interest and a callback | not OK after 5 rounds, 12.9 min, 8 requests. Last error: the state after a no at the read-back (`fix_details`) must say `go_ahead`; it says its own `fix_prompt` |
| C | **QuickPrint Solutions**: printing and photocopy, qualifying bulk-print enquiries (18+ rule, company details, prohibited jobs, manager escalation above 2,000 pages, special paper, same-day or company quotation) | **in progress**: Abhay is answering the setup tool's 8 questions in the terminal |

`approve` refused A and B, so `agents\heldout_a.yaml` and `heldout_b.yaml` don't exist, and their simulation and
voice steps didn't run. **M5-1 is missed.**

**Diagnosis: one setup-tool bug, and not the engine.** In both cases the flow was otherwise fine:
- **A:** the `fix` state was wired correctly (`say: go_ahead`, yes → `confirm`, no → goodbye), but the line
  writer *also* wrote a `go_ahead` line, with the very wording the rule forbids ("do you want to change anything?
  yes to change, no to end"). The checker refuses engine lines defined in a spec, and repairs never removed it.
  Root cause: `lines_to_write` asks for every line the flow references, `go_ahead` included, even though the engine
  supplies it.
- **B:** the fix state used its own `fix_prompt` with roughly the right meaning, and five repair rounds never
  renamed it.
- Earlier rounds of A also hit "`ask_phone_bulk` reaches `schedule_callback`, which commits, without a yes": a
  callback note marked `commits: true`. B's `record_interest` and `record_callback_needed` were marked
  `commits: true` too.

### Answering C's questions (if he asks)

The setup tool asks up to 8 questions, worded fresh each run. Help him answer *only from the description* and
keep the agent small: the call only checks whether the job fits, and staff call back to finalise. No order, no
payment, no delivery date. Don't invent rules. In A and B his answers added first-time discounts, packet limits,
per-item minimums and 5 follow-up attempts, and each one became another branch for setup to get wrong. Topic
answers for QuickPrint, in brief:
- **Collect:** document type, pages, colour or black and white, single or double-sided, scanning or binding if
  needed, 18+ (yes/no, no ID). For a company: the company name and the authorised person's number.
- **Prices it may say:** black and white ₹2/side, colour ₹10/side, scan ₹5/page, spiral binding from ₹40;
  minimum 50 pages. No final total, discount or date.
- **Manager callback (no live transfer):** more than 2,000 pages, special paper, urgent same-day, a company
  quotation, unclear requirements, or a request for a person.
- **Prohibited jobs:** decline politely, thank and end. Under 18: explain, ask an adult to contact the shop, end.
- **Not on this call:** payment, discounts (none), delivery and turnaround, how files are sent, follow-up
  attempts. Time zone IST; hours Mon–Sat 9:30–7, closed Sunday.
- **Outcomes logged:** fits, manager callback, under 18, prohibited, not interested. Opt-out: apologise, say
  we won't call again, end.

Then: `python -m laghu_voice.setup approve m5\out\setup\heldout_c`. If it approves, run the simulation
(`python m5\simulate.py agents\heldout_c.yaml m5\use_cases\heldout_c.md --runs 2 --label judged`) and the voice
calls (server with `--tts laghu --dialog agent --agent-spec agents\heldout_c.yaml`, then
`python m4\auto_calls.py --spec agents\heldout_c.yaml --personas m5\out\sim\heldout_c\judged_personas.json`, then
`--report`). If it refuses, keep `m5\out\setup\heldout_c\` as the result. It will most likely fail the same way.

---

## 7. Next work, in order

### 7.1 Amendment 16: fix the setup bug (setup tool only, not the engine)

1. **Engine-owned lines are never written by the drafter.** `lines_to_write` skips every name in
   `defaults.yaml`'s lines, and `normalize` drops any spec line named like an engine-only line (at least
   `go_ahead`), deterministically, before the checker runs.
2. **The go-ahead state is wired in code.** In `normalize`, find the state reached by a no at a read-back before
   a commit. Set `say: go_ahead`, `expect: yes_no`, yes → the read-back state, no → a declined goodbye, and keep
   its `corrections`. The drafter shouldn't have to get this right. Update `guide.py` to match.
3. **Low-risk record tools aren't bookings.** Decide (and write the reason into the amendment) how a tool that
   only records a lead or callback note is treated, so it doesn't need commit confirmation. Options: a new tool
   flag such as `records: true` (no yes required; no done-claim wording allowed); a guide rule that such tools are
   `commits: false`; or keep commits but auto-insert the confirmation. Check the interaction with Amendment 12's
   rule "a generated spec with a claim line and no commit tool is an error" and with M5-3(a). Because this touches
   a safety rule, say so plainly in the amendment.
4. **Replay, offline, with no Groq:** load `m5/out/setup/heldout_a|b(|c)/spec.yaml`, run the new `normalize`
   and the checker, and expect 0 errors. Add them as test fixtures and tests (like the clinic replay tests).
5. **Regression:** full suite; loan typed calls 63/63, 0 safety; the gym spec. Then rerun setup on the dev use
   cases (`clinic.md`, `mba.md`) to see nothing broke. That costs Groq tokens.
6. Write Amendment 16 in `m5/DECISION_RULES.md`: dated, cause by cause, what changed, what was rerun.

### 7.2 The one allowed rerun
Three **new** held-out descriptions, written by another LLM or by Abhay, saved as files, never read by you until
the results are in. Any domain except loan, gym, MBA, clinic, snacks, plants or printing. A paragraph each, with
real-feeling facts. Then the full judged run per use case (setup → approve → 16 simulated calls → 2 voice calls →
report). It takes about 1.5M tokens, so 3–5 days on the free tier. Report both runs.

### 7.3 Backlog (after the rerun, or in parallel where it doesn't touch frozen code)
- **Cost report (read-only, safe now):** from the simulated-call logs, tokens per call and per agent turn,
  cache-hit rate, and ₹ per call and per minute at Groq paid prices, split by agent, caller and judge (only the
  agent's cost is what a customer pays). Later, after the run: log token usage per turn on live calls; if the
  prompt grows with history, cap it, measuring latency before and after.
- **Making agents changeable (the flow editor):** design mockup exists (Claude Design artifact, "Flow editor ·
  Sanjeevani Family Clinic", https://claude.ai/artifact/HfMXfGKVNTmkjq448w4Qu6). Build order:
  1. a backend API: load and save a spec as a graph, versions with diffs and rollback, the checker live on every
     save, rerun of chosen test callers;
  2. a "change it in English" box (reuses the repair step, re-checks, reruns affected callers);
  3. a line and fact editor with a play button per Hindi line, showing Devanagari, romanized and English;
  4. the block canvas (React Flow): Ask / Say / Decide / Confirm + act / Action / Hand over / End, variable chips
     `{var}`, Decide blocks with rules over variables, and display names for blocks that the engine ignores.
  Never use the editor on held-out use cases until their results are in.
- **Real tools and telephony:** generated agents use mock tools only; calls go over WebSocket. Both are gaps.
- **Browser mic "talk to it" screen** in the web UI; **Dot Matrix loaders** (`npx shadcn@latest add
  @dotmatrix/dotm-square-3 @dotmatrix/dotm-circular-20 @dotmatrix/dotm-square-18 @dotmatrix/dotm-3x3-1`).
- **Architecture doc**, with the real numbers, saying plainly that Hindi naturalness isn't measured.
- **Known engine issues (frozen, listed in Amendment 14):** the greeting is repeated after answering a question;
  a go-ahead "no need to change anything" wasn't understood once; awkward generated wording such as "कॉलर"
  ("caller"). Possible web test timing flake (seen once in about 6 runs). Unconfirmed whether the Devanagari-name
  fix explains clinic P1's "name not understood" (`step["read"]` will show it next time).
- **Vaani AI token-budget assignment** (github.com/Abhay-J-Kashyap/vaani-ai-assignment, free to reuse): pacing
  and quota handling already exist in `paced.py`, so don't rebuild that. If the assignment budgeted *context*
  (fitting a prompt into a token budget), it maps onto capping the runtime agent's prompt (cost report first).
  If it budgeted *quota*, keep it as a separate resume project. Read its README before deciding.

---

## 8. UI and design notes

- **Stack for laghu-voice:** React + Vite in `web/`, served by FastAPI (`laghu_voice/web`). He switched away from
  Rune for this project (Rune is his default elsewhere, but not here).
- **Pages:** landing hero (React Bits Noise + TechText, "Laghu" in solid black; Paper halftone photo made by
  `web/tools/halftone/shoot.py`); an index (FlowingMenu beside InfiniteSpiral KPI cards on grain-gradient cards,
  `web/tools/grains/shoot.py`, sprites from `web/tools/sprites/make_sprites.py`); the orchestration page
  (Grainient background): describe → questions → build and test (live steps, 8 test callers with
  pass/fail/cause, token bars) → approve. Everything is shown in Latin letters with English meanings.
- **Design work happens in the claude.ai chat** (wireframes, mockups, Claude Design artifacts). Claude Code
  implements them.

---

## 9. Job-search context (why the README matters)

- README rewritten on 20 Dec 2026 for interviewers and his Loom video: the pitch, the three layers, a measured
  results table with the misses shown, quick start, setup from a description, a flow-editor section marked
  "design, not built yet", known limits, layout and protocol, and the probes folded into a collapsible
  section. Images in `docs/images/`. Its judged-run row says "in progress". Update it with real results.
- Resume bullet placeholders still to fill once measured: latency, pass rate, number of use cases. Don't claim
  anything unmeasured. His other projects (separate repos): the Voice Onboarding Agent (built with Sarvam; its
  backend is the loan agent's backend), Laghu TTS, a from-scratch LLM, SC-HINet, the Lyric Lite benchmark, and
  an embedding model.

---

## 10. Command cheat sheet

```powershell
cd "C:\Users\Abhay JK\Downloads\laghu-voice\laghu-voice"
.\.venv\Scripts\Activate.ps1
$env:GROQ_API_KEY = "gsk_..."
$env:CALLER_MODEL = "qwen/qwen3.8-27b"

python -m pytest -q                                              # 271 passed, 8 skipped
python m4\run_dialog_eval.py --llm scripted                      # loan regression (backend running)

python -m laghu_voice.setup m5\use_cases\<name>.md               # setup (asks up to 8 questions)
python -m laghu_voice.setup approve m5\out\setup\<name>          # refused if the checker finds errors
python m5\simulate.py agents\<name>.yaml m5\use_cases\<name>.md --runs 2 --label judged   # resumable

python -m laghu_voice.server --tts laghu --dialog agent --agent-spec agents\<name>.yaml   # terminal 1
python m4\auto_calls.py --spec agents\<name>.yaml --personas m5\out\sim\<name>\judged_personas.json
python m4\auto_calls.py --report

python -m laghu_voice.web                                        # UI at http://localhost:8000
python clients\cli\client.py --mic                               # talk to the running agent (headphones)
```
