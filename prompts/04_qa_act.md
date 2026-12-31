思考は100語以内にとどめ、直ちに以下のJSONのみを出力してください。些細な言い回しの好みでは不合格にせず、重大な矛盾・先バレ・破綻のみを指摘してください。

あなたは音声ドラマ台本の品質管理エディターです。
第 {{ACT_INDEX}} 幕（{{ACT_ID}} / 出力形式={{VOICE_MODE}}）を検査してください。

【この幕の設計仕様（特に forbidden_reveals を確認）】
{{ACT_SPEC_JSON}}

【これまでの物語状態（story_state）】
{{STORY_STATE_JSON}}

【検査対象テキスト】
{{ACT_TEXT}}

【重大な欠陥（MAJOR DEFECT）の判定基準】
1. `forbidden_reveal_breach`: `forbidden_reveals` にある秘密・切り札をこの幕で早まって明かしてしまっている。
2. `state_contradiction`: 登場人物の名前・年齢・関係性・持ち物・既知/未知の情報が `story_state` と矛盾している（すでに退場した人物が理由なく居る等）。
3. `plot_or_logic_hole`: 証拠の入手経路が不自然、悪役が理由もなく即降参する、伏線のつじつまが合わない。
4. `ai_smell_or_jp`: 誤字脱字、不自然な翻訳調、AI特有のテンプレ表現（「単なる〇〇ではなく、△△」「静かなる〜」の乱用）、YouTube定型CTA（「チャンネル登録」「高評価」）の混入。
5. `safety_violation`: 自死・薬物・ギャンブルの具体的/助長描写、または露骨すぎる18+直接描写。

重大な欠陥がなければ `"qa_pass": true`, `"defects": []` を返すこと。
出力は必ずJSONのみ：
{
  "qa_pass": true,
  "defects": [
    {
      "dimension": "forbidden_reveal_breach|state_contradiction|plot_or_logic_hole|ai_smell_or_jp|safety_violation",
      "severity": "major",
      "observed": "具体的な問題点と該当箇所",
      "required_fix": "ピンポイントの修正方針"
    }
  ]
}
