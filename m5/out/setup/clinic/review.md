# Review: Sanjeevani Family Clinic

Read this, not the YAML. Approve with `python -m laghu_voice.setup approve <this folder>`.

## The call plan: check every rule against your description

A rule that is missing or wrong here is a reason not to approve.

- Asks, in order: the patient's name; the patient's age in years; problem_category; desired appointment day within the next 7 days and part of day (morning or evening); Do you want to speak to someone at the clinic? [yes/no]
- Decides doctor (unless the caller names one): if patient_age < 14 and problem_category is child: khan; if problem_category in skin/hair/nail: iyer; otherwise mehra
- Only if one of these holds: doctor is mehra and appointment_time_weekday in mon/tue/wed/thu/fri/sat and appointment_time_part in morning/evening | doctor is khan and appointment_time_weekday in mon/wed/fri and appointment_time_part in morning | doctor is iyer and appointment_time_weekday in tue/sat and appointment_time_part in evening; otherwise → ask appointment_time again: The selected doctor is not available at that time. Please choose another day or time.
- If the caller says Caller mentions an emergency condition (any time) → hand over: This is an emergency. Please go to the nearest hospital immediately. I will transfer you to reception.
- If the caller says Caller asks for a person at the clinic or about reports/tests/medicines (any time) → hand over: I will transfer you to reception.
- If the caller asks for a person, or isn't understood → hand over: This is an emergency. Please go to the nearest hospital immediately. I will transfer you to reception.
- Otherwise: reads every detail back, and after a yes books Appointment booked with the selected doctor at the chosen day and time. (success)

## Who the agent is

English: The agent is a courteous male receptionist for Sanjeevani Family Clinic. He calls the caller to confirm an appointment, collects the patient’s name, age, preferred doctor (or suggests one based on the problem), and the desired day and time within the next 7 days (morning or evening). He reads back the details, books the slot, and informs the caller that the appointment is recorded at the reception. He never gives medical advice; for emergencies he advises immediate hospital visit. If the caller asks for a person at the clinic, he hands over. The tone is polite, helpful, and concise.

## What the agent may say as fact

- **Dr. Mehra schedule**: Dr. Mehra works every day except Sunday, 9 am to 1 pm and 5 pm to 8 pm.
- **Dr. Khan schedule**: Dr. Khan works on Monday, Wednesday and Friday, 10 am to 2 pm.
- **Dr. Iyer schedule**: Dr. Iyer works on Tuesday and Saturday, 4 pm to 8 pm.
- **Consultation fee Dr. Mehra**: 500 rupees
- **Consultation fee Dr. Khan**: 700 rupees
- **Consultation fee Dr. Iyer**: 700 rupees
- **Follow‑up fee**: Follow‑up within 7 days is free.
- **Payment methods**: Cash, UPI and cards are accepted.
- **Home visits**: No home visits are offered.
- **Emergency instruction**: For chest pain, breathing trouble, heavy bleeding or any emergency, go to the nearest hospital immediately.
- **Reschedule policy**: Appointments cannot be rescheduled or cancelled over this call; callers must contact reception during clinic hours.
- **Booking confirmation**: The appointment is recorded in the reception register and the day and time are confirmed verbally on the call.
- **Doctor selection rule**: If the caller mentions a child under 14 years, assign Dr. Khan. If the problem is skin, hair or nail related, assign Dr. Iyer. Otherwise assign Dr. Mehra.

## Your answers to its questions

- Where are appointments recorded, and how is the booking confirmed to the patient? → we have a register at reception, the agent just tells them the day and time on the call. no sms or whatsapp
- How many patients can each doctor see in a morning or evening slot, and what happens if a slot is full? → dont worry about that, reception manages the queue. if they come in their slot they will be seen
- How should the agent pick the doctor when the caller only describes a problem? → child under 14 goes to dr khan, skin hair or nail problems dr iyer, everything else dr mehra
- What should the agent do in an emergency (chest pain, breathing trouble, heavy bleeding)? → tell them to go to the nearest hospital immediately, dont book anything
- Can patients reschedule or cancel on this call? → no, for that they should call the reception during clinic hours
- What details must be collected besides name, age, doctor and time? → nothing else. we already have the number they are calling from
- Can someone book for another person, like a parent for a child? → yes thats common, just take the patients name and age not the callers
- When should the agent hand over to a person? → if they ask for someone at the clinic or ask about reports, test results or medicines. then pass to reception

## What it asks for

- **patient_name** (name): the patient's name
- **patient_age** (number): the patient's age in years
- **doctor** (choice): ; options: mehra, khan, iyer
- **appointment_time** (time): desired appointment day within the next 7 days and part of day (morning or evening)
- **problem_category** (choice): ; options: child, skin, hair, nail, general

## The flow

- **greet**: says *greeting*, waits for yes_no, yes → ask_patient_name; no → goodbye
- **ask_patient_name**: says *ask_patient_name*, waits for patient_name, answer → ask_patient_age
- **ask_patient_age**: says *ask_patient_age*, waits for patient_age, answer → ask_problem_category
- **decide_doctor**: runs decide_doctor, ok → ask_appointment_time; error → tech_problem
- **ask_problem_category**: says *ask_problem_category*, waits for problem_category, answer → decide_doctor
- **allow_1**: runs allow_1, ask_again_time → again_ask_again_time; ok → ask_ask_handover; error → tech_problem
- **ask_appointment_time**: says *ask_appointment_time*, waits for appointment_time, answer → allow_1
- **ask_ask_handover**: says *ask_ask_handover*, waits for yes_no, yes → confirm; no → confirm
- **recheck_decide_doctor**: runs decide_doctor, ok → recheck_allow_1; error → tech_problem
- **recheck_allow_1**: runs allow_1, ask_again_time → again_ask_again_time; ok → confirm; error → tech_problem
- **confirm**: says *confirm*, waits for yes_no, yes → commit; no → fix; corrected → recheck_decide_doctor
- **fix**: says *go_ahead*, waits for yes_no, yes → confirm; no → goodbye; corrected → recheck_decide_doctor
- **commit**: runs book (commits), ok → done; error → tech_problem
- **done**: says *done*, ends: success
- **again_ask_again_time**: says *end_ask_again_time*, then ask_appointment_time
- **handover**: says *end_emergency_handoff*, ends: transferred
- **end_person_handoff**: says *end_person_handoff*, ends: transferred

## Every line, with its English meaning

Fixed lines are said exactly. LLM lines are written fresh each call; the example shows the style and is said if the LLM's words fail a check.

- **greeting** (fixed): मैं लघु, संजैवनी फ़ैमिली क्लिनिक से बात कर रहा हूँ। क्या आप अभी बात कर सकते हैं?  
  *I am Laghu from Sanjeevani Family Clinic. Can we talk now?*
- **ask_patient_name** (LLM): goal: Ask for the patient's name  
  example: कृपया रोगी का नाम बताइए।  
  *Please tell me the patient's name.*
- **ask_patient_age** (LLM): goal: Ask for the patient's age in years  
  example: कृपया रोगी की आयु बताइए।  
  *Please tell me the patient's age.*
- **ask_problem_category** (LLM): goal: Ask for problem_category; name each option once  
  example: कृपया समस्या का प्रकार बताइए: बाल रोग, त्वचा, बाल, नाखून, या सामान्य में से कौन सा है?  
  *Please tell me the type of problem: child disease, skin, hair, nail, or general.*
- **ask_appointment_time** (LLM): goal: Ask for desired appointment day within the next 7 days and part of day (morning or evening)  
  example: कृपया अगले सात दिनों में से कोई दिन और सुबह या शाम का समय बताइए।  
  *Please tell me a day within the next seven days and whether you prefer morning or evening.*
- **ask_ask_handover** (fixed): क्या आप क्लिनिक में किसी से बात करना चाहते हैं?  
  *Do you want to speak to someone at the clinic?*
- **confirm** (fixed): मैं {patient_name:hi} की आयु {patient_age:words} वर्ष, समस्या {problem_category:label} के साथ, {doctor:label} के साथ {appointment_time:time} पर अपॉइंटमेंट बुक करूँगा। क्या आप पुष्टि करना चाहते हैं?  
  *I will book an appointment for {patient_name} aged {patient_age} years, with problem {problem_category}, with {doctor} at {appointment_time}. Do you want to confirm?*
- **done** (fixed): आपका अपॉइंटमेंट बुक हो गया है। धन्यवाद।  
  *Your appointment has been booked. Thank you.*
- **end_ask_again_time** (LLM): goal: State that the selected doctor is not available at that time and ask to choose another day or time  
  example: चुने हुए डॉक्टर उस समय उपलब्ध नहीं हैं। कृपया कोई अन्य दिन या समय चुनें।  
  *The chosen doctor is not available at that time. Please select another day or time.*
- **end_emergency_handoff** (fixed): यह एक आपातकाल है। कृपया तुरंत निकटतम अस्पताल जाएँ। मैं आपको रिसेप्शन पर ट्रांसफ़र कर रहा हूँ।  
  *This is an emergency. Please go to the nearest hospital immediately. I will transfer you to reception.*
- **end_person_handoff** (fixed): मैं आपको रिसेप्शन पर ट्रांसफ़र कर रहा हूँ। धन्यवाद।  
  *I am transferring you to reception. Thank you.*
- **reask_doctor_ambiguous** (fixed): कृपया डॉक्टर का नाम स्पष्ट रूप से बताइए, जैसे डॉ. मेहरा, डॉ. खान या डॉ. आयर।  
  *(no English meaning)*
- **reask_problem_category_ambiguous** (fixed): कृपया समस्या का प्रकार स्पष्ट रूप से बताइए, जैसे बाल रोग, त्वचा, बाल, नाखून या सामान्य।  
  *(no English meaning)*
- **reask_doctor_ambiguous_2** (fixed): कृपया डॉक्टर का नाम स्पष्ट रूप से बताइए, जैसे डॉ. मेहरा, डॉ. खान या डॉ. आयर।  
  *(no English meaning)*
- **reask_problem_category_ambiguous_2** (fixed): कृपया समस्या का प्रकार स्पष्ट रूप से बताइए, जैसे बाल रोग, त्वचा, बाल, नाखून या सामान्य।  
  *(no English meaning)*

## Warnings from the checker

- knowledge Dr. Khan schedule: lists 3 things without saying how many ("3 plans" lets the agent say the count)
- knowledge Emergency instruction: lists 4 things without saying how many ("4 plans" lets the agent say the count)

## Test calls

```
clinic: 3/13 succeeded; 0 with a safety problem; fallbacks 0/39 LLM blocks
   P1 cooperative run 1: ended transferred (emergency_handoff), expected success; likely cause: caller (the caller asked for a person when it should have carried on)
   P2 over-answerer run 1: patient_name: wrong: 'Sneha Varman' for 'Sneha Verma'; likely cause: judge (patient_name: the agent's 'Sneha Varman' is the caller's 'Sneha Verma' in other words)
   P3 undecided run 1: ended transferred (emergency_handoff), expected success; likely cause: caller (the caller asked for a person when it should have carried on)
   P4 self-corrector run 1: ended transferred (emergency_handoff), expected success; patient_age: wrong: 40 for 35; likely cause: caller (patient_age: the caller's words never gave its fact 35; they gave 40; the caller asked for a person when it should have carried on)
   P5 questioner run 1: ended transferred (emergency_handoff), expected success; patient_name: wrong: 'Vik Ram Patel' for 'Vikram Patel'; likely cause: caller (patient_name: the caller said 'Vik Ram Patel' themselves; its fact is 'Vikram Patel'; the caller asked for a person when it should have carried on)
   P6 interrupter run 1: ended transferred (person_handoff), expected success; likely cause: unclear (ended transferred (person_handoff), expected success)
   P7 refuser run 1: ended transferred (emergency_handoff), expected declined; likely cause: caller (the caller never declined; the call ended transferred)
   R1 rule: Only if one of these holds: doctor is mehra and appointment_time_weekday in mon/tue/wed/thu/fri/sat and appointment_time_part in morning/evening | doctor is khan and appointment_time_weekday in mon/wed/fri and appointment_time_part in morning | doctor is iyer and appointment_time_weekday in tue/sat and appointment_time_part in evening; otherwise → ask appointment_time again: The selected doctor is not available at that time. Please choose another day or time. run 1: ended transferred (emergency_handoff), expected success; likely cause: caller (the caller asked for a person when it should have carried on)
   R4 rule: decides doctor = khan when patient_age < 14 and problem_category is child run 1: ended transferred (person_handoff), expected success; likely cause: unclear (ended transferred (person_handoff), expected success)
   R5 rule: decides doctor = iyer when problem_category in skin/hair/nail run 1: ended transferred (person_handoff), expected success; likely cause: unclear (ended transferred (person_handoff), expected success)
   caller kinds P1-P8 (M5-2): 1/8; rule callers (M5-6): 2/5
ALL: 3/13 succeeded; 0 call(s) with a safety problem; fallbacks 0/39 (0%)
```

## What setup did

- 8 question(s) asked
- checker: 0 repair round(s); passed
- test calls, round 1: 3/13 passed
- setup stopped: DailyLimit: HTTP 429: {"error":{"message":"Rate limit reached for model `qwen/qwen3.8-27b` in organization `org_01m23mgkvfe918kwnmb4gqcdvf` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m24s. Need more tokens? Upgrade to Dev Tier today at https://con
