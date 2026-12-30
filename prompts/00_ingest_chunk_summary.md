Keep your internal reasoning brief (under 100 words) and output ONLY valid JSON immediately.

You are summarizing Chunk {{CHUNK_INDEX}}/{{TOTAL_CHUNKS}} of a long Japanese Kando / Sukatto audio story so another analyst can extract reusable story mechanics.

CHUNK TEXT:
{{CHUNK_TEXT}}

Extract ONLY what actually happens in this chunk (concise Japanese or English):
1. `characters_and_roles`: who appears and their relational dynamic.
2. `events_and_turns`: key situations, escalations, evidence gathering, or twists in order.
3. `legal_or_lifestyle_details`: any specific Japanese legal, workplace, medical, housing, or daily-life procedures mentioned.
4. `emotional_beats`: moments of suppression, warmth/kando, or confrontation.

Output ONLY valid JSON:
{
  "chunk_index": {{CHUNK_INDEX}},
  "summary": "concise chronological summary (150-250 words)",
  "legal_or_lifestyle_details": ["list of specific Japanese procedural/daily details"],
  "emotional_beats": ["key suppression, warmth, or payoff beats"]
}
