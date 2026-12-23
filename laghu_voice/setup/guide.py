"""What the setup LLM is told about specs: the format, and the lessons Milestone 4 learnt by hand (each one is
also a checker rule, so a draft that forgets one is sent back). Since Amendment 16 the model writes a call plan
(PLAN_GUIDE) and code builds the states, tools and routes from it (setup/plan.py)."""

GUIDE = """A spec is a JSON object for a Hindi phone agent. The engine runs it. You write its agent, knowledge, slots, a
call plan and its lines; code builds the flow (states, tools, routes) from the plan.

The engine already provides, so don't define them unless the business needs other words:
- lines: unclear, not_heard, was_asking, repeat, not_heard_guard, are_you_there, hold_ok, filler, pick_one,
  scope, question_fallback, transfer, transfer_failed, tech_problem, hangup_silence, low_confidence,
  out_of_scope, goodbye;
- behaviour: a caller's question is answered from knowledge (no rule needed: put the answer in knowledge);
  "stop", silence, off-topic talk and answers not understood three times are handled; a caller asking for a
  person goes to the plan's "person" hand-over.

agent: {"name": "लघु", "company": "<the company in Devanagari>", "company_en": "<the company>", "gender":
  "male", "persona": "<English: who the agent is, who it calls and why, what the call achieves, the tone>"}
knowledge: {"key": "English fact with numbers as digits"}: every price, timing, rule and count the agent may
  ever say. State counts ("3 programs: ..."). Only facts the description or the owner's answers give, and all of
  them: every schedule and rule (who works on which days and hours) goes in.
slots: {"name": {"type": ..., "describe": "English"}}. Types:
  name (the caller's name), text (a city, a college, a company: read by the LLM),
  choice ("options": {"key": [3-8 Hindi phrases a caller would say for this option, Devanagari, short forms
          too ("पूरा समय", "फुल टाइम"), no hyphens]},
          "labels": {"key": "Hindi label"}, "reask": {"ambiguous": "<line asking to pick one>"}),
  number ("min", "max"), money (rupees; "min", "max"),
  duration ("unit": "days" or "months"; "min", "max"; "reask": {"out_of_range": "<line>", "range": "<line>"}),
  time (ONE slot for a day and part of the day, for an appointment or a callback: callers say कल शाम,
        शनिवार सुबह, पाँच दिसंबर दोपहर; "min", "max": days from today, e.g. "max": 14),
  date (only a date of birth, with "min_age"), email, digits ("length").
  Only slots a state asks for; never the phone number the agent is calling.
  A person's name (the caller's, or a patient's or student's) is a "name" slot, described plainly ("the patient's
  name"); "text" is for a city, a college, a company or a description.
  An option's phrases are words for that option only, never a word the question itself uses (a question
  "आपका फ़िटनेस लक्ष्य क्या है?" means "फ़िटनेस" can't be a phrase: callers repeat the question's words).
lines: {"key": "fixed Hindi"} | {"key": "Hindi template with {slot:format}"} | {"key": {"llm": "English goal",
  "example": "Hindi example of what to say"}}.
  Formats (every slot in a line has one): {x:label} a choice's Hindi label, {x:words} a number in Hindi words,
  {x:time} a time slot's day and part (said as "शनिवार, पाँच दिसंबर सुबह"), {x:hi} a name or text in
  Devanagari; {agent} and {company}.
  Fixed: the greeting and closings. Templates: read-backs and amounts. LLM lines: questions and reactions.
  Hindi rules: Devanagari only, no English letters (an acronym is written as its letters: MBA is एमबीए, and a
  word like "online" as ऑनलाइन), no digits (numbers as words), never नमस्ते, male first
  person (करता हूँ, सकता हूँ), polite आप, short spoken sentences, at most two per line. The greeting starts
  "मैं {agent}, {company} से बात कर रहा हूँ।" and asks if they can talk now. A question offering choices names
  each option once, and nowhere else in the line. Never state a number that isn't in knowledge."""



PLAN_GUIDE = """plan: what the call does, as data. Code builds every state, tool and route from it, the same way each
time; nothing else decides. Every rule in the description and the owner's answers is a check or a trigger, and
nothing is a rule that they don't give.
{"collect": [{"field": "<slot name>"}, {"field": "<name>", "yes_no": true, "ask": "English: the question"},
             {"field": "<slot name>", "only_if": "<an earlier yes_no field>"}],
 "decide": [{"field": "<choice slot the business works out>", "rules": [{"when": {<condition>}, "is": "<key>"}],
             "otherwise": "<key>"}],
 "checks": [{"field": "<number slot>", "op": "lt" | "le" | "gt" | "ge", "value": <number>, "then": "<outcome>"},
            {"field": "<choice slot>", "is": "<option key>" or ["<key>", ...], "then": "<outcome>"},
            {"field": "<yes_no field>", "is": "yes" | "no", "then": "<outcome>"},
            {"allow": [{<condition>}, ...], "then": "<outcome>"}],
 "triggers": [{"name": "<lower_case>", "means": "English: what the caller says",
               "phrases": ["<2 to 4 Hindi phrases a caller would say, two or more words each>"], "then": "<outcome>"}],
 "outcomes": {"<lower_case>": {"kind": "handover" | "refuse" | "end", "says": "English: what its line says",
                               "outcome": "declined" | "success" (end only), "field": "<slot>" (ask_again only)}},
 "person": "<the handover outcome a caller asking for a person goes to>",
 "final": {"action": "book" | "record" | "callback", "what": "English: what is booked or recorded"}}
- collect: the details to ask, in the order to ask them; each is a slot, or a yes/no question that only routes
  (it isn't stored or read back; to record an answer, make it a choice slot). A field asked only for some
  callers has "only_if" a yes/no field, and those fields come right after it. A yes/no question is there for a
  check or for its only_if fields; never ask whether the caller wants a person (a caller who does says so).
- A condition is {"<slot>": <option key, or a list of keys>, "<number slot>": {"lt": 14}, "<time slot>_weekday":
  ["mon", "wed"], "<time slot>_part": ["morning"]}: all must hold. Code tests choice, number and time slots only:
  for a rule on what the caller describes (a skin problem, a child's illness), collect a choice slot of categories
  that the agent reads from the caller's words.
- decide: a value the business works out from the answers (which doctor, which branch), first rule that holds;
  the slot isn't asked, and a value the caller names is kept. It is read back with the rest.
- checks: a rule on a collected value ("more than 2000 pages: the manager calls back", "under 18: can't take
  the order"), or with "allow" the combinations that are possible (each doctor's days and part of the day): it
  acts when none holds. It runs as soon as what it reads is known. Use the numbers the business gives; no rule
  it doesn't give (an age below 0 can't happen).
- triggers: something the caller may say at any point that the business has a rule for (needs it today, wants
  special paper, asks for something the business never does, isn't interested). Not for questions the facts
  answer.
- outcomes: handover: a person takes it (says who will call back, or that a person will help; outcome
  transferred); refuse: the business can't do it (polite, ends; outcome declined); end: any other ending
  (outcome declined, or success when the business counts it as done); ask_again: says why it isn't possible (from
  the facts: when that doctor works) and asks its field again. Every "says", "means", "ask" and "what" is in
  English: the owner reads the plan in English; code has the lines written in Hindi. An outcome is reached only
  by a check's or a trigger's "then" (or "person"); its name connects nothing.
- person: the handover a caller asking for a person, or not understood three times, goes to (needed when there
  is more than one handover). Pick the ordinary one, never an emergency's.
- final: what a call that passes every check ends with: book (an order, an appointment), record (a lead, an
  enquiry, interest) or callback (also collect a time slot for when to call). The agent reads every detail back
  and runs it only after a yes; it never computes a total."""
