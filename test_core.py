import tempfile
import unittest
from pathlib import Path
from robail_core import Store, normalize, threat, is_ru, DEFAULTS

class NavigationTests(unittest.TestCase):
    def test_address(self):
        self.assertEqual(normalize("example.org"), "https://example.org")
        self.assertEqual(normalize("https://example.org/a?utm_source=x&x=1"), "https://example.org/a?x=1")
        self.assertIn("hello+world", normalize("hello world"))
        self.assertEqual(normalize(""), "robail://start")

    def test_security(self):
        settings = DEFAULTS["settings"].copy()
        settings["block_ru"] = True
        self.assertTrue(is_ru("example.xn--p1ai"))
        self.assertIsNotNone(threat("https://example.ru", settings))
        settings["whitelist"] = ["example.ru"]
        self.assertIsNone(threat("https://sub.example.ru", settings))
        settings["https_only"] = True
        self.assertIsNotNone(threat("http://example.org", settings))
        self.assertIsNotNone(threat("file:///etc/passwd", settings))

    def test_store(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            store = Store(path)
            store.bookmark("Example", "https://example.org")
            store.bookmark("Example", "https://example.org")
            store.visit("Example", "https://example.org")
            loaded = Store(path)
            self.assertEqual(len(loaded.data["bookmarks"]), 1)
            self.assertEqual(len(loaded.data["history"]), 1)

if __name__ == "__main__":
    unittest.main()
