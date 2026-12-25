"""Links in a joined file must stay inside the document they came from, on the server and in the browser."""

import shutil
from io import BytesIO
from unittest import TestCase, main, skipUnless

from pypdf import PdfReader

import awkward_pdfs as pdfs
import test_browser_pages
import test_document_safety
from test_document_safety import read
from test_orderly import link_targets, named_link_pdf, outline


class ServerJoinLinkTests(TestCase):
    setUp = test_document_safety.DocumentSafetyTests.setUp
    post = test_document_safety.DocumentSafetyTests.post

    def join(self, *sources):
        return read(self.post("/join/build", [(f"{index}.pdf", data) for index, data in enumerate(sources)]))

    def test_links_with_the_same_names_stay_in_their_document(self):
        reader = self.join(named_link_pdf(2), named_link_pdf(3), pdfs.text_pdf(2), pdfs.text_pdf(2))
        self.assertEqual(link_targets(reader, 0), [1, 1])
        self.assertEqual(link_targets(reader, 3), [5, 5])
        # These use the older way to store names.
        self.assertEqual(link_targets(reader, 7), [6])
        self.assertEqual(link_targets(reader, 9), [8])
        self.assertEqual(outline(reader)[:2], [("By name", 1, []), ("By name", 5, [])])

    def test_broken_link_does_not_lead_to_another_document(self):
        broken = pdfs._rewrite(named_link_pdf(3), lambda writer: writer.root_object["/Names"].pop("/Dests"))
        reader = self.join(named_link_pdf(2), broken)
        self.assertEqual(link_targets(reader, 0), [1, 1])
        self.assertEqual(link_targets(reader, 3), [])


@skipUnless(shutil.which("node"), "Node.js runs the browser code outside a browser")
class BrowserJoinLinkTests(ServerJoinLinkTests):
    run_tool = test_browser_pages.BrowserPageTests.run_tool

    def join(self, *sources):
        return PdfReader(BytesIO(self.run_tool("join", *sources)))


if __name__ == "__main__":
    main()
