"""Daily discovery for Personal Agent. Machine hits are leads, never evidence."""
from collections import Counter
from datetime import date, timedelta
from html import unescape
import json
from pathlib import Path
import re
import time
from urllib.parse import quote

from build import atomic_write, json_text, plain, web_url

FAMILIES = ('initiative', 'timing', 'discovery', 'policy', 'evaluation', 'intervention', 'production')
TYPES = ('论文', '工程博客', '产品复盘', '观点')


def enabled(policy, day):
    start = policy.get('personal_agent_from')
    return bool(start) and date.fromisoformat(start) <= day


def conference_url(source, day):
    if source.get('journal'):
        return source['poll_url']
    # Crossref container queries are fuzzy. Restrict the window, then verify the venue locally.
    start = day - timedelta(days=365)
    return source['poll_url'].replace('type:proceedings-article&',
        f'type:proceedings-article,from-pub-date:{start},until-pub-date:{day}&')


def conference_links(data, venue):
    works = json.loads(data)['message']['items']
    hits = {}
    for work in works:
        if not any(venue.casefold() in s.casefold() for s in work.get('container-title', [])):
            continue
        parts = work.get('published', {}).get('date-parts', [[]])[0]
        title = plain(next(iter(work.get('title', [])), ''), 400, markup=True)
        doi = work.get('DOI', '')
        if not title or not doi.startswith(('10.1145/', '10.1007/')):
            continue
        item = dict(title=title, url='https://doi.org/' + quote(doi, safe='/'))
        if len(parts) == 3:
            item['date'] = date(*parts).isoformat()
        hits[doi] = item
    return list(hits.values())


def arxiv_links(data):
    results = []
    for number, title in re.findall(
            r'href\s*=\s*["\']/abs/([\d.]+)["\'].*?class=["\']list-title[^>]*>.*?</span>(.*?)</div>',
            data.decode('utf-8', 'replace'), re.S):
        results.append({'title': plain(unescape(title), 400, markup=True),
                        'url': 'https://arxiv.org/abs/' + number})
    return results


def inspect_pool(targets, day, fetch):
    from concurrent.futures import ThreadPoolExecutor
    from poll_sources import inspect_source
    # Keep Crossref requests serial, independent of the rest of the daily crawl.
    def conferences():
        results = {}
        for s in targets:
            if not (s.get('venue') or s.get('journal')):
                continue
            if results:
                time.sleep(1.2)
            results[s['id']] = inspect_source({**s, 'poll_url': conference_url(s, day)}, fetch)
        return results

    def inspect_one(source):
        result = inspect_source(source, fetch)
        if source['mode'] == 'feed' and source['name'].startswith('arXiv · cs.') and result['status'] == 'error':
            category = source['name'].split()[-1]
            alt = inspect_source({**source, 'mode':'html', 'arxiv_listing':True,
                                  'poll_url':f'https://arxiv.org/list/{category}/recent?show=2000'}, fetch)
            original = result['detail']
            if alt['status'] == 'readable':
                alt['detail'] = f"订阅未取得内容（{original}），另查{alt['detail']}"
                alt['feed_attempt'] = result
                return alt
            result['listing_attempt'] = alt
        return result

    with ThreadPoolExecutor(max_workers=8) as pool:
        venues = pool.submit(conferences)
        jobs = {s['id']: pool.submit(inspect_one, s) for s in targets if not (s.get('venue') or s.get('journal'))}
        extra = venues.result()
        return [extra[s['id']] if (s.get('venue') or s.get('journal')) else jobs[s['id']].result() for s in targets]


def make_recall(poll, config):
    from poll_sources import fingerprint
    families = config['recall_families']
    if [f['id'] for f in families] != list(FAMILIES):
        raise ValueError('all seven recall families are required')
    patterns = [(f['id'], re.compile('|'.join(re.escape(term).replace(r'\ ', r'[\s-]+')
                 for term in f['terms']), re.I)) for f in families]
    leads = {}
    for source in poll['results']:
        for link in source['links']:
            families_hit = [k for k, rx in patterns if rx.search(link['title'])]
            if not families_hit:
                continue
            url = link['url']
            item = leads.setdefault(url, dict(url=url, title=link['title'], sources=[], families=[]))
            if link.get('date'):
                item['listed_date'] = link['date'][:10]
            if source['source_id'] not in item['sources']:
                item['sources'].append(source['source_id'])
            item['families'] = list(dict.fromkeys(item['families'] + families_hit))
    counts = Counter(fid for lead in leads.values() for fid in lead['families'])
    return dict(date=poll['date'], poll_sha256=fingerprint(poll), method='listing_keyword_screen',
                families=[dict(id=f['id'], name=f['name'], queries=f['queries'], hits=counts[f['id']])
                          for f in families], leads=list(leads.values()))


def save_recall(root, poll, config):
    path = Path(root)/'research'/'recall'/f"{poll['date']}-{poll['topic']}.json"
    atomic_write(path, json_text(make_recall(poll, config)).encode())
    return path


def verify_recall(root, poll, review, config):
    path = Path(root)/'research'/'recall'/f"{poll['date']}-{poll['topic']}.json"
    if not path.exists() or json.loads(path.read_text()) != make_recall(poll, config):
        raise ValueError('missing or stale seven-family recall, run poll_sources again')
    records = review.get('searches', [])
    if (len(records) != len(FAMILIES) or {r['family'] for r in records} != set(FAMILIES)
            or any(not str(r.get('query') or '').strip() or not str(r.get('result') or '').strip()
                   for r in records)):
        raise ValueError('record the actual query and outcome for each of seven search families')
    for c in review['candidates']:
        if (not c.get('title') or not web_url(c.get('url', '')) or c.get('source_type') not in TYPES
                or not c.get('date') or date.fromisoformat(c['date']) > date.fromisoformat(poll['date'])
                or c.get('reviewed_at') != poll['date']):
            raise ValueError('each candidate needs a source type, title, publication date and review date')
