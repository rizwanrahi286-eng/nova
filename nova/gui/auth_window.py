"""Nova — first-run auth window (auth FIRST, dashboard NEVER visible).

The app starts here, not in the dashboard. This window is the only
thing on screen while sign-up / log-in / API-key steps run. The
MainWindow dashboard is created ONLY after this window emits `done`
— constructing it earlier is refused (see MainWindow).

Design — ONE STYLE, the Stonic style, everywhere (2026-12-06 v2):
the same near-black #050508 background, cyan #22D3EE accent, white
headings, grey secondary text, Inter font (400/500/600/700), thin
1px borders and chamfered corners as the dashboard. The old auth
redesign's white cards, navy gradient background, gradient-glow
borders, shimmer bars, floating orbs and flying paper plane are
GONE — Stonic's look is simple, clean, dark + cyan. Sora / Space
Grotesk are not used anywhere.

Entrance animation is TRANSFORM-ONLY (the card slides up 18px):
the card is fully opaque in its base style and opacity is NEVER
animated — a headless screenshot once caught a blank cyan card
when an earlier build started at opacity 0. A card must never be
invisible on a slow frame.

Short windows (ROOT CAUSE of the 2026-12-06 clipped placeholders):
the sign-up card wants ~660px of height, but a 1080p laptop screen
at 150% scaling only offers ~680px of window height, so the window
comes up shorter than the requested 820px. Qt then squeezes the
card's vertical layout and the fixed-height fields are compressed
from 52px to ~20px — their text is vertically centred in a field
shorter than the font's line height, so the glyphs clip at the
bottom (measured on Muhammad's screenshot: fields ~28px tall
instead of 52px, placeholder glyphs cut mid-letter). The card
content therefore lives in a SCROLL AREA: a short window SCROLLS
instead of squeezing any field, so every field keeps its full
height on every screen. The window is also capped to the screen's
available geometry at startup, and its minimum height is 540px,
not 700px, so it never requests more than a short screen offers.
A regression test renders every auth screen at a 560px-tall window
and pixel-checks that each field's text is fully inside it.

Flow (exactly as ordered):
  1. First run, no valid account: SIGN-UP ONLY — First Name, Last
     Name, Country, About, Email, Password (all required, valid
     email, password >= 8 chars). The log-in form is NEVER the first
     screen when no account exists.
  2. After sign-up OK: LOG IN — Email + Password only, checked
     exactly against the signed-up credentials. The error is exact:
     "Incorrect email" / "Incorrect password" /
     "Email and password incorrect". Wrong credentials never open.
  3. After log-in: API KEY — Gemini key, saved encrypted in the
     existing keystore. Skipped when a key is already stored.
  Later runs: LOG IN directly, then API only if no key is stored.

Password reset (from the log-in card, "Forgot password?"):
  A real email, never a dummy. Supabase Auth sends the reset email
  when Supabase is configured; otherwise SMTP (sender Gmail + App
  Password, set up in Settings or from the reset screen) sends a
  real 6-digit code to the registered email. "Code sent" is shown
  ONLY after the send actually succeeds; a failure shows the real
  error. With neither set up, the screen says plainly that no email
  can be sent yet and points at Settings. No code is EVER shown on
  screen. Codes expire after 15 minutes and are single-use. The old
  password is never shown.

Escape never bypasses auth; closing this window quits the app.
"""

from __future__ import annotations

import math

from PyQt6.QtCore import (QEasingCurve, QPoint, QPropertyAnimation,
                          Qt, QTimer, QUrl, pyqtSignal)
from PyQt6.QtGui import (QBrush, QColor, QDesktopServices, QFont,
                         QPainter, QPainterPath, QPen,
                         QRegularExpressionValidator)
from PyQt6.QtCore import QRegularExpression
from PyQt6.QtWidgets import (QApplication, QFrame,
                             QHBoxLayout, QLabel, QLineEdit, QMainWindow,
                             QPushButton, QScrollArea, QVBoxLayout, QWidget)
from PyQt6.sip import delete as _sip_delete

from ..auth import (AccountStore, login_account, signup_account,
                   smtp_configured, test_smtp_login)
from ..keystore import Keystore
from .theme import (BG, GREY_DIM, GREY_TEXT, PANEL, PANEL_2,
                    PANEL_BORDER, STONIC_CYAN, WHITE, auth_body_font,
                    auth_display_font, mono_font)

# Stonic palette (same as the dashboard — one style everywhere).
CYAN = STONIC_CYAN          # accent (kept name: used across the file)
CYAN_DEEP = "#0E7490"       # darker cyan for small text on dark
INK = "#E5E7EB"             # near-white label text on dark
LINE = PANEL_BORDER         # thin border
MUTED = GREY_TEXT           # secondary text
PAPER = WHITE               # white text (kept name)
ERROR_BG = "#2A1215"
ERROR_LINE = "#7F2D2D"
ERROR_TEXT = "#F87171"
OK_BG = "#0A1F24"
OK_LINE = "#155E63"
PLACEHOLDER = "#6B7280"

# Field height: 52px for a 15px Inter font (line height 19px) leaves
# ~14px of clearance above and below the text. NEVER let a layout
# squeeze a field below this — see the module docstring: on a short
# screen the card scrolls instead.
FIELD_HEIGHT = 52
CARD_WIDTH = 560


class _CardScrollArea(QScrollArea):
    """Scroll area holding the card's content.

    Its sizeHint is the CONTENT's sizeHint, so the card asks for its
    full height on a tall window (no scrollbar, looks identical to
    before) — but when the window is short the card is given less
    than that and this area scrolls instead of squeezing the fields.
    With widgetResizable the content widget keeps its own minimum
    size, so a field can never be compressed below FIELD_HEIGHT.
    """

    def sizeHint(self):  # noqa: N802 - Qt naming
        widget = self.widget()
        if widget is None:
            return super().sizeHint()
        return widget.sizeHint()


def _wrapped_height(text: str, font, width: int) -> int:
    """True height of word-wrapped text at `width`.

    QLabel.heightForWidth() is unreliable for multi-paragraph plain
    text (it overcounts \\n breaks), and a wrapped label's sizeHint
    undercounts, so the layout can squeeze a line short and overlap
    the text. QTextLayout uses the same wrapping as the label's own
    painting, so its line count × line height is the honest number.
    Rich-text tags are stripped for the measurement (they add no
    visible width).
    """
    import re
    from PyQt6.QtGui import QTextLayout, QTextOption
    layout = QTextLayout(re.sub(r"<[^>]+>", "", text), font)
    layout.setTextOption(QTextOption(Qt.AlignmentFlag.AlignLeft))
    layout.beginLayout()
    total = 0.0
    while True:
        line = layout.createLine()
        if not line.isValid():
            break
        line.setLineWidth(width)
        total += line.height()
    layout.endLayout()
    return math.ceil(total)


# ---------------------------------------------------------------------------
# Background: flat near-black with a very faint static grid — the
# Stonic look. No gradient, no drifting glows, no floating orbs, no
# log-in halo: the old animated background is gone (2026-12-06 v2).
# set_mode is kept (tests + _show_step read _bg._mode); it only
# records the step now.
# ---------------------------------------------------------------------------
class AuthBackground(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode = "signup"

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        p = QPainter(self)
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return
        p.fillRect(self.rect(), QBrush(QColor(BG)))
        # Faint static grid.
        p.setPen(QPen(QColor(255, 255, 255, 6), 1))
        step = 56
        for x in range(0, w, step):
            p.drawLine(x, 0, x, h)
        for y in range(0, h, step):
            p.drawLine(0, y, w, y)


# ---------------------------------------------------------------------------
# Card frame: dark Stonic card with chamfered corners (cut corners,
# painted polygon — Qt stylesheets cannot do a cut corner) and a
# thin border. No gradient glow, no drop shadow, no animation.
# set_glow is a no-op kept for callers that used to enable it.
# ---------------------------------------------------------------------------
class CardFrame(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._glow = False
        self.setStyleSheet("background: transparent; border: none;")

    def set_glow(self, on: bool) -> None:
        # No glow in the Stonic style; kept so old callers keep working.
        self._glow = False

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        c = 14
        poly = QPainterPath()
        poly.moveTo(c, 0)
        poly.lineTo(w - c, 0)
        poly.lineTo(w, c)
        poly.lineTo(w, h - c)
        poly.lineTo(w - c, h)
        poly.lineTo(c, h)
        poly.lineTo(0, h - c)
        poly.lineTo(0, c)
        poly.closeSubpath()
        p.fillPath(poly, QBrush(QColor(PANEL)))
        p.setPen(QPen(QColor(PANEL_BORDER), 1))
        p.drawPath(poly)


# ---------------------------------------------------------------------------
# Small painted icons — no emoji font is installed on the machine, so the
# key (API screen) and lock (key note) are drawn, never tofu boxes.
# ---------------------------------------------------------------------------
class PaintedIcon(QLabel):
    """A 46px rounded tile with a hand-drawn key or padlock."""

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self._kind = kind
        self.setFixedSize(46, 46)
        self.setStyleSheet(
            f"background: {PANEL_2}; border: 1px solid {LINE}; "
            f"border-radius: 14px;")

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(CYAN_DEEP), 2.6, Qt.PenStyle.SolidLine,
                   Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if self._kind == "key":
            # Bow + shaft + two teeth, tilted like the preview key.
            p.save()
            p.translate(23, 23)
            p.rotate(-45)
            p.drawEllipse(-11, -6, 12, 12)
            p.drawLine(1, 0, 15, 0)
            p.drawLine(11, 0, 11, 6)
            p.drawLine(15, 0, 15, 5)
            p.restore()
        else:  # lock
            p.drawRoundedRect(14, 21, 18, 13, 3, 3)
            p.drawArc(16, 11, 14, 14, 0, 180 * 16)
            p.drawPoint(23, 27)


# ---------------------------------------------------------------------------
# Buttons — Stonic style only: pill-shaped, dark, thin border, cyan
# text. No gradient fills, no hover lift, no decoration. Every button
# has a clear label and a pointer cursor.
# ---------------------------------------------------------------------------
class PrimaryButton(QPushButton):
    """Main action: dark pill, 1px cyan border, cyan text."""

    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setDefault(True)
        self.setFixedHeight(52)
        self.setFont(auth_display_font(16, 700))
        self.setStyleSheet(
            f"QPushButton {{ background: {PANEL_2}; color: {CYAN}; "
            f"border: 1px solid {CYAN}; border-radius: 999px; "
            f"font-size: 16px; font-weight: 700; }}"
            f"QPushButton:hover {{ background: #12303A; }}"
            f"QPushButton:pressed {{ background: #0B2027; }}")


class SecondaryButton(QPushButton):
    """Secondary action: dark pill, thin grey border, grey text."""

    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(52)
        self.setFont(auth_body_font(14, 600))
        self.setStyleSheet(
            f"QPushButton {{ background: {PANEL_2}; color: {GREY_TEXT}; "
            f"border: 1px solid {LINE}; border-radius: 999px; "
            f"font-size: 14px; font-weight: 600; }}"
            f"QPushButton:hover {{ color: {CYAN}; "
            f"border-color: {CYAN}; }}")


class LinkButton(QPushButton):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(auth_body_font(13, 600))
        self.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {CYAN}; "
            f"font-size: 13px; font-weight: 600; border: none; "
            f"text-align: left; padding: 2px; }}"
            f"QPushButton:hover {{ text-decoration: underline; }}")


# ---------------------------------------------------------------------------
# Password field with the Show/Hide toggle fully INSIDE the input.
# ---------------------------------------------------------------------------
class PasswordEdit(QLineEdit):
    def __init__(self, placeholder: str = "", parent=None):
        super().__init__(parent)
        self.setPlaceholderText(placeholder)
        self.setEchoMode(QLineEdit.EchoMode.Password)
        self.setFixedHeight(FIELD_HEIGHT)
        self.setFont(auth_body_font(15, 400))
        self.setStyleSheet(
            f"QLineEdit {{ background: {PANEL_2}; "
            f"border: 1px solid {LINE}; border-radius: 12px; "
            f"padding: 0 76px 0 16px; color: {INK}; font-size: 15px; }}"
            f"QLineEdit:focus {{ border: 1px solid {CYAN}; "
            f"background: {PANEL_2}; }}")
        self._toggle = QPushButton("Show", self)
        self._toggle.setCheckable(True)
        self._toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle.setFixedSize(58, 32)
        self._toggle.setFont(auth_body_font(13, 600))
        self._toggle.setStyleSheet(
            f"QPushButton {{ background: {PANEL}; color: {CYAN}; "
            f"border: 1px solid {LINE}; border-radius: 8px; "
            f"font-size: 13px; font-weight: 600; }}"
            f"QPushButton:hover {{ border-color: {CYAN}; }}")
        self._toggle.toggled.connect(self._on_toggle)
        self._place_toggle()

    def _on_toggle(self, checked: bool) -> None:
        self.setEchoMode(QLineEdit.EchoMode.Normal if checked
                         else QLineEdit.EchoMode.Password)
        self._toggle.setText("Hide" if checked else "Show")

    def _place_toggle(self) -> None:
        self._toggle.move(self.width() - 58 - 8,
                          (self.height() - 32) // 2)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self._place_toggle()


# ---------------------------------------------------------------------------
# Reset code: six single-digit boxes, auto-advance, backspace goes back.
# ---------------------------------------------------------------------------
class CodeBox(QLineEdit):
    def __init__(self, index: int, row: "CodeRow", parent=None):
        super().__init__(parent)
        self._index = index
        self._row = row
        self.setMaxLength(1)
        self.setPlaceholderText("•")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedSize(52, 56)
        self.setFont(auth_display_font(24, 700))
        self.setValidator(QRegularExpressionValidator(
            QRegularExpression("[0-9]")))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            f"QLineEdit {{ background: {PANEL_2}; "
            f"border: 1px solid {LINE}; border-radius: 12px; "
            f"color: {INK}; font-size: 24px; }}"
            f"QLineEdit:focus {{ border: 1px solid {CYAN}; "
            f"background: {PANEL_2}; }}")
        self.textChanged.connect(self._on_text)

    def _on_text(self, text: str) -> None:
        if text:
            self._row.focus_next(self._index)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if (event.key() == Qt.Key.Key_Backspace and not self.text()):
            self._row.focus_prev(self._index)
            event.accept()
            return
        super().keyPressEvent(event)


class CodeRow(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.boxes = [CodeBox(i, self) for i in range(6)]
        for box in self.boxes:
            lay.addWidget(box)

    def text(self) -> str:
        return "".join(box.text() for box in self.boxes)

    def set_text(self, code: str) -> None:
        for box, ch in zip(self.boxes, code):
            box.setText(ch)

    def clear(self) -> None:
        for box in self.boxes:
            box.clear()
        self.boxes[0].setFocus()

    def focus_next(self, index: int) -> None:
        if index + 1 < len(self.boxes):
            self.boxes[index + 1].setFocus()

    def focus_prev(self, index: int) -> None:
        if index > 0:
            prev = self.boxes[index - 1]
            prev.clear()
            prev.setFocus()


def _smtp_settings(agent) -> dict:
    cfg = agent.config
    return {
        "enabled": bool(cfg.get("smtp", "enabled", default=False)),
        "server": str(cfg.get("smtp", "server", default="") or ""),
        "port": int(cfg.get("smtp", "port", default=587) or 587),
        "username": str(cfg.get("smtp", "username", default="") or ""),
    }


def _smtp_password(agent) -> str | None:
    try:
        return Keystore(agent.paths.keystore_dir / "smtp").load_key()
    except Exception:
        return None


def _supabase_client(agent):
    """Supabase client when supabase.url + supabase.anon_key are set
    in config.json, else None. The anon (public) key only — never a
    service-role key."""
    try:
        from ..supabase.auth import SupabaseClient
    except Exception:
        return None
    url = str(agent.config.get("supabase", "url", default="") or "")
    anon = str(agent.config.get("supabase", "anon_key", default="") or "")
    if not url or not anon:
        return None
    return SupabaseClient(url, anon)


def _delivery_status(agent) -> str:
    """One line describing how a reset email would actually be sent."""
    if _supabase_client(agent) is not None:
        return "Reset emails: Supabase (real email will be sent)."
    smtp = _smtp_settings(agent)
    if smtp_configured(smtp, _smtp_password(agent)):
        return ("Reset emails: Gmail sender "
                f"{smtp['username']} (real email will be sent).")
    return ("Reset emails: NOT set up yet — set up the sender email "
            "in Settings first.")


class AuthWindow(QMainWindow):
    """Standalone auth window. Emits `done` once the user is through."""

    done = pyqtSignal()

    def __init__(self, agent):
        super().__init__()
        self.agent = agent
        self.account = AccountStore(agent.paths.base / "account.json")
        self.setWindowTitle("Nova — sign in")
        self.resize(1000, 820)
        # Minimum height 540, not 700: a short screen must be allowed
        # to give us a short window (the scroll area handles the rest).
        self.setMinimumSize(700, 540)
        # Never request a window taller than the screen offers — on a
        # short screen Qt clamps the window and the card layout would
        # otherwise squeeze the fields (see module docstring).
        screen = QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            if avail.isValid() and avail.height() > 0:
                self.resize(min(1000, avail.width()),
                            min(820, avail.height()))
        self._step = "signup" if not self.account.exists() else "login"
        self._reset_email = ""
        self._anims: list = []
        self._entrance: QPropertyAnimation | None = None
        self._pending_entrance = False
        self._build()
        self._show_step(self._step)

    # -- layout ------------------------------------------------------------
    def _build(self) -> None:
        bg = AuthBackground()
        self.setCentralWidget(bg)
        self._bg = bg
        root = QVBoxLayout(bg)
        root.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.setContentsMargins(24, 20, 24, 20)
        self._stage_layout = root
        # Brand line above the card (preview wordmark).
        brand = QLabel(
            '<span style="letter-spacing: 6px;"><b>NOVA</b> '
            f'<font color="{CYAN}">· WEBLITEX</font></span>')
        brand.setFont(auth_display_font(15, 600))
        brand.setStyleSheet(f"color: {PAPER};")
        brand.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(brand, alignment=Qt.AlignmentFlag.AlignCenter)
        card = CardFrame()
        card.setFixedWidth(CARD_WIDTH)
        # CardFrame paints its own dark chamfered card; no stylesheet
        # fill here (a white `QFrame { background: ... }` rule would
        # paint over it and cascade onto the labels inside).
        # The card's content lives in a scroll area (see module
        # docstring): a short window scrolls the card instead of
        # squeezing the fields. self._card_layout is the INNER layout
        # — every step builder adds to it exactly as before.
        card_lay = QVBoxLayout(card)
        card_lay.setContentsMargins(0, 0, 0, 0)
        card_lay.setSpacing(0)
        scroll = _CardScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollBar:vertical { background: transparent; width: 8px;"
            " margin: 6px 2px 6px 0; }"
            "QScrollBar::handle:vertical { background: #2A3648;"
            " border-radius: 4px; min-height: 24px; }"
            "QScrollBar::handle:vertical:hover { background: #22D3EE; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical"
            " { height: 0; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical"
            " { background: transparent; }")
        scroll.viewport().setStyleSheet("background: transparent;")
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        self._card_layout = QVBoxLayout(content)
        self._card_layout.setContentsMargins(36, 24, 36, 22)
        self._card_layout.setSpacing(12)
        scroll.setWidget(content)
        card_lay.addWidget(scroll)
        root.addWidget(card, alignment=Qt.AlignmentFlag.AlignCenter)
        self._card = card
        self._scroll = scroll
        # Hint INSIDE the card, below the scroll area (reset fix
        # 2026-12-06): it used to sit below the card in the root
        # layout, where a short window clipped it at the bottom edge
        # — the settled screenshot showed it half-cut. Inside the
        # card it is always fully visible; the scroll area above it
        # absorbs any shortage of height instead.
        hint = QLabel("Your account and key stay on this device only.")
        hint.setFont(mono_font(10))
        hint.setStyleSheet(f"color: {GREY_DIM};")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setContentsMargins(0, 4, 0, 14)
        card_lay.addWidget(hint)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        if self._pending_entrance:
            self._pending_entrance = False
            self._play_entrance()

    # -- field helpers -------------------------------------------------------
    def _label(self, text: str) -> QLabel:
        lab = QLabel(text)
        lab.setFont(auth_body_font(13, 600))
        lab.setStyleSheet(f"color: {INK};")
        return lab

    def _field(self, placeholder: str, password: bool = False) -> QLineEdit:
        if password:
            return PasswordEdit(placeholder)
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        edit.setFixedHeight(FIELD_HEIGHT)
        edit.setFont(auth_body_font(15, 400))
        edit.setStyleSheet(
            f"QLineEdit {{ background: {PANEL_2}; "
            f"border: 1px solid {LINE}; border-radius: 12px; "
            f"padding: 0 16px; color: {INK}; font-size: 15px; }}"
            f"QLineEdit:focus {{ border: 1px solid {CYAN}; "
            f"background: {PANEL_2}; }}")
        return edit

    def _field_group(self, label_text: str,
                     widget: QWidget) -> QWidget:
        """Label ABOVE its field, 6px apart — nothing clips."""
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        lay.addWidget(self._label(label_text))
        lay.addWidget(widget)
        return box

    def _field_row(self, left: QWidget, right: QWidget) -> QWidget:
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)
        lay.addWidget(left, 1)
        lay.addWidget(right, 1)
        return row

    def _primary_button(self, text: str) -> PrimaryButton:
        return PrimaryButton(text)

    def _secondary_button(self, text: str) -> SecondaryButton:
        return SecondaryButton(text)

    def _link_button(self, text: str) -> LinkButton:
        return LinkButton(text)

    def _title(self, text: str) -> None:
        lab = QLabel(text)
        lab.setFont(auth_display_font(28, 700))
        lab.setStyleSheet(f"color: {WHITE};")
        lab.setWordWrap(True)
        # Word-wrapped labels under-report sizeHint, so the layout
        # can squeeze them a line short and overlap the text. Pin the
        # minimum height to what the text needs at the card's content
        # width (560 - 2×36 margins); see _wrapped_height.
        lab.setMinimumHeight(
            _wrapped_height(text, lab.font(), CARD_WIDTH - 72))
        self._card_layout.addWidget(lab)

    def _sub(self, text: str) -> None:
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setFont(auth_body_font(14, 400))
        lab.setStyleSheet(f"color: {MUTED}; font-size: 14px;")
        lab.setMinimumHeight(
            _wrapped_height(text, lab.font(), CARD_WIDTH - 72))
        self._card_layout.addWidget(lab)

    def _chip(self, text: str) -> None:
        lab = QLabel(text.upper())
        lab.setFont(auth_body_font(12, 700))
        lab.setStyleSheet(
            f"color: {CYAN}; background: {PANEL_2}; "
            f"border: 1px solid {LINE}; border-radius: 12px; "
            f"padding: 5px 12px;")
        self._card_layout.addWidget(
            lab, alignment=Qt.AlignmentFlag.AlignLeft)

    def _status_label(self) -> QLabel:
        """The text inside the status box (kept exact for tests)."""
        lab = QLabel("")
        lab.setWordWrap(True)
        lab.setFont(auth_body_font(14, 600))
        # Transparent + no border: the status box's own `QFrame {
        # border ... }` stylesheet cascades onto its QLabel children
        # in Qt and would otherwise paint a second bordered white
        # box around the icon and the text (seen 2026-12-06).
        lab.setStyleSheet(
            f"color: {ERROR_TEXT}; font-size: 14px; "
            f"background: transparent; border: none;")
        return lab

    def _set_status(self, text: str, kind: str = "error") -> None:
        """Show a status message. kind: 'error' (red box + shake),
        'ok' (pale cyan box), '' (hide). The text itself is never
        decorated — the exact log-in errors stay exact."""
        if not hasattr(self, "_status_wrap"):
            return
        if not text:
            self._status_wrap.setVisible(False)
            return
        if kind == "ok":
            self._status_wrap.setStyleSheet(
                f"QFrame {{ background: {OK_BG}; "
                f"border: 1px solid {OK_LINE}; border-radius: 12px; }}")
            self._status.setStyleSheet(
                f"color: {CYAN}; font-size: 14px; "
                f"background: transparent; border: none;")
            self._status_icon.setText("✓")
            self._status_icon.setStyleSheet(
                f"color: {CYAN}; font-size: 16px; "
                f"background: transparent; border: none;")
        else:
            self._status_wrap.setStyleSheet(
                f"QFrame {{ background: {ERROR_BG}; "
                f"border: 1px solid {ERROR_LINE}; border-radius: 12px; }}")
            self._status.setStyleSheet(
                f"color: {ERROR_TEXT}; font-size: 14px; "
                f"background: transparent; border: none;")
            self._status_icon.setText("⚠")
            self._status_icon.setStyleSheet(
                f"color: {ERROR_TEXT}; font-size: 16px; "
                f"background: transparent; border: none;")
        self._status.setText(text)
        self._status_wrap.setVisible(True)
        if kind == "error":
            self._shake(self._status_wrap)

    def _shake(self, widget: QWidget) -> None:
        """Transform-only shake (translateX keyframes, 450ms)."""
        anim = QPropertyAnimation(widget, b"pos", self)
        base = widget.pos()
        anim.setDuration(450)
        anim.setKeyValueAt(0.0, base)
        anim.setKeyValueAt(0.2, QPoint(base.x() - 5, base.y()))
        anim.setKeyValueAt(0.4, QPoint(base.x() + 5, base.y()))
        anim.setKeyValueAt(0.6, QPoint(base.x() - 3, base.y()))
        anim.setKeyValueAt(0.8, QPoint(base.x() + 2, base.y()))
        anim.setKeyValueAt(1.0, base)
        anim.start()
        self._anims.append(anim)

    def _make_status_box(self) -> None:
        """Red/green status box; hidden until a message is set."""
        wrap = QFrame()
        wrap.setFrameShape(QFrame.Shape.NoFrame)
        wrap.setVisible(False)
        lay = QHBoxLayout(wrap)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(10)
        self._status_icon = QLabel("")
        self._status_icon.setFont(auth_body_font(16, 700))
        lay.addWidget(self._status_icon,
                      alignment=Qt.AlignmentFlag.AlignTop)
        self._status = self._status_label()
        lay.addWidget(self._status, 1,
                      alignment=Qt.AlignmentFlag.AlignTop)
        self._card_layout.addWidget(wrap)
        self._status_wrap = wrap

    def _steps_indicator(self, current: int) -> QWidget:
        """Reset 3-step indicator: Email -> Code -> New password."""
        names = ["Email", "Code", "New password"]
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        for i, name in enumerate(names):
            dot = QLabel("✓" if i < current else str(i + 1))
            dot.setFixedSize(26, 26)
            dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
            dot.setFont(auth_body_font(12, 700))
            if i < current:
                dot.setStyleSheet(
                    f"background: {CYAN_DEEP}; color: {WHITE}; "
                    f"border-radius: 13px;")
            elif i == current:
                dot.setStyleSheet(
                    f"background: {CYAN}; color: #050508; "
                    f"border-radius: 13px;")
            else:
                dot.setStyleSheet(
                    f"background: {PANEL_2}; color: {CYAN_DEEP}; "
                    f"border: 1px solid {LINE}; border-radius: 13px;")
            lay.addWidget(dot)
            name_lab = QLabel(name)
            name_lab.setFont(auth_body_font(12, 600))
            name_lab.setStyleSheet(f"color: {MUTED};")
            lay.addWidget(name_lab)
            if i < len(names) - 1:
                line = QFrame()
                line.setFrameShape(QFrame.Shape.NoFrame)
                line.setFixedHeight(2)
                line.setStyleSheet(
                    "background: "
                    f"{CYAN if i < current else LINE}; border: none;")
                lay.addWidget(line, 1)
        return row

    def _clear_card(self) -> None:
        """Remove every widget from the card NOW, synchronously.

        deleteLater() is NOT enough here: it only fires inside a
        running event loop, so a step change driven without one leaves
        the old step's widgets painted over the new card (seen in the
        boot-test screenshots). Synchronous deletion keeps each card
        clean the moment the step changes.
        """
        for anim in self._anims:
            try:
                anim.stop()
            except Exception:
                pass
        self._anims = []
        if self._entrance is not None:
            try:
                self._entrance.stop()
            except Exception:
                pass
            self._entrance = None
        while self._card_layout.count():
            item = self._card_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                _sip_delete(widget)
            layout = item.layout()
            if layout is not None:
                while layout.count():
                    sub = layout.takeAt(0)
                    w = sub.widget()
                    if w is not None:
                        w.hide()
                        w.setParent(None)
                        _sip_delete(w)
                _sip_delete(layout)

    def _play_entrance(self) -> None:
        """Card entrance: TRANSFORM-ONLY slide up 18px over 700ms.
        Opacity is never touched — the card is fully opaque from the
        first frame, so it can never render as a blank card.

        Deferred by one event-loop turn: freshly added children have
        no usable sizeHint until Qt runs its own layout pass, and
        reading the base position now would centre a near-zero-height
        card and park it ~340px too low (seen in the boot shots).
        """
        self._entrance_token = getattr(self, "_entrance_token", 0) + 1
        token = self._entrance_token
        QTimer.singleShot(0, lambda: self._start_entrance(token))

    def _start_entrance(self, token: int) -> None:
        if token != getattr(self, "_entrance_token", 0):
            return
        if self._entrance is not None:
            try:
                self._entrance.stop()
            except Exception:
                pass
        self._card_layout.activate()
        self._stage_layout.activate()
        base = self._card.pos()
        anim = QPropertyAnimation(self._card, b"pos", self)
        anim.setDuration(700)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.setStartValue(QPoint(base.x(), base.y() + 18))
        anim.setEndValue(base)
        self._card.move(base.x(), base.y() + 18)
        anim.start()
        self._entrance = anim
        # When the animation ends, hand the card back to the layout:
        # `base` was captured at animation start, so a window resize
        # during the 700ms would otherwise park the card at the stale
        # x (seen offscreen: resize mid-animation left it 290px off
        # centre until the next resize). invalidate() first:
        # activate() alone is a no-op on a layout that already
        # considers itself valid, so without it the card stays put.
        anim.finished.connect(
            lambda: (self._stage_layout.invalidate(),
                     self._stage_layout.activate()))

    # -- steps ---------------------------------------------------------------
    def _show_step(self, step: str) -> None:
        self._step = step
        self._clear_card()
        {"signup": self._show_signup, "login": self._show_login,
         "api": self._show_api, "reset": self._show_reset_email,
         "reset_code": self._show_reset_code,
         "smtp_setup": self._show_smtp_setup,
         "reset_sent": self._show_reset_sent}[step]()
        self._bg.set_mode("login" if step == "login" else "signup"
                          if step == "signup" else step)
        if self.isVisible():
            self._play_entrance()
        else:
            self._pending_entrance = True

    def _show_signup(self) -> None:
        self._chip("Step 1 of 3 · Sign up")
        self._title("Create your Nova account")
        self._sub("First time here — set up your account. It is stored "
                  "on <b>this device only</b>, with your password hashed, "
                  "and works fully offline.")
        self._first = self._field("Muhammad")
        self._last = self._field("Rizwan")
        self._country = self._field("Pakistan")
        self._about = self._field("Student & developer")
        self._email = self._field("you@example.com")
        self._password = self._field("Password (min. 8 characters)",
                                     password=True)
        self._card_layout.addWidget(self._field_row(
            self._field_group("First name", self._first),
            self._field_group("Last name", self._last)))
        self._card_layout.addWidget(self._field_row(
            self._field_group("Country", self._country),
            self._field_group("About", self._about)))
        self._card_layout.addWidget(
            self._field_group("Email", self._email))
        self._card_layout.addWidget(
            self._field_group("Password", self._password))
        self._make_status_box()
        btn = self._primary_button("Create account")
        btn.clicked.connect(self._submit_signup)
        self._card_layout.addWidget(btn)
        foot = QWidget()
        lay = QHBoxLayout(foot)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        note = QLabel("Already have an account?")
        note.setFont(auth_body_font(13, 400))
        note.setStyleSheet(f"color: {MUTED};")
        lay.addWidget(note)
        login_link = self._link_button("Log in")
        login_link.clicked.connect(lambda: self._show_step("login"))
        lay.addWidget(login_link)
        lay.addStretch(1)
        self._card_layout.addWidget(
            foot, alignment=Qt.AlignmentFlag.AlignCenter)
        self._password.returnPressed.connect(self._submit_signup)
        self._first.setFocus()

    def _submit_signup(self) -> None:
        import time as _time
        tz = _time.tzname[0] if _time.tzname else ""
        ok, error = signup_account(
            self.account, self._first.text(), self._last.text(),
            self._country.text(), self._about.text(), self._email.text(),
            self._password.text(),
            supabase_client=_supabase_client(self.agent), timezone=tz)
        if not ok:
            self._set_status(error, "error")
            return
        profile = self.account.profile()
        self.agent.config.set("profile", "first_name",
                              value=profile.get("first_name", ""))
        self.agent.config.set("profile", "last_name",
                              value=profile.get("last_name", ""))
        self.agent.config.set("profile", "country",
                              value=profile.get("country", ""))
        self.agent.config.set("profile", "language",
                              value=profile.get("language", "auto"))
        self.agent.config.set("profile", "timezone",
                              value=profile.get("timezone", ""))
        # After sign-up, the user logs in with the same credentials.
        self._show_step("login")
        self._set_status("Account created — now log in with it.", "ok")

    def _show_login(self) -> None:
        self._title("Welcome back")
        self._sub("Log in with the same email and password you signed "
                  "up with.")
        self._login_email = self._field("you@example.com")
        self._login_password = self._field("Your password", password=True)
        self._card_layout.addWidget(
            self._field_group("Email", self._login_email))
        self._card_layout.addWidget(
            self._field_group("Password", self._login_password))
        self._make_status_box()
        btn = self._primary_button("Log in")
        btn.clicked.connect(self._submit_login)
        self._card_layout.addWidget(btn)
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        forgot = self._link_button("Forgot password?")
        forgot.clicked.connect(lambda: self._show_step("reset"))
        lay.addWidget(forgot)
        lay.addStretch(1)
        new_here = QLabel("New here?")
        new_here.setFont(auth_body_font(13, 400))
        new_here.setStyleSheet(f"color: {MUTED};")
        lay.addWidget(new_here)
        signup_link = self._link_button("Create an account")
        signup_link.clicked.connect(lambda: self._show_step("signup"))
        lay.addWidget(signup_link)
        self._card_layout.addWidget(row)
        self._login_password.returnPressed.connect(self._submit_login)
        self._login_email.setFocus()

    def _submit_login(self) -> None:
        email = self._login_email.text().strip()
        password = self._login_password.text()
        if not email or not password:
            self._set_status("Email and password are both required.",
                             "error")
            return
        ok, error, _mode = login_account(
            self.account, email, password,
            supabase_client=_supabase_client(self.agent))
        if not ok:
            # Exact error: "Incorrect email" / "Incorrect password" /
            # "Email and password incorrect". The app never opens.
            self._set_status(error, "error")
            return
        profile = self.account.profile()
        self.agent.config.set("profile", "first_name",
                              value=profile.get("first_name", ""))
        self.agent.config.set("profile", "last_name",
                              value=profile.get("last_name", ""))
        self.agent.config.set("profile", "country",
                              value=profile.get("country", ""))
        self.agent.config.set("profile", "language",
                              value=profile.get("language", "auto"))
        self.agent.config.set("profile", "timezone",
                              value=profile.get("timezone", ""))
        if self.agent.has_key():
            self._finish()
        else:
            self._show_step("api")

    def _show_api(self) -> None:
        self._card_layout.addWidget(
            PaintedIcon("key"),
            alignment=Qt.AlignmentFlag.AlignLeft)
        self._title("Enter your Gemini API key")
        self._sub("Nova talks to Google Gemini with your own free key. "
                  "It is saved <b>encrypted on this device</b> — never "
                  "sent anywhere else.")
        self._key = self._field("AIza…", password=True)
        self._key.setFont(QFont("JetBrains Mono", 14))
        paste = QPushButton("Paste")
        paste.setCursor(Qt.CursorShape.PointingHandCursor)
        paste.setFixedHeight(FIELD_HEIGHT)
        paste.setFont(auth_body_font(14, 600))
        paste.setStyleSheet(
            f"QPushButton {{ background: {PANEL_2}; color: {CYAN}; "
            f"border: 1px solid {CYAN}; border-radius: 999px; "
            f"padding: 0 18px; font-size: 14px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: #12303A; }}")
        paste.clicked.connect(self._paste_key)
        self._paste_btn = paste
        key_row = QWidget()
        lay = QHBoxLayout(key_row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(self._key, 1)
        lay.addWidget(paste)
        self._card_layout.addWidget(
            self._field_group("Gemini API key", key_row))
        btn = self._primary_button("Continue")
        btn.clicked.connect(self._submit_key)
        self._card_layout.addWidget(btn)
        studio = self._secondary_button("Get a free key — Google AI Studio")
        studio.clicked.connect(
            lambda: QDesktopServices.openUrl(
                QUrl("https://aistudio.google.com")))
        self._card_layout.addWidget(studio)
        self._make_status_box()
        note = QFrame()
        note.setFrameShape(QFrame.Shape.NoFrame)
        note.setStyleSheet(
            f"QFrame {{ background: {PANEL_2}; border: 1px solid {LINE}; "
            f"border-radius: 12px; }}")
        nlay = QHBoxLayout(note)
        nlay.setContentsMargins(14, 12, 14, 12)
        nlay.setSpacing(10)
        nlay.addWidget(PaintedIcon("lock"))
        ntext = QLabel("Your key is encrypted with the device keystore "
                       "before it is stored. Nova never shows it again "
                       "in full.")
        ntext.setWordWrap(True)
        ntext.setFont(auth_body_font(13, 400))
        ntext.setStyleSheet(
            f"color: {INK}; font-size: 13px; "
            f"background: transparent; border: none;")
        # (Transparent + no border: the note's own `QFrame { border
        # ... }` stylesheet would otherwise paint a second bordered
        # box around this text, as it did to the status box.)
        nlay.addWidget(ntext, 1)
        self._card_layout.addWidget(note)
        skip = self._link_button(
            "Skip for now — add the key later in Settings")
        skip.clicked.connect(self._finish)
        self._card_layout.addWidget(
            skip, alignment=Qt.AlignmentFlag.AlignCenter)
        self._key.returnPressed.connect(self._submit_key)
        self._key.setFocus()

    def _paste_key(self) -> None:
        text = QApplication.clipboard().text().strip()
        if text:
            self._key.setText(text)

    def _submit_key(self) -> None:
        key = self._key.text().strip()
        if not key:
            self._set_status("Paste your key, or skip for now.", "error")
            return
        try:
            mechanism = self.agent.save_key(key)
        except Exception as exc:
            self._set_status(f"Key save failed: {exc}", "error")
            return
        self._set_status(f"Key saved (encrypted, {mechanism}).", "ok")
        self._finish()

    # -- password reset --------------------------------------------------------
    def _show_reset_email(self) -> None:
        self._title("Reset your password")
        self._sub("Enter the email you signed up with. Nova sends a "
                  "REAL email to that address — a reset link from "
                  "Supabase, or a 6-digit code from your sender Gmail. "
                  "No code is ever shown on screen, and 'sent' is only "
                  "shown after the email really goes out.")
        self._card_layout.addWidget(self._steps_indicator(0))
        delivery = QLabel(_delivery_status(self.agent))
        delivery.setWordWrap(True)
        delivery.setFont(auth_body_font(12, 400))
        delivery.setStyleSheet(f"color: {MUTED}; font-size: 12px;")
        self._card_layout.addWidget(delivery)
        self._reset_email_field = self._field("Registered email")
        self._card_layout.addWidget(
            self._field_group("Email", self._reset_email_field))
        self._make_status_box()
        btn = self._primary_button("Send reset email")
        btn.clicked.connect(self._submit_reset_email)
        self._card_layout.addWidget(btn)
        setup = self._link_button("Set up the sender email (Gmail)")
        setup.clicked.connect(lambda: self._show_step("smtp_setup"))
        self._card_layout.addWidget(
            setup, alignment=Qt.AlignmentFlag.AlignCenter)
        back = self._link_button("Back to log in")
        back.clicked.connect(lambda: self._show_step("login"))
        self._card_layout.addWidget(
            back, alignment=Qt.AlignmentFlag.AlignCenter)
        self._reset_email_field.returnPressed.connect(
            self._submit_reset_email)
        self._reset_email_field.setFocus()

    def _submit_reset_email(self) -> None:
        email = self._reset_email_field.text().strip()
        if not email:
            self._set_status("Enter your registered email.", "error")
            return
        smtp = _smtp_settings(self.agent)
        result = self.account.request_reset(
            email, smtp=smtp, smtp_password=_smtp_password(self.agent),
            supabase_client=_supabase_client(self.agent))
        if not result["ok"]:
            # Nothing was sent. Show the real reason — a setup message
            # when no sender is configured, the real SMTP error when
            # the send itself failed.
            self._set_status(result["error"], "error")
            return
        self._reset_email = email
        if result.get("via") == "supabase":
            self._show_step("reset_sent")
            return
        # SMTP: the code really was emailed — only now say "sent".
        self._show_step("reset_code")

    def _show_reset_sent(self) -> None:
        """Supabase path: a real reset LINK was emailed (no code)."""
        self._title("Check your email")
        self._sub("A password reset link was sent to "
                  + self._reset_email + ". Open your inbox (and spam), "
                  "click the link, set a new password, then come back "
                  "here and log in with it.")
        back = self._primary_button("Back to log in")
        back.clicked.connect(lambda: self._show_step("login"))
        self._card_layout.addWidget(back)

    # -- sender email (SMTP) setup -----------------------------------------
    def _show_smtp_setup(self) -> None:
        self._title("Set up the sender email")
        self._sub("Nova has no mail server of its own — reset emails go "
                  "out from YOUR Gmail, with a Google App Password "
                  "(never your normal Gmail password).\n\n"
                  "1. myaccount.google.com → Security → turn ON "
                  "2-Step Verification.\n"
                  "2. Same page → 'App passwords' → create one for "
                  "'Nova'.\n"
                  "3. Paste the 16-character password below. Stored "
                  "ENCRYPTED on this device only.")
        cfg = self.agent.config
        self._smtp_server_f = self._field("SMTP server")
        self._smtp_server_f.setText(
            str(cfg.get("smtp", "server", default="") or "smtp.gmail.com"))
        self._smtp_port_f = self._field("Port")
        self._smtp_port_f.setText(
            str(cfg.get("smtp", "port", default=587) or 587))
        self._smtp_user_f = self._field("Your Gmail address")
        self._smtp_user_f.setText(
            str(cfg.get("smtp", "username", default="") or ""))
        self._smtp_pass_f = self._field(
            "Google App Password (16 characters)", password=True)
        self._make_status_box()
        self._card_layout.addWidget(self._field_row(
            self._field_group("SMTP server:", self._smtp_server_f),
            self._field_group("Port:", self._smtp_port_f)))
        self._card_layout.addWidget(
            self._field_group("Sender Gmail:", self._smtp_user_f))
        self._card_layout.addWidget(
            self._field_group("App password:", self._smtp_pass_f))
        save = self._primary_button("Save sender email")
        save.clicked.connect(self._submit_smtp_setup)
        self._card_layout.addWidget(save)
        test = self._link_button("Save and send me a test email")
        # (Plain "and", not "&": QPushButton treats & as a mnemonic
        # marker and rendered it as "Save_send...".)
        test.clicked.connect(self._test_smtp_setup)
        self._card_layout.addWidget(
            test, alignment=Qt.AlignmentFlag.AlignCenter)
        back = self._link_button("Back to reset password")
        back.clicked.connect(lambda: self._show_step("reset"))
        self._card_layout.addWidget(
            back, alignment=Qt.AlignmentFlag.AlignCenter)
        self._smtp_user_f.setFocus()

    def _read_smtp_setup(self) -> tuple[dict, str | None]:
        try:
            port = int((self._smtp_port_f.text() or "587").strip())
        except ValueError:
            return {}, None
        smtp = {"enabled": True,
                "server": self._smtp_server_f.text().strip(),
                "port": port,
                "username": self._smtp_user_f.text().strip()}
        return smtp, self._smtp_pass_f.text().strip() or None

    def _save_smtp_setup(self) -> tuple[bool, dict, str | None]:
        smtp, password = self._read_smtp_setup()
        if not smtp:
            self._set_status("Port must be a number.", "error")
            return False, {}, None
        if not smtp["server"] or not smtp["username"]:
            self._set_status("Fill in the server and your Gmail.", "error")
            return False, {}, None
        cfg = self.agent.config
        cfg.set("smtp", "enabled", value=True)
        cfg.set("smtp", "server", value=smtp["server"])
        cfg.set("smtp", "port", value=smtp["port"])
        cfg.set("smtp", "username", value=smtp["username"])
        if password:
            try:
                Keystore(self.agent.paths.keystore_dir / "smtp").save_key(
                    password)
            except Exception as exc:
                self._set_status(f"App password save failed: {exc}",
                                 "error")
                return False, {}, None
            self._smtp_pass_f.clear()
        return True, smtp, password or _smtp_password(self.agent)

    def _submit_smtp_setup(self) -> None:
        ok, _smtp, _pw = self._save_smtp_setup()
        if not ok:
            return
        self._set_status(
            "Sender email saved. Now go back and press "
            "'Send reset email' — the code will really arrive by email.",
            "ok")
        self._show_step("reset")

    def _test_smtp_setup(self) -> None:
        ok, smtp, password = self._save_smtp_setup()
        if not ok:
            return
        sent, err = test_smtp_login(smtp, password,
                                    send_test_to=smtp["username"])
        if sent:
            self._set_status(
                "Test email sent to " + smtp["username"] + " — check "
                "your inbox. Your sender is ready.", "ok")
        else:
            self._set_status(f"Test email failed: {err}", "error")

    def _show_reset_code(self) -> None:
        self._title("Reset your password")
        # The code was really emailed (SMTP send succeeded before this
        # step was reached). No code is ever shown on screen.
        self._sub("We sent a 6-digit code to your email. It expires in "
                  "<b>15 minutes</b> and works once.")
        self._card_layout.addWidget(self._steps_indicator(1))
        chip = QLabel("✓  Code sent to " + self._reset_email)
        chip.setFont(auth_body_font(13, 600))
        chip.setStyleSheet(
            f"color: {INK}; background: {PANEL_2}; "
            f"border: 1px solid {LINE}; border-radius: 12px; "
            f"padding: 7px 14px;")
        self._card_layout.addWidget(
            chip, alignment=Qt.AlignmentFlag.AlignLeft)
        self._code_row = CodeRow()
        self._code_boxes = self._code_row.boxes
        self._card_layout.addWidget(
            self._field_group("Reset code", self._code_row))
        self._new_password = self._field(
            "New password (min. 8 characters)", password=True)
        self._confirm_password = self._field(
            "Confirm new password", password=True)
        self._card_layout.addWidget(
            self._field_group("New password", self._new_password))
        self._card_layout.addWidget(
            self._field_group("Confirm new password",
                              self._confirm_password))
        self._make_status_box()
        btn = self._primary_button("Reset password")
        btn.clicked.connect(self._submit_reset_code)
        self._card_layout.addWidget(btn)
        foot = QWidget()
        lay = QHBoxLayout(foot)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        note = QLabel("Didn’t get the code?")
        note.setFont(auth_body_font(13, 400))
        note.setStyleSheet(f"color: {MUTED};")
        lay.addWidget(note)
        resend = self._link_button("Resend code")
        resend.clicked.connect(self._resend_code)
        lay.addWidget(resend)
        sep = QLabel("·")
        sep.setFont(auth_body_font(13, 400))
        sep.setStyleSheet(f"color: {MUTED};")
        lay.addWidget(sep)
        back = self._link_button("Back to log in")
        back.clicked.connect(lambda: self._show_step("login"))
        lay.addWidget(back)
        lay.addStretch(1)
        self._card_layout.addWidget(
            foot, alignment=Qt.AlignmentFlag.AlignCenter)
        self._confirm_password.returnPressed.connect(
            self._submit_reset_code)
        self._code_row.boxes[0].setFocus()

    def set_reset_code(self, code: str) -> None:
        """Test helper: fill the six code boxes (also what a user
        types, one digit per box)."""
        self._code_row.set_text(code)

    def _resend_code(self) -> None:
        """Re-send a real reset email through the same path."""
        smtp = _smtp_settings(self.agent)
        result = self.account.request_reset(
            self._reset_email, smtp=smtp,
            smtp_password=_smtp_password(self.agent),
            supabase_client=_supabase_client(self.agent))
        if not result["ok"]:
            self._set_status(result["error"], "error")
            return
        self._code_row.clear()
        self._set_status(
            "Code re-sent to " + self._reset_email + ".", "ok")

    def _submit_reset_code(self) -> None:
        code = self._code_row.text().strip()
        new_pw = self._new_password.text()
        confirm = self._confirm_password.text()
        if not code:
            self._set_status("Enter the 6-digit reset code.", "error")
            return
        if new_pw != confirm:
            self._set_status("The two passwords do not match.", "error")
            return
        try:
            self.account.reset_password(self._reset_email, code, new_pw)
        except ValueError as exc:
            self._set_status(str(exc), "error")
            return
        self._show_step("login")
        self._set_status(
            "Password reset — log in with your new password.", "ok")

    # -- finish ------------------------------------------------------------------
    def _finish(self) -> None:
        self.agent.config.set("first_run", "setup_done", value=True)
        self.hide()
        self.done.emit()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        # Closing the auth window quits the app — it never opens the
        # dashboard, and Escape / the X button cannot bypass auth.
        event.accept()
        QApplication.quit()

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.key() == Qt.Key.Key_Escape:
            event.ignore()
            return
        super().keyPressEvent(event)
