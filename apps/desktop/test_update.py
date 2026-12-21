import io
import tempfile
import unittest
import zipfile
from pathlib import Path

import update


def zip_of(**files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in files.items():
            z.writestr(update.PREFIX + name.replace("__", "/"), text)
    return buf.getvalue()


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = Path(self.tmp.name) / "app"
        self.app.mkdir()
        (self.app / "a.py").write_text("x = 1\n", newline="\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_only_it_different_and_saves_it_prior(self):
        new_items = update.changes(zip_of(**{"a.py": "x = 2\n", "web__b.js": "1", "README.md": "no"}), self.app)
        self.assertEqual(sorted(new_items), ["a.py", "web/b.js"])
        update.apply(new_items, self.app)
        self.assertEqual((self.app / "a.py").read_text(), "x = 2\n")
        self.assertEqual((self.app.with_name("app.prior") / "a.py").read_text(), "x = 1\n")

    def test_agent(self):
        agent = Path(self.tmp.name) / "windows_agent.py"
        agent.write_text("x = 1\n", newline="\n")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("white-windows_agent/windows_agent.py", "x = 2\n")
        original, update.download = update.download, lambda *a: buf.getvalue()
        try:
            self.assertTrue(update.update_agent("", "", agent))
            self.assertFalse(update.update_agent("", "", agent))
        finally:
            update.download = original
        self.assertEqual(agent.read_text(), "x = 2\n")

    def test_broken_code_changes_nothing(self):
        with self.assertRaises(SyntaxError):
            update.apply({"a.py": b"def ("}, self.app)
        self.assertEqual((self.app / "a.py").read_text(), "x = 1\n")

    def test_odd_paths_are_ignored(self):
        self.assertEqual(update.changes(zip_of(**{"..__outside.py": "1", "web__..__..__c.js": "1"}), self.app), {})


if __name__ == "__main__":
    unittest.main()
