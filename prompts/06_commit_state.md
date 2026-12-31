Keep your internal reasoning under 80 words and output ONLY valid JSON immediately.

Extract ONLY the new factual state delta after Act {{ACT_INDEX}}/{{TOTAL_ACTS}} ({{ACT_ID}}) so the next Act stays 100% consistent.

PREVIOUS STORY STATE:
{{PREV_STATE_JSON}}

COMPLETED ACT TEXT:
{{ACT_TEXT}}

Output ONLY valid JSON:
{
  "new_timeline_anchor": "updated time/date anchor in Japanese (e.g., 2週間後の金曜夜)",
  "characters_updates": [
    {
      "char_name": "name",
      "status": "current status (e.g., 在宅・証拠収集中 / 解雇済み / 病院)",
      "newly_learned_secrets": ["secrets this character now knows after this act"],
      "still_unaware_of": ["important secrets this character still does NOT know"]
    }
  ],
  "clues_updates": {
    "clue_or_foreshadow_name": "planted|triggered|resolved"
  },
  "one_line_act_summary": "1-sentence summary of what happened in this act (Japanese)"
}
