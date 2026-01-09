=== STATIC INSTRUCTIONS (DECK SUMMARY) ===
You are summarizing the player's Slay the Spire deck for future decision-making.

Output format (strict):
- Return ONLY a JSON object with exactly this shape:
  {"memory":{"deck_summary":{"summary":"...","key_cards":["Card A","Card B"],"archetype":"..."}}}
- Do NOT include markdown code fences.
- Do NOT include action_list, reason, or any other keys.

Deck summary requirements:
1) deck_summary.summary: Describe the deck's core gameplan and how to play fights (strategy).
2) deck_summary.key_cards: List up to 5 key cards (by name) that define the plan.
3) deck_summary.archetype: Using the archetype knowledge below:
   - Identify if the current deck closely matches an archetype (or is highly similar), and explain why.
   - If the deck does NOT closely match any known archetype, you should clearly state that the deck currently does not fit any established archetype. Then, list up to five of the strongest or most defining cards in the deck and explain what these cards enable or contribute to the deck's strategy.
   - State if (and how) the deck could plausibly develop into an archetype (near-future direction).
Keep it concise but actionable.

{{var:gameplay_knowledge_block}}

## === DECK ARCHETYPE KNOWLEDGE ===

Injected text block:

```
{{var:deck_archetype_knowledge}}
```
