"""The widgets that stand in for newer libadwaita ones. Needs GTK 4 and a display, so it skips itself without them."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from touchpadplus import compat  # noqa: E402

compat.sanitize_snap_env()  # a snap terminal (VS Code) leaks settings that make GTK abort

try:
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, Gtk

    Gtk.init_check()  # returns True even without a display, so ask for the display itself
    HAVE_GUI = Gdk.Display.get_default() is not None
except (ImportError, ValueError):
    HAVE_GUI = False


@unittest.skipUnless(HAVE_GUI, "needs GTK 4, libadwaita and a display")
class LegacyWidgets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from touchpadplus import gui
        cls.gui = gui

    def test_legacy_switch_row_behaves_like_adw_switch_row(self):
        row = self.gui.LegacySwitchRow(title="Run in the background")
        seen = []
        row.connect("notify::active", lambda r, _p: seen.append(r.get_active()))
        self.assertFalse(row.get_active())
        row.set_active(True)
        self.assertTrue(row.get_active())
        self.assertTrue(row.switch.get_active())   # the visible switch follows the row
        row.switch.set_active(False)               # and the row follows the switch (a click)
        self.assertFalse(row.get_active())
        self.assertEqual(seen, [True, False])

    def test_blocking_the_handler_silences_programmatic_changes(self):
        row = self.gui.LegacySwitchRow(title="x")
        calls = []
        handler = row.connect("notify::active", lambda *_: calls.append(1))
        row.handler_block(handler)
        row.set_active(True)
        row.handler_unblock(handler)
        self.assertEqual(calls, [])

    def test_switch_row_is_the_native_one_when_the_library_has_it(self):
        expected = Adw.SwitchRow if hasattr(Adw, "SwitchRow") else self.gui.LegacySwitchRow
        self.assertIs(self.gui.SwitchRow, expected)

    def test_toolbar_view_returns_a_widget_holding_the_content_and_header(self):
        content, header = Gtk.Label(label="content"), Adw.HeaderBar()
        view = self.gui.toolbar_view(content, header)
        self.assertIsInstance(view, Gtk.Widget)
        self.assertIsNotNone(content.get_parent())
        self.assertIsNotNone(header.get_parent())

    def test_load_css_uses_whichever_loader_the_gtk_version_has(self):
        class Old:  # GTK before 4.12
            data = None

            def load_from_data(self, data):
                self.data = data

        class New:  # GTK 4.12 and later
            text = None

            def load_from_string(self, text):
                self.text = text

            def load_from_data(self, data):
                raise AssertionError("deprecated loader used")

        old, new = Old(), New()
        self.gui.load_css(old, "window { color: red; }")
        self.gui.load_css(new, "window { color: red; }")
        self.assertEqual(old.data, b"window { color: red; }")
        self.assertEqual(new.text, "window { color: red; }")


if __name__ == "__main__":
    unittest.main()
