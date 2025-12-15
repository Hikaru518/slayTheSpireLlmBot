"""Command Reference Tab.

Hierarchical reference for CommunicationMod command syntax & examples.
Source: CommunicationMod/docs/API_REFERENCE.md.

UI:
- Left: expandable Treeview (command categories/sections)
- Right: read-only details panel for the selected node

Design notes:
- Keep protocol stdout clean: no printing from UI.
"""

from __future__ import annotations

from dataclasses import dataclass
import tkinter as tk
from tkinter import ttk


@dataclass(frozen=True)
class _Node:
    label: str
    details: str
    children: tuple["_Node", ...] = ()


def _build_reference_tree() -> tuple[_Node, ...]:
    # Content derived from CommunicationMod/docs/API_REFERENCE.md.
    handshake = _Node(
        label="Handshake",
        details=(
            "Handshake\n\n"
            "- Bot must write: ready\\n\n"
            "- stdout is protocol channel: do not print logs to stdout\n"
        ),
        children=(
            _Node(
                label="ready",
                details="Send once at startup: ready\\n",
            ),
        ),
    )

    commands = _Node(
        label="Commands",
        details="Commands are case-insensitive and space-separated.\n",
        children=(
            _Node(
                label="START",
                details=(
                    "START - start a new run (Main Menu)\n\n"
                    "Syntax:\n"
                    "  START <PlayerClass> [AscensionLevel] [Seed]\n\n"
                    "PlayerClass:\n"
                    "  IRONCLAD | SILENT (or THE_SILENT) | DEFECT | WATCHER\n\n"
                    "Examples:\n"
                    "  START IRONCLAD\n"
                    "  START SILENT 20\n"
                    "  START DEFECT 15 ABC123\n"
                ),
                children=(
                    _Node(
                        label="Syntax",
                        details="START <PlayerClass> [AscensionLevel] [Seed]",
                    ),
                    _Node(
                        label="Parameters",
                        details=(
                            "PlayerClass (required): IRONCLAD | SILENT | THE_SILENT | DEFECT | WATCHER\n"
                            "AscensionLevel (optional): 0-20, default 0\n"
                            "Seed (optional): alphanumeric string\n"
                        ),
                    ),
                    _Node(
                        label="Examples",
                        details="START IRONCLAD\nSTART SILENT 20\nSTART DEFECT 15 ABC123\n",
                    ),
                ),
            ),
            _Node(
                label="PLAY",
                details=(
                    "PLAY - play a card (Combat; no modal screen)\n\n"
                    "Syntax:\n"
                    "  PLAY <CardIndex> [TargetIndex]\n\n"
                    "CardIndex:\n"
                    "  1-based (1 = first card; 0 = tenth card)\n\n"
                    "TargetIndex:\n"
                    "  optional, 0-based (only for targeted cards)\n\n"
                    "Examples:\n"
                    "  PLAY 1\n"
                    "  PLAY 2 0\n"
                    "  PLAY 0 1\n"
                ),
                children=(
                    _Node(label="Syntax", details="PLAY <CardIndex> [TargetIndex]"),
                    _Node(
                        label="Parameters",
                        details=(
                            "CardIndex (required): 1-based (1=first; 0=tenth)\n"
                            "TargetIndex (optional): 0-based\n"
                        ),
                    ),
                    _Node(label="Examples", details="PLAY 1\nPLAY 2 0\nPLAY 0 1\n"),
                ),
            ),
            _Node(
                label="END",
                details=(
                    "END - end turn (Combat; no modal screen)\n\n"
                    "Syntax:\n"
                    "  END\n\n"
                    "Example:\n"
                    "  END\n"
                ),
                children=(
                    _Node(label="Syntax", details="END"),
                    _Node(label="Examples", details="END\n"),
                ),
            ),
            _Node(
                label="CHOOSE",
                details=(
                    "CHOOSE - choose an option (when choice_list available)\n\n"
                    "Syntax:\n"
                    "  CHOOSE <ChoiceIndex>\n"
                    "  CHOOSE <ChoiceName>\n\n"
                    "ChoiceIndex:\n"
                    "  0-based\n\n"
                    "ChoiceName:\n"
                    "  must match an item in choice_list\n\n"
                    "Examples:\n"
                    "  CHOOSE 0\n"
                    "  CHOOSE strike\n"
                    "  CHOOSE x=3\n"
                ),
                children=(
                    _Node(
                        label="Syntax",
                        details="CHOOSE <ChoiceIndex> OR CHOOSE <ChoiceName>",
                    ),
                    _Node(
                        label="Parameters",
                        details="ChoiceIndex (0-based) OR ChoiceName (string from choice_list)",
                    ),
                    _Node(
                        label="Examples",
                        details="CHOOSE 0\nCHOOSE strike\nCHOOSE x=3\n",
                    ),
                ),
            ),
            _Node(
                label="POTION",
                details=(
                    "POTION - use/discard a potion (Dungeon; potion available)\n\n"
                    "Syntax:\n"
                    "  POTION <Use|Discard> <PotionSlot> [TargetIndex]\n\n"
                    "PotionSlot:\n"
                    "  0-based\n\n"
                    "TargetIndex:\n"
                    "  optional, for targeted potions\n\n"
                    "Examples:\n"
                    "  POTION use 0\n"
                    "  POTION use 1 0\n"
                    "  POTION discard 2\n"
                ),
                children=(
                    _Node(
                        label="Syntax",
                        details="POTION <Use|Discard> <PotionSlot> [TargetIndex]",
                    ),
                    _Node(
                        label="Parameters",
                        details=(
                            "Use|Discard (required): use | discard\n"
                            "PotionSlot (required): 0-based\n"
                            "TargetIndex (optional): 0-based\n"
                        ),
                    ),
                    _Node(
                        label="Examples",
                        details="POTION use 0\nPOTION use 1 0\nPOTION discard 2\n",
                    ),
                ),
            ),
            _Node(
                label="PROCEED / CONFIRM",
                details=(
                    "PROCEED / CONFIRM - click proceed/confirm button\n\n"
                    "Syntax:\n"
                    "  PROCEED\n"
                    "  CONFIRM\n"
                ),
                children=(
                    _Node(label="Syntax", details="PROCEED  (alias: CONFIRM)"),
                    _Node(label="Examples", details="PROCEED\nCONFIRM\n"),
                ),
            ),
            _Node(
                label="RETURN / SKIP / CANCEL / LEAVE",
                details=(
                    "RETURN / SKIP / CANCEL / LEAVE - click cancel/back/skip/leave button\n\n"
                    "Syntax:\n"
                    "  RETURN | SKIP | CANCEL | LEAVE\n\n"
                    "Examples:\n"
                    "  SKIP\n"
                    "  LEAVE\n"
                    "  CANCEL\n"
                    "  RETURN\n"
                ),
                children=(
                    _Node(label="Syntax", details="RETURN | SKIP | CANCEL | LEAVE"),
                    _Node(label="Examples", details="SKIP\nLEAVE\nCANCEL\nRETURN\n"),
                ),
            ),
            _Node(
                label="KEY",
                details=(
                    "KEY - simulate a keyboard key (Dungeon)\n\n"
                    "Syntax:\n"
                    "  KEY <KeyName> [Timeout]\n\n"
                    "Timeout:\n"
                    "  optional frames to wait, default 100\n\n"
                    "Common KeyName:\n"
                    "  CONFIRM, CANCEL, MAP, DECK, DRAW_PILE, DISCARD_PILE, EXHAUST_PILE,\n"
                    "  END_TURN, UP/DOWN/LEFT/RIGHT, DROP_CARD, CARD_1 .. CARD_10\n\n"
                    "Examples:\n"
                    "  KEY MAP\n"
                    "  KEY DECK 50\n"
                    "  KEY CARD_1\n"
                ),
                children=(
                    _Node(label="Syntax", details="KEY <KeyName> [Timeout]"),
                    _Node(
                        label="Parameters",
                        details="KeyName (required), Timeout (optional, frames; default 100)",
                    ),
                    _Node(
                        label="Examples", details="KEY MAP\nKEY DECK 50\nKEY CARD_1\n"
                    ),
                ),
            ),
            _Node(
                label="CLICK",
                details=(
                    "CLICK - simulate a mouse click (Dungeon)\n\n"
                    "Syntax:\n"
                    "  CLICK <Left|Right> <X> <Y> [Timeout]\n\n"
                    "Coordinate system:\n"
                    "  (0,0) top-left; (1920,1080) bottom-right; auto-scaled by resolution\n\n"
                    "Examples:\n"
                    "  CLICK left 960 540\n"
                    "  CLICK right 100 100 50\n"
                ),
                children=(
                    _Node(
                        label="Syntax", details="CLICK <Left|Right> <X> <Y> [Timeout]"
                    ),
                    _Node(
                        label="Parameters",
                        details="Left|Right (required), X float, Y float, Timeout optional (frames)",
                    ),
                    _Node(
                        label="Examples",
                        details="CLICK left 960 540\nCLICK right 100 100 50\n",
                    ),
                ),
            ),
            _Node(
                label="WAIT",
                details=(
                    "WAIT - wait for N frames (Dungeon)\n\n"
                    "Syntax:\n"
                    "  WAIT <Timeout>\n\n"
                    "Example:\n"
                    "  WAIT 60\n"
                ),
                children=(
                    _Node(label="Syntax", details="WAIT <Timeout>"),
                    _Node(label="Examples", details="WAIT 60\n"),
                ),
            ),
            _Node(
                label="STATE",
                details=(
                    "STATE - request an immediate state snapshot\n\n"
                    "Syntax:\n"
                    "  STATE\n"
                ),
                children=(
                    _Node(label="Syntax", details="STATE"),
                    _Node(label="Examples", details="STATE\n"),
                ),
            ),
        ),
    )

    return (handshake, commands)


class CommandReferenceView(ttk.Frame):
    """Hierarchical command reference view (Tree + details)."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, padding=(6, 6))

        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=2)
        self.rowconfigure(0, weight=1)

        left = ttk.Frame(self)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1)

        right = ttk.Frame(self)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)

        self._tree = ttk.Treeview(left, show="tree")
        self._tree.grid(row=0, column=0, sticky="nsew")
        tree_scroll = ttk.Scrollbar(left, orient="vertical", command=self._tree.yview)
        tree_scroll.grid(row=0, column=1, sticky="ns")
        self._tree.configure(yscrollcommand=tree_scroll.set)

        self._details = tk.Text(right, wrap="word", undo=False)
        self._details.grid(row=0, column=0, sticky="nsew")
        details_scroll = ttk.Scrollbar(
            right, orient="vertical", command=self._details.yview
        )
        details_scroll.grid(row=0, column=1, sticky="ns")
        self._details.configure(yscrollcommand=details_scroll.set)

        # Map: tree item id -> details text
        self._details_by_iid: dict[str, str] = {}

        # Build tree
        for node in _build_reference_tree():
            self._insert_node("", node)

        # Bind selection
        self._tree.bind("<<TreeviewSelect>>", self._on_select)

        # Default selection: first root node
        roots = self._tree.get_children("")
        if roots:
            self._tree.selection_set(roots[0])
            self._tree.focus(roots[0])
            self._render_details(roots[0])

        # Make details read-only by default.
        self._details.configure(state="disabled")

    def _insert_node(self, parent_iid: str, node: _Node) -> str:
        iid = self._tree.insert(parent_iid, "end", text=node.label, open=False)
        self._details_by_iid[iid] = node.details
        for child in node.children:
            self._insert_node(iid, child)
        return iid

    def _on_select(self, _event: tk.Event) -> None:
        selection = self._tree.selection()
        if not selection:
            return
        self._render_details(selection[0])

    def _render_details(self, iid: str) -> None:
        text = self._details_by_iid.get(iid, "")
        self._details.configure(state="normal")
        self._details.delete("1.0", "end")
        self._details.insert("1.0", text)
        self._details.configure(state="disabled")


__all__ = ["CommandReferenceView"]
