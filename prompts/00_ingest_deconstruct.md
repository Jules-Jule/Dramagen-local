Keep your internal reasoning under 120 words and output ONLY valid JSON immediately.

You are a Senior Story Architect building a structured, reusable pattern library for Japanese `#スカッと` (Sukatto), `#感動する話` (Kando), and `#馴れ初め` audio dramas.

SOURCE METADATA:
- Source Unit: {{UNIT_LABEL}}
- Character Length: {{CHAR_COUNT}}
- OPENING EXCERPT:
{{OPENING_EXCERPT}}

- FULL STORY OR CHRONOLOGICAL CHUNK SUMMARIES:
{{STORY_DIGEST}}

- ENDING EXCERPT:
{{ENDING_EXCERPT}}

CRITICAL ABSTRACTION RULES (ZERO-COPY):
1. **NO VERBATIM COPYING**: NEVER include character names (e.g., 菅原, 裕子, 高橋), company names, or copied sentences from the source.
2. Abstract EVERY item into **reusable dramatic mechanics, structural templates, artistic intent, and psychological dynamics**.
3. **Content Safety & Taste**:
   - If the source involves suicide/self-harm/gambling/addiction, abstract only as a soft indirect backstory trigger (`indirect_reference_only`), never explicit methods.
   - If the source involves adult intimacy / affair / romance tension, abstract the **atmospheric build-up & fade-to-black transition technique**, never explicit description.
4. Populate the 7 buckets below (1-2 high-value, distinct entries per bucket; skip a bucket `[]` only if truly absent in the story).
5. `motif_key` MUST be short snake_case ASCII (e.g. `silent_father_omelet_anchor`, `hidden_landlord_leverage`). Write `pattern`, `artistic_intent`, and `structural_template` in **natural Japanese** (except `motif_key`, `core_genre`, `sub_niche` in snake_case ASCII) so downstream Japanese writers apply them naturally!

Output ONLY valid JSON matching this schema:
{
  "core_genre": "sukatto|kando|naresome_kando",
  "sub_niche": "b2b_tech|office_power|divorce_affair|inlaw_housing|neighbor_parent|school_bully|medical_rescue|family_bond|romance_pure",
  "hooks_cold_open": [
    {
      "motif_key": "snake_case_id",
      "core_genre": "sukatto|kando|naresome_kando",
      "sub_niche": "sub_niche",
      "pattern": "冒頭の引き方・構成パターン（固有名詞なし・抽象化）",
      "structural_template": "『〇〇なセリフ』→ 語り手の状況提示 → 破滅/逆転を匂わせる2文の前振り",
      "artistic_intent": "聴者の感情（義憤・共感・謎）を最初の20秒で掴む狙い"
    }
  ],
  "motifs_suppression": [
    {
      "motif_key": "snake_case_id",
      "core_genre": "sukatto|kando|naresome_kando",
      "sub_niche": "sub_niche",
      "pattern": "主人公が抑圧・見下し・理不尽を受ける構造（固有名詞なし）",
      "artistic_intent": "後のカタルシスを生むための心理的負債の設計"
    }
  ],
  "motifs_trump_cards": [
    {
      "motif_key": "snake_case_id",
      "core_genre": "sukatto|kando|naresome_kando",
      "sub_niche": "sub_niche",
      "pattern": "立場を一気に逆転させる切り札・仕掛けの仕組み（固有名詞なし）",
      "artistic_intent": "偶然ではなく事前の伏線と現実的根拠で納得させる仕組み"
    }
  ],
  "motifs_kando_anchors": [
    {
      "motif_key": "snake_case_id",
      "core_genre": "sukatto|kando|naresome_kando",
      "sub_niche": "sub_niche",
      "pattern": "家族・恩人・仲間との絆や静かな優しさを描く感情の核",
      "artistic_intent": "スカッと展開に人間味と涙の余韻を与える役割"
    }
  ],
  "motifs_collapse": [
    {
      "motif_key": "snake_case_id",
      "core_genre": "sukatto|kando|naresome_kando",
      "sub_niche": "sub_niche",
      "pattern": "追い詰められた悪役の段階的反応（否認→逆ギレ/脅迫→偽りの謝罪）と末路",
      "artistic_intent": "読者のストレスを段階的に解放するカタルシス設計"
    }
  ],
  "jp_reality_context": [
    {
      "motif_key": "snake_case_id",
      "core_genre": "general|sukatto|kando",
      "sub_niche": "legal|corporate|real_estate|medical|school|family",
      "pattern": "日本で実際に使われる制度・契約・慣習・手続きの知識（例：内容証明郵便、登記名義、年間保守契約の遅延失効条項など）",
      "artistic_intent": "物語に生活実感と現実的な説得力を与える背景知識"
    }
  ],
  "transitions_atmosphere": [
    {
      "motif_key": "snake_case_id",
      "core_genre": "general|kando|naresome_kando",
      "sub_niche": "pacing|cliffhanger|atmosphere|fade_to_black",
      "pattern": "場面転換・緊張の緩急・余韻・大人同士の親密さを直接描写せず空気感で伝える手法",
      "artistic_intent": "聴覚ドラマとして場面の切り替えと品位を保つ演出意図"
    }
  ]
}
