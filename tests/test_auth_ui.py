"""Nova — auth redesign UI tests (Qt offscreen, unittest).

Covers the approved auth redesign (Muhammad OK 2026-12-06) as ported
into the real Qt auth window — with the font change (2026-12-06,
Stonic rebuild): Inter everywhere, not Sora / Space Grotesk:
  * Inter actually loads with real weights
  * first run opens on SIGN-UP ONLY (no log-in widgets at all)
  * every field is 52px tall with its label ABOVE it and a fully
    visible placeholder; the password Show/Hide toggle sits INSIDE
    the field and is never clipped
  * every submit button carries a clear visible label
  * pointer cursor on every clickable element
  * card entrance is TRANSFORM-ONLY: the card is fully opaque from
    the first frame (no opacity effect anywhere, windowOpacity 1)
  * Stonic style throughout (2026-12-06 v2): dark card + dark
    fields, pill buttons, no gradient glow / shimmer / orbs / plane
  * exact log-in errors still render in the red error box and a
    wrong log-in never opens the app
  * reset code boxes: six digits, auto-advance, backspace goes back
  * REGRESSION (2026-12-06, Muhammad's screenshot): on a short
    window the card layout squeezed the fields to ~20px and their
    placeholders clipped at the bottom. The card now scrolls instead,
    and TestNoClipOnShortWindow renders EVERY auth screen at a
    560px-tall window and pixel-checks that each field's text is
    fully inside it — a height-only assertion missed this bug, so
    the pixel check is the point of the test.

Run: QT_QPA_PLATFORM=offscreen <venv>/bin/python -m unittest
     discover -s tests
"""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFontDatabase
from PyQt6.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton

from nova.agent import Agent
from nova.gui.auth_window import (AuthWindow, CardFrame, CodeRow,
                                  FIELD_HEIGHT, PasswordEdit, PrimaryButton)
from nova.gui.theme import load_fonts
from nova.paths import NovaPaths


def _settle(app, seconds=1.2):
    """Pump the event loop for real time so animations finish.

    A single processEvents() after time.sleep() does NOT advance
    QPropertyAnimations — the loop is blocked during the sleep, so
    screenshots taken that way catch the card mid-entrance. Loop
    processEvents with short sleeps instead."""
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


_APP = None


def _app():
    # Keep a module-level reference: a QApplication with no live
    # Python reference is garbage-collected immediately, which
    # destroys the C++ app and aborts the next QFontDatabase call.
    global _APP
    if _APP is None:
        _APP = QApplication.instance()
    if _APP is None:
        _APP = QApplication(sys.argv)
        load_fonts(_APP)
    return _APP


class _AuthCase(unittest.TestCase):
    def setUp(self):
        self.app = _app()
        self.tmp = tempfile.mkdtemp(prefix="nova-auth-ui-")
        self.agent = Agent(paths=NovaPaths(Path(self.tmp)))
        self.auth = AuthWindow(self.agent)
        self.auth.show()
        self.app.processEvents()

    def tearDown(self):
        self.auth.close()
        self.app.processEvents()


class TestFontsLoaded(unittest.TestCase):
    def test_inter_font_loaded(self):
        _app()
        families = QFontDatabase.families()
        self.assertIn("Inter", families)
        self.assertIn("JetBrains Mono", families)
        # No Sora / Space Grotesk files are bundled any more.
        fonts_dir = Path(__file__).resolve().parent.parent / "assets" / "fonts"
        names = " ".join(p.name for p in fonts_dir.iterdir())
        self.assertNotIn("Sora", names)
        self.assertNotIn("SpaceGrotesk", names)
        from nova.gui.theme import auth_body_font, auth_display_font
        # Stonic rebuild 2026-12-06: auth uses Inter, never
        # Sora / Space Grotesk.
        self.assertEqual(auth_display_font(14).family(), "Inter")
        self.assertEqual(auth_body_font(14).family(), "Inter")


class TestSignupFirst(_AuthCase):
    def test_first_run_is_signup_only(self):
        self.assertEqual(self.auth._step, "signup")
        self.assertFalse(hasattr(self.auth, "_login_email"),
                         "login form on first run!")

    def test_field_order_and_labels_above(self):
        labels = [w.text() for w in self.auth._card.findChildren(QLabel)
                  if w.text() in ("First name", "Last name", "Country",
                                  "About", "Email", "Password")]
        self.assertEqual(labels, ["First name", "Last name", "Country",
                                  "About", "Email", "Password"])

    def test_every_field_is_full_height(self):
        for field in (self.auth._first, self.auth._last,
                      self.auth._country, self.auth._about,
                      self.auth._email, self.auth._password):
            self.assertEqual(field.height(), FIELD_HEIGHT,
                             f"{field.placeholderText()} not "
                             f"{FIELD_HEIGHT}px")

    def test_placeholders_fully_visible(self):
        self.assertEqual(self.auth._first.placeholderText(), "Muhammad")
        self.assertEqual(self.auth._country.placeholderText(), "Pakistan")
        self.assertEqual(
            self.auth._password.placeholderText(),
            "Password (min. 8 characters)")

    def test_password_toggle_inside_field(self):
        pw = self.auth._password
        self.assertIsInstance(pw, PasswordEdit)
        toggle = pw._toggle
        self.assertTrue(toggle.isVisible())
        # Fully inside the field: right edge 8px from the field edge,
        # vertically centred, never clipped at the edge.
        self.assertEqual(toggle.x() + toggle.width(), pw.width() - 8)
        self.assertEqual(toggle.y(), (pw.height() - toggle.height()) // 2)
        self.assertEqual(pw.echoMode(), QLineEdit.EchoMode.Password)
        toggle.click()
        self.app.processEvents()
        self.assertEqual(pw.echoMode(), QLineEdit.EchoMode.Normal)
        self.assertEqual(toggle.text(), "Hide")
        toggle.click()
        self.assertEqual(pw.echoMode(), QLineEdit.EchoMode.Password)

    def test_signup_card_is_stonic_dark(self):
        # Stonic style (2026-12-06 v2): dark card, no gradient glow,
        # no effects — the old white card + glow are gone.
        self.assertIsInstance(self.auth._card, CardFrame)
        self.assertFalse(self.auth._card._glow)
        import nova.gui.auth_window as _aw
        self.assertFalse(hasattr(_aw, "ShimmerBar"),
                         "shimmer effect must be gone")
        # The card paints a dark panel: its centre pixel is dark
        # (#0A0F16 panel / #0E1620 field), never white.
        pix = self.auth._card.grab()
        img = pix.toImage()
        cx, cy = img.width() // 2, img.height() // 2
        colour = img.pixelColor(cx, cy)
        self.assertLess(colour.red(), 60)
        self.assertLess(colour.green(), 80)
        self.assertLess(colour.blue(), 100)

    def test_submit_button_has_clear_label(self):
        btns = [b for b in self.auth._card.findChildren(PrimaryButton)]
        self.assertEqual([b.text() for b in btns], ["Create account"])


class TestCursorsAndButtons(_AuthCase):
    def _signup_done(self):
        self.auth._first.setText("Test")
        self.auth._last.setText("User")
        self.auth._country.setText("Pakistan")
        self.auth._about.setText("tester")
        self.auth._email.setText("test@example.com")
        self.auth._password.setText("password123")
        self.auth._submit_signup()
        self.app.processEvents()
        self.assertEqual(self.auth._step, "login")

    def test_pointer_cursor_on_every_clickable(self):
        self._signup_done()
        self.auth._show_step("api")
        self.app.processEvents()
        bad = []
        for btn in self.auth._card.findChildren(QPushButton):
            if btn.cursor().shape() != Qt.CursorShape.PointingHandCursor:
                bad.append(f"{type(btn).__name__} {btn.text()!r}")
        for edit in self.auth._card.findChildren(PasswordEdit):
            if edit._toggle.cursor().shape() != \
                    Qt.CursorShape.PointingHandCursor:
                bad.append("password Show toggle")
        self.assertEqual(bad, [])

    def test_api_labels_and_paste(self):
        self._signup_done()
        self.auth._show_step("api")
        self.app.processEvents()
        btns = [b for b in self.auth._card.findChildren(PrimaryButton)]
        self.assertEqual([b.text() for b in btns], ["Continue"])
        self.assertIsNotNone(getattr(self.auth, "_paste_btn", None))
        self.assertEqual(self.auth._paste_btn.text(), "Paste")
        # Stonic pill buttons: dark, thin cyan border, pill radius,
        # no gradient fill anywhere.
        self.assertIn("border-radius: 999px",
                      btns[0].styleSheet())
        self.assertNotIn("qlineargradient", btns[0].styleSheet())
        self.app.clipboard().setText("AIzaPastedKey123")
        self.auth._paste_btn.click()
        self.assertEqual(self.auth._key.text(), "AIzaPastedKey123")

    def test_login_halo_mode_and_error_box(self):
        self._signup_done()
        self.assertEqual(self.auth._bg._mode, "login")
        self.auth._login_email.setText("test@example.com")
        self.auth._login_password.setText("wrongpassword")
        self.auth._submit_login()
        self.app.processEvents()
        self.assertEqual(self.auth._step, "login")
        self.assertTrue(self.auth._status_wrap.isVisible())
        self.assertEqual(self.auth._status.text(), "Incorrect password")
        # The error box is a dark red box, not plain text.
        self.assertIn("2A1215", self.auth._status_wrap.styleSheet())


class TestEntranceTransformOnly(_AuthCase):
    def test_card_never_uses_opacity(self):
        self.assertEqual(self.auth.windowOpacity(), 1.0)
        # No graphics effect on the card at all (no drop shadow, no
        # opacity effect): the Stonic card is flat and fully opaque.
        self.assertIsNone(self.auth._card.graphicsEffect())
        # Entrance animation exists and animates position only.
        self.assertIsNotNone(self.auth._entrance)
        self.assertEqual(self.auth._entrance.propertyName(), b"pos")

    def test_card_visible_mid_entrance(self):
        # A fresh step change + immediate grab: the card must be
        # opaque (never a blank card on a slow frame).
        self.auth._show_step("signup")
        self.app.processEvents()
        pix = self.auth._card.grab()
        img = pix.toImage()
        # The card's centre pixel must be the DARK panel colour
        # (#0A0F16 = 10,15,22 or the #0E1620 field), not the
        # near-black background (#050508 = 5,5,8) showing through
        # and never white.
        cx, cy = img.width() // 2, img.height() // 2
        colour = img.pixelColor(cx, cy)
        self.assertGreaterEqual(colour.red(), 8)
        self.assertLess(colour.red(), 60)
        self.assertLess(colour.blue(), 100)


class TestResetCodeBoxes(_AuthCase):
    def _to_reset_code(self):
        self.auth._first.setText("Test")
        self.auth._last.setText("User")
        self.auth._country.setText("Pakistan")
        self.auth._about.setText("tester")
        self.auth._email.setText("test@example.com")
        self.auth._password.setText("password123")
        self.auth._submit_signup()
        self.app.processEvents()
        self.auth._reset_email = "test@example.com"
        self.auth._show_step("reset_code")
        self.app.processEvents()

    def test_six_code_boxes(self):
        self._to_reset_code()
        self.assertIsInstance(self.auth._code_row, CodeRow)
        self.assertEqual(len(self.auth._code_boxes), 6)
        for box in self.auth._code_boxes:
            self.assertEqual(box.maxLength(), 1)
            self.assertEqual(box.size().width(), 52)
            self.assertEqual(box.size().height(), 56)

    def test_code_boxes_auto_advance_and_backspace(self):
        self._to_reset_code()
        from PyQt6.QtTest import QTest
        first = self.auth._code_boxes[0]
        first.setFocus()
        QTest.keyClick(first, Qt.Key.Key_4)
        self.app.processEvents()
        self.assertEqual(self.auth._code_row.text(), "4")
        # Focus moved to the second box; typing fills it.
        self.assertEqual(self.app.focusWidget(),
                         self.auth._code_boxes[1])
        QTest.keyClick(self.app.focusWidget(), Qt.Key.Key_8)
        self.assertEqual(self.auth._code_row.text(), "48")
        # Backspace on an empty box goes back and clears the previous.
        self.assertEqual(self.app.focusWidget(),
                         self.auth._code_boxes[2])
        QTest.keyClick(self.app.focusWidget(), Qt.Key.Key_Backspace)
        self.app.processEvents()
        self.assertEqual(self.app.focusWidget(),
                         self.auth._code_boxes[1])
        self.assertEqual(self.auth._code_row.text(), "4")

    def test_set_reset_code_fills_boxes(self):
        self._to_reset_code()
        self.auth.set_reset_code("481516")
        self.assertEqual(self.auth._code_row.text(), "481516")

    def test_no_code_attribute_on_screen(self):
        self._to_reset_code()
        self.assertFalse(hasattr(self.auth, "_reset_code"),
                         "code must never exist on screen as an attribute")


class TestNoClipOnShortWindow(_AuthCase):
    """REGRESSION for the 2026-12-06 clipped placeholders.

    Muhammad's screenshot showed every placeholder cut off at the
    bottom because his (short) window squeezed the fields from 48px
    to ~20px. A height-only assertion missed it — the old test only
    checked the placeholder STRINGS. So this class resizes the
    window to 560px tall (shorter than the card wants) and then
    PIXEL-CHECKS every field on every auth screen: the rendered
    glyph rows must exist and must clear the field's top and bottom
    edges by at least 4px. On the old code the height assertions
    fail first (fields squeeze below FIELD_HEIGHT); the pixel check
    is the backstop that catches any future text-clipping even if
    the height happens to look right.
    """

    def _assert_text_fully_inside(self, field, label):
        """Glyph rows of the field's text/placeholder, fully inside."""
        self.assertEqual(field.height(), FIELD_HEIGHT,
                         f"{label}: field squeezed to {field.height()}px")
        pix = field.grab()
        img = pix.toImage()
        w, h = img.width(), img.height()
        # Scan the middle of the field (skip the rounded corners) and,
        # for password fields, the Show toggle on the right.
        x_end = w - 80 if isinstance(field, PasswordEdit) else w - 18
        rows = []
        for y in range(0, h):
            bright = 0
            for x in range(18, max(19, x_end)):
                # DARK field (Stonic style): the field background is
                # #0E1620 (lightness ~24) and the 1px border ~30, so
                # glyphs are the BRIGHT pixels — placeholder #6B7280
                # (~114) and typed text #E5E7EB (~230). Count pixels
                # brighter than the background but not pure white.
                li = img.pixelColor(x, y).lightness()
                if 55 < li < 245:
                    bright += 1
            # A border line spans the whole width (>150 bright
            # pixels); glyph rows have far fewer. Skip border lines
            # so they can never masquerade as text touching an edge.
            if 3 <= bright <= 150:
                rows.append(y)
        self.assertTrue(rows, f"{label}: no text pixels rendered")
        self.assertGreaterEqual(
            rows[0], 4, f"{label}: text touches the top edge")
        self.assertLessEqual(
            rows[-1], h - 5, f"{label}: text clipped at the bottom edge")

    def _short_window(self):
        self.auth.resize(1000, 560)
        _settle(self.app)
        # The card must scroll, not squeeze: its content is taller
        # than a 560px window can show.
        self.assertGreater(self.auth._scroll.widget().sizeHint().height(),
                           500)

    def test_signup_fields_at_short_window(self):
        self._short_window()
        for name, field in (
                ("first", self.auth._first), ("last", self.auth._last),
                ("country", self.auth._country),
                ("about", self.auth._about),
                ("email", self.auth._email),
                ("password", self.auth._password)):
            self._assert_text_fully_inside(field, f"signup {name}")
        # The Show toggle is fully inside its field, not clipped.
        toggle = self.auth._password._toggle
        pw = self.auth._password
        self.assertEqual(toggle.x() + toggle.width(), pw.width() - 8)
        self.assertGreaterEqual(toggle.y(), 4)
        self.assertLessEqual(toggle.y() + toggle.height(),
                             pw.height() - 4)

    def test_login_fields_at_short_window(self):
        self._short_window()
        self.auth._show_step("login")
        _settle(self.app)
        self._assert_text_fully_inside(self.auth._login_email,
                                       "login email")
        self._assert_text_fully_inside(self.auth._login_password,
                                       "login password")

    def test_api_key_field_at_short_window(self):
        self._short_window()
        self.auth._show_step("api")
        _settle(self.app)
        self._assert_text_fully_inside(self.auth._key, "api key")

    def test_reset_and_smtp_fields_at_short_window(self):
        self._short_window()
        self.auth._show_step("reset")
        _settle(self.app)
        self._assert_text_fully_inside(self.auth._reset_email_field,
                                       "reset email")
        self.auth._reset_email = "test@example.com"
        self.auth._show_step("reset_code")
        _settle(self.app)
        for i, box in enumerate(self.auth._code_boxes):
            self.assertEqual(box.size().height(), 56,
                             f"code box {i} squeezed")
        self._assert_text_fully_inside(self.auth._new_password,
                                       "reset new password")
        self._assert_text_fully_inside(self.auth._confirm_password,
                                       "reset confirm password")
        self.auth._show_step("smtp_setup")
        _settle(self.app)
        for name, field in (
                ("smtp server", self.auth._smtp_server_f),
                ("smtp port", self.auth._smtp_port_f),
                ("smtp user", self.auth._smtp_user_f),
                ("smtp password", self.auth._smtp_pass_f)):
            self._assert_text_fully_inside(field, name)


class TestStatusBoxNoNestedFrame(_AuthCase):
    """The status box's `QFrame { border ... }` stylesheet cascaded
    onto its QLabel children and painted a second bordered white box
    around the icon and the text (seen 2026-12-06). Labels inside a
    bordered QFrame must be explicitly transparent + borderless —
    same for the API key note text."""

    def _signup_done(self):
        self.auth._first.setText("Test")
        self.auth._last.setText("User")
        self.auth._country.setText("Pakistan")
        self.auth._about.setText("tester")
        self.auth._email.setText("test@example.com")
        self.auth._password.setText("password123")
        self.auth._submit_signup()
        self.app.processEvents()
        self.assertEqual(self.auth._step, "login")

    def test_status_labels_are_borderless(self):
        self._signup_done()
        self.auth._login_email.setText("test@example.com")
        self.auth._login_password.setText("wrongpassword")
        self.auth._submit_login()
        self.app.processEvents()
        self.assertEqual(self.auth._status.text(), "Incorrect password")
        for widget in (self.auth._status, self.auth._status_icon):
            self.assertIn("background: transparent",
                          widget.styleSheet())
            self.assertIn("border: none", widget.styleSheet())

    def test_api_note_text_is_borderless(self):
        self._signup_done()
        self.auth._show_step("api")
        self.app.processEvents()
        notes = [w for w in self.auth._card.findChildren(QLabel)
                 if w.text().startswith("Your key is encrypted")]
        self.assertEqual(len(notes), 1)
        self.assertIn("background: transparent", notes[0].styleSheet())
        self.assertIn("border: none", notes[0].styleSheet())


if __name__ == "__main__":
    unittest.main()
