# laghu-voice

A Hindi voice-agent platform built from scratch around **Laghu TTS 7M Hindi**, my own speech model. Describe a
phone call in plain English. The platform asks what's missing, writes the agent, checks it against about 40
rules, tests it with eight simulated callers, and gives you a review in English to approve. The approved agent
runs in real time: it listens, speaks Laghu's voice and can be interrupted.

No Pipecat or LiveKit: the audio pipeline, turn-taking, barge-in and dialog engine are all written here.

![Landing page](docs/images/hero-page.png)

## What's in it

**A real-time voice runtime.** Laghu streams speech out sentence by sentence, paced in real time. On the way in,
Silero VAD, Smart Turn v3.2 and IndicConformer 120M handle listening, end-of-turn detection and Hindi speech to
text. If the caller talks over the agent, its volume drops at once, and after 250 ms of speech the agent stops
and listens. A short "haan" counts as a backchannel and doesn't interrupt. Every turn is traced to JSONL with
its timings.

**A dialog engine that doesn't depend on the use case.** An agent is one YAML spec: what to ask for (typed slots),
the flow (states), tools (HTTP or mock), facts it may state, and its lines. The engine tries rules first and
asks the LLM only when the rules can't decide. Some things are guaranteed by code, not left to the prompt:
- a tool that books or pays never runs without a yes to the question just before it;
- the agent never says it has booked something until the tool has confirmed it;
- it never says a number that isn't in the facts, the tools' answers or the caller's own words;
- every LLM-written sentence is checked before Laghu says it, and a fixed fallback line is said if a check fails.

**Setup from a description.** The setup tool turns a plain-English use case into a spec. A drafter writes it, a
checker validates it (with up to 5 repair rounds), eight simulated callers test it, and a judge written in code
scores the calls. Then it writes a review in English, and a person approves the agent before it goes live. The
same flow runs in the browser.

![Agent index](docs/images/index.png)

## Measured results

Each milestone's rules were written down before it ran (`m*/DECISION_RULES.md`), and the results go there too,
including the misses.

| What | Result | Target |
| --- | --- | --- |
| Laghu: time to first audio (Milestone 1) | 34 ms | |
| Barge-in: server-side stop (Milestone 1) | 0.22 ms, no stale audio after a stop | |
| End of speech to transcript, p95 (Milestone 2) | 487 ms: **missed** | 400 ms |
| End of speech to end of turn (Milestone 2) | p50 364 ms, p95 425 ms | reported |
| Transcript latency with barge-in on, p95 (Milestone 3) | 408 ms (p50 306 ms): **missed** | 400 ms |
| Barge-in trials stopped (Milestone 3) | 20 of 20, 0 stale frames | all |
| Speech start to stop, p95 (Milestone 3) | 585 ms: **missed** | 400 ms |
| Backchannels that wrongly interrupted (Milestone 3) | 6 of 20: **missed** | at most 2 |
| Loan onboarding, typed calls against the real backend | 63 of 63, 0 safety violations | all |
| Setup on 3 held-out use cases the tool never saw (Milestone 5) | in progress | see `m5/DECISION_RULES.md` |
| Test suite | 271 passed, 8 skipped (they need models not downloaded) | |

## Quick start (Windows PowerShell)

```powershell
cd laghu-voice
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts\get_laghu.py            # Laghu from Hugging Face (Abhay2310/laghu-tts-7m-hindi), about 31 MB
python scripts\get_listen_models.py    # Silero VAD, Smart Turn, IndicConformer 120M, about 490 MB
$env:GROQ_API_KEY = "gsk_..."          # the LLMs run on Groq
python -m pytest -q                    # 271 passed
```

The models go in `vendor\`, which is never committed. The server runs Laghu's own streaming runtime and text
frontend (₹ amounts, OTPs, dates), so the code files are downloaded along with the weights.

## Talk to an agent

Use headphones, because talking over the agent interrupts it, and a speaker next to the mic would make it
interrupt itself. With a speaker, add `--half-duplex` to the server.

```powershell
# terminal 1: the gym agent (mock tools, needs only GROQ_API_KEY)
python -m laghu_voice.server --tts laghu --dialog agent --agent-spec agents\gym_onboarding.yaml
# terminal 2
python clients\cli\client.py --mic
```

`m4\gym_test_calls.md` has seven test calls aimed at the gym agent's edge cases. Without a mic, start the client
without `--mic` and send a recording with `/wav <file.wav>`, or type Hindi. Useful server options:
`--tts stub` (no model, a tone with Laghu's timing), `--listen stub`, `--no-turn-model` (end turns after 700 ms of
silence), `--barge-in-ms 250`.

| Agent | Tools |
| --- | --- |
| `agents/loan_onboarding.yaml` | the Voice Onboarding Agent backend (OTP, PAN, loan details) |
| `agents/gym_onboarding.yaml` | mock answers in the spec, no backend |
| any agent made by the setup tool | mock answers |

## Set up an agent from a description

```powershell
python -m laghu_voice.setup m5\use_cases\clinic.md        # answer its questions, then wait 15-25 minutes
# read m5\out\setup\clinic\review.md, then:
python -m laghu_voice.setup approve m5\out\setup\clinic   # refused if the checker still finds errors
python m5\simulate.py agents\clinic.yaml m5\use_cases\clinic.md   # fresh simulated callers
```

Nobody edits the YAML: setup either produces a spec that passes the checker or reports what it couldn't fix.

Models (Groq): `openai/gpt-oss-120b` writes the spec (`SETUP_MODEL`), `openai/gpt-oss-20b` is the agent, and the
simulated callers run on the model in `CALLER_MODEL`. Requests are paced to Groq's free-tier limits. At a daily
limit, the run stops cleanly and the same command resumes it.

### In the browser

```powershell
python -m laghu_voice.web      # http://localhost:8000
```

Describe the call, answer the questions, and watch the drafting, checking and the eight test calls live. Each
failed call is labelled with its likely cause: the spec, the engine, the test caller or the judge. Every line
and transcript is shown in Latin letters with its English meaning, so you can review an agent without reading
Devanagari. Then approve it. Runs started from the command line show up here too.

To change the page, you need Node.js:

```powershell
cd web
npm install
npm run dev      # http://localhost:5173, with python -m laghu_voice.web running for the API
npm run build    # writes web\dist, which python -m laghu_voice.web serves
```

### Voice tests of a generated agent

`m4\auto_calls.py` runs simulated callers over real audio. Laghu speaks the caller's lines through the full
listening path, so mishearings and timing reach the agent just as they would on a real line. The interrupter
caller talks over the agent on every other question.

```powershell
python -m laghu_voice.server --tts laghu --dialog agent --agent-spec agents\clinic.yaml    # terminal 1
python m4\auto_calls.py --spec agents\clinic.yaml --personas m5\out\sim\clinic\dev_personas.json
python m4\auto_calls.py --report     # outcomes, and turn end to first audio p50/p95
```

## Next: the flow editor (design, not built yet)

![Flow editor design](docs/images/flow-editor.png)

A way to change an agent after setup. The call flow is shown as blocks: Ask, Say, Decide, Confirm + act, Hand
over and End. Variables pulled from the description appear as chips, and a Decide block routes on them (for
example, which doctor based on the problem and the patient's age). The checker runs on every change, and a
change can also be typed in plain English. Every edit goes through the same checker as setup.

## Known limits

- Hindi only, with one agent voice.
- Calls run over a WebSocket client, not a phone line.
- Agents made by the setup tool use mock tools only.
- The listening and barge-in targets above were missed, and the numbers are recorded as measured.
- Nothing measures how natural the Hindi sounds. That needs native speakers listening.

## Layout

```
laghu_voice/
  server.py              python -m laghu_voice.server
  orchestrator/          one call: segmenter -> TTS -> real-time pacer; listener; floor control and barge-in
  audio/                 Silero VAD, Smart Turn, Whisper log-mel features in NumPy
  dialog/
    agent.py             the engine: rules first, LLM second, transitions, tools, streamed replies
    spec.py              loads and checks agent specs (the checker)
    slots.py, hindi.py   reading names, numbers, dates, amounts, PAN and choices from spoken Hindi
    guard.py             checks on every LLM-written sentence and on everything spoken
    defaults.yaml        the engine's own lines and handlers (repeat, silence, transfer, go-ahead)
    llm.py, tools.py, backend.py, runner.py
  setup/
    tool.py              drafter, checker and repair loop, review, approve
    simulate.py          simulated callers and the judge
    guide.py             how to write a spec, for the drafter
  services/              Laghu TTS, IndicConformer STT, OpenAI-compatible LLM client, Groq pacing
  text/                  sentence cuts, Laghu text prep, banking words, romanization
  transport/ws_server.py WebSocket protocol
  web/                   the browser UI's API (FastAPI)
  obs/trace.py           per-turn JSONL traces
web/                     the browser UI (React, Vite)
clients/cli/client.py    terminal client
agents/                  agent specs
m0/ m2/ m3/ m4/ m5/      each milestone's decision rules, probes and evals
tests/                   pytest suite
```

## Protocol (WebSocket: JSON control, binary audio)

Client to server: `say`, `text` (a typed caller turn), `interrupt`, `playback` (segment id and samples played),
`hangup`. Binary: microphone PCM16, 16 kHz mono, sent continuously, silence included.

Server to client: `ready`, `segment_start`, `flush`, `turn_trace`, `vad`, `user_turn`, `duck`, `unduck`,
`barge_in`, `dialog`, `end_call`, `error`. Binary: `uint32 epoch, uint32 segment_id` (little-endian), then PCM16
mono 24 kHz. The client drops audio from any epoch older than the last flush, so nothing stale plays after an
interruption.

<details>
<summary>Re-running the milestone probes</summary>

Each probe's rules are in its `DECISION_RULES.md` and were committed before it ran.

```powershell
# Milestone 0: Groq latency, Laghu clause vs sentence timing, IndicConformer CER
python m0\probe_groq.py --yes
python m0\probe_laghu.py
python -m pip install -r m0\requirements-m0.txt
python m0\probe_stt.py --groq-whisper

# Milestone 2: 30 clips streamed into the listener in real time
python m2\probe_listen.py

# Milestone 3: barge-in trials
python m3\probe_bargein.py

# Milestone 4: typed loan calls against the backend, with a scripted LLM stand-in
python m4\run_dialog_eval.py --llm scripted
```

</details>
