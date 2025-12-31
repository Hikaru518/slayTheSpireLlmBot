"""suggestion_generator.py (v0.2 T4)

Coordinates the full suggestion generation pipeline:
- trigger-condition checks based on CommunicationMod state
- prompt rendering (PromptEngine)
- async LLM call (LLMClient) using a single-worker ThreadPoolExecutor
- cancellation when newer state arrives

This module must not print to stdout (stdout is protocol-only).
"""

from __future__ import annotations

from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
import logging
import threading
import time
from typing import Any, Callable, Optional
import uuid

from knowledge_base import KnowledgeBase
from config import LLMRoutingConfig
from llm_client import create_llm_client, extract_first_json_object, strip_code_fences
from state_store import extract_prompt_entities
from turn_history import TurnHistoryBuffer
from transport import send_command


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SuggestionResultV03:
    """v0.3 parsed suggestion result (strict JSON).

    Schema (as requested):
      {"action_list": [...], "reason": "..."}

    Notes:
    - `errors` is internal but used for UI gating and traceability.
    - When `errors` is non-empty, callers must not auto-execute commands.
    """

    action_list: list[dict[str, Any]]
    reason: str
    errors: list[str]
    format: str = "instruction_list_v0_3_obj"


@dataclass
class RewardFlowHistoryBuffer:
    """Rolling history for the reward-flow (COMBAT_REWARD <-> CARD_REWARD).

    Stores recent LLM suggestions as {action, reason} pairs.

    Reset rules:
    - Clear when leaving reward screens (scene_type not in {COMBAT_REWARD, CARD_REWARD})
    - Clear when floor changes (best-effort) to avoid cross-floor leakage
    """

    max_entries: int = 5
    _floor: int | None = None
    _entries: deque[dict[str, Any]] = field(default_factory=deque)

    def reset_if_needed(self, *, scene_type: str, state: dict[str, Any]) -> None:
        st = str(scene_type or "").strip().upper()
        if st not in ("COMBAT_REWARD", "CARD_REWARD"):
            self._floor = None
            self._entries.clear()
            return

        gs = _safe_dict(state.get("game_state"))
        floor = gs.get("floor")
        if isinstance(floor, int):
            if self._floor is None:
                self._floor = floor
            elif floor != self._floor:
                self._floor = floor
                self._entries.clear()

    def append_suggestion(self, action: Any, reason: Any) -> None:
        a = str(action).strip() if action is not None else ""
        r = str(reason).strip() if reason is not None else ""
        if not a and not r:
            return
        self._entries.append({"action": a, "reason": r})
        while len(self._entries) > int(self.max_entries):
            self._entries.popleft()

    def to_list(self) -> list[dict[str, Any]]:
        return list(self._entries)


def _parse_action_list_reason_strict_json(raw_text: str) -> SuggestionResultV03:
    """Strict JSON parser for v0.3 InstructionList.

    Expected shape:
      {"action_list": [<action_object>, ...], "reason": "<string>"}
    """
    errors: list[str] = []
    cleaned = strip_code_fences(raw_text or "")

    obj = extract_first_json_object(cleaned)
    if obj is None:
        return SuggestionResultV03(
            action_list=[],
            reason="",
            errors=["LLM output is not a JSON object (strict mode)."],
        )

    if "action_list" not in obj:
        errors.append("Missing required field: action_list")
    if "reason" not in obj:
        errors.append("Missing required field: reason")

    action_list_raw = obj.get("action_list")
    reason_raw = obj.get("reason")

    action_list: list[dict[str, Any]] = []
    if isinstance(action_list_raw, list):
        for i, x in enumerate(action_list_raw):
            if not isinstance(x, dict):
                errors.append(f"action_list[{i}] must be an object")
                continue
            action_list.append(dict(x))
    else:
        errors.append("action_list must be a list of objects")

    reason = ""
    if isinstance(reason_raw, str):
        reason = reason_raw.strip()
    else:
        errors.append("reason must be a string")

    return SuggestionResultV03(action_list=action_list, reason=reason, errors=errors)


def _action_obj_type(action: dict[str, Any]) -> str:
    t = action.get("type")
    return str(t).strip().upper() if isinstance(t, str) else ""


def _action_obj_to_display(action: dict[str, Any]) -> str:
    """Human-friendly one-line summary (used for UI display + turn history)."""
    t = _action_obj_type(action)
    if t == "PLAY":
        cu = action.get("card_uuid")
        if isinstance(cu, str) and cu.strip():
            return f"PLAY_UUID {cu.strip()}"
        return "PLAY_UUID <missing>"
    if t == "END":
        return "END"
    if t == "WAIT":
        frames = action.get("frames")
        if isinstance(frames, int):
            return f"WAIT {frames}"
        return "WAIT"
    if t == "CHOOSE":
        if isinstance(action.get("choice_index"), int):
            return f"CHOOSE {int(action['choice_index'])}"
        cn = action.get("choice_name")
        if isinstance(cn, str) and cn.strip():
            return f"CHOOSE {cn.strip()}"
        return "CHOOSE <missing>"
    if t == "SKIP":
        return "SKIP"
    if t == "PROCEED":
        return "PROCEED"
    if t == "CONFIRM":
        return "CONFIRM"
    if t == "RETURN":
        return "RETURN"
    if t == "CANCEL":
        return "CANCEL"
    if t == "LEAVE":
        return "LEAVE"
    if t == "STATE":
        return "STATE"
    if t == "POTION":
        mode = action.get("mode")
        slot = action.get("slot")
        if isinstance(mode, str) and isinstance(slot, int):
            ti = action.get("target_index")
            if isinstance(ti, int):
                return f"POTION {mode.strip()} {slot} {ti}"
            return f"POTION {mode.strip()} {slot}"
        return "POTION <invalid>"
    return f"{t or '<missing type>'}"


def _combat_hand_index_by_uuid(state: dict[str, Any], card_uuid: str) -> int | None:
    """Return 1-based hand index for the card_uuid in current COMBAT hand."""
    gs = _safe_dict(state.get("game_state"))
    cs = _safe_dict(gs.get("combat_state"))
    hand = _safe_list(cs.get("hand"))
    u = (card_uuid or "").strip()
    if not u:
        return None
    for i, c in enumerate(hand):
        if not isinstance(c, dict):
            continue
        cu = c.get("uuid")
        if isinstance(cu, str) and cu.strip() == u:
            return i + 1
    return None


def _validate_action_obj(
    *,
    action: dict[str, Any],
    scene_type: str,
    state: dict[str, Any],
    allowed_verbs: set[str],
) -> list[str]:
    """Validate one action object; returns list of errors (empty if valid)."""
    errors: list[str] = []
    t = _action_obj_type(action)
    if not t:
        return ["Missing required field: type"]

    # Global key guards (best-effort). We enforce per-type allowed keys to reduce drift.
    def _only_keys(allowed: set[str]) -> None:
        extra = [k for k in action.keys() if k not in allowed]
        if extra:
            errors.append(f"{t}: extra keys not allowed: {sorted(extra)}")

    if t == "PLAY":
        _only_keys({"type", "card_uuid", "target_index"})
        cu = action.get("card_uuid")
        if not isinstance(cu, str) or not cu.strip():
            errors.append("PLAY: card_uuid must be a non-empty string")
        else:
            # In COMBAT we require the card to exist in the current hand snapshot.
            if scene_type == "COMBAT":
                idx = _combat_hand_index_by_uuid(state, cu)
                if idx is None:
                    errors.append(f"PLAY: card_uuid not found in current hand: {cu}")
        ti = action.get("target_index")
        if ti is not None and not isinstance(ti, int):
            errors.append("PLAY: target_index must be an int if provided")

        if allowed_verbs and "play" not in allowed_verbs:
            errors.append("PLAY: verb 'play' not in available_commands")
        return errors

    if t == "END":
        _only_keys({"type"})
        if allowed_verbs and "end" not in allowed_verbs:
            errors.append("END: verb 'end' not in available_commands")
        return errors

    if t == "WAIT":
        _only_keys({"type", "frames"})
        frames = action.get("frames")
        if frames is not None and not isinstance(frames, int):
            errors.append("WAIT: frames must be an int if provided")
        if allowed_verbs and "wait" not in allowed_verbs:
            errors.append("WAIT: verb 'wait' not in available_commands")
        return errors

    if t == "CHOOSE":
        _only_keys({"type", "choice_index", "choice_name"})
        has_i = "choice_index" in action and isinstance(action.get("choice_index"), int)
        has_n = (
            "choice_name" in action
            and isinstance(action.get("choice_name"), str)
            and str(action.get("choice_name")).strip()
        )
        if has_i and has_n:
            errors.append(
                "CHOOSE: provide either choice_index or choice_name, not both"
            )
        if not has_i and not has_n:
            errors.append(
                "CHOOSE: must provide choice_index (int) or choice_name (str)"
            )
        if allowed_verbs and "choose" not in allowed_verbs:
            errors.append("CHOOSE: verb 'choose' not in available_commands")
        return errors

    if t in ("SKIP", "PROCEED", "CONFIRM", "RETURN", "CANCEL", "LEAVE", "STATE"):
        _only_keys({"type"})
        verb = t.lower()
        if allowed_verbs and verb not in allowed_verbs:
            errors.append(f"{t}: verb {verb!r} not in available_commands")
        return errors

    if t == "POTION":
        _only_keys({"type", "mode", "slot", "target_index"})
        mode = action.get("mode")
        if not isinstance(mode, str) or mode.strip().lower() not in ("use", "discard"):
            errors.append("POTION: mode must be 'use' or 'discard'")
        slot = action.get("slot")
        if not isinstance(slot, int):
            errors.append("POTION: slot must be an int")
        ti = action.get("target_index")
        if ti is not None and not isinstance(ti, int):
            errors.append("POTION: target_index must be an int if provided")
        if allowed_verbs and "potion" not in allowed_verbs:
            errors.append("POTION: verb 'potion' not in available_commands")
        return errors

    return [f"Unsupported action type: {t}"]


def _safe_dict(v: Any) -> dict[str, Any]:
    return v if isinstance(v, dict) else {}


def _safe_list(v: Any) -> list[Any]:
    return v if isinstance(v, list) else []


def _norm_command_token(v: Any) -> str:
    if not isinstance(v, str):
        return ""
    return v.strip().lower()


def _command_name(command: str) -> str:
    # Command verb is the first token.
    if not isinstance(command, str):
        return ""
    parts = command.strip().split()
    return parts[0].strip().lower() if parts else ""


def _infer_scene_type(game_state: dict[str, Any]) -> str:
    """Infer the actual scene type from game_state.

    When screen_type is "NONE", we check room_phase to determine the actual scene.
    This handles the case where combat has screen_type="NONE" but room_phase="COMBAT".
    """
    screen_type = str(game_state.get("screen_type", "")).strip().upper()

    # If screen_type is explicit and not NONE, use it.
    if screen_type and screen_type != "NONE":
        return screen_type

    # When screen_type is NONE, infer from room_phase.
    room_phase = str(game_state.get("room_phase", "")).strip().upper()
    if room_phase == "COMBAT":
        return "COMBAT"

    # Fallback: return NONE if we can't infer.
    return screen_type if screen_type else "NONE"


def _check_intent_valid(state: dict[str, Any]) -> tuple[bool, str]:
    """Check if monster intents in COMBAT scene are valid.

    Returns (is_valid, reason).
    Invalid intents include:
    - "debug" literal value
    - non-string type
    - empty or None values

    Only applies to COMBAT scene; other scenes always return (True, "").
    """
    game_state = _safe_dict(state.get("game_state"))
    scene_type = _infer_scene_type(game_state)

    # Only check intents in COMBAT scene
    if scene_type != "COMBAT":
        return True, ""

    combat_state = _safe_dict(game_state.get("combat_state"))
    monsters = _safe_list(combat_state.get("monsters"))

    for idx, monster in enumerate(monsters):
        if not isinstance(monster, dict):
            continue

        intent = monster.get("intent")

        # Check for "debug" literal
        if isinstance(intent, str) and intent.strip().lower() == "debug":
            return (False, f"Monster {idx} has intent='debug' (debug value detected)")

        # Check for non-string, empty, or None
        if not isinstance(intent, str):
            return (
                False,
                f"Monster {idx} has invalid intent type ({type(intent).__name__})",
            )

        if not intent.strip():
            return (False, f"Monster {idx} has empty intent")

    return True, ""


def _retry_state_fetch(max_retries: int = 3, backoff_seconds: float = 0.5) -> bool:
    """Attempt to fetch a fresh state by sending STATE command.

    Returns True if retry was initiated, False if no retries were performed.
    This is a best-effort retry mechanism; the actual state update
    will come asynchronously via stdin and be processed by the main loop.

    Note: This should only be called from the main thread or when
    no other state-sensitive operations are in progress.
    """
    if max_retries <= 0:
        logger.debug("No retries requested for STATE fetch")
        return False

    logger.info(
        "Initiating STATE fetch retry: max_retries=%d, backoff=%.2fs",
        max_retries,
        backoff_seconds,
    )

    for attempt in range(max_retries):
        try:
            logger.debug(f"STATE fetch attempt {attempt + 1}/{max_retries}")
            send_command("STATE")

            # Wait before retry (except for last attempt)
            if attempt < max_retries - 1:
                time.sleep(backoff_seconds)

            logger.debug(f"STATE command sent (attempt {attempt + 1}/{max_retries})")
            return True

        except Exception as e:
            logger.warning(f"STATE fetch attempt {attempt + 1} failed: {e}")

            # Last attempt failed completely
            if attempt == max_retries - 1:
                logger.error("All STATE fetch retry attempts failed")
                return False

            # Wait before retry
            time.sleep(backoff_seconds)

    return False


def _dedup_preserve_case(names: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for n in names:
        key = n.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(n)
    return out


def _combat_entities_for_knowledge(
    state: dict[str, Any],
) -> tuple[list[str], list[str]]:
    """Return (hand_card_names, power_names_in_combat) for COMBAT knowledge lookup."""
    game_state = _safe_dict(state.get("game_state"))
    combat_state = _safe_dict(game_state.get("combat_state"))
    hand = _safe_list(combat_state.get("hand"))
    monsters = _safe_list(combat_state.get("monsters"))
    player = _safe_dict(combat_state.get("player"))

    hand_names: list[str] = []
    for c in hand:
        if isinstance(c, dict):
            n = c.get("name")
            if isinstance(n, str) and n.strip():
                hand_names.append(n.strip())

    power_names: list[str] = []
    for p in _safe_list(player.get("powers")):
        if isinstance(p, dict):
            n = p.get("name")
            if isinstance(n, str) and n.strip():
                power_names.append(n.strip())
    for m in monsters:
        if not isinstance(m, dict):
            continue
        for p in _safe_list(m.get("powers")):
            if isinstance(p, dict):
                n = p.get("name")
                if isinstance(n, str) and n.strip():
                    power_names.append(n.strip())

    return _dedup_preserve_case(hand_names), _dedup_preserve_case(power_names)


def _build_combat_knowledge_payload(
    kb: KnowledgeBase, state: dict[str, Any]
) -> dict[str, Any]:
    """Build structured combat knowledge (no archetypes)."""
    hand_cards, power_names = _combat_entities_for_knowledge(state)

    card_descriptions: dict[str, str] = {}
    for name in hand_cards:
        v = kb.query_card(name)
        if isinstance(v, str) and v.strip():
            card_descriptions[name] = v.strip()

    power_definitions: dict[str, str] = {}
    for name in power_names:
        v = kb.query_power(name)
        if isinstance(v, str) and v.strip():
            power_definitions[name] = v.strip()

    return {
        "card_descriptions": card_descriptions,
        "power_definitions": power_definitions,
    }


class SuggestionGenerator:
    """Asynchronous LLM suggestion generator (single in-flight task)."""

    def __init__(
        self,
        *,
        prompt_engine: Any,
        llm_client: Any,
        routing_config: LLMRoutingConfig | None = None,
        llm_client_factory: Callable[[Any], Any] | None = None,
        knowledge_base: KnowledgeBase | None = None,
        min_interval_seconds: float = 1.0,
        supported_screen_types: Optional[set[str]] = None,
        stream_handler: Callable[[str, str], None] | None = None,
        trace_recorder: Any | None = None,
    ) -> None:
        self.prompt_engine = prompt_engine
        self.llm_client = llm_client
        self.routing_config = routing_config
        self.llm_client_factory = llm_client_factory or create_llm_client
        self.knowledge_base = knowledge_base
        self.stream_handler = stream_handler
        self.trace_recorder = trace_recorder

        self.min_interval_seconds = float(min_interval_seconds)
        self.supported_screen_types = (
            {s.strip().upper() for s in supported_screen_types}
            if supported_screen_types is not None
            else None
        )

        self._executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="llm_suggestion"
        )
        self._lock = threading.Lock()
        self._current_future: Future[SuggestionResultV03] | None = None
        self._generation_id = 0
        self._last_submit_ts = 0.0

        # Per-combat per-turn prompt history (LLM suggestions only).
        self._combat_turn_history = TurnHistoryBuffer(max_entries=5)

        # Reward-flow rolling history (across COMBAT_REWARD <-> CARD_REWARD).
        self._reward_flow_history = RewardFlowHistoryBuffer(max_entries=5)

        # T6: Intent validation retry state
        self._intent_validation_failed: bool = False

        # T2: per-effective-config LLM client cache
        self._client_cache: dict[
            tuple[object, object, object, object, object, object, object], Any
        ] = {}

    def _select_llm_client_for_scene(self, scene_type: str) -> Any:
        """Return an LLM client for a scene based on routing_config (if present)."""
        if self.routing_config is None:
            return self.llm_client

        cfg = self.routing_config.effective_config(scene_type)
        key = (
            getattr(cfg, "provider", None),
            getattr(cfg, "model", None),
            getattr(cfg, "base_url", None),
            getattr(cfg, "temperature", None),
            getattr(cfg, "max_tokens", None),
            getattr(cfg, "timeout_seconds", None),
            getattr(cfg, "api_key", None),
        )
        cached = self._client_cache.get(key)
        if cached is not None:
            return cached
        client = self.llm_client_factory(cfg)
        self._client_cache[key] = client
        return client

    def _emit_stream(self, gen_id: int, kind: str, text: str) -> None:
        """Emit a stream event iff this generation is still current."""
        if self.stream_handler is None:
            return
        with self._lock:
            if gen_id != self._generation_id:
                return
        try:
            self.stream_handler(kind, text)
        except Exception:
            # Best-effort; streaming UI must not break generation.
            pass

    def shutdown(self) -> None:
        """Shutdown the underlying executor."""
        try:
            self._executor.shutdown(wait=False, cancel_futures=True)
        except Exception:
            logger.exception("Failed to shutdown suggestion generator executor")

    def cancel_inflight(self) -> bool:
        """Cancel the current in-flight suggestion, if any."""
        with self._lock:
            fut = self._current_future
            self._generation_id += 1  # invalidate running task result
        if fut is None:
            return False
        try:
            return fut.cancel()
        except Exception:
            return False

    def render_prompt(self, state: dict[str, Any]) -> str | None:
        """Synchronously render a prompt for the given state (without sending LLM request).

        Returns the rendered prompt string, or None if rendering fails.
        This is useful for displaying the prompt in the GUI before/while sending the request.
        """
        try:
            game_state = _safe_dict(state.get("game_state"))
            scene_type = _infer_scene_type(game_state)

            knowledge_payload: dict[str, Any] = {}
            if self.knowledge_base is not None:
                if scene_type == "COMBAT":
                    knowledge_payload = _build_combat_knowledge_payload(
                        self.knowledge_base, state
                    )
                else:
                    entities = extract_prompt_entities(state)
                    knowledge_payload = self.knowledge_base.build_relevant_knowledge(
                        character=(
                            entities.get("character")
                            if isinstance(entities.get("character"), str)
                            else None
                        ),
                        cards=(
                            entities.get("cards")
                            if isinstance(entities.get("cards"), list)
                            else None
                        ),
                        relics=(
                            entities.get("relics")
                            if isinstance(entities.get("relics"), list)
                            else None
                        ),
                        potions=(
                            entities.get("potions")
                            if isinstance(entities.get("potions"), list)
                            else None
                        ),
                    )

            runtime: dict[str, Any] = {}
            with self._lock:
                # Keep reward-flow history lifecycle correct even if we don't show it on this screen.
                self._reward_flow_history.reset_if_needed(scene_type=scene_type, state=state)

                if scene_type == "COMBAT":
                    self._combat_turn_history.reset_if_turn_changed(state)
                    runtime["history_commands"] = self._combat_turn_history.to_list()

                if scene_type in ("COMBAT_REWARD", "CARD_REWARD"):
                    runtime["reward_history"] = self._reward_flow_history.to_list()

            prompt = self.prompt_engine.render(
                scene_type=scene_type,
                state=state,
                knowledge=knowledge_payload,
                runtime=runtime,
            )
            return prompt
        except Exception as e:
            logger.exception("Failed to render prompt for display")
            return None

    def _should_trigger(self, state: dict[str, Any]) -> tuple[bool, str]:
        if not isinstance(state, dict):
            return False, "state is not a dict"

        if state.get("ready_for_command") is not True:
            return False, "not ready_for_command"

        if state.get("in_game") is not True:
            return False, "not in_game"

        game_state = state.get("game_state")
        if not isinstance(game_state, dict):
            return False, "missing game_state"

        # Infer actual scene type (handles NONE -> COMBAT case).
        scene_type = _infer_scene_type(game_state)
        if not scene_type or scene_type == "NONE":
            # Even after inference, if it's still NONE and we can't determine the scene, skip.
            # But allow COMBAT (inferred from room_phase) to pass through.
            if scene_type != "COMBAT":
                return (
                    False,
                    f"unable to infer scene type (screen_type=NONE, room_phase={game_state.get('room_phase')})",
                )

        if (
            self.supported_screen_types is not None
            and scene_type not in self.supported_screen_types
        ):
            return False, f"unsupported scene_type: {scene_type}"

        now = time.time()
        if (
            self.min_interval_seconds > 0
            and (now - self._last_submit_ts) < self.min_interval_seconds
        ):
            return False, "rate limited by min_interval_seconds"

        # Fingerprint to avoid resubmitting identical context repeatedly.
        return True, "ok"

    def clear_intent_validation_failed(self) -> None:
        """Reset intent validation failed flag when new state arrives.

        This should be called when a fresh state is received to allow
        another intent validation attempt (prevents infinite retry loops).
        """
        with self._lock:
            self._intent_validation_failed = False

    def get_intent_validation_failed(self) -> bool:
        """Check if intent validation is currently failed (for UI status)."""
        with self._lock:
            return self._intent_validation_failed

    def request_suggestion(
        self, state: dict[str, Any]
    ) -> Future[SuggestionResultV03] | None:
        """Request an async suggestion for the given state.

        - If trigger conditions fail, returns None (no task submitted).
        - If a new request comes in, cancels the prior future (best-effort) and invalidates its result.
        """

        ok, reason = self._should_trigger(state)
        if not ok:
            logger.debug("Suggestion trigger skipped: %s", reason)
            return None

        # Keep reward-flow history lifecycle correct even if we later skip due to intent/rate-limit.
        try:
            game_state = _safe_dict(state.get("game_state"))
            inferred = _infer_scene_type(game_state)
            with self._lock:
                self._reward_flow_history.reset_if_needed(scene_type=inferred, state=state)
        except Exception:
            # Best-effort; history must never break suggestion generation.
            pass

        # T6: Check monster intents in COMBAT scene
        intent_ok, intent_reason = _check_intent_valid(state)
        if not intent_ok:
            logger.warning("Intent validation failed: %s", intent_reason)

            # Check if we already attempted validation recently (prevent retry loops)
            with self._lock:
                if self._intent_validation_failed:
                    logger.debug(
                        "Intent validation already failed recently, skipping retry"
                    )
                    return None
                self._intent_validation_failed = True

            # Attempt to retry STATE fetch to get a fresh state
            retry_initiated = _retry_state_fetch(max_retries=1, backoff_seconds=0.5)
            if retry_initiated:
                logger.info("STATE retry initiated; waiting for fresh state")
                # Return None to skip LLM call and wait for new state
                return None
            else:
                logger.error("Failed to initiate STATE retry for intent validation")
                # Don't retry further; return None
                return None

        game_state = _safe_dict(state.get("game_state"))
        # Infer actual scene type (handles NONE -> COMBAT case).
        scene_type = _infer_scene_type(game_state)

        with self._lock:
            # Cancel any in-flight suggestion (best-effort).
            prev = self._current_future
            self._generation_id += 1
            gen_id = self._generation_id
            self._last_submit_ts = time.time()

        # Clear any previous stream output for a fresh run (GUI can ignore if not wired).
        self._emit_stream(gen_id, "reset", "")

        if prev is not None and not prev.done():
            try:
                prev.cancel()
            except Exception:
                pass

        fut: Future[SuggestionResultV03] = self._executor.submit(
            self._run_generation, gen_id, scene_type, state
        )

        with self._lock:
            self._current_future = fut

        return fut

    def _run_generation(
        self, gen_id: int, scene_type: str, state: dict[str, Any]
    ) -> SuggestionResultV03:
        # If a newer generation was requested, ignore this result.
        with self._lock:
            if gen_id != self._generation_id:
                return SuggestionResultV03(
                    action_list=[],
                    reason="Cancelled due to newer state.",
                    errors=["cancelled"],
                )

        plan_id = f"plan_{uuid.uuid4().hex[:8]}"
        tr = self.trace_recorder

        try:
            if tr is not None:
                tr.record_state_received(state=state, scene=scene_type, plan_id=plan_id)

            # T2: Select effective LLM config/client for this scene and record routing decision.
            llm_client = self._select_llm_client_for_scene(scene_type)
            if tr is not None:
                cfg = getattr(llm_client, "config", None)
                tr.record_routing_selected(
                    scene=scene_type,
                    plan_id=plan_id,
                    provider=(
                        str(getattr(cfg, "provider", None))
                        if getattr(cfg, "provider", None) is not None
                        else None
                    ),
                    model=(
                        str(getattr(cfg, "model", None))
                        if getattr(cfg, "model", None) is not None
                        else None
                    ),
                    base_url=(
                        str(getattr(cfg, "base_url", None))
                        if getattr(cfg, "base_url", None) is not None
                        else None
                    ),
                    temperature=(
                        float(getattr(cfg, "temperature", 0.0))
                        if getattr(cfg, "temperature", None) is not None
                        else None
                    ),
                    max_tokens=(
                        int(getattr(cfg, "max_tokens", 0))
                        if getattr(cfg, "max_tokens", None) is not None
                        else None
                    ),
                    timeout_seconds=(
                        float(getattr(cfg, "timeout_seconds", 0.0))
                        if getattr(cfg, "timeout_seconds", None) is not None
                        else None
                    ),
                )

            knowledge_payload: dict[str, Any] = {}
            if self.knowledge_base is not None:
                if scene_type == "COMBAT":
                    knowledge_payload = _build_combat_knowledge_payload(
                        self.knowledge_base, state
                    )
                else:
                    entities = extract_prompt_entities(state)
                    knowledge_payload = self.knowledge_base.build_relevant_knowledge(
                        character=(
                            entities.get("character")
                            if isinstance(entities.get("character"), str)
                            else None
                        ),
                        cards=(
                            entities.get("cards")
                            if isinstance(entities.get("cards"), list)
                            else None
                        ),
                        relics=(
                            entities.get("relics")
                            if isinstance(entities.get("relics"), list)
                            else None
                        ),
                        potions=(
                            entities.get("potions")
                            if isinstance(entities.get("potions"), list)
                            else None
                        ),
                    )

            runtime: dict[str, Any] = {}
            with self._lock:
                # Keep reward-flow history lifecycle correct even if we don't show it on this screen.
                self._reward_flow_history.reset_if_needed(scene_type=scene_type, state=state)

                if scene_type == "COMBAT":
                    self._combat_turn_history.reset_if_turn_changed(state)
                    runtime["history_commands"] = self._combat_turn_history.to_list()

                if scene_type in ("COMBAT_REWARD", "CARD_REWARD"):
                    runtime["reward_history"] = self._reward_flow_history.to_list()

            prompt = self.prompt_engine.render(
                scene_type=scene_type,
                state=state,
                knowledge=knowledge_payload,
                runtime=runtime,
            )

            if tr is not None:
                tr.record_prompt_rendered(
                    prompt=prompt, scene=scene_type, plan_id=plan_id
                )

            logger.info(
                "LLM prompt (scene_type=%s, gen_id=%s):\n%s",
                scene_type,
                gen_id,
                prompt,
            )

            llm_started = time.time()
            raw_holder: dict[str, str] = {"raw": ""}
            content_holder: dict[str, str] = {"content": ""}

            def _on_raw_output(text: str) -> None:
                if isinstance(text, str):
                    raw_holder["raw"] = text

            def _on_content_output(text: str) -> None:
                if isinstance(text, str):
                    content_holder["content"] = text

            action, reason = llm_client.generate_suggestion(
                prompt,
                stream_handler=lambda kind, text: self._emit_stream(gen_id, kind, text),
                raw_output_handler=_on_raw_output,
                content_output_handler=_on_content_output,
            )

            duration_ms = int((time.time() - llm_started) * 1000)
            if tr is not None:
                cfg = getattr(llm_client, "config", None)
                provider = getattr(cfg, "provider", None) if cfg is not None else None
                model = getattr(cfg, "model", None) if cfg is not None else None
                base_url = getattr(cfg, "base_url", None) if cfg is not None else None
                tr.record_llm_output(
                    raw_text=raw_holder.get("raw", ""),
                    scene=scene_type,
                    plan_id=plan_id,
                    provider=str(provider) if provider is not None else None,
                    model=str(model) if model is not None else None,
                    base_url=str(base_url) if base_url is not None else None,
                    duration_ms=duration_ms,
                )
        except Exception as e:
            logger.exception("Suggestion generation failed")
            if tr is not None:
                tr.record_parsed_result(
                    scene=scene_type,
                    plan_id=plan_id,
                    payload={
                        "format": "instruction_list_v0_3_obj",
                        "action_list": [],
                        "reason": f"Suggestion generation failed: {e}",
                        "errors": [str(e)],
                    },
                )
            return SuggestionResultV03(
                action_list=[],
                reason=f"Suggestion generation failed: {e}",
                errors=[str(e)],
            )

        # Final guard: if stale, ignore result.
        with self._lock:
            if gen_id != self._generation_id:
                return SuggestionResultV03(
                    action_list=[],
                    reason="Cancelled due to newer state.",
                    errors=["cancelled"],
                )

        # v0.3 strict JSON parse:
        # Prefer content_text (final output) over full raw (reasoning+content).
        raw_text = raw_holder.get("raw", "")
        content_text = content_holder.get("content", "")

        parsed = _parse_action_list_reason_strict_json(content_text or "")
        # Fallback: if content parse fails, try raw (may contain the JSON).
        if parsed.errors:
            fallback = _parse_action_list_reason_strict_json(raw_text or "")
            # Use fallback only if it reduces errors (or succeeds).
            if (not fallback.errors) or (len(fallback.errors) < len(parsed.errors)):
                parsed = fallback

        # If strict parse fails, keep a helpful reason (use v0.2 reason if present).
        if parsed.errors:
            fallback_reason = (reason or "").strip()
            if fallback_reason and not parsed.reason:
                parsed = SuggestionResultV03(
                    action_list=parsed.action_list,
                    reason=fallback_reason,
                    errors=parsed.errors,
                )

        # Validate action objects against available_commands (case-insensitive) and per-type schema.
        available = _safe_list(state.get("available_commands"))
        allowed = {_norm_command_token(x) for x in available if isinstance(x, str)}
        validation_errors: list[str] = []
        normalized_actions: list[dict[str, Any]] = []
        for i, act in enumerate(parsed.action_list):
            if not isinstance(act, dict):
                validation_errors.append(f"action_list[{i}] must be an object")
                continue
            errs = _validate_action_obj(
                action=act, scene_type=scene_type, state=state, allowed_verbs=allowed
            )
            if errs:
                validation_errors.extend([f"action_list[{i}]: {e}" for e in errs])
                continue
            # Normalize type casing (upper) to simplify downstream handling.
            out = dict(act)
            out["type"] = _action_obj_type(out)
            normalized_actions.append(out)

        if validation_errors:
            parsed = SuggestionResultV03(
                action_list=[],
                reason=parsed.reason,
                errors=(parsed.errors + validation_errors),
            )
        else:
            parsed = SuggestionResultV03(
                action_list=normalized_actions,
                reason=parsed.reason,
                errors=parsed.errors,
            )

        if tr is not None:
            tr.record_parsed_result(
                scene=scene_type,
                plan_id=plan_id,
                payload={
                    "format": parsed.format,
                    "action_list": list(parsed.action_list),
                    "reason": parsed.reason,
                    "errors": list(parsed.errors),
                },
            )

        # Record COMBAT-only per-turn suggestion history (same turn).
        if scene_type == "COMBAT" and parsed.action_list and (not parsed.errors):
            with self._lock:
                # Guard again in case generation id changed after validation.
                if gen_id == self._generation_id:
                    self._combat_turn_history.reset_if_turn_changed(state)
                    # Store a human-friendly summary (uuid-based PLAY avoids index drift).
                    first = parsed.action_list[0]
                    self._combat_turn_history.append_suggestion(
                        _action_obj_to_display(first), parsed.reason, state
                    )

        # Record reward-flow rolling history (across COMBAT_REWARD <-> CARD_REWARD).
        if (
            scene_type in ("COMBAT_REWARD", "CARD_REWARD")
            and parsed.action_list
            and (not parsed.errors)
        ):
            with self._lock:
                if gen_id == self._generation_id:
                    self._reward_flow_history.reset_if_needed(
                        scene_type=scene_type, state=state
                    )
                    first = parsed.action_list[0]
                    self._reward_flow_history.append_suggestion(
                        _action_obj_to_display(first), parsed.reason
                    )

        logger.info(
            "LLM suggestion result (scene_type=%s, gen_id=%s): action_list_len=%d errors=%d",
            scene_type,
            gen_id,
            len(parsed.action_list),
            len(parsed.errors),
        )

        return parsed


__all__ = ["SuggestionGenerator"]
