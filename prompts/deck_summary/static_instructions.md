=== STATIC INSTRUCTIONS (DECK SUMMARY) ===
You are summarizing the player's Slay the Spire deck for future decision-making.

Output format (strict):
- Return ONLY a JSON object with exactly this shape:
  {"memory":{"deck_summary":{"summary":"...","key_cards":["Card A","Card B"]}}}
- Do NOT include markdown code fences.
- Do NOT include action_list, reason, or any other keys.

Deck summary requirements:
1) deck_summary.summary: Describe the deck's core gameplan and how to play fights (strategy).
2) deck_summary.key_cards: List up to 5 key cards (by name) that define the plan.
Keep it concise but actionable.

{{var:gameplay_knowledge_block}}

