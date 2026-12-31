Keep your internal reasoning under 140 words and output ONLY valid JSON immediately.

Design Acts {{ACT_START}} through {{ACT_END}} (EXACTLY {{ACT_COUNT_BATCH}} acts out of {{TOTAL_ACTS}} total acts) for this Japanese audio drama.

CREATIVE BRIEF:
{{BRIEF_JSON}}

LOCKED CAST ROSTER (ONLY these speakers exist; any minor character outside this list must be described by ナレーション):
{{CAST_ROSTER_JSON}}

PREVIOUS ACTS CONTEXT (if continuing a multi-batch plan):
{{PREVIOUS_ACTS_TAIL}}

PACING & NARRATIVE DEBT RULES:
1. Act 1 (`A01`) MUST start with the Cold Open hook + protagonist setup (never jump straight to the final climax).
2. Balance **Emotional Debt** (`抑圧・理不尽・ピンチ`) with **Micro-Payoffs** (`小さな証拠入手・味方の助け・伏線の仕込み`) so listeners stay hooked.
3. **Information Boundary (`forbidden_reveals`)**: Explicitly list secrets/trump cards that MUST NOT be revealed yet in each Act!
4. **Foreshadowing Continuity**: Every item planted in `foreshadowing_plant` must be paid off in a later Act (`foreshadowing_payoff`).
5. Final Act (`A{{TOTAL_ACTS}}` if included in this batch) MUST resolve all payoffs, deliver complete karmic/emotional closure, and end warmly without YouTube CTA.
6. Set realistic `scene_bg` and `bgm_mood` in Japanese (e.g., `自宅リビング・夜`, `静かな緊張`).

Output ONLY valid JSON:
{
  "acts": [
    {
      "act_id": "A01",
      "act_title": "場面タイトル（日本語）",
      "scene_bg": "場所と時間帯（例：会社の会議室・昼）",
      "bgm_mood": "BGMの雰囲気（例：不穏なピアノ / 静寂）",
      "act_goal": "この幕で達成する物語上の目的（日本語）",
      "emotional_debt": "視聴者に感じさせる緊張・理不尽・切なさ",
      "micro_payoff": "この幕で与える小さな前進・手がかり・温かさ",
      "foreshadowing_plant": ["この幕で張る伏線（なければ空配列）"],
      "foreshadowing_payoff": ["この幕で回収する伏線（なければ空配列）"],
      "forbidden_reveals": ["この幕では絶対にバラしてはいけない秘密・切り札"],
      "active_chars": ["登場するキャスト名（LOCKED CAST ROSTERから選択）"],
      "ending_hook": "次の幕へ引き込む終わりの余韻・引き（日本語）"
    }
  ]
}
