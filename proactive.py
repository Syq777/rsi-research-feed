"""Editorial contract and constrained selection for the Personal Agent brief."""
from collections import Counter
from datetime import date
from functools import lru_cache
from math import floor
import re

from build import plain
from recall import TYPES

TASKS = {1: '发现用户问题', 2: '评价推送策略', 3: '挖掘未发现的买点', 4: '查漏推与误推'}
LEVELS = ('直接相关', '可迁移', '背景')
EVIDENCE = ('线上 A/B', '离线实验', '模拟', '案例复盘', '观点')
MIN_DIRECT, MIN_INDUSTRY, MAX_TRANSFER, MAX_MAINTENANCE = 4, 2, 4, 2


def text_field(raw, key, limit=180):
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f'missing or invalid Personal Agent field: {key}')
    return plain(value, limit)


def checked_fields(raw):
    result = {}
    for key, allowed in [('relevance', LEVELS), ('source_type', TYPES), ('evidence_type', EVIDENCE)]:
        if raw.get(key) not in allowed:
            raise ValueError(f'unknown or missing {key}')
        result[key] = raw[key]
    tasks = raw.get('tasks')
    if (not isinstance(tasks, list) or not tasks or any(type(t) is not int or t not in TASKS for t in tasks)
            or len(set(tasks)) != len(tasks)):
        raise ValueError('tasks must be an ordered, nonempty list of distinct IDs 1–4')
    result['tasks'] = tasks
    for key in ('industry_firsthand', 'maintenance'):
        if type(raw.get(key)) is not bool:
            raise ValueError(f'{key} must be an explicit boolean')
        result[key] = raw[key]
    for key in ('risk', 'topic_id'):
        result[key] = text_field(raw, key)
    if raw.get('new_evidence'):
        result['new_evidence'] = text_field(raw, 'new_evidence')
    if not re.search(r'[0-9０-９]|无量化证据', raw['summary']):
        raise ValueError('summary needs a measured result or 无量化证据')
    if (raw['kind'] == 'paper') != (raw['source_type'] == '论文'):
        raise ValueError('paper kind and source type disagree')
    if (raw['kind'] == 'perspective' or raw['source_type'] == '观点') and raw['evidence_type'] != '观点':
        raise ValueError('opinion must be labelled 观点')
    if raw['industry_firsthand'] and (raw['source_type'] not in ('工程博客', '产品复盘')
                                      or raw['evidence_type'] == '观点'):
        raise ValueError('industrial first-hand evidence requires an engineering or product report')
    if raw['relevance'] == '直接相关':
        if raw.get('domain') != 'proactive':
            raise ValueError('direct items belong to the proactive domain')
        result['direct_basis'] = text_field(raw, 'direct_basis')
    elif raw.get('domain') == 'proactive':
        raise ValueError('only direct material belongs to the proactive domain')
    if raw['maintenance']:
        if raw['relevance'] != '背景':
            raise ValueError('maintenance must be labelled 背景 and cannot count towards direct coverage')
        result['push_step'] = text_field(raw, 'push_step')
    return result


def task_names(item):
    return '、'.join(TASKS[n] for n in item['tasks'])


def counts(items):
    return dict(direct=sum(i['relevance'] == '直接相关' for i in items),
                transferable=sum(i['relevance'] == '可迁移' for i in items),
                maintenance=sum(i['maintenance'] for i in items),
                background=sum(i['relevance'] == '背景' for i in items),
                industry=sum(i['industry_firsthand'] for i in items),
                papers=sum(i['kind'] == 'paper' for i in items))


def audit(items, gap=None):
    c = counts(items)
    if not 1 <= len(items) <= 10 or c['papers'] > floor(.4 * len(items)):
        raise ValueError('issue size or paper limit exceeded')
    if c['industry'] < MIN_INDUSTRY:
        raise ValueError('need at least two first-hand industry reports')
    if len(items) - c['direct'] - c['maintenance'] > MAX_TRANSFER or c['maintenance'] > MAX_MAINTENANCE:
        raise ValueError('too many transferable/background or maintenance items')
    numeral = '零一二三四五六七八九十'[len(items)]
    line = (f"今日{numeral}条中直接相关 {c['direct']} 条、可迁移 {c['transferable']} 条、"
            f"系统自我维护 {c['maintenance']} 条，工业一手 {c['industry']} 条，论文 {c['papers']} 条。")
    other = c['background'] - c['maintenance']
    if other:
        line += f'另有背景 {other} 条。'
    if c['direct'] < MIN_DIRECT:
        if c['maintenance'] or not isinstance(gap, str) or not gap.strip():
            raise ValueError('direct coverage below four: remove maintenance and document direct_gap')
        line += '今日直接相关不足，原因是候选池缺口在' + plain(gap, 200).rstrip('。') + '。'
    return {**c, 'line': line}


def select(eligible, policy, prior, day, history):
    """Find a feasible set before accepting a high-ranked item that could crowd out a quota."""
    from balance import adjustment
    from digest import url_key
    recent = [e for e in prior if 0 < (day - date.fromisoformat(e['date'])).days <= policy['repeat_days']]
    last = max(recent, key=lambda e: e['date'], default={'items': []})
    topics = {i.get('topic_id') for i in last['items']}
    pool = []
    for i in eligible:
        checked_fields(i)
        if i['topic_id'] in topics and not i.get('new_evidence'):
            continue
        i['_rank'] += adjustment(i, [], history, policy)
        pool.append(i)
    # Only shortlisted, source-checked articles reach this step. Prefer measurements over opinion.
    pool.sort(key=lambda i: (i['evidence_type'] == '观点',
                             -i['_rank'] + .13 * EVIDENCE.index(i['evidence_type']), i['url']))
    limit = min(10, policy['size'], len(pool))
    ceiling = min(.4, policy['paper_max'])
    cap = policy['max_per_source']
    sources = Counter(i['source_id'] for i in pool)
    keys = [(i['event_id'], url_key(i['url'])) for i in pool]
    duplicates = {k for k, n in Counter((t, val) for pair in keys for t, val in enumerate(pair)).items() if n > 1}
    conflicts = [frozenset(enumerate(pair)) & duplicates for pair in keys]
    suffix = [Counter() for _ in range(len(pool)+1)]
    for pos in reversed(range(len(pool))):
        i = pool[pos]
        suffix[pos] = suffix[pos+1] + Counter(d=i['relevance'] == '直接相关',
            b=i['industry_firsthand'], nonpaper=i['kind'] != 'paper')

    def search(size, minimum):
        @lru_cache(None)
        def fill(start, left, direct, industry, transfers, maintenance, papers, used, blocked):
            if not left:
                return () if direct == industry == 0 else None
            if (max(direct, industry) > left or len(pool)-start < left or suffix[start]['d'] < direct
                    or suffix[start]['b'] < industry or suffix[start]['nonpaper'] + papers < left
                    or suffix[start]['d'] + transfers + maintenance < left):
                return None
            for p in range(start, len(pool)-left+1):
                i = pool[p]
                sid = i['source_id']
                d, m, paper = i['relevance'] == '直接相关', i['maintenance'], i['kind'] == 'paper'
                t = not d and not m
                if (t > transfers or m > maintenance or paper > papers
                        or conflicts[p] & blocked or used.count(sid) >= cap):
                    continue
                next_used = tuple(sorted(used+(sid,))) if sources[sid] > cap else used
                rest = fill(p+1, left-1, max(0, direct-d), max(0, industry-i['industry_firsthand']),
                            transfers-t, maintenance-m, papers-paper, next_used, blocked | conflicts[p])
                if rest is not None:
                    return (p,) + rest
            return None
        return fill(0, size, minimum, MIN_INDUSTRY, MAX_TRANSFER,
                    MAX_MAINTENANCE if minimum == MIN_DIRECT else 0, floor(size*ceiling), (), frozenset())

    for minimum in range(MIN_DIRECT, -1, -1):
        for size in range(limit, max(minimum, MIN_INDUSTRY)-1, -1):
            positions = search(size, minimum)
            if positions:
                chosen = [pool[p] for p in positions]
                chosen.sort(key=lambda i: (i['relevance'] != '直接相关', i['evidence_type'] == '观点'))
                first = next((i for i, row in enumerate(chosen)
                              if row['kind'] != 'paper' and row['relevance'] == '直接相关'
                              and row['evidence_type'] != '观点'), 0)
                chosen.insert(0, chosen.pop(first))
                return [{k:v for k,v in row.items() if k != '_rank'} for row in chosen]
    return []


def validate_inputs(items, review):
    from digest import url_key
    shortlist = {url_key(x['url']): x for x in review['candidates'] if x['decision'] == 'shortlist'}
    for item in items:
        source = shortlist.get(url_key(item['url']))
        if item['industry_firsthand'] and (not source or source['evidence_level'] != 'full_text'):
            raise ValueError('first-hand industry reports need full text')
        if not source or source['date'] != item['date'][:10] or source['source_type'] != item['source_type']:
            raise ValueError('shortlist, publication date or source type disagrees with selected item')


def extra_lines(item):
    fields = [('相关性', item['relevance']), ('项目环节', task_names(item)),
              ('证据类型', item['evidence_type']), ('风险或反例', item['risk'])]
    if item['industry_firsthand']:
        fields.append(('工业一手', item['source_type']))
    if item['maintenance']:
        fields.append(('系统自我维护', item['push_step']))
    if item.get('new_evidence'):
        fields.append(('新增证据', item['new_evidence']))
    return fields


def export_issue(edition):
    items = []
    for row in edition['items']:
        item = dict(row)
        if 'relevance' in row:
            item.update(task_names=[TASKS[t] for t in row['tasks']], finding=row['summary'], action=row['why_read'])
        items.append(item)
    return {**edition, 'items': items}
