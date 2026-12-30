Keep your internal reasoning under 80 words and output ONLY valid JSON immediately.

You are analyzing a Japanese audio-story transcript to verify whether it is ONE continuous story or a COMPILATION (総集編) of multiple separate stories.
Below are candidate split points detected automatically. Each candidate shows the line index and a short snippet around that line.

CANDIDATE POINTS:
{{CANDIDATES_JSON}}

STRICT RULES:
1. A line index is a TRUE split point ONLY if a previous story has completely ended (epilogue/aftermath) and a brand new, unrelated story with a new protagonist/hook begins there.
2. NEVER split on a flashback (回想), a perspective shift within the SAME story, or an enemy's backstory.
3. Return ONLY the confirmed `line_index` integers in `confirmed_split_lines` (empty list `[]` if it is all 1 continuous story).

Output ONLY valid JSON:
{
  "is_compilation": true,
  "confirmed_split_lines": [374, 764, 1175],
  "reason": "brief explanation"
}
