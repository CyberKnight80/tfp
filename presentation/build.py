"""Build presentation/index.html and presentation/talk.md: python3 presentation/build.py"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

from notes import NOTES, QUESTIONS

ROOT = Path(__file__).resolve().parent.parent
GRAPHS = ROOT / "docs" / "graphs"
NBSP = " "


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


def metrics(state: str) -> dict:
    return json.loads((GRAPHS / state / "metrics.json").read_text())


def slide(sid: str, number: str, title: str, body: str, klass: str = "") -> dict:
    notes = NOTES[sid]
    klass = f"{klass} graph" if sid in ("before", "after") else klass
    prefix = f'<span class="num">{number}</span>{NBSP}{NBSP}' if number else ""
    markup = (
        f'<section class="slide {klass}" id="{sid}"><h2>{prefix}{title}</h2>{body}'
        f'<p class="page"></p><aside>{html.escape(notes)}</aside></section>'
    )
    return {"id": sid, "title": f"{number} {title}".strip(), "html": markup, "notes": notes}


def change(number: int, title: str, pattern: str, motive: str, before: str, after: str) -> str:
    return f"""<div class="change"><div class="head"><h3>{number}.{NBSP}{title}</h3><span class="tag">{pattern}</span></div>
<p class="motive">{motive}</p>
<div class="pair"><div><p class="cap">до</p>{code(before)}</div><div><p class="cap">после</p>{code(after, "new")}</div></div></div>"""


before, after = metrics("before"), metrics("after")


def slides() -> list[dict]:
    return [
        {
            "id": "cover",
            "title": "Применение стратифицированного дизайна",
            "notes": NOTES["cover"],
            "html": f"""<section class="slide cover" id="cover"><div class="top"><h1>Применение стратифицированного дизайна</h1><p class="sub">Слои и граф вызовов dotmage-lite</p></div>
<div class="foot"><p>Исходный код: yepIwt/tfp_seminar, ветка stratified-design</p></div><aside>{html.escape(NOTES["cover"])}</aside></section>""",
        },
        slide(
            "about",
            "1.1",
            "Приложение и структуры данных",
            f"""<div class="pairs"><div class="block"><p class="cap">до</p><div class="fig">{svg(GRAPHS / "data-before.svg", (1150, 330))}</div>
<p class="aside-note">Сущности те же. <span class="mono">Api</span> держит восемь сервисов и репозитории сам.</p></div>
<div class="block"><p class="cap">после</p><div class="fig">{svg(GRAPHS / "data-after.svg", (1150, 330))}</div>
<p class="aside-note"><span class="mono">Api</span> держит один <span class="calc">Services</span>, его строит <span class="mono">build_services</span>.</p></div></div>""",
        ),
        slide(
            "before",
            "1.2",
            "Граф вызовов до",
            f"""<div class="fig wide">{svg(GRAPHS / "before" / "bands.svg", (1664, 770))}</div>
<p class="legend">Перепрыгивают слой или больше (оранжевые и красные линии): 187 из 510 стрелок. Все {before["nodes"]} функций; крупно: <span class="mono">docs/graphs/before/bands.svg</span></p>""",
        ),
        slide(
            "layers",
            "1.3",
            "Слои и категории кода",
            """<div class="split"><div class="col"><table class="plain"><tr><th style="width:90px">№</th><th style="width:480px">Слой</th><th>Назначение</th></tr>
<tr><td>8</td><td>Консоль</td><td>разбор команд, вывод</td></tr>
<tr><td>7</td><td>Клиент SDK</td><td>шифрование, push и pull</td></tr>
<tr><td>6</td><td>API</td><td>край системы: часы, токены</td></tr>
<tr><td>5</td><td>Сервисы</td><td>прочитать, посчитать, сохранить</td></tr>
<tr><td>4</td><td>Общие действия и защита</td><td>токен, роль, поиск по имени</td></tr>
<tr><td>3</td><td>Репозитории</td><td>единственное место записи</td></tr>
<tr><td>2</td><td>Вычисления, конструкторы</td><td>чистая логика</td></tr>
<tr><td>1</td><td>Данные</td><td>сущности, хранилище</td></tr></table></div></div>
<div class="cats"><div><p class="cap">действия</p><p><span class="act">172</span> читают и меняют состояние, время, случайность, вывод</p></div>
<div><p class="cap">вычисления</p><p><span class="calc">66</span> результат зависит только от аргументов</p></div>
<div><p class="cap">данные</p><p><span class="dat">31</span> структуры и конструкторы</p></div></div>""",
        ),
        slide(
            "disputed",
            "1.4",
            "Спорные методы и проблемы",
            f"""<table class="plain"><tr><th style="width:620px">Метод</th><th style="width:200px">Решение</th><th>Почему</th></tr>
<tr><td class="mono">Repository.find, filter</td><td>действие</td><td>читают изменяемую таблицу, хотя отбор чистый</td></tr>
<tr><td class="mono">auth.require_device_token</td><td>действие</td><td>называется проверкой, но пишет last_seen</td></tr>
<tr><td class="mono">models._new_uuid</td><td>действие</td><td>случайность спрятана в данных</td></tr>
<tr><td class="mono">settings.utc_now</td><td>действие</td><td>часы лежат рядом с чистыми данными</td></tr>
<tr><td class="mono">Api._request</td><td>действие</td><td>часы, проверка и запись last_seen</td></tr></table>
<div class="stats"><div><p class="big">{before["layers"]}</p><p class="cap">слоёв</p></div><div><p class="big">{before["max_arrow"]}</p><p class="cap">максимальная стрелка</p></div>
<div><p class="big">{before["long_arrows"]}</p><p class="cap">стрелок длиннее 1 из {before["arrows"]}</p></div><div><p class="big">{before["functions_with_long_arrows"]}</p><p class="cap">функций с такими стрелками</p></div></div>""",
        ),
        slide(
            "changes1",
            "2.1",
            "Изменения 1 и 2",
            change(
                1,
                "Разбить calculations на пакет domain",
                "Шаблон 3: Минимальный интерфейс",
                "508 строк мешали поиск, права, ревизии, команду и представление. Репозиторий ради двух функций зависел от всего.",
                "from dotmage_lite.calculations import filter_where, find_where",
                "from dotmage_lite.domain.query import filter_where, find_where",
            )
            + change(
                2,
                "AccessService вместо auth.py и Api._request",
                "Шаблон 4: Удобные слои",
                "Проверка запроса жила в трёх местах, Api знал о репозиториях и правилах.",
                'actor, now = self._request(token, role="editor", scope=(app, env))',
                'actor, now = self.services.access.authorize(\n    token, role="editor", scope=(app, env))',
            ),
        ),
        slide(
            "changes2",
            "2.2",
            "Изменения 3 и 4",
            change(
                3,
                "Собирать сервисы вне Api",
                "Шаблон 2: Барьер из абстракций",
                "Api строил 8 репозиториев и 9 сервисов. Теперь он видит один объект Services.",
                "accounts = AccountRepository(db)\nself.account_service = AccountService(\n    accounts, self.users, audit, tokens)\n# ещё семь сервисов",
                "self.services = build_services(\n    db, clock=clock, settings=settings, tokens=tokens)",
            )
            + change(
                4,
                "Клиент зовёт crypto только через Session",
                "Шаблон 2: Барьер из абстракций",
                "DotMage вызывал crypto и sha256 в шести местах, консоль лезла в crypto и client.api.",
                "redeem_hash=sha256_hash(redeem_secret),\nsealed_ak=crypto.seal_account_key(\n    self._session.account_key, redeem_secret)",
                "redeem_hash, sealed_ak = (\n    self._session.invitation(redeem_secret))",
            ),
        ),
        slide(
            "changes3",
            "2.3",
            "Изменения 5 и 6",
            change(
                5,
                "Корень композиции для консоли",
                "Шаблон 4: Удобные слои",
                "Консоль сама создавала InMemoryDB и Api. Выбор хранилища теперь в одной функции.",
                "self.api = Api(InMemoryDB())",
                "self.api = create_api()",
            )
            + change(
                6,
                "Часы, настройки и токены приходят из корня",
                "Шаблон 1: Несложная реализация",
                "Значения по умолчанию заставляли Api импортировать settings и tokens снизу.",
                "clock: Callable[[], datetime] = utc_now,\nsettings: Settings = Settings(),\ntokens: TokenGenerator = TokenGenerator(),",
                "clock: Callable[[], datetime],\nsettings: Settings,\ntokens: TokenGenerator,",
            ),
        ),
        slide(
            "after",
            "3.1",
            "Граф вызовов после",
            f"""<div class="fig wide">{svg(GRAPHS / "after" / "bands.svg", (1664, 770))}</div>
<p class="legend">Перепрыгивают слой или больше (оранжевые и красные линии): 16 из 516 стрелок. Все {after["nodes"]} функций; крупно: <span class="mono">docs/graphs/after/bands.svg</span></p>""",
        ),
        slide(
            "compare",
            "3.2",
            "Сравнение графов",
            f"""<table class="plain"><tr><th style="width:760px">Показатель</th><th class="r" style="width:220px">До</th><th class="r" style="width:220px">После</th><th></th></tr>
<tr><td>Слоёв</td><td class="r">{before["layers"]}</td><td class="r">{after["layers"]}</td><td></td></tr>
<tr><td>Максимальная длина стрелки</td><td class="r">{before["max_arrow"]}</td><td class="r">{after["max_arrow"]}</td><td class="muted">без bootstrap: 2</td></tr>
<tr><td>Стрелок длиннее 1</td><td class="r">{before["long_arrows"]}</td><td class="r">{after["long_arrows"]}</td><td></td></tr>
<tr><td>Функций с длинными стрелками</td><td class="r">{before["functions_with_long_arrows"]}</td><td class="r">{after["functions_with_long_arrows"]}</td><td></td></tr>
<tr><td>Функций, зовущих нижние слои через слой</td><td class="r">{before["functions_calling_bottom_directly"]}</td><td class="r">{after["functions_calling_bottom_directly"]}</td><td></td></tr></table>
<p class="note">Слои заданы вручную. Без ручных слоёв метрика не изменилась, см. слайд 11.</p>
<div class="removed"><p class="cap">устранены длинные стрелки</p>
<p>сервисы <span class="arrow">→</span> вычисления, репозитории, конструкторы: 141 стрелка стала короче</p>
<p>клиент <span class="arrow">→</span> <span class="mono">crypto</span>: 7 стрелок длиной 5</p>
<p>консоль <span class="arrow">→</span> <span class="mono">crypto</span>, <span class="mono">db</span>: до 7</p>
<p>API <span class="arrow">→</span> репозитории, настройки, токены</p></div>""",
        ),
        slide(
            "left",
            "3.3",
            "Что осталось и чего метрика не показывает",
            """<ul class="list"><li><span class="mono">bootstrap.create_api</span> видит <span class="mono">db</span>, <span class="mono">settings</span>, <span class="mono">tokens</span>: 4 стрелки длиной 4–5. Корень композиции видит всё по определению.</li>
<li><span class="mono">Session</span> <span class="arrow">→</span> <span class="mono">crypto</span>: 8 стрелок длиной 2, закрытые барьером.</li>
<li><span class="mono">Console.do_init</span> <span class="arrow">→</span> <span class="mono">Api.init_account</span>: создание владельца минует клиента.</li>
<li><span class="mono">models._new_uuid</span> всё ещё прячет случайность в данных. Я не трогал.</li></ul>
<p class="note">Слои выше заданы мной. Если взять слои из самого графа, улучшения нет: по высоте функций 256 → 258 длинных стрелок, по правилу «функция без вызовов под тем, кто её вызывает» 200 → 200, а функций с такими стрелками 81 → 83. Они наказывают любой вызов мелкой функции вроде <span class="mono">required</span>. Мои слои отвечают на другой вопрос: кто кого вправе вызывать.</p>""",
        ),
        slide(
            "summary",
            "3.4",
            "Выводы",
            """<div class="three"><div class="box"><h3>Сопровождение</h3><p>Нет слоя, который все обходят. Смена шифрования затрагивает <span class="mono">Session</span>, а не четыре метода клиента. Хранилище, часы и случайность выбираются в одной функции.</p></div>
<div class="box"><h3>Тестирование</h3><p><span class="mono">AccessService</span> и <span class="mono">Session</span> проверяются без Api и консоли. Систему с поддельными часами собирает строка <span class="mono">create_api(clock=...)</span>. Тестов 87 вместо 63, все проходят.</p></div>
<div class="box"><h3>Переиспользование</h3><p><span class="mono">domain.query</span> и <span class="mono">domain.envdiff</span> не тянут чужие правила. Клиентская логика отделена от серверной.</p></div></div>
<p class="note">Ветка <span class="mono">stratified-design</span>: каждое изменение отдельным коммитом. Граф строит <span class="mono">python3 -m tools.callgraph</span>.</p>""",
        ),
    ]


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
.r{text-align:right}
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


def build() -> tuple[str, str]:
    items = slides()
    body = "\n".join(item["html"] for item in items)
    page = (
        '<!doctype html>\n<html lang="ru"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>Применение стратифицированного дизайна</title>"
        f'<style>{CSS}</style></head><body><div id="stage">{body}</div><div id="notes"></div>'
        f"<script>{SCRIPT}</script></body></html>\n"
    )
    words = sum(len(item["notes"].split()) for item in items)
    sections = [f"## Слайд {number}. {item['title']}\n\n{item['notes']}" for number, item in enumerate(items, 1)]
    questions = "\n".join(f"{n}. {q} {a}" for n, (q, a) in enumerate(QUESTIONS, 1))
    talk = (
        "# Текст выступления (5 минут)\n\n"
        f"Основная часть: {len(items)} слайдов, около {words} слов, примерно {words / 130:.1f} мин в спокойном темпе.\n\n"
        + "\n\n".join(sections)
        + f"\n\n---\n\n## Вопросы\n\nВозможные вопросы и ответы.\n{questions}"
    )
    return page, talk + "\n"


if __name__ == "__main__":
    page, talk = build()
    (ROOT / "presentation" / "index.html").write_text(page)
    (ROOT / "presentation" / "talk.md").write_text(talk)
