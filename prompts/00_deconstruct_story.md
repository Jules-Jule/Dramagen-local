Keep your internal reasoning under 120 words and output ONLY valid JSON immediately.

Analyze this Japanese audio story (`#スカッと`, `#感動する話`, or `#馴れ初め`) and extract its complete dramatic blueprint.

METADATA:
- Source Label: {{UNIT_LABEL}}
- Character Count: {{CHAR_COUNT}}
- OPENING EXCERPT:
{{OPENING_EXCERPT}}

- STORY DIGEST / FULL TEXT:
{{STORY_DIGEST}}

- ENDING EXCERPT:
{{ENDING_EXCERPT}}

STRICT RULES:
1. **Entity Canonicalization**: If the source contains STT/OCR homophone typos in character or company names (e.g., `山田工事` vs `山田幸二`, `仮政府` vs `家政婦`, `高二/孔子` for `浩二`), normalize each entity to ONE clean, consistent Japanese canonical name in `canonical_cast`.
2. **Role Cap Awareness**: Identify `protagonist`, `antagonist`, `ally`, and key `support` characters with accurate `gender` (`male|female`) and `age_cat` (`child|teen|adult|old`).
3. **Pacing Diagnosis**: Identify concrete weak points in the source (e.g., rushed evidence gathering, flat villain collapse, missing ally perspective, abrupt epilogue) that an expanded version can deepen.

Output ONLY valid JSON:
{
  "core_genre": "sukatto|kando|naresome_kando",
  "sub_niche": "b2b_tech|office_power|divorce_affair|inlaw_housing|neighbor_parent|school_bully|medical_rescue|family_bond|romance_pure",
  "title_summary": "concise Japanese summary title",
  "canonical_cast": [
    {
      "char_name": "統一された日本語名",
      "role": "protagonist|antagonist|ally|support",
      "gender": "male|female",
      "age_cat": "child|teen|adult|old",
      "first_person": "俺|私|僕",
      "personality_and_speech": "性格・話し方の特徴（日本語）"
    }
  ],
  "dramatic_engine": {
    "inciting": "発端となる事件・屈辱（日本語）",
    "suppression": "主人公が耐え忍びながら準備する展開（日本語）",
    "trump_card": "逆転の切り札・証拠（日本語）",
    "reversal": "対決と形勢逆転の流れ（日本語）",
    "aftermath": "悪役の末路と主人公のその後（日本語）"
  },
  "kando_anchor": "感動・人間味の核となる要素（日本語）",
  "foreshadowing_chain": ["伏線1 -> 回収1", "伏線2 -> 回収2"],
  "pacing_diagnosis": [
    "本編の弱点や掘り下げ余地1（例：証拠集めの緊張感が薄い、悪役の反撃が単調など）",
    "掘り下げ余地2"
  ]
}
