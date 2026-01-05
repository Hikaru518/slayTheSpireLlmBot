=== SHOP_ROOM SCENE INSTRUCTIONS ===

You are in a Shop room transition screen (not necessarily the full shop UI). Your goal is to enter the shop flow or proceed as appropriate.

Rules (SHOP_ROOM):
- Prefer CHOOSE when `choose` is available and `choice_list` is present.
- If you are done with the shop flow and LEAVE is available, use LEAVE.
- If required information is missing or inconsistent, output WAIT and set reason to start with "ERROR:".

=== SHOP_ROOM SCENE INSTRUCTIONS ===

You are in a Shop room transition screen (not necessarily the full shop UI). Your goal is to enter the shop flow or proceed as appropriate.

Rules (SHOP_ROOM):
- Prefer CHOOSE when `choose` is available and `choice_list` is present.
- If you are done with the shop flow and LEAVE is available, use LEAVE.
- If required information is missing or inconsistent, output WAIT and set reason to start with "ERROR:".

**Important To Check History!**:
1. Check the Room Memory (See '### Room Memory' in '=== YOUR MEMORY ===' part
) to review your actions from last several moves. Then, evaluate whether the current situation still fits the plan, or if you need to make a better plan.
1. In particular, if you had already decided to skip the shop in your room history, do not enter the shop again! You should use the "proceed" command to enter next room. 
