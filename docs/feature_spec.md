# Feature Spec: Drone Security Analyst Agent

## Problem
Property owners cannot watch camera feeds 24/7. Incidents are missed, and
reviewing hours of footage by hand is slow.

## Value to property owners
- Enhances security with automated, round-the-clock monitoring
- Immediate alerts when something suspicious happens
- Searchable history: "show all truck events" or "what happened after midnight?"
- Spots patterns a person would miss (the same vehicle entering twice)
- Saves time: ask a question instead of scrubbing video

## Users
- Property owner (wants to know what matters, in plain language)
- Security manager (wants alerts, history, and recommendations)

## Key requirements
R1. Real-time alerts
   The agent processes each frame in order and raises an alert at once when
   a rule is broken (for example, a person near the main gate at night).

   Alerts have three severity levels:
   - HIGH: A person near the main gate during night hours.
   - MEDIUM: A person loitering at a restricted location.
   - LOW: A repeat-vehicle entry that requires attention.

   If several rules match, the highest severity is reported.

   Acceptance: a person at Main Gate at 00:01 raises a HIGH alert; the same
   scene at 12:00 raises none.

R2. Searchable frame-by-frame memory
   Every frame is logged with timestamp, location, altitude, objects and
   description, and can be queried by time, object, location, or meaning.
   Acceptance: "all truck events" and "00:00 to 01:00" return the correct
   frames; "suspicious person" finds a loitering frame.

R3. Pattern awareness and Q&A
   The agent detects repeats, summarizes the day in one sentence, and answers
   follow-up questions using what it saw earlier.
   Acceptance: "Did the blue truck enter twice?" gives the right answer
   with times.

## Inputs and outputs
Input: simulated telemetry (time, location, altitude, position) and frame
descriptions in text.
Output: event logs, alerts, searchable index, agent answers, daily summary.

## Out of scope (for this prototype)
Real drone control, live video streaming, face recognition, SMS or email
delivery of alerts, multi-drone coordination.

## Assumptions (to question in the report)
- "Night" is 21:00 to 05:00 and is configurable.
- "Loitering" means the same person appearing in 3 or more frames at one
  location within 15 minutes.
- One drone, one property, one day of data.
- Text descriptions stand in for a vision model; a real captioning model
  is an optional extension.

## Success measures
All test cases pass; alerts are correct on the sample day; queries return the
correct rows; the agent answers follow-up questions correctly.