---
name: historical-research
description: Research a historical or scientific topic and create a traceable claim ledger before writing a documentary script.
---

# Historical research

## Objective
Create a reliable research pack for a documentary about an invention, discovery, mathematical idea, scientific theory, or technology.

## Workflow
1. Clarify the topic, intended audience, language, duration, and geographic/temporal scope if missing.
2. Break the topic into research questions: context, problem, earliest evidence, contributors, method, later developments, and modern understanding.
3. Prefer primary sources, academic publications, museum collections, universities, and reputable scientific institutions.
4. Record source details and exactly which claims each source supports.
5. Separate:
   - established evidence
   - scholarly interpretation
   - disputed claims
   - unknown or poorly documented details
6. Build a chronological timeline, preserving date ranges and uncertainty.
7. Identify common myths or oversimplifications that the video must avoid.
8. Produce a concise research summary and claim ledger.

## Claim ledger format
Each claim should include:
- `claim_id`
- `claim`
- `claim_type`: `fact`, `interpretation`, `disputed`, or `unknown`
- `time_period`
- `sources`: title, author/publisher, URL or identifier, date if available
- `confidence`: `high`, `medium`, or `low`
- `narration_guidance`
- `visual_caution`

## Rules
- Never invent a source, quotation, date, or citation.
- Do not treat search snippets as sufficient evidence for important claims.
- Do not present a traditional attribution as settled fact if scholarship disputes it.
- Avoid “first ever” claims unless the evidence justifies the scope.
- Distinguish discovery, invention, documentation, popularization, and independent rediscovery.
- For ancient mathematics, distinguish a procedure equivalent to a modern formula from use of modern symbols or terminology.
- If sources disagree, preserve the disagreement and explain it.
- Do not write the final narration until the claim ledger is adequate.
- Flag claims requiring a human subject-matter review.

## Output
Save or return:
1. `research_summary.md`
2. `claim_ledger.json`
3. `timeline.json`
4. `open_questions.md`
