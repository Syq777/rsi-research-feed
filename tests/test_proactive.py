from datetime import date
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

import build
import check_daily
import digest
import poll_sources
import proactive
import recall
from test_digest import candidate

DAY = date(2026, 12, 28)
ROOT = Path(__file__).resolve().parents[1]
POLICY = {**digest.DEFAULTS, 'personal_agent_from': DAY.isoformat()}


def item(n, level='直接相关', industry=False, paper=False, **changes):
    row = candidate(n, date='2026-12-24', reviewed_at=DAY.isoformat(), source_id=f'org-{n}',
                    kind='paper' if paper else 'engineering',
                    relevance=level, tasks=[4, 2], risk='没有观测未发送组。', summary='点击率提升 3%。',
                    topic_id=f'question-{n}', maintenance=False, industry_firsthand=industry,
                    source_type='论文' if paper else '工程博客', evidence_type='离线实验',
                    domain='proactive' if level == '直接相关' else 'methods')
    if level == '直接相关':
        row['direct_basis'] = '实测消息漏发与打扰率。'
    if level == '背景':
        row.update(maintenance=True, push_step='清掉会反复唤醒消息队列的过期规则。')
    return {**row, **changes}


def choose(rows, prior=()):
    return digest.select_items(rows, DAY, POLICY, prior)


class ProjectTests(unittest.TestCase):
    def test_constraints_win_over_more_popular_material(self):
        rows = [item(i, '背景', score=5) for i in range(6)]
        rows += [item(i, '可迁移', score=5) for i in range(6, 16)]
        rows += [item(i, score=3, paper=True) for i in range(16, 25)]
        rows += [item(i, '可迁移', industry=True, score=3) for i in range(25, 27)]
        chosen = choose(rows)
        c = proactive.audit(chosen)
        self.assertEqual((len(chosen), c['direct'], c['industry'], c['maintenance'], c['papers']),
                         (10, 4, 2, 2, 4))
        self.assertIn('今日十条中直接相关 4 条', c['line'])

    def test_low_direct_coverage_needs_explanation_and_no_maintenance(self):
        chosen = choose([item(1, industry=True), item(2, industry=True), item(3, '背景'),
                         item(4, '可迁移'), item(5, paper=True), item(6, '可迁移', paper=True)])
        self.assertEqual((len(chosen), proactive.counts(chosen)['direct']), (5, 3))
        self.assertFalse(any(i['maintenance'] for i in chosen))
        with self.assertRaisesRegex(ValueError, 'direct_gap'):
            proactive.audit(chosen)
        self.assertIn('今日直接相关不足，原因是候选池缺口在漏推标注', proactive.audit(chosen, '漏推标注')['line'])
        self.assertEqual(choose([item(n, industry=n == 0) for n in range(10)]), [])

    def test_source_limits_and_article_event_duplicates(self):
        rows = [item(n, industry=True, source_id='site-a') for n in range(5)]
        rows += [item(6, event_id='duplicate'), item(7, event_id='duplicate'), item(8, url=item(7)['url'])]
        chosen = choose(rows)
        self.assertEqual(len(chosen), 5)
        self.assertEqual(len(set(i['event_id'] for i in chosen)), 5)
        prev = [{'date':'2026-12-27', 'items':chosen}]
        self.assertFalse({i['url'] for i in choose(rows, prev)} & {i['url'] for i in chosen})

    def test_repeat_topic_requires_new_evidence(self):
        prior = [{'date':'2026-12-27','items':[item(10, topic_id='continuing')]}]
        rows = [item(1, industry=True), item(2, industry=True), item(3, topic_id='continuing')]
        self.assertEqual(len(choose(rows, prior)), 2)
        rows[-1]['new_evidence'] = '新增四周对照，补报取消率。'
        self.assertEqual(len(choose(rows, prior)), 3)

    def test_missing_or_conflicting_project_labels(self):
        for change in [dict(tasks=[]), dict(tasks=[1, 1]), dict(tasks=[5]), dict(risk=' '),
                       dict(summary='表现改善'), dict(maintenance=True), dict(direct_basis=''),
                       dict(kind='paper'), dict(kind='perspective'), dict(industry_firsthand=True, evidence_type='观点')]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                digest.checked_item(item(0, **change))
        with self.assertRaisesRegex(ValueError, 'push_step'):
            digest.checked_item(item(2, '背景', push_step=''))
        digest.checked_item(item(2, summary='无量化证据，作者建议记录主动关闭。', evidence_type='观点'))

    def test_old_fingerprints_and_active_sources(self):
        old = poll_sources.load_registry(ROOT, 'rsi', date(2026,12,27))
        self.assertEqual(poll_sources.fingerprint(old), build.read_json(ROOT/'research/polls/2026-12-27-rsi.json')['registry_sha256'])
        new = poll_sources.load_registry(ROOT, 'rsi', DAY)
        self.assertEqual([len(d['top20']) for d in new['domains']], [20]*7)
        self.assertEqual(len([s for s in new['sources'] if s['mode'] in ('html','feed')]), 217)

    def test_parsers_do_not_promote_navigation_or_unrelated_venues(self):
        source = {'id':'pa','name':'RecSys','mode':'html','venue':'Recommender Systems','poll_url':'https://api.crossref.org/works'}
        good = {'title':['Intent discovery'], 'DOI':'10.1145/1', 'published':{'date-parts':[[2026,12,15]]},
                'container-title':['Proceedings of the ACM Conference on Recommender Systems']}
        body = {'message':{'items':[good,{**good,'DOI':'10.1145/2','container-title':['Other']} ]}}
        row = poll_sources.inspect_source(source,lambda u:(200,u,'application/json',json.dumps(body).encode()))
        self.assertEqual(row['links'],[{'url':'https://doi.org/10.1145/1','title':'Intent discovery','date':'2026-12-15'}])
        html = b'<a href ="/abs/2612.12345">id</a><div class="list-title mathjax"><span>Title:</span>Over-proactivity &amp; costs</div>'
        self.assertEqual(recall.arxiv_links(html)[0]['title'],'Over-proactivity & costs')
        source.update(name='arXiv · cs.AI',mode='feed',url='https://example.org/feed')
        del source['venue']
        def stub(url):
            return (200,url,'text/html',html) if '/recent' in url else (200,url,'application/xml',b'<rss><channel/></rss>')
        result = recall.inspect_pool([source], DAY, stub)[0]
        self.assertEqual((result['feed_attempt']['status'],result['status']),('error','readable'))

    def test_full_pipeline_with_real_pilot_material_in_temporary_workspace(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            def put(name, obj):
                build.atomic_write(root/name, build.json_text(obj).encode())
            cfg = build.load_config(ROOT,'rsi')
            cfg['sources'] = []
            cfg.pop('catalog')
            cfg.pop('research_guide')
            put('site.json', {'topic':'rsi'})
            put('topics/rsi.json',cfg)
            put('weeks/2026-W53-rsi.json',dict(week='2026-W53',focus_domains=['proactive'],reason='验证'))
            put('sources/rsi.json',dict(domains=[],ranking_note='测试',sources=[
                dict(id='pa',name='Test',url='https://example.org/',poll_url='https://example.org/',mode='html',note='Test')]))
            _, poll = poll_sources.run_poll(root,'rsi',DAY,fetch=lambda url:(200,url,'text/html',b'<a href="/d">notification timing</a>'))
            pilot = build.read_json(ROOT/'research/pilots/2026-12-27-personal-agent.json')
            items = [{**i, 'reviewed_at':DAY.isoformat()} for i in pilot['items']]
            put('editorial/rsi.json',items)
            review = dict(poll_sha256=poll_sources.fingerprint(poll),
                source_reviews=[dict(source_id='pa',decision='candidates',note='fixture')],
                shortfall_reason='small fixture', searches=[dict(family=k,query='test',result='fixture') for k in recall.FAMILIES],
                candidates=[dict(i,date=i['date'][:10],decision='shortlist',reason='fixture',evidence_level='full_text') for i in items])
            with self.assertRaisesRegex(ValueError, 'search families'):
                poll_sources.validate_coverage(root,'rsi',DAY,{**review,'searches':review['searches'][:-1]})
            with self.assertRaisesRegex(ValueError, 'publication date'):
                poll_sources.validate_coverage(root,'rsi',DAY,{**review,'candidates':[{**review['candidates'][0],'date':None}]})
            put('research/reviews/2026-12-28-rsi.json',review)
            _, edition = digest.make_edition(root,DAY,'测试导读','RSI 六条｜测试',['时机','遗漏','回放'])
            build.build(root,'rsi',True,'https://example.org/',root/'public')
            self.assertEqual(check_daily.check(root,DAY)['items'],6)
            exported = build.read_json(root/'public/latest.json')
            self.assertEqual(exported['self_check']['direct'],5)
            self.assertEqual(exported['items'][0]['action'],edition['items'][0]['why_read'])
            self.assertIn('直接相关',ET.parse(root/'public/feed.xml').findall('./channel/item/category')[1].text)
            put('public/latest.json',{})
            with self.assertRaisesRegex(ValueError,'latest.json'):
                check_daily.check(root,DAY)
