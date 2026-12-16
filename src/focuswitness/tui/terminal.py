"""Rich layout with a curses keyboard and screen driver."""

from __future__ import annotations

import curses
import logging
import os
import sys
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from io import StringIO

from rich import box
from rich.color import ColorType
from rich.console import Console, Group
from rich.panel import Panel
from rich.segment import Segment
from rich.table import Table
from rich.text import Text

from focuswitness.tui.app import THEME, Workspace
from focuswitness.tui.views import text

DASHBOARD_DESCRIPTION = (
    "Investigate keyboard accessibility bugs. Generate independently verified regression tests."
)
TITLES = {
    "setup": "New investigation",
    "library": "Investigations & evidence",
    "insights": "Project insights",
    "loading": "Open evidence",
    "verify": "Verify regression test",
    "live": "Investigation pipeline",
    "recorded": "Recorded timeline",
    "result": "Results",
    "compare": "Build comparison",
    "comparison-details": "Detailed comparison",
    "trace": "Keyboard and focus trace",
    "trace-details": "Trace timestamps",
    "controls": "Observed controls",
    "evidence": "Evidence details",
    "file-details": "Paths and SHA-256",
    "preview": "Playwright test preview",
    "evaluation": "Evaluation dashboard",
    "findings": "SDK engineering findings",
    "diagnostics": "Environment diagnostics",
    "help": "Keyboard help",
}
DASHBOARD_HINTS = (
    "Live · Authorize provider use and confirm the expected keyboard behavior.",
    "Offline · Browse and inspect saved investigations.",
    "Offline · Replay a saved plan in sandboxed Chromium.",
    "Offline · Explore the bundled verified witness.",
    "Offline · Read the published evaluation and SDK findings.",
    "Offline · Check local readiness.",
    "Exit FocusWitness.",
)
KEYS = {
    curses.KEY_UP: "up",
    curses.KEY_DOWN: "down",
    curses.KEY_LEFT: "left",
    curses.KEY_RIGHT: "right",
    curses.KEY_PPAGE: "pageup",
    curses.KEY_NPAGE: "pagedown",
    curses.KEY_HOME: "home",
    curses.KEY_END: "end",
    curses.KEY_F1: "help",
    curses.KEY_F2: "example",
    curses.KEY_BACKSPACE: "backspace",
    curses.KEY_DC: "delete",
    curses.KEY_ENTER: "enter",
    "\t": "tab",
    "\n": "enter",
    "\r": "enter",
    "\x1b": "esc",
    "\x03": "cancel",
    "\x7f": "backspace",
    "\b": "backspace",
}


def key_for(raw: str | int) -> str | None:
    return KEYS.get(raw, raw if isinstance(raw, str) else None)


@contextmanager
def quiet_terminal():
    """Suppress raw diagnostics for the lifetime of the interactive command."""
    root = logging.getLogger()
    sdk = logging.getLogger("openminion")
    root_level, sdk_level = root.level, sdk.level
    handlers, disabled = root.handlers, root.manager.disable

    # Curses uses the C terminal descriptors. Keep those intact, while giving
    # Python output (and Playwright's driver stderr) a non-terminal stream.
    with open(os.devnull, "w", encoding="utf-8") as sink:
        logging.disable(sys.maxsize)
        # OpenMinion configures the root logger at bootstrap. Give it a handler
        # so it neither creates a console handler nor reconfigures existing ones.
        root.handlers = [logging.NullHandler()]
        try:
            with redirect_stdout(sink), redirect_stderr(sink):
                yield
        finally:
            root.handlers = handlers
            root.setLevel(root_level)
            sdk.setLevel(sdk_level)
            logging.disable(disabled)


def dashboard_content(workspace: Workspace, width: int, *, highlight: bool = True):
    menu = Table.grid(expand=True)
    menu.add_column(ratio=1)
    menu.add_row(text("WORKSPACE", "accent.bold"))
    for index, (name, _) in enumerate(workspace.actions()):
        if index == 3:
            menu.add_row(text(""))
            menu.add_row(text("RESOURCES", "accent.bold"))
        selected = highlight and index == workspace.selection
        marker = "›" if selected else " "
        menu.add_row(text(f"{marker} {index + 1}  {name}"), style="selected" if selected else "")

    hint = text(DASHBOARD_HINTS[workspace.selection], "muted") if highlight else text("")
    if width < 72:
        return Group(menu, text(""), workspace.dashboard_info(compact=True), hint)
    layout = Table.grid(expand=True, padding=(0, 2))
    layout.add_column(ratio=4)
    layout.add_column(ratio=5)
    layout.add_row(menu, workspace.dashboard_info())
    return Group(layout, text(""), hint)


def action_lines(workspace: Workspace, width: int, *, stacked: bool) -> list:
    actions = workspace.actions()
    items = [
        text(
            f"{'›' if index == workspace.selection % len(actions) else ' '} {index + 1}  {name}",
            "selected" if index == workspace.selection % len(actions) else "",
        )
        for index, (name, _) in enumerate(actions)
    ]
    if stacked or not items:
        return items
    if width < 62:
        selected = workspace.selection % len(items)
        return [items[selected].copy().append(f"  ({selected + 1}/{len(items)})", "muted")]
    columns = 4 if width >= 105 else 3
    grid = Table.grid(expand=True, padding=(0, 1))
    for _ in range(columns):
        grid.add_column(ratio=1)
    for index in range(0, len(items), columns):
        grid.add_row(*items[index : index + columns])
    return [grid]


def frame(workspace: Workspace, width: int, height: int) -> list[list[Segment]]:
    """Lay out viewport content while keeping the source label and keys pinned."""
    console = Console(file=StringIO(), width=width, theme=THEME, markup=False, highlight=False)

    def lines(*renderables):
        return console.render_lines(Group(*renderables), pad=False)

    if height < 10 or width < 24:
        return lines(text("FocusWitness"), text("Enlarge terminal · Q exit"))[:height]

    dashboard = workspace.screen == "dashboard"
    brand = text(" FocusWitness ", "brand")
    header = [brand]
    if dashboard:
        if width >= 72:
            header.append(text(""))
        header.append(text(DASHBOARD_DESCRIPTION))
    else:
        parents = {
            "compare": "Results",
            "comparison-details": "Build comparison",
            "trace": "Results",
            "trace-details": "Focus trace",
            "file-details": "Evidence details",
            "evaluation": "Project insights",
            "findings": "Project insights",
        }
        parent = parents.get(workspace.screen)
        title = (
            "Investigation setup"
            if workspace.screen == "live" and workspace.setup_step
            else TITLES[workspace.screen]
        )
        if parent and width >= 70:
            title = f"{parent}  /  {title}"
        header[0].append(text(f"  /  {title} ", "header"))
    mode = workspace.next_mode if workspace.screen == "live" else workspace.mode
    if mode:
        header.append(text(f" {mode}", "warn.bold" if "RECORDED" in mode else "accent.bold"))

    stacked = workspace.screen in (
        "dashboard",
        "setup",
        "library",
        "insights",
        "verify",
        "diagnostics",
    ) or workspace.setup_step in ("consent", "review", "fields")
    body = dashboard_content(workspace, width) if dashboard else workspace.body(width)
    menu = [] if dashboard else action_lines(workspace, width, stacked=stacked)
    footer = []
    if workspace.prompt:
        prompt = workspace.prompt
        value, position = prompt.value, prompt.cursor
        cursor = value[position : position + 1] or " "
        entry = Text.assemble(
            text(value[:position]), text(cursor, "reverse"), text(value[position + 1 :])
        )
        wrapped = entry.wrap(console, max(8, width - 4), overflow="fold")
        active = next(
            (
                index
                for index, row in enumerate(wrapped)
                if any(span.style == "reverse" for span in row.spans)
            ),
            len(wrapped) - 1,
        )
        visible_input = wrapped[max(0, active - 3) : max(4, active + 1)]
        panel = Panel(
            Group(*visible_input),
            title=text("Input", "accent.bold"),
            title_align="left",
            box=box.ROUNDED,
            border_style="bad" if prompt.error else "accent",
        )
        body = Group(
            text(prompt.step, "accent.bold"),
            text(prompt.title, "bold"),
            text(prompt.hint, "muted"),
            panel,
            text(f"Error · {prompt.error}" if prompt.error else "", "bad"),
        )
        hint = "Enter submit   Esc back   ←/→ edit"
        if prompt.example:
            hint += "   F2 booking example"
        footer = [text(hint, "muted")]
    else:
        if not stacked:
            footer.extend(menu)
        if dashboard:
            keys = "↑↓ select   Enter open   1–7 jump   ? help"
        elif workspace.screen == "recorded":
            keys = "←/→ step   Space play/pause   R restart   PgUp/Dn scroll   Esc back"
        elif not menu:
            keys = "↑↓ / PgUp/PgDn scroll   Esc back   ? help"
        else:
            keys = "↑↓ select   Enter open   PgUp/PgDn scroll   Esc back   ? help"
        footer.append(text(keys, "muted"))
    if workspace.notice and not workspace.prompt:
        footer.insert(0, text(workspace.notice, "warn"))
    if workspace.job and workspace.job.cancelled.is_set() and workspace.screen == "live":
        header.append(text(" Waiting for cleanup", "warn"))

    top = lines(*header, text(""))
    bottom = lines(text(""), *footer)
    available = max(1, height - len(top) - len(bottom))
    if workspace.prompt:
        content = lines(body)
    elif stacked and menu:
        if width < 60 or workspace.screen == "library":
            content = lines(*menu, text(""), body)
        else:
            content = lines(body, text(""), *menu)
    else:
        content = lines(body)

    upper = max(0, len(content) - available)
    workspace.offset = min(workspace.offset, upper)
    visible = content[workspace.offset : workspace.offset + available]
    if upper:
        hint = f"  {workspace.offset + 1}–{workspace.offset + len(visible)} of {len(content)}"
        bottom[-1] = Segment.adjust_line_length(
            bottom[-1] + lines(text(hint, "muted"))[0], width, pad=False
        )
    return (top + visible + [[] for _ in range(available - len(visible))] + bottom)[:height]


class Palette:
    def __init__(self):
        self.colors = 0
        self.pairs: dict[tuple[int, int], int] = {}
        if curses.has_colors():
            curses.start_color()
            try:
                curses.use_default_colors()
                self.colors = curses.COLORS
            except curses.error:
                pass
        self.background = 234 if self.colors >= 256 else -1

    def color(self, value, default: int) -> int:
        if value is None or value.is_default:
            return default
        if self.colors >= 256:
            return value.downgrade(ColorType.EIGHT_BIT).number
        if self.colors >= 8:
            return value.downgrade(ColorType.STANDARD).number % 8
        return default

    def attributes(self, style=None) -> int:
        base = 0
        if style:
            if style.bold:
                base |= curses.A_BOLD
            if style.reverse:
                base |= curses.A_REVERSE
            if style.dim:
                base |= curses.A_DIM
        if not self.colors:
            return base
        fg = self.color(style.color if style else None, -1)
        bg = self.color(style.bgcolor if style else None, self.background)
        if (fg, bg) not in self.pairs:
            pair = len(self.pairs) + 1
            try:
                curses.init_pair(pair, fg, bg)
            except curses.error:
                return base
            self.pairs[fg, bg] = pair
        return base | curses.color_pair(self.pairs[fg, bg])


def run_terminal(window, workspace: Workspace) -> int:
    curses.set_escdelay(35)
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    window.timeout(80)
    palette = Palette()
    window.bkgd(" ", palette.attributes())
    workspace.diagnostics()
    previous = None
    previous_view = None
    while workspace.running:
        workspace.tick()
        height, columns = window.getmaxyx()
        margin = int(columns >= 50)
        rows = frame(workspace, max(1, columns - 1 - margin), height)
        signature = (height, columns, rows)
        view = (
            height,
            columns,
            workspace.screen,
            workspace.setup_step,
            workspace.prompt.title if workspace.prompt else None,
            workspace.progress.state if workspace.screen == "live" else None,
        )
        if view != previous_view:
            # Erase clears the window's cells. clearok also invalidates curses'
            # model of the physical screen across screen changes and resizes.
            window.clearok(True)
        if view != previous_view or previous != signature:
            window.erase()
            for row, segments in enumerate(rows):
                window.move(row, margin)
                for segment in segments:
                    if not segment.control and segment.text:
                        try:
                            window.addstr(segment.text, palette.attributes(segment.style))
                        except curses.error:
                            break
            window.refresh()
            previous = signature
            previous_view = view
        try:
            raw = window.get_wch()
        except KeyboardInterrupt:
            workspace.handle("cancel")
        except curses.error:
            continue
        else:
            if raw == curses.KEY_RESIZE:
                previous_view = None
            elif key := key_for(raw):
                workspace.handle(key)
    return 0
