"""News messages from hamios.space (modules/news.py): which ones show, and bad input is harmless."""

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules import news  # noqa: E402


def _parse(*items, version="6.9.1", today="2026-12-22"):
    return news.parse(json.dumps({"news": list(items)}), version, today)


def _item(**kw):
    return dict({"id": "x", "title": {"en": "Title", "nl": "Titel"}, "text": "Text"}, **kw)


class NewsTests(unittest.TestCase):

    def test_language_falls_back_to_english(self):
        n = _parse(_item())[0]
        self.assertEqual(n.in_lang("nl"), ("Titel", "Text"))
        self.assertEqual(n.in_lang("fr"), ("Title", "Text"))

    def test_dates_include_the_last_day(self):
        it = _item(**{"from": "2026-12-22", "until": "2027-01-31"})
        for day, shown in (("2026-12-21", 0), ("2026-12-22", 1), ("2027-01-31", 1), ("2027-02-01", 0)):
            self.assertEqual(len(_parse(it, today=day)), shown, day)

    def test_versions(self):
        it = _item(min="6.9.1", max="6.9.9")
        for v, shown in (("6.9.0", 0), ("6.9.1", 1), ("6.9.9", 1), ("6.10.0", 0)):
            self.assertEqual(len(_parse(it, version=v)), shown, v)
        self.assertEqual(_parse(_item(min="abc")), [])

    def test_only_links_to_the_own_site(self):
        self.assertEqual(_parse(_item(link="https://hamios.space/#download"))[0].link, "https://hamios.space/#download")
        for bad in ("http://hamios.space/", "https://hamios.space.evil.org/", "https://x@evil.org/", "file:///etc", "https://[", 5):
            self.assertEqual(_parse(_item(link=bad))[0].link, "", bad)

    def test_bad_input_is_skipped(self):
        for text in ("", "<html>404</html>", "[]", "{}", '{"news": 5}', '{"news": null}', "null"):
            self.assertEqual(news.parse(text), [], text)
        good = _item(id="good")
        self.assertEqual([n.id for n in _parse(5, {}, _item(id=""), _item(title={"nl": "x"}), _item(text=None),
                                              _item(min=6, id="n"), good)], ["good"])
        self.assertEqual(len(_parse(_item(text="a" * 5000))[0].text["en"]), news.MAX_TEXT)

    def test_archive(self):
        with mock.patch.object(news, "APP_DIR", tempfile.mkdtemp()):
            self.assertEqual(news.archive(), [])
            a, b = _parse(_item(id="a"), _item(id="b", link="https://hamios.space/"))
            for n in (a, b, a):
                news.remember(n)
            self.assertEqual([(n.id, n.link) for n in news.archive()], [("b", b.link), ("a", "")])
            self.assertEqual(news.archive()[1].in_lang("nl"), ("Titel", "Text"))
            self.assertTrue(news.archive()[0].shown)
            news.forget("b")
            self.assertEqual([n.id for n in news.archive()], ["a"])
            with open(news.archive_path(), "w", encoding="utf-8") as f:
                f.write("{half")
            self.assertEqual(news.archive(), [])

    def test_fetch(self):
        f = os.path.join(tempfile.mkdtemp(), "news.json")
        with mock.patch.dict(os.environ, {"HAMIOS_NEWS_URL": f}):
            self.assertIsNone(news.fetch())
            with open(f, "w", encoding="utf-8") as fh:
                json.dump({"news": [_item()]}, fh)
            self.assertEqual(len(news.fetch()), 1)
        with mock.patch.dict(os.environ, {"HAMIOS_NEWS_URL": "http://127.0.0.1:9/news.json"}):
            self.assertIsNone(news.fetch(timeout=1))


if __name__ == "__main__":
    unittest.main()
