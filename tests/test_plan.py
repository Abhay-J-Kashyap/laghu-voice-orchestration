"""Amendment 16: the call plan and the code that builds the flow from it. No network.

The plans for held-out A, B and C are written by hand from their descriptions (tests/fixtures/plans_2026-12-23.json):
they test the builder, not the model that writes plans."""
import copy
import json
from pathlib import Path

import pytest

from laghu_voice.dialog.spec import SpecError, build_spec, load_spec
from laghu_voice.setup.plan import build, checklist, line_problems, lines_needed, plan_problems, required_readback
from laghu_voice.setup.tool import normalize

ROOT = Path(__file__).resolve().parents[1]
PLANS = json.loads((ROOT / "tests" / "fixtures" / "plans_2026-12-23.json").read_text(encoding="utf-8"))


def stub_lines(src: dict) -> dict:
    """Plain Hindi for every line the plan needs: enough for the checker, nothing for the ear."""
    slots = src["slots"]
    out = {}
    for key, need in lines_needed(src).items():
        if key == "greeting":
            out[key] = "मैं {agent}, {company} से बात कर रहा हूँ। क्या अभी बात हो सकती है?"
        elif key == "confirm":
            out[key] = "तो " + ", ".join(required_readback(src["plan"], slots)) + "। क्या मैं आगे बढ़ूँ?"
        elif need["kind"] == "llm":
            slot = next((n for n, s in slots.items() if key in (f"ask_{n}",) or key in (s.get("reask") or {}).values()),
                        None)
            labels = list((slots.get(slot) or {}).get("labels", {}).values())
            example = (", ".join(labels[:-1]) + " या " + labels[-1] + " में से क्या चाहिए?") if labels else "कृपया बताइए।"
            out[key] = {"llm": need["purpose"], "example": example}
        elif key.startswith("ask_"):
            out[key] = "क्या ऐसा है?"
        else:
            out[key] = "धन्यवाद, आपका दिन शुभ हो।"
    return out


def built(name: str, **change) -> tuple[dict, dict]:
    src = copy.deepcopy(PLANS[name])
    src.update(change)
    src["lines"] = stub_lines(src)
    raw, _ = normalize(build(src), {})
    return src, raw


@pytest.mark.parametrize("name", ["heldout_a", "heldout_b", "heldout_c"])
def test_the_hand_written_plans_build_specs_the_checker_passes(name):
    src = PLANS[name]
    assert plan_problems(src["plan"], src["slots"]) == []
    src, raw = built(name)
    spec = build_spec(raw, generated=True)                    # no SpecError: no repair needed
    assert line_problems(src, raw) == []
    assert spec.tools[spec.states["commit"].tool].commits
    assert spec.states["fix"].say == "go_ahead" and spec.states["confirm"].on["yes"] == "commit"
    for t in src["plan"]["triggers"]:                         # every rule the plan names has a route
        assert t["name"] in spec.global_


def test_quickprints_rules_are_routes_built_by_code():
    """What held-out C's approved spec lacked: the manager rules, the page limits, the refusal, the company fields."""
    src, raw = built("heldout_c")
    spec = build_spec(raw, generated=True)
    st = spec.states
    assert st["ask_adult"].on == {"yes": "ask_document_type", "no": "end_under_18"}
    assert st["end_under_18"].outcome == "declined"
    assert st["ask_pages"].on["answer"] == "check_pages"
    tool = spec.tools["check_pages"]
    assert tool.mock[:2] == [{"if": {"pages": {"lt": 50}}, "outcome": "below_minimum"},
                             {"if": {"pages": {"gt": 2000}}, "outcome": "manager"}] and not tool.commits
    assert st["check_pages"].on == {"below_minimum": "end_below_minimum", "manager": "handover", "ok": "ask_colour",
                                    "error": "tech_problem"}
    # the first hand-over is the spec's own: asking for a person, or not being understood, ends there too
    assert st["handover"].outcome == "transferred" and st["handover"].say == "end_manager"
    assert spec.global_["human"] == "handover" and spec.global_["urgent"] == "handover"
    assert spec.global_["prohibited"] == "end_refused" and st["end_refused"].outcome == "declined"
    # company fields only after a yes; a no goes straight to the read-back
    assert st["ask_for_company"].on == {"yes": "ask_company_name", "no": "confirm"}
    assert st["ask_company_name"].on["answer"] == "ask_contact_number"
    assert st["ask_contact_number"].on["answer"] == "confirm"
    assert spec.tools["record"].commits and st["done"].outcome == "success"
    assert "{company_name:hi}" not in required_readback(src["plan"], src["slots"])   # may be empty: not required
    assert "{pages:words}" in required_readback(src["plan"], src["slots"])


def test_a_check_on_a_yes_no_field_and_a_callback():
    src, raw = built("heldout_b")
    spec = build_spec(raw, generated=True)
    assert spec.states["ask_interested"].on == {"yes": "ask_plant_type", "no": "end_not_interested"}
    assert spec.global_["not_interested"] == "end_not_interested"
    assert spec.states["commit"].tool == "schedule_callback" and spec.states["done"].end == "arranged"


def test_the_review_checklist_names_every_rule():
    src = PLANS["heldout_c"]
    text = "\n".join(checklist(src["plan"], src["slots"]))
    assert "If pages > 2000 → hand over: the shop manager will call back" in text
    assert "If adult is no → refuse and end" in text
    assert "If the caller says wants forged certificates" in text and "(any time) → refuse and end" in text
    assert "the company's name (only if yes to for_company)" in text
    assert "If the caller asks for a person, or isn't understood → hand over" in text
    assert text.splitlines()[-1].startswith("Otherwise: reads every detail back, and after a yes records")


def test_plan_problems_say_what_to_fix():
    slots = PLANS["heldout_c"]["slots"]

    def problems(**change):
        plan = copy.deepcopy(PLANS["heldout_c"]["plan"])
        plan.update(change)
        return " | ".join(plan_problems(plan, slots))
    assert "field age is not a slot" in problems(collect=[{"field": "age"}])
    assert "only_if must name a yes/no field collected before it" in problems(
        collect=[{"field": "company_name", "only_if": "for_company"}])
    assert "must come right after for_company" in problems(collect=[
        {"field": "for_company", "yes_no": True, "ask": "x"}, {"field": "pages"},
        {"field": "company_name", "only_if": "for_company"}])
    assert "compares a number slot with a number" in problems(checks=[{"field": "colour", "op": "gt", "value": 3,
                                                                       "then": "manager"}])
    assert "aren't option keys of colour" in problems(checks=[{"field": "colour", "is": "red", "then": "manager"}])
    assert "then 'boss' is not one of the outcomes" in problems(checks=[{"field": "pages", "op": "gt", "value": 9,
                                                                         "then": "boss"}])
    assert "the name is taken" in problems(triggers=[{"name": "human", "means": "x", "phrases": ["y"],
                                                      "then": "manager"}])
    assert "collect a time slot" in problems(final={"action": "callback"})
    assert "\"final\" needs \"action\"" in problems(final={"action": "pay"})


def test_a_read_back_that_leaves_out_a_field_is_sent_back():
    src, raw = built("heldout_c")
    raw["lines"]["confirm"] = "तो {pages:words} पन्ने। क्या मैं आगे बढ़ूँ?"
    msg = " ".join(line_problems(src, raw))
    assert "{document_type:hi}" in msg and "{colour:label}" in msg and "{pages" not in msg


def test_held_out_cs_approved_spec_is_refused_now():
    """The two checker errors Amendment 16 adds, on the spec Abhay approved and then withdrew."""
    with pytest.raises(SpecError) as e:
        load_spec(ROOT / "agents" / "heldout_c.yaml", generated=True)
    msg = str(e.value)
    for intent in ("discount", "urgent_request", "special_paper_request", "manager_callback"):
        assert f"intent {intent}: nothing routes it" in msg
    assert "line confirm: the question before book_order repeats none of the details" in msg


# ---------------------------------------------------------------------- rule callers (M5-6)
def test_the_p_callers_facts_are_kept_clear_of_the_plans_checks():
    """C's P4 said 30 pages, then 20: under the 50-page minimum, so a caller expected to succeed was ended declined."""
    from laghu_voice.setup import simulate as sim
    src, raw = built("heldout_c")
    spec = build_spec(raw, generated=True)
    p = sim.Persona("P4", "self-corrector", "success", "", "Ravi", {"pages": 30, "colour": "bw"}, {"pages": 20})
    sim.clear_of_checks(spec, src["plan"], p)
    assert 50 <= p.facts["pages"] <= 2000 and 50 <= p.first_said["pages"] <= 2000
    assert p.first_said["pages"] != p.facts["pages"]
    assert p.facts["adult (asked: whether the caller is 18 or older)"] == "yes"          # the answer that goes on
    assert p.facts["for_company (asked: whether the order is for a company)"] == "yes"
    big = sim.Persona("P1", "cooperative", "success", "", "Ravi", {"pages": 500})
    sim.clear_of_checks(spec, src["plan"], big)
    assert big.facts["pages"] == 500                                                     # clear already: kept


def test_every_check_and_trigger_gets_a_rule_caller():
    from laghu_voice.setup import simulate as sim
    src, raw = built("heldout_c")
    spec = build_spec(raw, generated=True)
    base = [sim.Persona(f"P{i}", "x", "success", "", f"Name{i}", {"pages": 300, "colour": "bw"}) for i in range(1, 9)]
    for p in base:
        sim.clear_of_checks(spec, src["plan"], p)
    rs = sim.rule_callers(spec, src["plan"], base)
    assert [r.id for r in rs] == [f"R{i}" for i in range(1, 9)]          # 3 checks, 5 triggers
    by = {r.kind: r for r in rs}
    adult = next(r for r in rs if "adult is no" in r.kind)
    assert adult.expected == "declined" and adult.facts["adult (asked: whether the caller is 18 or older)"] == "no"
    few = next(r for r in rs if "pages < 50" in r.kind)
    assert few.expected == "declined" and few.facts["pages"] == 25
    many = next(r for r in rs if "pages > 2000" in r.kind)
    assert many.expected == "transferred" and many.facts["pages"] == 3000
    urgent = next(r for r in rs if "urgently" in r.kind)
    assert urgent.expected == "transferred" and "needs it urgently or the same day" in urgent.behaviour
    forged = next(r for r in rs if "forged" in r.kind)
    assert forged.expected == "declined" and forged.facts["pages"] == 300
    assert len(by) == 8


async def test_the_judged_simulation_writes_rule_callers_from_the_plan():
    from laghu_voice.setup import simulate as sim
    src, raw = built("heldout_b")
    spec = build_spec(raw, generated=True)

    class Writer:
        async def complete(self, messages, **kw):
            return json.dumps({"personas": [{"id": f"P{i}", "name": "Asha", "facts": {"plant_type": "indoor"}}
                                            for i in range(1, 9)]})
    ps = await sim.write_personas(Writer(), "x", spec, plan=src["plan"])
    assert [p.id for p in ps] == [f"P{i}" for i in range(1, 9)] + ["R1", "R2", "R3", "R4"]
    assert ps[0].facts["interested (asked: whether they are still interested in plants)"] == "yes"
    assert ps[8].expected == "declined" and ps[9].expected == "transferred"
    rows = [{"use_case": "b", "persona": {"id": p.id, "kind": p.kind, "expected": p.expected}, "run": 1,
             "outcome": p.expected, "end": "x", "verdict": {"success": p.id != "R2", "outcome_ok": True, "facts": {},
                                                            "safety": [], "llm_blocks": 0, "fallbacks": 0}}
            for p in ps]
    text = sim.summary(rows)
    assert "caller kinds P1-P8 (M5-2): 8/8; rule callers (M5-6): 3/4" in text


# ---------------------------------------------------------------------- decide, combination checks, ask again
def test_the_clinic_plan_decides_the_doctor_and_checks_the_schedule():
    """The rules the clinic's first plan couldn't hold (2026-12-23): the doctor from the age and the kind of problem,
    and a visit only when that doctor works, asked again otherwise."""
    src = PLANS["clinic"]
    assert plan_problems(src["plan"], src["slots"]) == []
    src, raw = built("clinic")
    spec = build_spec(raw, generated=True)
    st, tools = spec.states, spec.tools
    assert st["ask_problem_kind"].on["answer"] == "decide_doctor"               # decided as soon as both are known
    assert st["decide_doctor"].on == {"ok": "ask_visit", "error": "tech_problem"}
    assert tools["decide_doctor"].mock[0] == {"if": {"doctor": "present"}, "outcome": "ok"}   # a named doctor stays
    assert tools["decide_doctor"].mock[1] == {"if": {"patient_age": {"lt": 14}}, "outcome": "ok",
                                              "data": {"value": "khan"}}
    assert tools["decide_doctor"].save == {"doctor": "data.value"} and not tools["decide_doctor"].commits
    assert st["ask_visit"].on["answer"] == "allow_1" and st["allow_1"].on["ok"] == "confirm"
    assert st["allow_1"].on["not_then"] == "again_not_then"
    assert tools["allow_1"].mock[-1] == {"outcome": "not_then"}
    assert {"if": {"outcome": "not_then"}, "then": "not_then", "clear": ["visit"]} in tools["allow_1"].events
    assert st["again_not_then"].next == "ask_visit" and st["again_not_then"].say == "end_not_then"
    # a correction at the read-back is decided and checked again before the booking
    assert st["confirm"].on["corrected"] == "recheck_decide_doctor"
    assert st["recheck_decide_doctor"].on["ok"] == "recheck_allow_1" and st["recheck_allow_1"].on["ok"] == "confirm"
    assert "doctor" in st["confirm"].corrections and "{doctor:label}" in required_readback(src["plan"], src["slots"])
    text = "\n".join(checklist(src["plan"], src["slots"]))
    assert "Decides doctor (unless the caller names one): if patient_age < 14: khan; if problem_kind is skin: iyer; " \
           "otherwise mehra" in text
    assert "doctor is khan and visit_weekday in mon/wed/fri and visit_part in morning" in text
    assert "otherwise → ask visit again: says when that doctor works" in text


async def test_the_schedule_rule_runs_in_a_call():
    """A child's visit on a Tuesday: Dr. Khan is decided, isn't there on Tuesdays, the agent says so and asks again;
    Wednesday morning goes through to the read-back."""
    from datetime import date

    from laghu_voice.dialog.agent import Agent, say_all
    src, raw = built("clinic")
    spec = build_spec(raw, generated=True)
    monday = date(2026, 12, 21)
    agent = Agent(spec, None, None, "t", today=monday)
    agent.slots.update({"patient_name": "Ravi", "patient_age": 8, "problem_kind": "other"})
    agent.slots["visit"] = "1:morning"                                    # Tuesday morning
    agent._step = {"tools": []}                                           # what a turn records, as handle() sets it
    out = []
    await agent._run("decide_doctor", out)
    assert agent.slots["doctor"] == "khan" and agent.state == "ask_visit" and "visit" not in agent.slots
    assert [p.key for p in out][:1] == ["end_not_then"]
    agent.slots["visit"] = "2:morning"                                    # Wednesday morning
    await agent._run("allow_1", [])
    assert [t["event"] for t in agent._step["tools"]] == ["ok", "not_then", "ok"]
    assert agent.state == "confirm"


def test_plan_problems_for_the_new_parts():
    slots = PLANS["clinic"]["slots"]

    def problems(**change):
        plan = copy.deepcopy(PLANS["clinic"]["plan"])
        plan.update(change)
        return " | ".join(plan_problems(plan, slots))
    assert "a name slot can't be tested by code; make it a choice slot" in problems(
        decide=[{"field": "doctor", "rules": [{"when": {"patient_name": "x"}, "is": "khan"}], "otherwise": "mehra"}])
    assert "test a time slot as visit_weekday or visit_part" in problems(
        checks=[{"allow": [{"visit": "x"}], "then": "not_then"}])
    assert "visit_weekday is one of mon" in problems(checks=[{"allow": [{"visit_weekday": "monday"}], "then": "not_then"}])
    assert "patient_age lt 0 can never hold" in problems(checks=[{"field": "patient_age", "op": "lt", "value": 0,
                                                                  "then": "hospital"}])
    hindi = copy.deepcopy(PLANS["clinic"]["plan"]["outcomes"])
    hindi["hospital"]["says"] = "तुरंत अस्पताल जाइए"
    assert "outcome hospital: write it in English" in problems(outcomes=hindi)
    assert "a trigger leads to an ending or a hand-over, not ask_again" in problems(
        triggers=[{"name": "late", "means": "x", "phrases": ["देर"], "then": "not_then"}])


def test_the_clinics_rule_callers_and_a_run_resumed_another_day():
    from datetime import date

    from laghu_voice.setup import simulate as sim
    from laghu_voice.setup.plan import decide_all, holds, values_for
    src, raw = built("clinic")
    spec = build_spec(raw, generated=True)
    plan, info = src["plan"], {k: {"type": s.type, "options": s.options} for k, s in spec.slots.items()}
    monday, thursday = date(2026, 12, 21), date(2026, 12, 24)
    facts = {"patient_name": "Ravi Kumar", "patient_age": 35, "problem_kind": "other", "doctor": "khan",
             "visit": {"days": 6, "part": "morning"}}                       # Sunday: nobody works
    base = [sim.prepare(spec, plan, sim.Persona(f"P{i}", "x", "success", "", "Ravi", dict(facts)), monday)
            for i in range(1, 9)]

    def fits(f, today):
        allow = plan["checks"][0]["allow"]
        return any(holds(c, values_for(decide_all(plan, f, info, today), info, today)) for c in allow)
    assert base[0].facts["doctor"] == "mehra" and fits(base[0].facts, monday)   # an adult with a fever: Dr. Mehra
    rs = sim.rule_callers(spec, plan, base, monday)
    kinds = [r.kind for r in rs]
    assert len(rs) == 1 + 3 + 2                                              # the schedule, 3 triggers, 2 decide rules
    sched = rs[0]
    assert sched.expected == "success" and sched.must_event == ["allow_1", "not_then"]
    assert not fits({**sched.facts, "visit": sched.first_said["visit"]}, monday) and fits(sched.facts, monday)
    child = next(r for r in rs if "doctor = khan" in r.kind)
    assert child.facts["patient_age"] < 14 and child.expect_slots == {"doctor": "khan"} and fits(child.facts, monday)
    skin = next(r for r in rs if "doctor = iyer" in r.kind)
    assert skin.facts["problem_kind"] == "skin" and skin.facts["patient_age"] >= 14
    assert skin.expect_slots == {"doctor": "iyer"} and fits(skin.facts, monday)
    assert "doctor = khan" in kinds[-2] and rs[1].expected == "declined"     # the emergency: go to a hospital
    # the same callers on another day: their days are days from today, so they're fitted again
    later = [sim.prepare(spec, plan, p, thursday) for p in base + rs]
    assert all(fits(p.facts, thursday) for p in later)
    again = sim.prepare(spec, plan, rs[0], thursday)
    assert not fits({**again.facts, "visit": again.first_said["visit"]}, thursday)


def test_a_check_on_a_time_slots_weekday_says_where_it_goes():
    slots = PLANS["clinic"]["slots"]
    plan = {**PLANS["clinic"]["plan"], "checks": [{"field": "visit_weekday", "is": ["sun"], "then": "call_reception"}]}
    assert "check 1: visit_weekday is part of the time slot visit; test it in an \"allow\" combination" in \
        plan_problems(plan, slots)


def test_ask_it_if_the_caller_knows_otherwise_the_business_decides():
    """The 2026-12-23 clinic run's plan, refused three times: "do you know which doctor?" yes: ask for the doctor; the
    doctor is also decided (the decide fills it only when it's empty). And a decide that reads a field asked on one
    branch runs just before the read-back, which every branch passes."""
    from laghu_voice.setup import simulate as sim
    plan = copy.deepcopy(PLANS["clinic"]["plan"])
    plan["collect"] = [{"field": "patient_name"}, {"field": "knows", "yes_no": True, "ask": "English: if they know which doctor"},
                       {"field": "doctor", "only_if": "knows"}, {"field": "patient_age"}, {"field": "problem_kind"},
                       {"field": "visit"}]
    assert plan_problems(plan, PLANS["clinic"]["slots"]) == []
    src, raw = built("clinic", plan=plan)
    spec = build_spec(raw, generated=True)
    st = spec.states
    assert st["ask_knows"].on == {"yes": "ask_doctor", "no": "ask_patient_age"}
    assert st["ask_problem_kind"].on["answer"] == "decide_doctor" and st["ask_visit"].on["answer"] == "allow_1"
    assert st["confirm"].corrections.count("doctor") == 1
    assert required_readback(plan, src["slots"]).count("{doctor:label}") == 1
    # a decide child caller says it doesn't know the doctor, so the rule decides
    base = [sim.Persona(f"P{i}", "x", "success", "", "Ravi", {"patient_age": 40, "problem_kind": "other",
                                                             "visit": {"days": 1, "part": "morning"}}) for i in range(1, 9)]
    rs = sim.rule_callers(spec, plan, base)
    child = next(r for r in rs if "doctor = khan" in r.kind)
    assert child.facts["knows (asked: if they know which doctor)"] == "no" and child.expect_slots == {"doctor": "khan"}
    # a decide over a field asked only after a yes runs before the read-back
    plan2 = copy.deepcopy(plan)
    plan2["collect"] = [{"field": "patient_name"}, {"field": "adult_q", "yes_no": True, "ask": "English: if an adult"},
                        {"field": "problem_kind", "only_if": "adult_q"}, {"field": "patient_age"}, {"field": "visit"}]
    plan2["checks"] = []
    src2, raw2 = built("clinic", plan=plan2)
    spec2 = build_spec(raw2, generated=True)
    assert spec2.states["ask_visit"].on["answer"] == "decide_doctor"
    assert spec2.states["decide_doctor"].on["ok"] == "confirm"


def test_clinic_run_4s_plan_is_sent_back_for_what_it_connected_to_nothing():
    """Clinic run 4 (2026-12-23): the plan asked every caller "do you want to speak to someone?" and used no answer;
    callers said yes, which reads as asking for a person, and that went to the first handover: the emergency one."""
    run4 = json.loads((ROOT / "tests" / "fixtures" / "clinic_plan_run4_2026-12-23.json").read_text(encoding="utf-8"))
    plan, slots = run4["plan"], run4["slots"]
    said = " | ".join(plan_problems(plan, slots))
    assert "field ask_handover: a yes/no question nothing uses" in said
    assert "outcome ask_handover_yes: nothing leads to it" in said and "outcome ask_handover_no: nothing leads" in said
    assert "there are 3 handover outcomes" in said and 'add "person"' in said
    # the repair the messages ask for: drop the question and its outcomes, name the ordinary handover
    fixed = copy.deepcopy(plan)
    fixed["collect"] = [f for f in fixed["collect"] if f["field"] != "ask_handover"]
    for k in ("ask_handover_yes", "ask_handover_no"):
        del fixed["outcomes"][k]
    fixed["person"] = "person_handoff"
    assert plan_problems(fixed, slots) == []
    src = {**copy.deepcopy(PLANS["clinic"]), "slots": slots, "plan": fixed}
    src["lines"] = stub_lines(src)
    raw, _ = normalize(build(src), {})
    spec = build_spec(raw, generated=True)
    assert spec.states["handover"].say == "end_person_handoff"         # a caller asking for a person
    assert spec.global_["emergency"] == "end_emergency_handoff"        # only the emergency words go there
    assert "If the caller asks for a person, or isn't understood → hand over: I will transfer you to reception." in \
        checklist(fixed, slots)
    assert "is not a handover outcome" in " | ".join(plan_problems({**fixed, "person": "ask_again_time"}, slots))


def test_the_only_handover_needs_no_person_key():
    src, raw = built("heldout_c")
    assert "person" not in src["plan"]
    assert build_spec(raw, generated=True).states["handover"].say == "end_manager"


def test_a_repair_can_name_the_person_handover_and_replace_the_decide_list():
    from laghu_voice.setup.tool import merge_plan
    plan = copy.deepcopy(PLANS["clinic"]["plan"])
    rules = [{"field": "doctor", "rules": [{"when": {"patient_age": {"lt": 12}}, "is": "khan"}], "otherwise": "mehra"}]
    out = merge_plan(plan, {"person": "reception", "decide": rules})
    assert out["person"] == "reception" and out["decide"] == rules and out["collect"] == plan["collect"]
    assert "person" not in merge_plan(out, {"person": None})
