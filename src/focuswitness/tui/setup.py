"""Labels and field projections for the investigation setup screens."""

from __future__ import annotations

from dataclasses import dataclass

from rich.console import Group
from rich.table import Table

from focuswitness.contracts import IntentDraft, SemanticTarget
from focuswitness.tui.views import label, text


@dataclass(frozen=True)
class InputField:
    title: str
    hint: str
    value: str = ""


FIELD_NAMES = {
    "subject": "Subject and context",
    "trigger_name": "Trigger name",
    "activation": "Activation key",
    "dialog_name": "Dialog name",
    "dismissal": "Dismissal method",
    "dismiss_name": "Dismissal control",
    "return_rule": "Focus-return rule",
    "alternative": "Alternative focus destination",
    "reported_wrong": "Reported incorrect destination",
}

SOURCE_HINTS = (
    "Uses the bundled builds, complaint, and draft. Next, review hosted disclosure.",
    "A reviewed JSON case describes the complaint, builds, and optional draft. Use the build locations listed in the file.",
    "Enter a complaint and supply a reviewed static candidate build. A reference build is optional.",
)
CONTEXT_HINT = "Use row_header for a named row, group_name for a named group, or dialog_name for a named dialog."


def describe_target(value: SemanticTarget | None) -> str:
    if value is None:
        return "Not supplied"
    anchor = (
        f" · {value.anchor.name} ({value.anchor.kind.replace('_', ' ')})" if value.anchor else ""
    )
    return f"{value.name} ({value.role}){anchor}"


def intent_review(draft: IntentDraft, unresolved: tuple[str, ...], feedback: str):
    subject = draft.subject
    opener = (
        describe_target(SemanticTarget(role="button", name=draft.trigger_name, anchor=subject))
        if draft.trigger_name
        else "Unspecified"
    )
    expected = "Unspecified"
    if draft.return_rule == "invoker":
        expected = opener
    elif draft.return_rule == "invoker_or_alternative":
        expected = f"{opener} or {describe_target(draft.alternative)}"
    dismissal = {
        "escape": "Escape",
        "button": f"Button · {draft.dismiss_name or 'unique Cancel or Close control'}",
        None: "Unspecified",
    }[draft.dismissal]
    messages = []
    if feedback:
        messages.append(label("Correction error", feedback, "bad"))
    if unresolved:
        messages.append(
            label("Needs review", ", ".join(FIELD_NAMES[name] for name in unresolved), "warn")
        )
    if draft.question:
        messages.append(label("Clarification", draft.question, "warn"))
    table = Table.grid(padding=(0, 1), expand=True)
    table.add_column(style="muted", max_width=25)
    table.add_column(ratio=1)
    rows = (
        (
            "Subject",
            f"{subject.name} ({subject.kind.replace('_', ' ')})" if subject else "Unspecified",
            "",
        ),
        ("Trigger", f"{draft.trigger_name} (button)" if draft.trigger_name else "Unspecified", ""),
        ("Activation", draft.activation or "Unspecified", ""),
        ("Dialog", draft.dialog_name or "Not named", ""),
        ("Dismissal", dismissal, ""),
        (
            "Focus-return rule",
            {
                "invoker": "Return to the opening button",
                "invoker_or_alternative": "Return to the opening button or an alternative",
                None: "Unspecified",
            }[draft.return_rule],
            "",
        ),
        ("Expected final focus", expected, "good.bold"),
        ("Reported incorrect focus", describe_target(draft.reported_wrong), "warn"),
    )
    for name, value, style in rows:
        table.add_row(text(name), text(value, style))
    return Group(text("4 / 5  Confirm expected behavior", "accent.bold"), table, *messages)


def intent_inputs(field: str, draft: IntentDraft) -> tuple[InputField, ...]:
    value = getattr(draft, field)
    if field == "subject":
        return (
            InputField("Semantic context", CONTEXT_HINT, value.kind if value else ""),
            InputField(
                "Subject name",
                "Enter the exact accessible name of the row, group, or dialog.",
                value.name if value else "",
            ),
        )
    if field in ("alternative", "reported_wrong"):
        anchor = value.anchor if value else None
        return (
            InputField(
                FIELD_NAMES[field],
                "Enter the accessible name of the button. Leave blank to remove this optional destination.",
                value.name if value else "",
            ),
            InputField(
                "Destination context (optional)",
                CONTEXT_HINT + " Leave blank for an unscoped button.",
                anchor.kind if anchor else "",
            ),
            InputField(
                "Destination context name",
                "Enter the exact accessible context name. Leave blank if you skipped context.",
                anchor.name if anchor else "",
            ),
        )
    guidance = {
        "trigger_name": "Enter the accessible name of the button that opens the dialog.",
        "activation": "Enter Enter, Space, or either.",
        "dialog_name": "Enter the dialog's accessible name, or leave blank.",
        "dismissal": "Enter escape for Escape or button for a dismissal control.",
        "dismiss_name": "For button dismissal, enter the control name or leave blank to use the unique Cancel or Close control.",
        "return_rule": "Enter invoker or invoker_or_alternative. Set an alternative destination if applicable.",
    }
    return (InputField(FIELD_NAMES[field], guidance[field], value or ""),)


def intent_patch(field: str, values: tuple[str, ...]) -> dict:
    """Encode a correction for the existing intent loop to validate."""
    value = values[0] or None
    if field == "subject":
        value = {"kind": values[0], "name": values[1]}
    elif field in ("alternative", "reported_wrong") and value is not None:
        kind, name = values[1:]
        value = {
            "role": "button",
            "name": value,
            "anchor": {"kind": kind, "name": name} if kind or name else None,
        }
    patch = {field: value}
    if field == "dismissal" and value == "escape":
        patch["dismiss_name"] = None
    if field == "return_rule" and value == "invoker":
        patch["alternative"] = None
    return patch
