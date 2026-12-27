"""Select and archive a dated reading brief from source-checked editorial notes.

RSS collection alone never creates a new issue or invents Chinese summaries.
"""
import argparse
from collections import Counter
from datetime import date, datetime, timezone
import json
import math
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from zoneinfo import ZoneInfo
from balance import DOMAINS, history_stats, adjustment, load_plan
from recall import enabled
import proactive

KINDS = {'research': '研究观察', 'engineering': '工程实践', 'assessment': '评测解读',
         'perspective': '观点分析', 'podcast': '访谈播客', 'paper': '论文'}
DEFAULTS = {'size': 10, 'paper_target': .3, 'paper_max': .4, 'recent_days': 14,
            'max_age_days': 30, 'repeat_days': 7, 'max_per_source': 3,
            'min_score': 3, 'timezone': 'Asia/Shanghai'}


def url_key(url):
    from build import canonical_url
    p = urlsplit(canonical_url(url))
    return urlunsplit((p.scheme, p.netloc, p.path.rstrip('/') or '/', p.query, ''))


def checked_item(raw):
    from build import normalized_item, plain
    item = normalized_item(raw)
    for name, limit in [('headline', 100), ('summary', 260), ('why_read', 180), ('event_id', 160)]:
        value = raw.get(name)
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError(f'brief item needs {name} (1–{limit} characters)')
        item[name] = plain(value, limit)
    if raw.get('kind') not in KINDS:
        raise ValueError('brief item needs a known kind')
    score = raw.get('score')
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not 1 <= score <= 5:
        raise ValueError('brief item needs a score from 1 to 5')
    item.update(kind=raw['kind'], score=score, reviewed_at=date.fromisoformat(raw['reviewed_at']).isoformat())
    if raw.get('domain'):
        if raw['domain'] not in DOMAINS: raise ValueError('unknown content domain')
        item['domain'] = raw['domain']
    if 'relevance' in raw:
        item.update(proactive.checked_fields(raw))
    return item


def policy_for(config):
    policy = {**DEFAULTS, **config.get('daily_brief', {})}
    if not 1 <= policy['size'] <= 20 or not 0 <= policy['paper_target'] <= policy['paper_max'] < .5:
        raise ValueError('brief size must be 1–20; paper target <= maximum < 50%')
    return policy


def select_items(candidates, day, policy, prior=()):
    used_urls, used_events = set(), set()
    for edition in prior:
        age = (day - date.fromisoformat(edition['date'])).days
        if 0 < age <= policy['repeat_days']:
            used_urls.update(url_key(row['url']) for row in edition['items'])
            used_events.update(row['event_id'] for row in edition['items'])
    eligible = []
    for raw in candidates:
        if not raw.get('headline'):
            continue  # Legacy curated notes remain in the archive, not in the brief.
        item = checked_item(raw)
        age = (day - date.fromisoformat(item['date'][:10])).days
        if (not 0 <= age <= policy['max_age_days'] or item['score'] < policy['min_score']
                or item['reviewed_at'] != day.isoformat() or url_key(item['url']) in used_urls
                or item['event_id'] in used_events):
            continue
        item['_rank'] = item['score'] - age * .035 - (.5 if age > policy['recent_days'] else 0)
        eligible.append(item)
    eligible.sort(key=lambda row: (-row['_rank'], row['url']))
    size = policy['size']
    history = history_stats(prior, day)
    if enabled(policy, day):
        return proactive.select(eligible, policy, prior, day, history)
    selected, sources, counts, events, urls = [], Counter(), Counter(), set(), set()
    def take(item):
        if (len(selected) >= size or sources[item['source_id']] >= policy['max_per_source']
                or item['event_id'] in events or url_key(item['url']) in urls):
            return False
        if item['kind'] == 'paper' and counts['paper'] >= math.floor(size * policy['paper_max']):
            return False
        selected.append(item); sources[item['source_id']] += 1; counts[item['kind']] += 1
        events.add(item['event_id']); urls.add(url_key(item['url'])); return True
    # No fixed daily slots: quality first, then rolling diversity and weekly focus.
    remaining = list(eligible)
    while remaining and len(selected) < size:
        item = min(remaining, key=lambda row: (-(row['_rank'] + adjustment(row, selected, history, policy)), row['url']))
        remaining.remove(item)
        take(item)
    # The ceiling applies to the actual issue length too, including sparse days.
    while selected and counts['paper'] / len(selected) > policy['paper_max']:
        worst = min((row for row in selected if row['kind'] == 'paper'), key=lambda row: row['_rank'])
        selected.remove(worst); counts['paper'] -= 1
    selected.sort(key=lambda row: (-row['_rank'], row['url']))
    # Never open with a wall of papers when a non-paper can introduce the subject.
    for i, item in enumerate(selected):
        if item['kind'] != 'paper':
            selected.insert(0, selected.pop(i)); break
    return [{k: v for k, v in row.items() if k != '_rank'} for row in selected]


def load_editions(root, topic):
    editions = []
    for path in sorted((Path(root) / 'editions' / topic).glob('????-??-??.json'), reverse=True):
        obj = json.loads(path.read_text(encoding='utf-8'))
        if obj.get('topic') != topic or obj.get('date') != path.stem:
            raise ValueError(f'invalid edition: {path.name}')
        date.fromisoformat(obj['date'])
        obj['items'] = [checked_item(item) for item in obj['items']]
        if 'self_check' in obj and obj['self_check'] != proactive.audit(obj['items'], obj.get('direct_gap')):
            raise ValueError(f'stale issue audit: {path.name}')
        editions.append(obj)
    return editions


def make_edition(root, day, lead, name=None, keywords=None):
    from build import read_json, load_config, atomic_write, json_text, build_lock
    root = Path(root).resolve()
    topic = read_json(root / 'site.json')['topic']
    config = load_config(root, topic)
    if not config.get('daily_brief'):
        raise ValueError('enable daily_brief in the topic configuration first')
    if not lead.strip() or len(lead) > 240:
        raise ValueError('write a short issue introduction (1–240 characters)')
    coverage = None
    review = None
    if config.get('daily_brief', {}).get('require_source_review'):
        from poll_sources import validate_coverage
        if not name or not 3 <= len(keywords or []) <= 5:
            raise ValueError('write a natural issue name and 3–5 keywords')
        review = read_json(root / 'research' / 'reviews' / f'{day.isoformat()}-{topic}.json')
        coverage = validate_coverage(root, topic, day, review)
    if name and (len(name) > 70 or not name.strip()):
        raise ValueError('issue name must be 1–70 characters')
    if keywords and (len(set(keywords)) != len(keywords) or any(not x.strip() or len(x) > 24 for x in keywords)):
        raise ValueError('keywords must be distinct short phrases')
    with build_lock(root):
        previous = load_editions(root, topic)
        plan = load_plan(root, topic, day, config['daily_brief'].get('require_week_plan', False))
        policy = {**policy_for(config), 'focus_domains': plan['focus_domains']}
        eligible = read_json(root / 'editorial' / f'{topic}.json')
        if review:
            allowed = {url_key(c['url']) for c in review['candidates'] if c['decision'] == 'shortlist'}
            eligible = [r for r in eligible if url_key(r['url']) in allowed]
        chosen = select_items(eligible, day, policy, previous)
        if not chosen and enabled(policy, day):
            raise ValueError('no feasible Personal Agent issue with two industry reports and ≤40% papers; previous issue retained')
        if not chosen:
            raise ValueError('no fresh, reviewed mixed selection; previous edition retained')
        if config['daily_brief'].get('require_week_plan') and any(not row.get('domain') for row in chosen):
            raise ValueError('classify the content domain of each selected article for weekly balance')
        edition = {'topic': topic, 'date': day.isoformat(), 'timezone': policy_for(config)['timezone'],
                   'lead': lead, 'items': chosen}
        if enabled(policy, day):
            proactive.validate_inputs(chosen, review)
            gap = review.get('direct_gap')
            edition['self_check'] = proactive.audit(chosen, gap)
            if edition['self_check']['direct'] < proactive.MIN_DIRECT:
                edition['direct_gap'] = gap
            numeral = '零一二三四五六七八九十'[len(chosen)]
            if not name or not name.startswith((f'RSI {numeral}条｜', f'RSI {len(chosen)}条｜')):
                raise ValueError(f'issue name must reflect {len(chosen)} selected items')
        if name: edition['name'] = name
        if keywords: edition['keywords'] = keywords
        if coverage: edition['coverage'] = coverage
        edition['weekly_focus'] = plan
        edition['reading_history'] = history_stats(previous, day)
        path = root / 'editions' / topic / f'{day.isoformat()}.json'
        atomic_write(path, json_text(edition).encode())
    return path, edition


def feed_items(editions):
    seen, items = set(), []
    for edition in editions:
        for row in edition['items']:
            key = url_key(row['url'])
            if key in seen:
                continue
            seen.add(key)
            extra = ''
            if 'self_check' in edition:
                extra = ''.join(f'\n{k}　{v}' for k,v in proactive.extra_lines(row))
                extra += '\n' + edition['self_check']['line']
            action = '项目动作' if extra else '为什么读'
            items.append({**row, 'title': row['headline'],
                          'date': datetime.fromisoformat(edition['date']).replace(
                              tzinfo=ZoneInfo(edition.get('timezone', DEFAULTS['timezone']))
                          ).astimezone(timezone.utc).isoformat(),
                          'summary': f"{row['summary']}\n{action}：{row['why_read']}\n原文发布：{row['date'][:10]} · {row['source']}" +
                          (f"\n本期：{edition['name']}\n关键词：{'、'.join(edition.get('keywords', []))}" if edition.get('name') else '') + extra})
    return items


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=Path(__file__).resolve().parent)
    p.add_argument('--date', required=True, type=date.fromisoformat)
    p.add_argument('--lead', required=True, help='source-grounded Chinese introduction for this issue')
    p.add_argument('--name', help='a natural issue name including the number of selections')
    p.add_argument('--keywords', nargs='+', help='3–5 concrete topic keywords')
    args = p.parse_args()
    try:
        path, edition = make_edition(args.root, args.date, args.lead, args.name, args.keywords)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        p.exit(1, f'Brief not published: {exc}\n')
    print(json.dumps({'edition': str(path), 'items': len(edition['items']),
                      'mix': dict(Counter(row['kind'] for row in edition['items']))}, ensure_ascii=False))


    if edition.get('self_check'):
        print(edition['self_check']['line'])


if __name__ == '__main__':
    main()
