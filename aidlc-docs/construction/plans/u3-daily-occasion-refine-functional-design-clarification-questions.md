# U3 Functional Design: Clarification Questions

**Unit**: U3 Daily, Occasion & Refine
**Source**: answers to Questions 14 and 18 in `u3-daily-occasion-refine-functional-design-plan.md`

The other 19 answers are option A and are clear. These two answers point the same way: place and venue norms are contextual recommendations, not universal rules. That direction is clear. What needs settling is how it fits one acceptance criterion and which place types stay.

---

## Clarification 1: US-5.5 and the "recommendation" wording

**Your answers**:
- Q14: "B (Religious service (3; modest attire may be appropriate depending on the venue and religious tradition; users should follow venue-specific guidance)."
- Q18: "B (Place norms are contextual recommendations, not universal dress-code requirements.)"

**The conflict**: the approved US-5.5 acceptance criterion says: "Given day 2 includes the Sagrada Família, when the plan is made, then the place is identified as a place of worship, and day 2's outfit covers shoulders and knees, with the explanation saying why."

Read strictly, "recommendations, not requirements" would let a plan for Sagrada Família show bare shoulders. That fails the criterion.

**How should U3 treat place norms?**

A) **(Recommended)** Norms are written as recommendations ("usually expected", "check the venue's own rules"), and code does not check them the way it checks the dress-code formality in Q16. The agent is told to follow the norm when the closet allows it. For a place of worship, it should choose covered shoulders and knees, and the explanation says why and suggests checking the venue. US-5.5 stays as written: it becomes a check of the AI's output, not a code rule. This keeps your wording and still meets the approved story.

B) Norms are recommendations, and US-5.5 is changed to: "...the place is identified as a place of worship, and the explanation recommends modest attire (for example covered shoulders and knees) and suggests checking the venue's rules." The outfit itself need not change. US-5.5 is a trip story that U4 (Emma Dai) relies on, so this story change needs Emma's agreement and is recorded as a requirements update.

C) Norms are recommendations in general, but a place of worship is checked in code like Questions 5 and 6: uncovered shoulders or knees are a problem unless the agent gives a reason (for example "no long trousers in the closet"), and the reason appears in the explanation. This is the strictest option and the closest to the current story.

X) Other (please describe after [Answer]: tag below)

[Answer]: A. Reasoning (Katherine Yang, 2026-12-12): "Place norms are recommendations, not code-enforced rules. However, the AI should follow them when the user's closet allows. For places of worship, such as Sagrada Família, the AI should recommend outfits with covered shoulders and knees and explain why. It should also advise users to check the venue's own rules. This preserves the existing US-5.5 acceptance criteria without making place norms strict validation rules."

---

## Clarification 2: The place-type list (Question 18)

Question 18's option B asked for the changes to the list, but the answer gave a principle rather than changes. Should the 8 proposed place types stay?

A) **(Recommended)** Keep all 8 types (place of worship, upscale restaurant or bar, museum or gallery, theater or concert hall, beach, park or hiking, office or government building, other). Reword every norm as a recommendation and end each with "check the venue's own rules". Drop the specific "no hats indoors for some" point, because it varies by tradition. Place of worship becomes: "modest attire is often expected, such as covered shoulders and knees; rules vary by venue and tradition".

B) Keep the 8 types with these changes (please list them).

X) Other (please describe after [Answer]: tag below)

[Answer]: A. Reasoning (Katherine Yang, 2026-12-12): "Keep the original eight categories, but word each as a contextual recommendation rather than a universal requirement. Each recommendation should end with 'Check the venue's own rules.' Remove the guidance about hats, since this varies by religious tradition."

---

## Interpretation recorded (tell Claude if it is wrong)

**Confirmed by Katherine Yang (2026-12-12)**: "Yes, Religious service stays at formality level 3 (smart casual), and code continues to validate that formality level. The modesty guidance about covered shoulders and knees is displayed as additional guidance only, not enforced as a code validation rule."

- **Q14 "Religious service"**: stays level 3 (smart casual). Code checks the formality as in Question 16. The modesty point is shown as guidance worded as you wrote it, and code does not check it (unless Clarification 1 is answered C). The other 17 guide types stay as proposed.

---

## Clarification Review (2026-12-12T23:02:16Z)

The three answers above were checked against US-5.5, the requirements and U4's dependencies.

| # | Checked against | Result | Consequence for the design |
| --- | --- | --- | --- |
| R1 | US-5.5 AC 1 (Sagrada Família: place of worship, covered shoulders and knees, explanation says why) | **Consistent.** The norm is passed to the agent, and the agent is told to follow it when the closet allows. The explanation must say why and add "Check the venue's own rules." | This AC is checked against the AI's output (a scenario test or manual check), not by a code validation rule. Code tests cover the deterministic parts: Nominatim `amenity=place_of_worship` maps to "place of worship"; the norm text reaches the agent's context; the explanation field is present |
| R2 | US-5.5 AC 2 (place not found: generic guidance, labeled) | **Consistent.** "Other" is one of the 8 types; its guidance is labeled generic and ends with "Check the venue's own rules." | None |
| R3 | FR-5.4 ("mapped to dress norms (D6)") and D6 (curated guidance first) | **Consistent.** The 8-type table is curated content. FR-5.4 does not say norms are enforced | No requirements change needed |
| R4 | FR-4.3, D6, D7 (curated dress-code guide, 15 to 20 types) | **Consistent.** Still 18 types. Religious service stays level 3, checked in code by the Question 16 rule; its modesty note is guidance only | None |
| R5 | NFR-Q.2, NFR-Q.3 (zero weather contradictions; closet faithfulness) | **Not affected.** These stay hard code checks. Place norms never override them | None |
| R6 | D13, US-7.1 (best owned item plus "to buy" card) | **Gap to note.** U2's gap finder knows missing categories, weather and formality, not modesty. Because place norms are recommendations, no "to buy" card is produced for them. If the closet has nothing covering shoulders or knees, the explanation says so | No new `GapType` and no shared-contract change. This is stated in the business rules for confirmation at the Functional Design gate |
| R7 | U4 dependency (U4 consumes `lookup_place` and place-type norms for trip days; `unit-of-work-dependency.md`: U3 owns the place-norm capability, U4 consumes only) | **Consistent; U4 should know.** U4's trip validator must treat place norms as recommendations too: it must not check them, and must not turn them into composition problems. The interface stays as planned in `component-methods.md` (`lookup_place` returns the place type or None; norms are looked up by type) | Recommend telling Emma Dai (U4 owner) about this decision. It changes no interface, so her approval is not required |
| R8 | Question 17 (place norms also used for occasion venues) | **Consistent.** The same recommendation behaviour applies to a named occasion venue (for example a church wedding) | None |

**Outcome**: no contradiction remains. No requirement, story or shared contract needs to change. R6 and R7 go into the Functional Design documents as stated rules.
