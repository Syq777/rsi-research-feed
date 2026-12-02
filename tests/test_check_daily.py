from datetime import date
from pathlib import Path
import tempfile
import unittest

from check_daily import check, check_pages


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.edition = {'date': '2026-12-02', 'name': '今天的精选', 'items': [
            {'url': 'https://example.org/new', 'headline': '新进展', 'summary': '具体发现', 'why_read': '能学到什么'}]}
        self.page = '<h1>今天的精选</h1><time datetime="2026-12-02"></time><a href="https://example.org/new">文章</a>'
        self.rss = '<rss><channel><item><link>https://example.org/new</link><title>新进展</title><description>具体发现；能学到什么</description></item></channel></rss>'

    def test_rebuild_without_daily_edition_cannot_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'site.json').write_text('{"topic":"rsi"}')
            with self.assertRaisesRegex(ValueError, 'no daily edition'):
                check(root, date(2026, 12, 2))

    def test_new_issue_with_stale_homepage_or_rss_cannot_pass(self):
        with self.assertRaisesRegex(ValueError, 'homepage'):
            check_pages(self.edition, self.page.replace('2026-12-02', '2026-11-30'), self.page, self.rss)
        with self.assertRaisesRegex(ValueError, 'RSS'):
            check_pages(self.edition, self.page, self.page, '<rss><channel/></rss>')
        with self.assertRaisesRegex(ValueError, 'reading reason'):
            check_pages(self.edition, self.page, self.page, self.rss.replace('能学到什么', ''))

    def test_complete_daily_publication_passes(self):
        check_pages(self.edition, self.page, self.page, self.rss)
