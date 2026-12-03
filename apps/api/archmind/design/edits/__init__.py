"""Edit engine (ARCH-200): typed operations that change a building, applied by deterministic code.

An AI (or a form) only PROPOSES an operation. This package validates it, applies it to a copy of the
layout, re-runs the rule checks, quantities and estimate, and saves the result as a new revision. An
existing option is never changed. See docs/edit-engine.md for what each operation moves and refuses.

The contract (everything else in this package is internal):

    from archmind.design.edits import (
        EditOp, MoveWall, ResizeRoom, ChangeBrief,   # the operations; EditOp is the union tagged by "op"
        EditRefused,                                 # an invariant would break: .code, .message
        EditPreview, OptionDiff, OptionState, ApplyResult,
        preview, apply, compare,
    )

preview(option: LayoutOption, brief: DesignBrief, pack: RulePack, op: EditOp, rates: RateTable) -> EditPreview
    Pure. Nothing is saved. A move or resize gives the edited layout, the notes on what moved, and a diff
    against `option`: rooms (before and after sizes), footprints, rule checks (newly failing, newly
    resolved, unchanged count), quantities and estimate (with the project's rate table). change_brief
    gives the changed brief and the options it would generate, each with the same diff.
    Raises EditRefused (a code from ops.CODES and a plain message naming the limit).

apply(db: Session, p: Principal, option: DesignOption, op: EditOp) -> ApplyResult
    Saves a move or resize as a new DesignOption (parent_option_id, edit, created_by set), or a
    change_brief as a new Brief and new options. Audits and records usage; the caller commits and has
    already checked organisation scope and the create_brief permission. Raises EditRefused.

compare(a: OptionState, b: OptionState, pack: RulePack, rates: RateTable) -> OptionDiff
    Pure. The same diff between any two options of one project.

Rule checks never refuse an edit. An edit that makes a rule fail is applied and the failing check is in
the diff, worded by summary.py: nothing here says a design passes, is compliant or is allowed.
"""

from archmind.design.edits.diff import OptionDiff
from archmind.design.edits.engine import EditPreview, OptionState, compare, preview
from archmind.design.edits.ops import ChangeBrief, EditOp, EditRefused, MoveWall, ResizeRoom
from archmind.design.edits.store import ApplyResult, Revisions, apply, revisions

__all__ = [
    "ApplyResult",
    "ChangeBrief",
    "EditOp",
    "EditPreview",
    "EditRefused",
    "MoveWall",
    "OptionDiff",
    "OptionState",
    "ResizeRoom",
    "Revisions",
    "apply",
    "compare",
    "preview",
    "revisions",
]
