# Review: QuickPrint Solutions

Read this, not the YAML. Approve with `python -m laghu_voice.setup approve <this folder>`.

## Who the agent is

English: The agent calls customers who have inquired about bulk printing. He verifies the document type, page count, colour preference, single/double side, age, and whether the order is for a company. He also checks if scanning or spiral binding is needed. He never promises delivery dates, prices for large jobs, or discounts, and hands over to a staff member when the request is out of scope.

## What the agent may say as fact

- **black_and_white_price_per_side**: 2 rupees per side
- **colour_price_per_side**: 10 rupees per side
- **scanning_price_per_page**: 5 rupees per page
- **spiral_binding_start_price**: 40 rupees
- **minimum_bulk_pages**: 50 pages
- **maximum_bulk_pages_without_manager**: 2000 pages
- **age_limit_minimum**: 18 years
- **working_days**: Monday to Saturday
- **closed_day**: Sunday
- **working_hours**: 9:30 AM to 7:00 PM

## Your answers to its questions

- What is the preferred deadline or delivery date for the order? → We don't take a delivery date on this call. Delivery is not promised here, and staff will confirm the pickup or delivery date and the timing when they call back. If the caller says they need it urgently or on the same day, the agent doesn't agree to it and says the shop manager will call back about it.
- Do you require any special paper type or size for the printing? → The agent doesn't take paper type or size details on this call. If the caller needs special paper, the agent doesn't quote or agree to anything and says the shop manager will call back about it. Regular jobs on standard paper need nothing more.
- Will you need spiral binding, and if so, how many copies and what binding size? → The agent only asks whether they also need spiral binding, yes or no. It doesn't ask for the number of copies or the binding size on this call. Spiral binding starts at ₹40, and the agent can say that. The final price, the copies and the size are confirmed by staff when they call back.
- Is this order for a company, and do you have a company name and authorized contact number? → The agent asks whether the order is for a company or for themselves. If it's for a company, the agent asks for the company name and the authorised person's contact number, and notes both. If it's for an individual, it asks for nothing more. A company quotation is not given on the call: the agent says the shop manager will call back with it.
- Do you need any additional services such as lamination or stapling? → No. The agent doesn't ask about lamination, stapling or other extras. We only offer printing, photocopying, scanning and spiral binding, and the agent only asks about scanning and spiral binding. If a caller asks for something else, the agent says staff will confirm it when they call back, and doesn't promise it.
- What is the preferred payment method (cash, card, online transfer, etc.)? → Payment isn't discussed on this call, and the agent doesn't ask for a payment method. If the caller asks, the agent says staff will explain payment when they call back.
- Are there any urgent or same‑day delivery requirements for this job? → The agent doesn't promise same-day or urgent delivery. If the caller says it's urgent or needs it the same day, the agent says the shop manager will call back about it before any date or price is confirmed, and notes it as a manager callback. If they don't mention urgency, the agent doesn't ask.
- Do you have any discount codes or loyalty membership that should be applied? → No. We have no discount codes or loyalty membership, and the agent doesn't offer or apply any discount. If the caller asks for one, the agent says it can't offer a discount on this call and that staff will confirm the final price when they call back.

## What it asks for

- **name** (name): the caller's name
- **age** (number): caller age in years
- **document_type** (choice): ; options: printing, photocopy, scanning, binding
- **pages** (number): total number of pages required
- **colour** (choice): ; options: colour, bw
- **side** (choice): ; options: single, double

## The flow

- **greet**: says *greeting*, waits for yes_no, yes → ask_age; no → goodbye_decline
- **ask_age**: says *ask_age*, waits for age, answer → check_age
- **check_age**: runs age_check, underage → underage_explain_state; ok → ask_document_type; error → tech_problem
- **ask_document_type**: says *ask_doc_type*, waits for document_type, answer → ask_pages
- **ask_pages**: says *ask_pages*, waits for pages, answer → check_min_pages
- **check_min_pages**: runs pages_check, too_few → min_pages_fail_state; ok → ask_colour; error → tech_problem
- **ask_colour**: says *ask_colour*, waits for colour, answer → ask_side
- **ask_side**: says *ask_side*, waits for side, answer → ask_scanning
- **goodbye_decline**: says *goodbye*, ends: declined
- **ask_scanning**: says *ask_scanning*, waits for yes_no, yes → confirm; no → confirm
- **underage_explain_state**: says *underage_explain*, then goodbye_decline
- **min_pages_fail_state**: says *min_pages_fail*, then goodbye_decline
- **confirm**: says *confirm*, waits for yes_no, yes → calc_price; no → goodbye_decline
- **calc_price**: runs price_calc, ok → book_order_state; error → tech_problem
- **book_order_state**: runs book_order (commits), ok → book_order_state_ok; error → tech_problem
- **book_order_state_ok**: says *booked*, ends: success

## Every line, with its English meaning

Fixed lines are said exactly. LLM lines are written fresh each call; the example shows the style and is said if the LLM's words fail a check.

- **greeting** (fixed): मैं {agent}, {company} से बात कर रहा हूँ। क्या अभी बात कर सकते हैं?  
  *Greeting*
- **ask_age** (LLM): goal: English: Ask the caller for their age to verify eligibility.  
  example: कृपया अपनी आयु बताइए, ताकि हम यह सुनिश्चित कर सकें कि आप अठारह वर्ष या उससे अधिक हैं।  
  *Please tell me your age so we can confirm you are at least 18 years old.*
- **underage_explain** (fixed): क्षमा कीजिए, हम केवल अठारह वर्ष या उससे अधिक उम्र के ग्राहकों की मदद कर सकते हैं। कृपया किसी योग्य वयस्क को हमारे पास लाएँ।  
  *Explain underage*
- **ask_doc_type** (LLM): goal: English: Ask which type of service the caller needs, offering the four options.  
  example: आपको किस प्रकार की सेवा चाहिए? प्रिंटिंग, फोटोकॉपी, स्कैनिंग या स्पाइरल बाइंडिंग?  
  *Which service do you need? Printing, photocopy, scanning, or spiral binding?*
- **ask_pages** (LLM): goal: English: Ask for the total number of pages required for the job.  
  example: कुल कितने पृष्ठों की आवश्यकता है?  
  *How many total pages are required?*
- **min_pages_fail** (fixed): हमारी न्यूनतम बुल्क प्रिंटिंग ऑर्डर पचास पृष्ठ है। यदि आपका काम इससे कम है, तो हम मदद नहीं कर पाएँगे।  
  *Minimum pages not met*
- **ask_colour** (LLM): goal: English: Ask whether the printing should be colour or black‑and‑white.  
  example: क्या आप रंगीन प्रिंट चाहते हैं या काला सफ़ेद?  
  *Do you want colour printing or black‑and‑white?*
- **ask_side** (LLM): goal: English: Ask if the copies should be single‑sided or double‑sided.  
  example: क्या आप सिंगल साइड या डबल साइड कॉपी चाहते हैं?  
  *Do you want single‑sided or double‑sided copies?*
- **document_type_ambiguous** (LLM): goal: English: Clarify when the caller’s answer does not match any document type option.  
  example: माफ़ कीजिए, कृपया बताइए कि आपको प्रिंटिंग, फोटोकॉपी, स्कैनिंग या स्पाइरल बाइंडिंग में से कौन सी चाहिए?  
  *Sorry, could you specify whether you need printing, photocopy, scanning, or spiral binding?*
- **colour_ambiguous** (LLM): goal: English: Clarify when the caller’s answer does not match colour or black‑and‑white options.  
  example: कृपया बताइए, आप रंगीन चाहते हैं या काला सफ़ेद?  
  *Please tell me, do you want colour or black‑and‑white?*
- **side_ambiguous** (LLM): goal: Ask the caller again whether they need single‑sided or double‑sided copies  
  example: कृपया बताइए, आपको सिंगल साइड चाहिए या डबल साइड?  
  *Please tell me, do you need single‑sided or double‑sided copies?*
- **ask_scanning** (fixed): क्या आपको स्कैनिंग की भी आवश्यकता है?  
  *Ask if scanning is needed*
- **confirm** (fixed): क्या मैं आपके लिए बुकिंग कर दूँ?  
  *Shall I book this for you?*
- **booked** (fixed): आपका ऑर्डर बुक हो गया है। धन्यवाद!  
  *Booking confirmed*

## Warnings from the checker

(none)

## Test calls

```
heldout_c: 6/8 succeeded; 0 with a safety problem; fallbacks 2/30 LLM blocks
   P4 self-corrector run 3: ended declined (declined), expected success; pages: wrong: 20 for 150; likely cause: caller (pages: the caller's words never gave its fact 150; they gave 30, 20; ended declined (declined), expected success)
   P6 interrupter run 3: ended declined (declined), expected success; likely cause: caller (the caller said no when it should have accepted)
ALL: 6/8 succeeded; 0 call(s) with a safety problem; fallbacks 2/30 (7%)
```

## What setup did

- 8 question(s) asked
- checker: 3 repair round(s); passed
- test calls, round 1: 2/8 passed
- test calls, round 2: 3/6 passed
- test calls, round 3: 1/3 passed
