"""The automated caller of Milestone 4 part B (m4/auto_calls.py), over a real WebSocket against the full server
loop: a tone stands in for the caller's voice, and the stub STT returns the line the caller is saying."""
import asyncio
import importlib.util
from pathlib import Path

import numpy as np
from fake_backend import FakeBackend
from test_agent import RAJESH_NAME, Scripted
from websockets.asyncio.server import serve

from laghu_voice.audio.vad import EnergyVAD
from laghu_voice.config import Settings
from laghu_voice.dialog.backend import BackendClient
from laghu_voice.dialog.llm import DialogLLM  # noqa: F401  (the handler builds it)
from laghu_voice.dialog.spec import load_spec
from laghu_voice.orchestrator.listener import ListenModels
from laghu_voice.services.stt_indic import STTBase
from laghu_voice.services.tts_stub import StubTTS
from laghu_voice.transport.ws_server import DialogDeps, make_handler

ROOT = Path(__file__).resolve().parents[1]
_s = importlib.util.spec_from_file_location("auto_calls", ROOT / "m4" / "auto_calls.py")
auto = importlib.util.module_from_spec(_s)
_s.loader.exec_module(auto)


class LineSTT(STTBase):
    """Whatever the caller is saying right now."""
    def __init__(self):
        super().__init__()
        self.line = ""

    def transcribe(self, audio):
        return self.line if len(audio) >= 1600 else ""


class ToneVoice:
    async def say(self, text):
        t = np.arange(int(16000 * min(2.0, 0.3 + 0.02 * len(text)))) / 16000
        return (0.3 * 32767 * np.sin(2 * np.pi * 220 * t)).astype(np.int16)


async def test_the_automated_caller_completes_l1(tmp_path):
    settings = Settings()
    settings.trace_dir = tmp_path
    settings.dialog = "agent"
    fb = FakeBackend()
    stt = LineSTT()
    spec = load_spec(ROOT / "agents" / "loan_onboarding.yaml")
    deps = DialogDeps(spec, BackendClient("http://fake", "k", transport=fb.transport()), Scripted(RAJESH_NAME))
    handler = make_handler(StubTTS(first_audio_ms=2, rtf=50, ms_per_char=8), settings,
                           listen=ListenModels(EnergyVAD(), stt, None), dialog=deps)
    log = []

    def heard(text):
        stt.line = text
    async with serve(handler, "127.0.0.1", 0) as srv:
        url = f"ws://127.0.0.1:{srv.sockets[0].getsockname()[1]}"
        st = await asyncio.wait_for(auto.call(url, auto.SCRIPTS["L1"], ToneVoice(), log, on_line=heard), 120)
    assert st["end"] == "completed", "\n".join(log)
    s = next(iter(fb.sessions.values()))
    assert s["state"] == "completed" and s["consents"] == [True]
    assert st["said"] == 11                   # one answer per question: nothing was asked twice


# ---------------------------------------------------------------------- Milestone 5: the persona writes the lines
async def test_a_persona_call_through_the_whole_server():
    """The persona LLM's lines (here scripted), spoken and heard, on a generated spec with mock tools: the call
    books, and the persona sees what the agent said."""
    from test_setup import CLINIC_SPEC_C, Lines, Reads

    from laghu_voice.setup.simulate import Caller, Persona
    settings = Settings()
    settings.dialog = "agent"
    stt = LineSTT()
    spec = load_spec(CLINIC_SPEC_C, generated=True)
    agent_llm = Reads({"अमित शर्मा": {"intent": "answer", "name": "Amit Sharma", "name_hi": "अमित शर्मा"}})
    deps = DialogDeps(spec, None, agent_llm)
    handler = make_handler(StubTTS(first_audio_ms=2, rtf=50, ms_per_char=8), settings,
                           listen=ListenModels(EnergyVAD(), stt, None), dialog=deps)
    said = ["जी हाँ", "अमित शर्मा", "तीस साल", "सामान्य समस्या है", "परसों सुबह", "हाँ बुक कर दीजिए"]
    caller_llm = Lines(said)
    p = Persona("P1", "cooperative", "success", "Answer plainly.", "Amit Sharma",
                {"name": "Amit Sharma", "age": 30, "problem": "general", "appointment_time": {"days": 2, "part": "morning"}})
    lines = auto.PersonaLines(Caller(caller_llm, spec, p))
    log = []

    def heard(text):
        stt.line = text
    async with serve(handler, "127.0.0.1", 0) as srv:
        url = f"ws://127.0.0.1:{srv.sockets[0].getsockname()[1]}"
        st = await asyncio.wait_for(auto.call(url, lines, ToneVoice(), log, on_line=heard), 120)
    assert st["end"] == "booked", "\n".join(log)
    assert [t for w, t in st["transcript"] if w == "caller"] == said
    assert lines.transcript[0].startswith("Agent: ") and "संजीवनी" in lines.transcript[0]   # it heard the greeting


async def test_the_interrupter_cuts_in_on_every_other_question():
    class Echo:
        async def say(self, transcript):
            return "हाँ"
    lines = auto.PersonaLines(Echo(), interrupter=True)
    assert lines.cut_in({"asked": 1}) and not lines.cut_in({"asked": 2})
    await lines.next({"asked": 1}, ["कृपया रोगी का नाम बताइए।"], cut=True)
    assert lines.transcript[0].endswith("…") and len(lines.transcript[0]) < len("Agent: कृपया रोगी का नाम बताइए।")
    assert not auto.PersonaLines(Echo()).cut_in({"asked": 1})


def test_the_voice_report_gives_outcomes_and_latency(tmp_path, capsys):
    import json
    rows = [{"use_case": "a", "persona": "P1", "kind": "cooperative", "expected": "success", "end": "booked",
             "outcome": "success", "ok": True, "caller_turns": 6, "cut_ins": 0, "reasks": 0,
             "turns": [{"turn_end_to_first_audio": ms} for ms in (300, 350, 420)]},
            {"use_case": "a", "persona": "P6", "kind": "interrupter", "expected": "success", "end": "transferred",
             "outcome": "transferred", "ok": False, "caller_turns": 9, "cut_ins": 3, "reasks": 2,
             "turns": [{"turn_end_to_first_audio": ms} for ms in (380, 950)]}]
    f = tmp_path / "calls.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    auto.report(f)
    out = capsys.readouterr().out
    assert "outcome as expected: 1/2" in out and "BAD a P6 (interrupter)" in out
    assert "5 turns: p50 380 ms (within 400), p95 950 ms (over 900)" in out
