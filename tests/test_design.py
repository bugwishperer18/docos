import re
import unittest
from pathlib import Path

from app import HOME_GROUPS, TOOL_REGISTRY, app

ROOT = Path(__file__).resolve().parent.parent
PAGES = ["/", "/privacy", "/terms", "/contact", "/refunds", "/pro", *[tool["slug"] for tool in TOOL_REGISTRY]]


class DesignTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.css = (ROOT / "static" / "app.css").read_text(encoding="utf-8")

    def page(self, path):
        return self.client.get(path).get_data(as_text=True)

    def test_every_tool_has_an_icon_a_scene_and_words(self):
        icons = (ROOT / "templates" / "_icons.html").read_text(encoding="utf-8")
        for tool in TOOL_REGISTRY:
            with self.subTest(tool=tool["name"]):
                self.assertIn(f'"{tool["scene"]}":', icons)
                self.assertIn(f'[data-scene="{tool["scene"]}"]', self.css)
                self.assertTrue(tool["caption"])
                self.assertTrue(tool["keywords"])

    def test_front_page_lists_every_tool_once(self):
        listed = [slug for _, slugs in HOME_GROUPS for slug in slugs]
        self.assertEqual(sorted(listed), sorted(tool["slug"] for tool in TOOL_REGISTRY if tool["slug"] != "/batch"))

    def test_front_page_names_the_tools_that_run_in_the_browser(self):
        note = re.search(r'<p class="home-note">(.*?)</p>', self.page("/"), re.S).group(1)
        for tool in TOOL_REGISTRY:
            if tool.get("runs_in_browser"):
                self.assertIn(tool["name"], note.split(" work inside your browser")[0])

    def test_each_tool_page_has_its_heading_and_scene(self):
        for tool in TOOL_REGISTRY:
            with self.subTest(tool=tool["name"]):
                html = self.page(tool["slug"])
                self.assertEqual(re.findall(r"<h1[^>]*>(.*?)</h1>", html), [tool["smoke_text"]])
                self.assertIn(f'data-scene="{tool["scene"]}"', html)

    def test_pictures_are_hidden_from_screen_readers(self):
        for path in PAGES:
            with self.subTest(path=path):
                html = self.page(path)
                self.assertFalse(re.findall(r'<div class="sheet[^"]*"(?! aria-hidden="true")[^>]*>', html))
                self.assertFalse(re.findall(r'<svg class="icon"(?![^>]*aria-hidden="true")[^>]*>', html))

    def test_pages_obey_the_security_policy(self):
        for path in PAGES:
            with self.subTest(path=path):
                html = self.page(path)
                self.assertNotRegex(html, r"<style|\sstyle=|\son\w+=")
                scripts = re.findall(r"<script(?![^>]*\bsrc=)([^>]*)>", html)
                self.assertTrue(all("application/ld+json" in attributes for attributes in scripts))

    def test_missing_page_is_helpful_but_api_errors_stay_plain(self):
        page = self.client.get("/no-such-page")
        self.assertEqual(page.status_code, 404)
        self.assertIn("This page is missing", page.get_data(as_text=True))
        for path in ("/api/no-such-call", "/static/no-such-file.js"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 404)
            self.assertNotIn("This page is missing", response.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
