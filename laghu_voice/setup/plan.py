"""The call plan (Milestone 5, Amendment 16): what the setup LLM writes instead of a flow, and the code that builds the
flow from it.

The LLM's free-form flows left out rules the owner gave (held-out C: the manager rules routed nowhere, no page
limit, a booking where the call only checks the job). As in the Voice Onboarding Agent, code owns the decisions:
the plan is data, and `build` turns it into states, tools and routes the same way every time. The LLM still writes
the facts, the slots, the plan and the Hindi lines.

    {"collect":  [{"field": "patient_age"}, {"field": "for_company", "yes_no": true, "ask": "English: ..."},
                  {"field": "company_name", "only_if": "for_company"}, {"field": "visit"}],
     "decide":   [{"field": "doctor", "rules": [{"when": {"patient_age": {"lt": 14}}, "is": "khan"}],
                   "otherwise": "mehra"}],
     "checks":   [{"field": "pages", "op": "gt", "value": 2000, "then": "manager"},
                  {"field": "adult", "is": "no", "then": "under_18"},
                  {"allow": [{"doctor": "khan", "visit_weekday": ["mon", "wed"], "visit_part": ["morning"]}, ...],
                   "then": "not_then"}],
     "triggers": [{"name": "urgent", "means": "English: ...", "phrases": ["आज ही चाहिए"], "then": "manager"}],
     "outcomes": {"manager": {"kind": "handover", "says": "English: ..."},
                  "not_then": {"kind": "ask_again", "field": "visit", "says": "English: when the doctor works"}},
     "final":    {"action": "book", "what": "English: the appointment"}}

A field is a slot (asked with its own question) or a yes/no question ("yes_no": true) that only routes: it is
neither stored nor read back. `only_if` names an earlier yes/no field; its fields follow that field directly.
`decide` sets a choice slot from the answers (first rule that holds; a value the caller gave is kept). A check
tests one field (a number, a choice, a yes or no) or, with "allow", a combination: it acts when no allowed
combination holds. Conditions name slots, and a time slot's <slot>_weekday (mon..sun) and <slot>_part (morning,
afternoon, evening, night). Each decide and check runs as soon as everything it reads is known; a correction at the
read-back runs them again. Outcome kinds: handover (a person takes it: transferred), refuse (declined, the call
ends politely), end (declined, or success if it says so), ask_again (says why, then asks its field again). The
final action (book, record or callback) commits, after a read-back of every detail and a yes. "person" names the
handover that a caller asking for a person (or not understood three times) goes to; it is needed when there is
more than one handover. Every yes/no field is used (a check reads it, or fields are only_if it), and every outcome
is reached (by a check, a trigger or "person"): a question or rule connected to nothing is refused, not dropped.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from ..dialog.spec import BUILTIN_INTENTS, DEFAULT_FORMAT

ACTIONS = {"book": ("book", "booked"), "record": ("record", "recorded"), "callback": ("schedule_callback", "arranged")}
KINDS = {"handover": "transferred", "refuse": "declined", "end": "declined", "ask_again": None}
OPS = {"lt", "le", "gt", "ge"}
NUMERIC = {"number", "money", "duration"}
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
PARTS = ["morning", "afternoon", "evening", "night"]
_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
_DEVANAGARI = re.compile(r"[\u0900-\u097F]")


# ---------------------------------------------------------------------------------------------- conditions
def base_field(key: str, slots: dict) -> str:
    """visit_weekday -> visit (for a time slot); any other key is itself."""
    for suffix in ("_weekday", "_part"):
        if key.endswith(suffix) and (slots.get(key[: -len(suffix)]) or {}).get("type") == "time":
            return key[: -len(suffix)]
    return key


def _cond_problems(cond, where: str, slots: dict, known: set[str]) -> list[str]:
    if not isinstance(cond, dict) or not cond:
        return [f"{where}: a condition is an object of field: value"]
    out = []
    for key, want in cond.items():
        base = base_field(key, slots)
        if base not in known:
            out.append(f"{where}: {key} isn't a field known by then (collected, or decided before)")
            continue
        t = (slots.get(base) or {}).get("type")
        vals = want if isinstance(want, list) else [want]
        if key != base:
            allowed = WEEKDAYS if key.endswith("_weekday") else PARTS
            if isinstance(want, dict) or any(v not in allowed for v in vals):
                out.append(f"{where}: {key} is one of {', '.join(allowed)}")
        elif isinstance(want, dict):
            if t not in NUMERIC or not want or any(op not in OPS or not _number(v) for op, v in want.items()):
                out.append(f"{where}: {{op: number}} (lt, le, gt, ge) is for a number slot; {key} is {t}")
        elif t == "choice":
            bad = [v for v in vals if v not in ((slots.get(base) or {}).get("options") or {})]
            if bad:
                out.append(f"{where}: {bad} aren't option keys of {key}")
        elif t == "time":
            out.append(f"{where}: test a time slot as {key}_weekday or {key}_part")
        elif t not in NUMERIC:
            out.append(f"{where}: a {t} slot can't be tested by code; make it a choice slot of categories that the "
                       f"agent reads from what the caller says")
    return out


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _english(text, where: str) -> list[str]:
    return [f"{where}: write it in English (the owner reads the plan in English)"] if _DEVANAGARI.search(str(text)) else []


# ---------------------------------------------------------------------------------------------- validation
def plan_problems(plan, slots: dict) -> list[str]:
    """What makes a plan unbuildable, in words the model can act on. An empty list: `build` will succeed."""
    if not isinstance(plan, dict):
        return ["the plan is not a JSON object"]
    out: list[str] = []
    fields = plan.get("collect")
    if not isinstance(fields, list) or not fields:
        return ['the plan has no "collect" list of fields']
    outcomes = plan.get("outcomes") if isinstance(plan.get("outcomes"), dict) else {}
    seen: dict[str, dict] = {}
    for i, f in enumerate(fields):
        if not isinstance(f, dict) or not isinstance(f.get("field"), str):
            out.append(f"collect item {i + 1} needs a \"field\" name")
            continue
        name = f["field"]
        if name in seen:
            out.append(f"field {name} is collected twice")
        if f.get("yes_no"):
            if not _NAME.match(name):
                out.append(f"field {name}: a yes/no field's name is lower_case_with_underscores")
            if name in slots:
                out.append(f"field {name}: a yes/no field can't share its name with a slot")
            if not f.get("ask"):
                out.append(f"field {name}: a yes/no field needs \"ask\", the question in English")
            out += _english(f.get("ask"), f"field {name}")
        elif name not in slots:
            out.append(f"field {name} is not a slot: define the slot, or mark the field \"yes_no\": true")
        dep = f.get("only_if")
        if dep is not None:
            src = seen.get(dep)
            if src is None or not src.get("yes_no"):
                out.append(f"field {name}: only_if must name a yes/no field collected before it")
            elif src.get("only_if"):
                out.append(f"field {name}: only_if {dep}, which is itself only_if something; one level only")
            else:
                prev = fields[i - 1] if i else {}
                if not (isinstance(prev, dict) and (prev.get("field") == dep or prev.get("only_if") == dep)):
                    out.append(f"field {name}: the fields only_if {dep} must come right after {dep}")
        seen[name] = f
    # a decide or a combination check may read a field asked only on one branch (it then runs just before the
    # read-back, and a value not given simply doesn't hold); a single-field check needs a field every caller gives
    known = {n for n, f in seen.items() if not f.get("yes_no")}
    decided: set[str] = set()
    for i, d in enumerate(plan.get("decide") or []):
        where = f"decide {i + 1}"
        if not isinstance(d, dict):
            out.append(f"{where} is not an object")
            continue
        field = d.get("field")
        sl = slots.get(field) or {}
        where = f"decide {field}"
        if sl.get("type") != "choice":
            out.append(f"{where}: decides a choice slot")
            continue
        opts = sl.get("options") or {}
        for j, r in enumerate(d.get("rules") or []):
            if not isinstance(r, dict):
                out.append(f"{where}, rule {j + 1} is not an object")
                continue
            out += _cond_problems(r.get("when"), f"{where}, rule {j + 1}", slots, known)
            if r.get("is") not in opts:
                out.append(f"{where}, rule {j + 1}: \"is\" is an option key of {field}")
        if not d.get("rules"):
            out.append(f"{where}: needs \"rules\"")
        if d.get("otherwise") not in opts:
            out.append(f"{where}: \"otherwise\" is an option key of {field}")
        known.add(field)
        decided.add(field)
    for k, o in outcomes.items():
        if not _NAME.match(str(k)) or k in ("ok", "error"):
            out.append(f"outcome {k}: its name is lower_case_with_underscores (not ok or error)")
        if not isinstance(o, dict) or o.get("kind") not in KINDS:
            out.append(f"outcome {k}: \"kind\" is one of {', '.join(KINDS)}")
            continue
        if not o.get("says"):
            out.append(f"outcome {k}: \"says\" is what its line says, in English")
        out += _english(o.get("says"), f"outcome {k}")
        if o["kind"] == "end" and o.get("outcome", "declined") not in ("declined", "success"):
            out.append(f"outcome {k}: an end's outcome is declined or success")
        if o["kind"] == "ask_again":
            f = seen.get(o.get("field"))
            if f is None or f.get("yes_no") or f.get("only_if"):
                out.append(f"outcome {k}: ask_again names the slot field to ask again (collected for every caller)")
    for i, c in enumerate(plan.get("checks") or []):
        where = f"check {i + 1}"
        if not isinstance(c, dict):
            out.append(f"{where} is not an object")
            continue
        if "allow" in c:
            if not isinstance(c["allow"], list) or not c["allow"]:
                out.append(f"{where}: \"allow\" lists the allowed combinations")
            for j, combo in enumerate(c.get("allow") or []):
                out += _cond_problems(combo, f"{where}, combination {j + 1}", slots, known)
        else:
            f = seen.get(c.get("field"))
            if c.get("field") in decided:
                f = {"field": c["field"]}
            if f is None and base_field(str(c.get("field")), slots) != c.get("field"):
                out.append(f"{where}: {c['field']} is part of the time slot {base_field(c['field'], slots)}; test it "
                           f"in an \"allow\" combination")
            elif f is None:
                out.append(f"{where}: field {c.get('field')!r} is not collected")
            elif f.get("yes_no"):
                if c.get("is") not in ("yes", "no"):
                    out.append(f"{where}: a check on yes/no field {c['field']} has \"is\": \"yes\" or \"no\"")
            elif f.get("only_if"):
                out.append(f"{where}: {c['field']} is asked only after a yes; check a field every caller gives")
            elif c.get("op") in OPS:
                sl = slots.get(c["field"]) or {}
                if sl.get("type") not in NUMERIC or not _number(c.get("value")):
                    out.append(f"{where}: \"{c['op']}\" compares a number slot with a number")
                elif _never(c, sl):
                    out.append(f"{where}: {c['field']} {c['op']} {c['value']} can never hold ({c['field']} is from "
                               f"{sl.get('min')} to {sl.get('max')}); keep only rules the business gives")
            elif "is" in c:
                out += _cond_problems({c["field"]: c["is"]}, where, slots, known | {c["field"]})
            else:
                out.append(f"{where}: give \"op\" (lt, le, gt, ge) with \"value\", \"is\", or \"allow\"")
        if c.get("then") not in outcomes:
            out.append(f"{where}: then {c.get('then')!r} is not one of the outcomes")
    names = set()
    for i, t in enumerate(plan.get("triggers") or []):
        if not isinstance(t, dict):
            out.append(f"trigger {i + 1} is not an object")
            continue
        n = t.get("name")
        if not isinstance(n, str) or not _NAME.match(n):
            out.append(f"trigger {i + 1}: \"name\" is lower_case_with_underscores")
        elif n in BUILTIN_INTENTS or n in names or n in seen:
            out.append(f"trigger {n}: the name is taken (built-in requests: {', '.join(sorted(BUILTIN_INTENTS))})")
        names.add(n)
        if not t.get("means"):
            out.append(f"trigger {n}: \"means\" says in English what the caller says")
        out += _english(t.get("means"), f"trigger {n}")
        if not isinstance(t.get("phrases"), list) or not t["phrases"]:
            out.append(f"trigger {n}: \"phrases\" lists Hindi words a caller would say")
        if t.get("then") not in outcomes:
            out.append(f"trigger {n}: then {t.get('then')!r} is not one of the outcomes")
        elif (outcomes.get(t["then"]) or {}).get("kind") == "ask_again":
            out.append(f"trigger {n}: a trigger leads to an ending or a hand-over, not ask_again")
    handovers = [k for k, o in outcomes.items() if isinstance(o, dict) and o.get("kind") == "handover"]
    person = plan.get("person")
    if person is not None and person not in handovers:
        out.append(f"\"person\": {person!r} is not a handover outcome; it names the handover a caller asking for a "
                   f"person goes to")
    elif person is None and len(handovers) > 1:
        out.append(f"there are {len(handovers)} handover outcomes ({', '.join(handovers)}): add \"person\": the one "
                   f"a caller asking for a person, or not understood, goes to")
    # a question or a rule connected to nothing changes no call: the model meant something by it, so say so
    # rather than drop it (clinic run 4 asked every caller "do you want to speak to someone?" and used no answer)
    checks = [c for c in plan.get("checks") or [] if isinstance(c, dict)]
    for name, f in seen.items():
        if f.get("yes_no") and not any(c.get("field") == name for c in checks) and \
                not any(g.get("only_if") == name for g in seen.values()):
            out.append(f"field {name}: a yes/no question nothing uses (no check reads it, no field is only_if it). "
                       f"Remove it, or add the check it is for. A caller who wants a person says so; the engine "
                       f"hands over without a question")
    used = {c.get("then") for c in checks} | {t.get("then") for t in plan.get("triggers") or [] if isinstance(t, dict)}
    used.add(person if person is not None else (handovers[0] if len(handovers) == 1 else None))
    for k in outcomes:
        if k not in used:
            out.append(f"outcome {k}: nothing leads to it (no check or trigger has then {k!r}). Remove it, or add "
                       f"the check or trigger it is for; an outcome's name does not connect it")
    final = plan.get("final")
    if not isinstance(final, dict) or final.get("action") not in ACTIONS:
        out.append(f"the plan's \"final\" needs \"action\": one of {', '.join(ACTIONS)}")
    else:
        out += _english(final.get("what"), "final")
        if final["action"] == "callback" and not any(
                (slots.get(f.get("field")) or {}).get("type") == "time" for f in fields if isinstance(f, dict)):
            out.append("final action callback: collect a time slot (the day and part of the day) for it")
    return out


def _never(c: dict, sl: dict) -> bool:
    lo, hi, v = sl.get("min"), sl.get("max"), c["value"]
    return ((c["op"] == "lt" and lo is not None and v <= lo) or (c["op"] == "le" and lo is not None and v < lo) or
            (c["op"] == "gt" and hi is not None and v >= hi) or (c["op"] == "ge" and hi is not None and v > hi))


# ---------------------------------------------------------------------------------------------- the steps
def _state(field: dict) -> str:
    return f"ask_{field['field']}"


def person_outcome(plan: dict) -> str | None:
    """The handover a caller asking for a person goes to: the plan's "person", or its only handover."""
    if plan.get("person"):
        return plan["person"]
    handovers = [k for k, x in plan["outcomes"].items() if x.get("kind") == "handover"]
    return handovers[0] if len(handovers) == 1 else None


def outcome_state(plan: dict, name: str) -> str:
    """The state of an outcome. The person handover is the spec's own `handover` state, so the engine's routes to a
    person (a caller asking for one, three answers not understood, a technical problem) end there too."""
    o = plan["outcomes"].get(name) or {}
    if o.get("kind") == "ask_again":
        return f"again_{name}"
    return "handover" if name == person_outcome(plan) else f"end_{name}"


def slot_fields(plan: dict, slots: dict) -> list[dict]:
    return [f for f in plan["collect"] if not f.get("yes_no") and f["field"] in slots]


def steps(plan: dict, slots: dict) -> list[tuple[int, str, dict]]:
    """The decides and checks that run as tools, in order, each with the index of the field after which it runs:
    (position, tool name, item). Checks on one field share a tool (check_<field>); a decide is decide_<field>; a
    combination check is allow_<n>. A yes/no check is a route of its question, not a tool."""
    fields = plan["collect"]
    pos = {f["field"]: i for i, f in enumerate(fields)}
    yes_no = {f["field"] for f in fields if f.get("yes_no")}
    decided_at: dict[str, int] = {}
    out: list[tuple[int, str, dict]] = []
    singles: dict[str, list[dict]] = {}
    for c in plan.get("checks") or []:
        if "allow" not in c and c.get("field") not in yes_no:
            singles.setdefault(c["field"], []).append(c)

    def at(keys) -> int:
        """After the last field read; a field asked only on one branch, or one decided from such a field: just
        before the read-back (position len(fields)), which every branch passes."""
        out = 0
        for k in keys:
            b = base_field(k, slots)
            if b in decided_at:
                out = max(out, decided_at[b])
            else:
                out = max(out, len(fields) if fields[pos[b]].get("only_if") else pos[b])
        return out
    for f in plan["collect"]:
        if f["field"] in singles and f["field"] in pos:
            out.append((pos[f["field"]], f"check_{f['field']}", {"checks": singles[f["field"]]}))
    for d in plan.get("decide") or []:
        keys = {k for r in d["rules"] for k in r["when"]}
        decided_at[d["field"]] = at(keys)
        out.append((decided_at[d["field"]], f"decide_{d['field']}", d))
        if d["field"] in singles and d["field"] not in pos:
            out.append((decided_at[d["field"]], f"check_{d['field']}", {"checks": singles[d["field"]]}))
    for i, c in enumerate(plan.get("checks") or []):
        if "allow" in c:
            out.append((at({k for combo in c["allow"] for k in combo}), f"allow_{i + 1}", c))
    order = {name: k for k, (_, name, _) in enumerate(out)}
    return sorted(out, key=lambda s: (s[0], order[s[1]]))


def _tool(plan: dict, name: str, item: dict) -> dict:
    ok = [{"if": {"outcome": "ok"}, "then": "ok"}]

    def event(o: str) -> dict:
        e = {"if": {"outcome": o}, "then": o}
        x = plan["outcomes"][o]
        if x.get("kind") == "ask_again":
            e["clear"] = [x["field"]]                # asked again: its old value goes
        return e
    if name.startswith("decide_"):
        field = item["field"]
        mock = [{"if": {field: "present"}, "outcome": "ok"}]          # a value the caller gave stays
        mock += [{"if": r["when"], "outcome": "ok", "data": {"value": r["is"]}} for r in item["rules"]]
        mock.append({"outcome": "ok", "data": {"value": item["otherwise"]}})
        return {"mock": mock, "save": {field: "data.value"}, "events": ok + [{"then": "error"}], "commits": False}
    if name.startswith("check_"):
        cs = item["checks"]
        mock = [{"if": {c["field"]: ({c["op"]: c["value"]} if c.get("op") in OPS else c["is"])}, "outcome": c["then"]}
                for c in cs] + [{"outcome": "ok"}]
        evs = [event(o) for o in dict.fromkeys(c["then"] for c in cs)]
        return {"mock": mock, "events": evs + ok + [{"then": "error"}], "commits": False}
    mock = [{"if": combo, "outcome": "ok"} for combo in item["allow"]] + [{"outcome": item["then"]}]
    return {"mock": mock, "events": ok + [event(item["then"]), {"then": "error"}], "commits": False}


def _outcomes_of(name: str, item: dict) -> list[str]:
    if name.startswith("decide_"):
        return []
    if name.startswith("check_"):
        return list(dict.fromkeys(c["then"] for c in item["checks"]))
    return [item["then"]]


# ---------------------------------------------------------------------------------------------- building
def build(src: dict) -> dict:
    """The spec (raw, before normalize) from {"agent", "knowledge", "slots", "plan", "lines"}."""
    plan, slots = src["plan"], src.get("slots") or {}
    fields = plan["collect"]
    n = len(fields)
    action = plan["final"]["action"]
    tool_name = ACTIONS[action][0]
    states: dict[str, dict] = {}
    tools: dict[str, dict] = {}
    yes_no_checks: dict[str, list[dict]] = {}
    for c in plan.get("checks") or []:
        if "allow" not in c and any(f["field"] == c.get("field") and f.get("yes_no") for f in fields):
            yes_no_checks.setdefault(c["field"], []).append(c)
    chain = steps(plan, slots)
    at: dict[int, list[tuple[str, dict]]] = {}
    for p, name, item in chain:
        at.setdefault(p, []).append((name, item))
        tools[name] = _tool(plan, name, item)

    pre_confirm = "confirm"                         # the steps that run just before the read-back (set below)

    def target(j: int) -> str:
        return _state(fields[j]) if j < n else pre_confirm

    def after(i: int, group) -> int:
        j = i + 1
        while j < n and fields[j].get("only_if") not in (None, group):
            j += 1
        return j

    def run(prefix: str, todo: list[tuple[str, dict]], last: str) -> str:
        """Tool states for `todo` in a row, the last going on to `last`; returns the first state's name."""
        names = [f"{prefix}{t}" for t, _ in todo]
        for k, (t, item) in enumerate(todo):
            on = {o: outcome_state(plan, o) for o in _outcomes_of(t, item)}
            states[names[k]] = {"tool": t, "on": {**on, "ok": names[k + 1] if k + 1 < len(names) else last,
                                                  "error": "tech_problem"}}
        return names[0] if names else last

    pre_confirm = run("", at.get(n, []), "confirm")
    names = [f["field"] for f in fields if not f.get("yes_no") and (slots.get(f["field"]) or {}).get("type") == "name"]
    states["greet"] = {"say": "greeting", "expect": "yes_no", "also": names[:1],
                       "on": {"yes": target(0), "no": "goodbye"}}
    for i, f in enumerate(fields):
        name, group = f["field"], f.get("only_if")
        if f.get("yes_no"):
            on = {}
            for branch in ("yes", "no"):
                hit = next((c for c in yes_no_checks.get(name, []) if c["is"] == branch), None)
                if hit is not None:
                    on[branch] = outcome_state(plan, hit["then"])
                elif branch == "yes":
                    on[branch] = target(i + 1 if i + 1 < n and fields[i + 1].get("only_if") == name else after(i, group))
                else:
                    on[branch] = target(after(i, group))
            states[_state(f)] = {"say": _state(f), "expect": "yes_no", "on": on}
            continue
        first = run("", at.get(i, []), target(after(i, group)))
        states[_state(f)] = {"say": _state(f), "expect": name, "skip_if": name, "on": {"answer": first}}
    # a correction at the read-back runs every decide and check again before going ahead (as the clinic spec of
    # Amendment 11 did): the same tools, in the same order
    recheck = run("recheck_", [(t, item) for _, t, item in chain], "confirm")
    collected = list(dict.fromkeys([f["field"] for f in slot_fields(plan, slots)] +
                                   [d["field"] for d in plan.get("decide") or []]))
    states["confirm"] = {"say": "confirm", "expect": "yes_no", "corrections": collected,
                         "on": {"yes": "commit", "no": "fix", "corrected": recheck}}
    states["fix"] = {"say": "go_ahead", "expect": "yes_no", "corrections": collected,
                     "on": {"yes": "confirm", "no": "goodbye", "corrected": recheck}}
    states["commit"] = {"tool": tool_name, "on": {"ok": "done", "error": "tech_problem"}}
    states["done"] = {"say": "done", "end": ACTIONS[action][1], "outcome": "success"}
    tools[tool_name] = {"mock": [{"outcome": "ok"}],
                        "events": [{"if": {"outcome": "ok"}, "then": "ok"}, {"then": "error"}], "commits": True}
    for k, o in plan["outcomes"].items():
        if o["kind"] == "ask_again":
            states[outcome_state(plan, k)] = {"say": f"end_{k}", "next": f"ask_{o['field']}"}
            continue
        outcome = o.get("outcome", "declined") if o["kind"] == "end" else KINDS[o["kind"]]
        states[outcome_state(plan, k)] = {"say": f"end_{k}", "end": k, "outcome": outcome}
    intents, routes = {}, {}
    for t in plan.get("triggers") or []:
        intents[t["name"]] = {"describe": t["means"], "phrases": list(t["phrases"])}
        routes[t["name"]] = outcome_state(plan, t["then"])
    # outcomes nothing reaches (named in the plan, used by no check or trigger) would be unreachable states
    reached = {t for st in states.values() for t in (st.get("on") or {}).values()} | set(routes.values()) | {"handover"}
    for k in list(plan["outcomes"]):
        s = outcome_state(plan, k)
        if s not in reached:
            states.pop(s, None)
    return {"agent": {**(src.get("agent") or {}), "gender": "male"}, "knowledge": src.get("knowledge") or {},
            "slots": slots, "intents": intents, "lines": dict(src.get("lines") or {}),
            "backend": {"provider": "mock"}, "tools": tools, "states": states, "global": routes}


# ---------------------------------------------------------------------------------------------- lines
def required_readback(plan: dict, slots: dict) -> list[str]:
    """The placeholders the read-back must say: every slot field asked on every path and every decided slot (a field
    asked only after a yes may be empty, so it isn't required)."""
    names = [f["field"] for f in slot_fields(plan, slots) if not f.get("only_if")]
    names += [d["field"] for d in plan.get("decide") or [] if d.get("field") in slots]
    names = list(dict.fromkeys(names))
    return [f"{{{n}:{DEFAULT_FORMAT.get((slots.get(n) or {}).get('type'), 'hi')}}}" for n in names]


def lines_needed(src: dict) -> dict:
    """Every line the built flow says, with its kind and purpose for the line writer, and the slots' re-asks."""
    plan, slots = src["plan"], src.get("slots") or {}
    action = plan["final"]["action"]
    what = _en(plan["final"].get("what")) or "the request"
    verb = {"book": "booked", "record": "noted down", "callback": "arranged as a callback"}[action]
    need = {"greeting": {"kind": "fixed", "purpose": "English: the greeting: says who is calling and from where, then "
                                                     "asks if they can talk now"}}
    for f in plan["collect"]:
        key = _state(f)
        if f.get("yes_no"):
            need[key] = {"kind": "fixed", "purpose": f"English: asks, as a yes/no question: {_en(f['ask'])}"}
        else:
            sl = slots.get(f["field"]) or {}
            extra = "; names each option once" if sl.get("type") == "choice" else ""
            need[key] = {"kind": "llm", "purpose": f"English: asks for {sl.get('describe') or f['field']}{extra}"}
    req = required_readback(plan, slots)
    need["confirm"] = {"kind": "template", "purpose": (
        f"English: reads back the details as what WILL be {verb} ({what}), never as done, then asks whether to go "
        f"ahead (yes/no). It says each of these exactly once: {', '.join(req) or '(no details)'}")}
    need["done"] = {"kind": "fixed", "purpose": f"English: says {what} has been {verb} and thanks the caller; asks "
                                                 f"nothing (said only after it went through)"}
    reached = set(build(src)["states"])
    for k, o in plan["outcomes"].items():
        if outcome_state(plan, k) not in reached:
            continue
        if o["kind"] == "ask_again":
            need[f"end_{k}"] = {"kind": "llm", "purpose": f"English: {_en(o['says'])}, from the facts; a statement, "
                                                          f"no question (the question is asked next)"}
        else:
            need[f"end_{k}"] = {"kind": "fixed", "purpose": f"English: {_en(o['says'])}; the call ends after it, so "
                                                            f"it asks nothing"}
    for name, sl in slots.items():
        for key in ((sl or {}).get("reask") or {}).values() if isinstance(sl, dict) else ():
            if isinstance(key, str) and _NAME.match(key) and key not in need:
                need[key] = {"kind": "llm", "purpose": f"English: asks again for {name}"}
    return need


def _en(text) -> str:
    return str(text or "").removeprefix("English:").strip()


def line_problems(src: dict, raw: dict) -> list[str]:
    """What the checker can't know about the lines, because it comes from the plan: the read-back must repeat every
    detail the plan collects or decides."""
    text = raw.get("lines", {}).get("confirm")
    if isinstance(text, dict):
        text = text.get("example")
    if not isinstance(text, str):
        return []
    missing = [p for p in required_readback(src["plan"], src.get("slots") or {})
               if not re.search(r"\{" + re.escape(p[1:].split(":")[0]) + r"(?::\w+)?\}", text)]
    return [f"line confirm: the read-back must repeat {', '.join(missing)} (every detail collected)"] if missing else []


# ---------------------------------------------------------------------------------------------- evaluating (test callers)
def values_for(facts: dict, slots: dict, today: date) -> dict:
    """A caller's facts as the conditions read them: a time slot also as <slot>_weekday and <slot>_part."""
    out = dict(facts)
    for k, v in facts.items():
        if (slots.get(k) or {}).get("type") == "time" and isinstance(v, dict) and isinstance(v.get("days"), int):
            out[f"{k}_weekday"] = WEEKDAYS[(today + timedelta(days=v["days"])).weekday()]
            out[f"{k}_part"] = v.get("part")
    return out


def holds(cond: dict, values: dict) -> bool:
    for key, want in cond.items():
        have = values.get(key)
        if have is None:
            return False
        if isinstance(want, dict):
            try:
                h = float(have)
            except (TypeError, ValueError):
                return False
            if not all({"lt": h < v, "le": h <= v, "gt": h > v, "ge": h >= v}[op] for op, v in want.items()):
                return False
        elif isinstance(want, list):
            if have not in want:
                return False
        elif have != want and str(have) != str(want):
            return False
    return True


def decide_all(plan: dict, facts: dict, slots: dict, today: date) -> dict:
    """The facts with every decided slot set as the built tools would (a value already there stays)."""
    out = dict(facts)
    for d in plan.get("decide") or []:
        if out.get(d["field"]) is not None:
            continue
        vals = values_for(out, slots, today)
        out[d["field"]] = next((r["is"] for r in d["rules"] if holds(r["when"], vals)), d["otherwise"])
    return out


# ---------------------------------------------------------------------------------------------- the checklist
def checklist(plan: dict, slots: dict) -> list[str]:
    """The plan in plain English, one line per rule, for the review (the owner checks it against the description).
    The order: what it asks, how it decides, the checks, the triggers, the hand-over, the final action."""
    out = []
    asked = []
    for f in plan["collect"]:
        d = _en(f.get("ask")) if f.get("yes_no") else ((slots.get(f["field"]) or {}).get("describe") or f["field"])
        asked.append(f"{d}" + (f" (only if yes to {f['only_if']})" if f.get("only_if") else "")
                     + (" [yes/no]" if f.get("yes_no") else ""))
    out.append("Asks, in order: " + "; ".join(asked))
    for d in plan.get("decide") or []:
        rules = "; ".join(f"if {_cond_text(r['when'])}: {r['is']}" for r in d["rules"])
        out.append(f"Decides {d['field']} (unless the caller names one): {rules}; otherwise {d['otherwise']}")
    for c in plan.get("checks") or []:
        if "allow" in c:
            combos = " | ".join(_cond_text(x) for x in c["allow"])
            out.append(f"Only if one of these holds: {combos}; otherwise → {_outcome_text(plan, c['then'])}")
        elif c.get("op") in OPS:
            cond = f"{c['field']} {dict(lt='<', le='≤', gt='>', ge='≥')[c['op']]} {c['value']}"
            out.append(f"If {cond} → {_outcome_text(plan, c['then'])}")
        else:
            cond = f"{c['field']} is {' or '.join(c['is']) if isinstance(c['is'], list) else c['is']}"
            out.append(f"If {cond} → {_outcome_text(plan, c['then'])}")
    for t in plan.get("triggers") or []:
        out.append(f"If the caller says {_en(t['means'])} (any time) → {_outcome_text(plan, t['then'])}")
    person = person_outcome(plan)
    if person:
        out.append(f"If the caller asks for a person, or isn't understood → {_outcome_text(plan, person)}")
    action = plan["final"]["action"]
    out.append(f"Otherwise: reads every detail back, and after a yes "
               f"{dict(book='books', record='records', callback='arranges a callback for')[action]} "
               f"{_en(plan['final'].get('what')) or 'it'} (success)")
    return out


def _cond_text(cond: dict) -> str:
    parts = []
    for k, v in cond.items():
        if isinstance(v, dict):
            parts += [f"{k} {dict(lt='<', le='≤', gt='>', ge='≥')[op]} {x}" for op, x in v.items()]
        else:
            parts.append(f"{k} {'in ' + '/'.join(map(str, v)) if isinstance(v, list) else 'is ' + str(v)}")
    return " and ".join(parts)


def _outcome_text(plan: dict, name: str) -> str:
    o = plan["outcomes"].get(name) or {}
    kind = {"handover": "hand over", "refuse": "refuse and end", "end": "end",
            "ask_again": f"ask {o.get('field')} again"}.get(o.get("kind"), "?")
    return f"{kind}: {_en(o.get('says'))}"
