"""Verify the daily edition itself, rather than treating a successful build as publication."""
import argparse
from datetime import date
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.in_title = False
        self.title = ''
        self.dates, self.links = set(), set()
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'h1': self.in_title = True
        if tag == 'time': self.dates.add(attrs.get('datetime'))
        if tag == 'a': self.links.add(attrs.get('href'))

    def handle_endtag(self, tag):
        if tag == 'h1': self.in_title = False

    def handle_data(self, data):
        if self.in_title: self.title += data


def check_pages(edition, homepage, issue_page, rss):
    from digest import url_key
    urls = {url_key(row['url']) for row in edition['items']}
    if not urls: raise ValueError('daily edition has no articles')
    for label, text in [('homepage', homepage), ('issue page', issue_page)]:
        page = Page(text)
        if page.title.strip() != edition['name'] or edition['date'] not in page.dates:
            raise ValueError(f'{label} does not show the requested daily edition')
        if not urls <= {url_key(u) for u in page.links if u and u.startswith(('https://', 'http://'))}:
            raise ValueError(f'{label} is missing selected articles')
    records = {url_key(item.findtext('link', '')): item for item in ET.fromstring(rss).findall('./channel/item')}
    for row in edition['items']:
        item = records.get(url_key(row['url']))
        if item is None or item.findtext('title') != row['headline']:
            raise ValueError('RSS is missing a daily article or its edited headline')
        description = unescape(item.findtext('description', ''))
        if row['summary'] not in description or row['why_read'] not in description:
            raise ValueError('RSS does not include the daily summary and reading reason')
        if edition.get('self_check'):
            from proactive import extra_lines
            values = [v for _,v in extra_lines(row)] + [edition['self_check']['line'], row['summary'], row['why_read']]
            if any(v not in description for v in values):
                raise ValueError('RSS lacks Personal Agent fields or the self-check')
            for page in (homepage, issue_page):
                if any(v not in unescape(page) for v in values):
                    raise ValueError('HTML lacks Personal Agent fields or the self-check')


def check(root, day, live=False, site_url=None):
    from build import load_config
    from poll_sources import validate_coverage
    root = Path(root)
    topic = json.loads((root / 'site.json').read_text())['topic']
    path = root / 'editions' / topic / f'{day}.json'
    if not path.exists(): raise ValueError(f'no daily edition for {day}; a page rebuild is not a daily update')
    edition = json.loads(path.read_text())
    if edition.get('date') != str(day): raise ValueError('edition date mismatch')
    config = load_config(root, topic)
    if config.get('daily_brief', {}).get('require_source_review'):
        review = json.loads((root / 'research/reviews' / f'{day}-{topic}.json').read_text())
        validate_coverage(root, topic, day, review)
    from recall import enabled
    from proactive import audit, checked_fields, export_issue, validate_inputs
    project = enabled(config.get('daily_brief', {}), day)
    if project:
        for row in edition['items']:
            checked_fields(row)
        validate_inputs(edition['items'], review)
        if edition.get('self_check') != audit(edition['items'], edition.get('direct_gap')):
            raise ValueError('missing or stale Personal Agent self-check')
    names = ['index.html', f'issues/{day}.html', 'feed.xml']
    if live:
        if not site_url:
            from build import default_site_url
            site_url = default_site_url()
        if 'localhost' in site_url or '127.0.0.1' in site_url:
            raise ValueError('live verification needs the published site URL')
        def read(name):
            request = Request(urljoin(site_url.rstrip('/') + '/', name), headers={'User-Agent': 'ResearchFeedPublicationCheck/1.0', 'Cache-Control': 'no-cache'})
            with urlopen(request, timeout=25) as response:
                return response.read().decode('utf-8')
    else:
        def read(name): return (root / 'public' / name).read_text()
    check_pages(edition, *(read(name) for name in names))
    if project and json.loads(read('latest.json')) != export_issue(edition):
        raise ValueError('latest.json is not the selected edition')
    return {'date': str(day), 'items': len(edition['items']), 'verified': 'live' if live else 'local'}


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--root', type=Path, default=Path(__file__).resolve().parent)
    cli.add_argument('--date', type=date.fromisoformat, required=True)
    cli.add_argument('--live', action='store_true')
    cli.add_argument('--site-url')
    args = cli.parse_args()
    try:
        print(json.dumps(check(args.root, args.date, args.live, args.site_url), ensure_ascii=False))
    except (ValueError, OSError, KeyError, ET.ParseError) as error:
        cli.exit(1, f'Daily update incomplete: {error}\n')
