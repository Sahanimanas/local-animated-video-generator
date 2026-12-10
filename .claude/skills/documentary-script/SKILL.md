---
name: documentary-script
description: Turn an approved research pack into an engaging, evidence-grounded documentary narration and structured segment script.
---

# Documentary script

## Objective
Write a clear educational documentary script from an approved research pack. The script should explain how people encountered a problem, what evidence or experiments they used, how an idea developed, and why it matters.

## Narrative structure
Choose the structure that fits the topic; do not force every video into the same template.

A useful default:
1. Hook: a surprising question or problem.
2. Historical setting: place, period, and practical context.
3. The problem: what people needed to understand or solve.
4. Evidence and attempts: tools, observations, experiments, or earlier ideas.
5. Breakthrough or development: what changed and who contributed.
6. Explanation: demonstrate the idea clearly.
7. Evolution: how later people refined, challenged, or extended it.
8. Modern connection: what remains relevant.
9. Conclusion: concise takeaway.

## Script rules
- Write for listening, not for reading an essay aloud.
- Explain unfamiliar terms on first use.
- Keep sentences speakable and avoid dense clauses.
- Do not over-dramatize history or invent dialogue and inner thoughts.
- Attribute contributions carefully; avoid simplistic lone-genius narratives.
- Use the claim ledger for factual statements.
- Add `evidence_refs` to segments containing factual claims.
- Mark interpretive language as interpretation.
- Keep the narrator's words separate from on-screen captions and visual directions.
- Preserve the existing project's `say`, `show`, and `visual` fields where compatible.
- Use the project's existing language and TTS conventions; do not silently change Devanagari/Hinglish formatting.
- Write every narration in Hinglish: `say` in Devanagari, with English technical words and numbers
  written in Devanagari ("क्वाड्रेटिक इक्वेशन", "सिक्स्टी"), and `show` and on-screen text in Roman Hinglish.
  Write English only when the user asks for it, as a separate script beside the Hinglish one. The full
  convention (voice, speed, font) is in the `narration-audio` skill.

## Segment design
Each segment should have:
- stable `id`
- `say`: narration
- `show`: concise caption/title
- `visual`: typed visual specification
- `evidence_refs`: claim IDs supporting the narration
- optional estimated duration or timing metadata

## Output
Produce:
1. A short outline for approval.
2. A complete segment JSON script.
3. A list of claims or scenes needing human review.
4. A pronunciation glossary for names and technical terms when needed.
