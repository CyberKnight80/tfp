"""Shared parts of the slide decks: styles, navigation, inline svg and code blocks."""

from __future__ import annotations

import html
import re
from pathlib import Path

NBSP = "\u00a0"


def svg(path: Path, box: tuple[int, int]) -> str:
    """Inline svg with explicit pixel size, so every browser lays it out the same way."""
    text = path.read_text()
    text = text[text.index("<svg") :]
    width, height = map(float, re.search(r'viewBox="[\d.]+ [\d.]+ ([\d.]+) ([\d.]+)"', text).groups())
    scale = min(box[0] / width, box[1] / height)
    size = f'<svg width="{width * scale:.0f}" height="{height * scale:.0f}"'
    return re.sub(r'<svg width="[^"]*" height="[^"]*"', size, text, count=1)


def code(source: str, mark: str = "") -> str:
    lines = []
    for line in html.escape(source.strip("\n")).split("\n"):
        lines.append(f'<span class="{mark}">{line}</span>' if mark and line.strip() else line)
    return f'<pre class="code">{chr(10).join(lines)}</pre>'


CSS = """
@import url('https://fonts.googleapis.com/css2?family=PT+Serif:ital,wght@0,400;0,700;1,400&family=PT+Sans:wght@400;700&family=JetBrains+Mono:wght@400;600&display=swap');
:root{--bg:#FCFCFA;--ink:#161616;--text:#2A2A28;--soft:#3D3D3A;--cap:#5E5E59;--page:#6B6B66;--num:#77776F;--line:#C8C8C4;--code:#F1F0EB;--calc:#2B6338;--act:#9C3D0E}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;background:#E9E8E2;overflow:hidden}
body{font-family:'PT Sans',Arial,sans-serif;color:var(--ink)}
#stage{position:absolute;left:0;top:0;width:1920px;height:1080px;transform-origin:0 0}
.slide{position:absolute;inset:0;width:1920px;height:1080px;background:var(--bg);padding:112px 128px 136px;display:none;flex-direction:column;gap:32px}
.slide.active{display:flex}
h1{font:400 76px/1.15 'PT Serif',Georgia,serif;color:var(--ink)}
h2{font:400 56px/1.15 'PT Serif',Georgia,serif;color:var(--ink)}
h3{font:700 34px/1.2 'PT Sans',Arial,sans-serif;color:var(--ink)}
.num{color:var(--num)}
.cover{justify-content:space-between;padding:112px 128px}
.cover .top{display:flex;flex-direction:column;gap:28px;padding-top:160px}
.sub{font-size:40px;line-height:1.4;color:var(--soft)}
.foot{display:flex;flex-direction:column;gap:10px;padding-top:28px;border-top:1px solid var(--line)}
.foot p{font-size:30px;line-height:1.4;color:var(--text)}
p,li,td,th{font-size:34px;line-height:1.35;color:var(--text)}
.mono,.code,code{font-family:'JetBrains Mono','Courier New',monospace}
.mono{font-size:.88em;color:var(--ink)}
.calc{color:var(--calc);font-weight:700}.act{color:var(--act);font-weight:700}.dat{color:var(--page);font-weight:700}
.arrow{color:var(--page)}
.pairs{display:flex;flex-direction:column;gap:20px}
.block{display:grid;grid-template-columns:1150px 1fr;column-gap:40px;align-items:center}
.block .cap{grid-column:1 / 3}
.aside-note{font-size:32px}
.graph{padding:72px 128px 88px;gap:12px}
.graph h2{font-size:48px}
.page{position:absolute;right:128px;bottom:56px;width:120px;font-size:24px;color:var(--page);text-align:right}
.cap{font-size:28px;color:var(--cap)}
.muted{color:var(--page)}
aside{display:none}
.code{font-size:28px;line-height:1.4;white-space:pre;color:var(--ink);background:var(--code);padding:20px;overflow:hidden}
.code .new{color:var(--calc)}
.split{display:flex;gap:64px;align-items:flex-start;flex:1}
.col{flex:1}.col.text{display:flex;flex-direction:column;gap:24px;flex:.8}
.col.fig{flex:1.2}
.fig svg{display:block}
.fig.wide{flex:1;display:flex;justify-content:center;align-items:center;min-height:0}
.legend{font-size:28px;line-height:1.4;color:var(--cap)}
.legend i{display:inline-block;width:22px;height:22px;margin:0 10px 0 28px;vertical-align:-3px;border:2px solid var(--ink)}
.legend i:first-child{margin-left:0}
.legend .a{background:#F3DCCB;border-color:var(--act)}.legend .c{background:#D8E6DA;border-color:var(--calc)}.legend .d{background:#E9E8E2;border-color:var(--page)}
.legend .l{height:0;width:40px;border:0;border-top:4px solid #B42318;vertical-align:5px}
table.plain{width:100%;border-collapse:collapse}
table.plain th{text-align:left;font-weight:700;color:var(--ink);border-bottom:2px solid var(--ink);padding:8px 12px}
table.plain td{border-bottom:1px solid var(--line);padding:6px 12px}
table.plain th.r,table.plain td.r{text-align:right}
td.mono{font-size:30px}
.cats{display:flex;gap:64px;margin-top:8px}
.cats>div{flex:1;border-top:2px solid var(--ink);padding-top:12px}
.cats p:last-child{font-size:31px}
.cats span{display:block;font-family:'PT Serif',Georgia,serif;font-size:64px;line-height:1.1}
.stats{display:flex;gap:48px;margin-top:16px}
.stats>div{flex:1;border-top:2px solid var(--ink);padding-top:10px}
.big{font:400 96px/1.05 'PT Serif',Georgia,serif;color:var(--ink)}
.change{display:flex;flex-direction:column;gap:6px;margin-bottom:12px}
.head{display:flex;align-items:baseline;gap:24px}
.tag{font-size:30px;color:var(--act);font-weight:700}
.motive{font-size:31px;color:var(--soft)}
.pair{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:32px}
.pair .code{min-height:100px;font-size:26px;white-space:pre-wrap}
.list{padding-left:36px;display:flex;flex-direction:column;gap:20px}
.list li{font-size:36px;line-height:1.4}
.note{font-size:30px;color:var(--soft);border-top:1px solid var(--line);padding-top:20px}
.removed{display:flex;flex-direction:column;gap:2px}
.removed p{font-size:32px}
.three{display:grid;grid-template-columns:repeat(3,1fr);gap:32px;align-items:stretch}
.box{border:2px solid var(--ink);padding:24px 28px;display:flex;flex-direction:column;gap:14px}
.box p{font-size:33px}
#notes{position:fixed;left:0;right:0;bottom:0;background:#161616;color:#FCFCFA;font:18px/1.45 'PT Sans',Arial,sans-serif;padding:14px 24px;display:none;max-height:32vh;overflow:auto}
#notes.on{display:block}
@media print{
 @page{size:1920px 1080px;margin:0}
 html,body{height:auto;overflow:visible;background:var(--bg)}
 #stage{position:static;transform:none!important;width:1920px;height:auto}
 .slide{position:relative;display:flex!important;break-after:page;page-break-after:always}
 #notes{display:none!important}
}
"""

SCRIPT = """
const stage=document.getElementById('stage'),slides=[...document.querySelectorAll('.slide')],notes=document.getElementById('notes');let i=0;
const fit=()=>{const s=Math.min(innerWidth/1920,innerHeight/1080);stage.style.transform=`scale(${s})`;stage.style.left=(innerWidth-1920*s)/2+'px';stage.style.top=(innerHeight-1080*s)/2+'px'};
slides.forEach((s,k)=>{const p=s.querySelector('.page');if(p)p.textContent=k+1});
const show=k=>{i=Math.max(0,Math.min(slides.length-1,k));slides.forEach((s,j)=>s.classList.toggle('active',j===i));notes.textContent=slides[i].querySelector('aside').textContent;history.replaceState(null,'','#'+(i+1))};
addEventListener('resize',fit);
addEventListener('keydown',e=>{if(['ArrowRight','PageDown',' '].includes(e.key))show(i+1);if(['ArrowLeft','PageUp'].includes(e.key))show(i-1);if(e.key==='n'||e.key==='т')notes.classList.toggle('on')});
addEventListener('click',e=>{if(e.clientY<innerHeight*.68||!notes.classList.contains('on'))show(e.clientX>innerWidth/2?i+1:i-1)});
fit();show((parseInt(location.hash.slice(1))||1)-1);
"""


def page(title: str, body: str, extra_css: str = "", extra_script: str = "") -> str:
    return (
        '<!doctype html>\n<html lang="ru"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{title}</title>"
        f'<style>{CSS}{extra_css}</style></head><body><div id="stage">{body}</div><div id="notes"></div>'
        f"<script>{SCRIPT}{extra_script}</script></body></html>\n"
    )


def talk(items: list[dict], questions: list[tuple[str, str]], minutes: int) -> str:
    words = sum(len(item["notes"].split()) for item in items)
    sections = [f"## Слайд {number}. {item['title']}\n\n{item['notes']}" for number, item in enumerate(items, 1)]
    answers = "\n".join(f"{n}. {q} {a}" for n, (q, a) in enumerate(questions, 1))
    return (
        f"# Текст выступления ({minutes} минут)\n\n"
        f"Основная часть: {len(items)} слайдов, около {words} слов, примерно {words / 130:.1f} мин в спокойном темпе.\n\n"
        + "\n\n".join(sections)
        + f"\n\n---\n\n## Вопросы\n\nВозможные вопросы и ответы.\n{answers}"
        + "\n"
    )
