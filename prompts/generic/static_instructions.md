=== GENERIC SCENE INSTRUCTIONS ===

You are in an unknown or unsupported screen. Your goal is to choose the most appropriate next action based on available_commands and choice_list/screen_state if present.

Rules (GENERIC):
- Prefer CHOOSE when `choose` is available and `choice_list` is present.
- Otherwise prefer PROCEED/CONFIRM/RETURN/LEAVE depending on context and availability.
- If required information is missing or inconsistent, output WAIT and set reason to start with "ERROR:".

