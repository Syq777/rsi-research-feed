"""Render dated editorial annotations separately from the daily RSS editions."""
from collections import Counter
from html import escape
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
REPO = 'https://github.com/Syq777/rsi-research-feed/blob/main/'


def latest_report(root, topic):
    paths = sorted((Path(root) / 'research' / 'syntheses').glob(f'????-??-??-{topic}.json'))
    if not paths:
        return None
    data = json.loads(paths[-1].read_text(encoding='utf-8'))
    theme_ids = {t['id'] for t in data['themes']}
    ids = [item['event_id'] for item in data['items']]
    if len(ids) != len(set(ids)):
        raise ValueError('duplicate annotated event')
    for item in data['items']:
        if item['primary_theme'] not in theme_ids or not set(item['secondary_themes']) <= theme_ids:
            raise ValueError('unknown annotation theme')
        if item['primary_theme'] in item['secondary_themes']:
            raise ValueError('primary theme repeated in secondary themes')
        if item['source_category'] not in data['source_categories']:
            raise ValueError('unknown source category')
        for field in ('comment', 'open_question', 'limitation', 'evidence_role'):
            if not item.get(field):
                raise ValueError(f'missing {field}')
        if urlsplit(item['url']).scheme not in ('https', 'http'):
            raise ValueError('invalid source URL')
    for theme in data['themes']:
        if not set(theme['anchors']) <= set(ids):
            raise ValueError('unknown theme anchor')
    return data


def markdown(data):
    themes = {t['id']: t for t in data['themes']}
    items = {i['event_id']: i for i in data['items']}
    counts = Counter(i['primary_theme'] for i in data['items'])
    lines = [f"# {data['title']}", '', f"整理日期：{data['date']}。", '', data['scope'], '', data['method'], '',
             '评论均为 AI 辅助编辑判断，供用户取舍；概要沿用原精选，原文观点与编辑评论分别标注。', '',
             '[分类与日周使用方法](../docs/reading-workflow.md) · [结构化数据](syntheses/' + data['date'] + '-rsi.json) · [在线阅读](https://syq777.github.io/rsi-research-feed/themes.html)', '',
             '| 持续主题 | 核心问题 | 主归类条数 |', '| --- | --- | --- |']
    for theme in data['themes']:
        lines.append(f"| {theme['name']} | {theme['question']} | {counts[theme['id']]} |")
    lines += ['', '主归类共 ' + str(len(items)) + ' 条；关联主题不重复计数。主题分布是本批次选稿结构，不能解释为行业活动比例。', '']
    for theme in data['themes']:
        lines += [f"## {theme['name']}：{theme['question']}", '', f"**跨文章评论｜{theme['title']}**", '', theme['judgement'], '',
                  '**依据材料：** ' + '；'.join(f"[{items[k]['headline']}]({items[k]['url']})" for k in theme['anchors']) + '。', '',
                  '**结论边界：** ' + theme['boundary'], '', '**下一步：** ' + theme['next_step'], '']
        for item in data['items']:
            if item['primary_theme'] != theme['id']:
                continue
            b = item['basis']
            lines += [f"### {item['headline']}", '', f"[原文：{item['title']}]({item['url']})", '',
                      f"原文日期：{item['date'][:10]}；精选收录：{item['collected_on']}；批注：{item['annotation_date']}。", '',
                      f"观点主体：{item['source_actor']}；主体分类：{data['source_categories'][item['source_category']]}；发布渠道：{item['publication_channel']}。", '',
                      f"原领域：{item['domain']}；形式：{item['kind']}；材料作用：{item['evidence_role']}。", '',
                      '**原精选概要：** ' + item['summary'], '', '**编辑评论（AI 辅助）：** ' + item['comment'], '',
                      '**证据限制：** ' + item['limitation'], '', '**待验证：** ' + item['open_question'], '',
                      '**关联主题：** ' + '、'.join(themes[k]['name'] for k in item['secondary_themes']) + '。', '',
                      f"**阅读依据：** [{b['reviewed_at']} 的核查记录]({Path(b['path']).relative_to('research')})；存档层级 `{b['evidence_level']}`。本次整理未将旧核对日期改为今日。", '']
    return '\n'.join(lines)


def render_notes(data, out):
    from render_site import BRIEF_STYLE, READING_FONT, TYPE_STYLE
    e = lambda v: escape(str(v), quote=True)
    themes = {t['id']: t for t in data['themes']}
    items = {i['event_id']: i for i in data['items']}
    counts = Counter(i['primary_theme'] for i in data['items'])
    nav = ''.join(f'<li><a href="#{e(t["id"])}">{e(t["name"])} · {counts[t["id"]]} 条</a></li>' for t in data['themes'])
    sections = []
    for theme in data['themes']:
        anchors = '；'.join(f'<a href="{e(items[k]["url"])}">{e(items[k]["headline"])}</a>' for k in theme['anchors'])
        notes = []
        for item in data['items']:
            if item['primary_theme'] != theme['id']:
                continue
            b = item['basis']
            extra = '、'.join(themes[k]['name'] for k in item['secondary_themes'])
            fields = [('原精选概要', item['summary']), ('编辑评论（AI 辅助）', item['comment']), ('证据限制', item['limitation']), ('待验证', item['open_question']), ('关联主题', extra)]
            body = ''.join(f'<p><strong>{e(k)}：</strong>{e(v)}</p>' for k,v in fields)
            notes.append(f'''<details class="note" id="{e(item['event_id'])}"><summary><h3>{e(item['headline'])}</h3><span>收录 {e(item['collected_on'])} · {e(item['evidence_role'])}</span></summary>
<div class="note-body"><p><a href="{e(item['url'])}">{e(item['title'])} ↗</a></p>
<p class="meta">原文 {e(item['date'][:10])} · 批注 {e(item['annotation_date'])}<br>观点主体：{e(item['source_actor'])} · {e(data['source_categories'][item['source_category']])}<br>发布渠道：{e(item['publication_channel'])} · 原领域 {e(item['domain'])} · 形式 {e(item['kind'])}</p>
{body}<p class="meta">阅读依据：<a href="{e(REPO+b['path'])}">{e(b['reviewed_at'])} 的核查记录</a>；存档层级 {e(b['evidence_level'])}。旧核查日期保留。</p></div></details>''')
        sections.append(f'''<section class="theme" id="{e(theme['id'])}"><p class="eyebrow">{e(theme['name'])} · {counts[theme['id']]} 条</p><h2>{e(theme['title'])}</h2><p><strong>持续问题：</strong>{e(theme['question'])}</p><p>{e(theme['judgement'])}</p><p class="meta">依据：{anchors}</p><p><strong>结论边界：</strong>{e(theme['boundary'])}</p><p><strong>下一步：</strong>{e(theme['next_step'])}</p><p class="meta">展开条目，查看概要、评论、限制与待验证问题。</p>{''.join(notes)}<p><a href="#themes">返回主题目录 ↑</a></p></section>''')
    style = '''.notes-wrap{max-width:880px;margin:0 auto;padding:28px 24px 64px}.notes-wrap p{margin:14px 0;line-height:1.9;overflow-wrap:anywhere}.notes-wrap a{text-decoration:underline;text-underline-offset:3px}.notes-wrap h1{font-size:clamp(24px,4vw,30px);line-height:1.35;margin:24px 0}.notes-wrap h2{font-size:24px;font-weight:400;line-height:1.5}.notes-wrap h3{display:inline;font-size:19px;font-weight:400;line-height:1.65}.notes-wrap .meta{font-size:13px;color:var(--muted);display:block}.theme{padding-top:35px;margin-top:35px;border-top:2px solid var(--ink);scroll-margin-top:20px}.note{border-top:1px solid var(--line);padding:14px 0}.note summary{display:block;cursor:pointer;list-style:revert}.note summary:before{content:"＋ ";color:var(--accent)}.note[open] summary:before{content:"− "}.note summary span{display:block;color:var(--muted);font-size:12px;margin-top:4px}.note-body{padding:4px 0 10px 20px}.theme-list{padding-left:22px}.theme-list li{padding:6px 0}.notes-nav{display:flex;flex-wrap:wrap;gap:18px}.notes-wrap :focus-visible{outline:3px solid #287b66;outline-offset:4px}'''
    html = f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(data['title'])}</title>{READING_FONT}<style>{BRIEF_STYLE}{TYPE_STYLE}\n{style}</style></head><body><a class="skip" href="#content">跳到内容</a><main class="notes-wrap" id="content"><nav class="notes-nav" aria-label="资料导航"><a href="index.html">每日精选</a><a href="{REPO}docs/reading-workflow.md">分类与阅读方法</a><a href="{REPO}research/{data['date']}-thematic-review.md">完整文档</a></nav><p class="eyebrow">跨期阅读评论 · {e(data['date'])}</p><h1>{e(data['title'])}</h1><p>{e(data['scope'])}</p><p>{e(data['method'])}</p><p>每条概要沿用原精选；评论、限制与待验证问题另外标注。主归类共 {len(items)} 条，关联主题不重复计数。主题分布不代表行业活动比例。</p><nav id="themes" aria-label="五个持续主题"><ul class="theme-list">{nav}</ul></nav>{''.join(sections)}</main></body></html>'''
    Path(out).mkdir(parents=True, exist_ok=True)
    (Path(out) / 'themes.html').write_text(html, encoding='utf-8')


if __name__ == '__main__':
    topic = json.loads((ROOT / 'site.json').read_text())['topic']
    data = latest_report(ROOT, topic)
    if data is None:
        raise SystemExit('No dated reading notes')
    (ROOT / 'research' / f"{data['date']}-thematic-review.md").write_text(markdown(data), encoding='utf-8')
    render_notes(data, ROOT / 'public')
    print(f"Rendered {len(data['items'])} notes across {len(data['themes'])} themes")
