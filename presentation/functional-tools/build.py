"""Build index.html and talk.md of this deck: python3 presentation/functional-tools/build.py"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))

from deck import svg, talk  # noqa: E402
from notes import NOTES, QUESTIONS  # noqa: E402

ROOT = HERE.parent.parent
GRAPHS = ROOT / "docs" / "graphs" / "functional"
TITLE = "Применение функциональных инструментов"

CSS = """
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;600&family=IBM+Plex+Mono:wght@400&display=swap');
:root{--bg:#FFFFFF;--ink:#1A1A1A;--muted:#5F5F5F;--rule:#BDBDBD;--code:#F4F4F4}
@media screen{html.dark{--bg:#1B1B1B;--ink:#E6E6E6;--muted:#A3A3A3;--rule:#4A4A4A;--code:#252525}
 html.dark .fig svg{filter:invert(.9) hue-rotate(180deg)}}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;background:var(--bg);overflow:hidden}
body{font-family:'IBM Plex Sans',Arial,sans-serif;color:var(--ink)}
#stage{position:absolute;left:0;top:0;width:1920px;height:1080px;transform-origin:0 0}
.slide{position:absolute;inset:0;width:1920px;height:1080px;background:var(--bg);display:none;padding:80px 120px}
.slide.active{display:block}
aside{display:none}
.page{position:absolute;right:120px;bottom:50px;font-size:24px;color:var(--muted)}
#notes{position:fixed;left:0;right:0;bottom:0;background:#1A1A1A;color:#F2F2F2;font:18px/1.45 'IBM Plex Sans',Arial,sans-serif;padding:14px 24px;display:none;max-height:32vh;overflow:auto}
#notes.on{display:block}
h1{font-weight:600;font-size:60px;line-height:1.2}
h2{font-weight:600;font-size:46px;line-height:1.2;padding-bottom:18px;border-bottom:2px solid var(--rule)}
p,li,td,th{font-size:29px;line-height:1.4}
.mono{font-family:'IBM Plex Mono',monospace;font-size:.9em}
.block{margin-top:26px}
.cover{flex-direction:column;justify-content:center}
.cover.active{display:flex}
.cover .sub{margin-top:28px;color:var(--muted)}
.cover .meta{position:absolute;left:120px;bottom:80px;color:var(--muted);font-size:26px}
.duo{display:grid;grid-template-columns:1fr 1fr;gap:48px}
.cap{font-size:25px;color:var(--muted);margin-bottom:8px}
.stack .cap{margin-top:14px}
pre{font-family:'IBM Plex Mono',monospace;font-size:22px;line-height:1.45;white-space:pre;background:var(--code);border:1px solid var(--rule);padding:14px 22px}
table{border-collapse:collapse;width:100%}
th{text-align:left;font-weight:600;border-bottom:2px solid var(--rule);padding:8px 14px}
td{border-bottom:1px solid var(--rule);padding:7px 14px;vertical-align:top}
td.r,th.r{text-align:right}
ol{padding-left:40px}
ol li{margin-top:14px}
.fig{display:flex;justify-content:center;margin-top:20px}
.fig svg{display:block}
.legend{font-size:25px;color:var(--muted)}

@media print{
 @page{size:1920px 1080px;margin:0}
 html,body{height:auto;overflow:visible}
 #stage{position:static;transform:none!important}
 .slide{position:relative;display:block!important;break-after:page}
 .cover{display:flex!important}
 #notes{display:none!important}
}
"""

SCRIPT = """
const root=document.documentElement;
const saved=(()=>{try{return localStorage.getItem('theme')}catch(e){return null}})();
root.classList.toggle('dark',saved!=='light');
const stage=document.getElementById('stage'),slides=[...document.querySelectorAll('.slide')],notes=document.getElementById('notes');let i=0;
const fit=()=>{const s=Math.min(innerWidth/1920,innerHeight/1080);stage.style.transform=`scale(${s})`;stage.style.left=(innerWidth-1920*s)/2+'px';stage.style.top=(innerHeight-1080*s)/2+'px'};
slides.forEach((s,k)=>{const p=s.querySelector('.page');if(p)p.textContent=k+1});
const show=k=>{i=Math.max(0,Math.min(slides.length-1,k));slides.forEach((s,j)=>s.classList.toggle('active',j===i));notes.textContent=slides[i].querySelector('aside').textContent;history.replaceState(null,'','#'+(i+1))};
addEventListener('resize',fit);
addEventListener('keydown',e=>{if(['ArrowRight','PageDown',' '].includes(e.key))show(i+1);if(['ArrowLeft','PageUp'].includes(e.key))show(i-1);if(e.key==='n'||e.key==='т')notes.classList.toggle('on');if(e.key==='t'||e.key==='е'){root.classList.toggle('dark');try{localStorage.setItem('theme',root.classList.contains('dark')?'dark':'light')}catch(e){}}});
addEventListener('click',e=>{if(e.clientY<innerHeight*.68||!notes.classList.contains('on'))show(e.clientX>innerWidth/2?i+1:i-1)});
fit();show((parseInt(location.hash.slice(1))||1)-1);
"""

STALE_BEFORE = """
rows = []
for rev in self.table.values():
    env = self.db.environments[rev.environment_id]
    app = self.db.apps[env.app_id]
    if app.account_id == account_id and rev.key_gen < new_gen:
        rows.append((rev, env.name, app.name))
rows.sort(key=lambda row: (row[2], row[1], row[0].rev_number))
return rows
"""
STALE_AFTER = """
envs_by_id = index_by(envs, attrgetter("id"))
apps_by_id = index_by(apps, attrgetter("id"))
outdated = filter(lambda revision: revision.key_gen < new_gen, revisions)
placed = map(partial(_place, envs_by_id, apps_by_id), outdated)
owned = filter(lambda stale: stale.app.account_id == account_id, placed)
return sorted(owned, key=attrgetter("app.name", "env.name", "revision.rev_number"))
"""
AUDIT_BEFORE = """
selected = [e for e in reversed(events)
            if (app_name is None or e.app_name == app_name)
            and (env_name is None or e.env_name == env_name)]
names = {u.id: u.name for u in self.db.users.values() if u.account_id == account_id}
return {"events": [event_to_dict(e, names) for e in selected[:limit]]}
"""
AUDIT_AFTER = """
authors = index_by(users, attrgetter("id"))
newest_first = reversed(events)
relevant = filter(_about(app_name, env_name), newest_first)
page = islice(relevant, limit)
return list(map(partial(event_to_dict, authors=authors), page))
"""
PARSE_BEFORE = """
result: dict[str, str] = {}
for raw_line in text.splitlines():
    line = raw_line.strip()
    if not line or line.startswith("#"):
        continue
    if line.startswith("export "):
        line = line[len("export ") :].lstrip()
    if "=" not in line:
        continue
    key, _, value = line.partition("=")
    key = key.strip()
    if not key:
        continue
    result[key] = _parse_value(value.strip())
return result
"""
PARSE_AFTER = """
lines = map(str.strip, text.splitlines())
statements = filter(_is_statement, lines)
bare = map(_without_export, statements)
parts = map(_split, bare)
assignments = filter(_is_assignment, parts)
pairs = map(_key_and_value, assignments)
return dict(pairs)
"""
INDEX_BY = """
def index_by(items: Iterable[T], key: Callable[[T], K]) -> dict[K, T]:
    \"\"\"`{key(item): item}`: the last item wins on equal keys.\"\"\"
    return {key(item): item for item in items}
"""
OWNER_BEFORE = """
return next((u for u in users
             if u.role == "owner" and u.status == "active"), None)
"""
OWNER_AFTER = """
owners = filter(is_active_owner, users)
return min(owners, key=attrgetter("created_at"), default=None)
"""
WHERE_BEFORE = """
selected = [item for item in items if matches(item, criteria)]
if order_by is not None:
    selected.sort(key=lambda item: getattr(item, order_by))
return selected
"""
WHERE_AFTER = """
selected = filter(partial(matches, criteria=criteria), items)
return sorted(selected, key=attrgetter(order_by)) if order_by is not None else list(selected)
"""


def metrics(state: str) -> dict:
    return json.loads((GRAPHS / state / "metrics.json").read_text())


before, after = metrics("before"), metrics("after")


def pre(source: str) -> str:
    return f"<pre>{html.escape(source.strip(chr(10)))}</pre>"


def mono(text: str) -> str:
    return f'<span class="mono">{html.escape(text)}</span>'


def plain(markup: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", markup))


def slide(sid: str, title: str, body: str) -> dict:
    notes = NOTES[sid]
    markup = (
        f'<section class="slide" id="{sid}"><h2>{title}</h2>{body}'
        f'<p class="page"></p><aside>{html.escape(notes)}</aside></section>'
    )
    return {"id": sid, "title": plain(title), "html": markup, "notes": notes}


def side_by_side(before_code: str, after_code: str) -> str:
    return (
        f'<div class="duo block"><div><p class="cap">До</p>{pre(before_code)}</div>'
        f'<div><p class="cap">После</p>{pre(after_code)}</div></div>'
    )


def stacked(before_code: str, after_code: str, name: str = "") -> str:
    was, became = (f"{name}, до", f"{name}, после") if name else ("До", "После")
    return (
        f'<div class="stack block"><p class="cap">{was}</p>{pre(before_code)}'
        f'<p class="cap">{became}</p>{pre(after_code)}</div>'
    )


def task(text: str) -> str:
    return f'<p class="block">Задача: {text}</p>'


def tools(*names: str) -> str:
    return f'<p class="block">Инструменты: {", ".join(map(mono, names))}</p>'


def graph(sid: str, title: str, state: str, legend: str) -> dict:
    figure = svg(GRAPHS / state / "focus.svg", (1680, 760))
    return slide(sid, title, f'<div class="fig">{figure}</div><p class="legend block">{legend}</p>')


def cover() -> dict:
    notes = NOTES["cover"]
    markup = f"""<section class="slide cover" id="cover"><h1>{TITLE}</h1>
<p class="sub">Семинар 3. Проект dotmage-lite</p>
<p class="meta">Репозиторий: yepIwt/tfp_seminar, ветка functional-tools</p>
<aside>{html.escape(notes)}</aside></section>"""
    return {"id": "cover", "title": TITLE, "html": markup, "notes": notes}


def slides() -> list[dict]:
    package_before, package_after = before["package"], after["package"]
    tool_calls = package_after["tool_calls"]
    return [
        cover(),
        slide(
            "state",
            "Исходное состояние",
            f"""<table class="block"><tr><th>Показатель</th><th class="r">Значение</th></tr>
<tr><td>Функций в пакете</td><td class="r">{package_before["functions"]}</td></tr>
<tr><td>Функций с циклом, включением или генераторным выражением</td><td class="r">{package_before["functions_with_loops"]}</td></tr>
<tr><td>Вызовов map, filter, reduce</td><td class="r">0</td></tr></table>
<table class="block"><tr><th style="width:700px">Метод для замены</th><th>Задача</th></tr>
<tr><td>{mono("RevisionRepository.list_stale")}</td><td>ревизии со старым ключом при ротации</td></tr>
<tr><td>{mono("views.filter_events")}, {mono("user_names")}</td><td>лента журнала аудита</td></tr>
<tr><td>{mono("dotenv.parse")}</td><td>разбор .env-файла</td></tr>
<tr><td>{mono("access.owner_of")}</td><td>поиск владельца аккаунта</td></tr>
<tr><td>{mono("query.filter_where")}</td><td>отбор по критериям для всех репозиториев</td></tr></table>""",
        ),
        graph(
            "before",
            "Граф вызовов до изменений",
            "before",
            "Рамкой выделены методы, выбранные для замены. Нижний уровень: конструкции языка (красные) и функции стандартной библиотеки (синие).",
        ),
        slide(
            "tool",
            f"Собственный инструмент {mono('index_by')}",
            f"""<div class="block">{pre(INDEX_BY)}</div>
<p class="block">Выделен из построения словаря пользователей в {mono("AuditRepository.user_names")} и поиска окружений и приложений по id в {mono("list_stale")}. Используется в функциях 1 и 2.</p>
<table class="block"><tr><th style="width:460px">Инструмент занятия 15</th><th>Отличие</th></tr>
<tr><td>{mono("groupBy")}</td><td>значение по ключу: список; при уникальных id пришлось бы брать первый элемент</td></tr>
<tr><td>{mono("frequenciesBy")}</td><td>значение по ключу: количество, а не элемент</td></tr>
<tr><td>{mono("pluck")}</td><td>возвращает список значений поля, сам элемент теряется</td></tr></table>""",
        ),
        slide(
            "stale",
            f"Функция 1. {mono('stale_revisions')}",
            task(f"ревизии аккаунта, зашифрованные старым ключом, по приложению, окружению и номеру. Вызывается из {mono('RotationService')}.")
            + stacked(STALE_BEFORE, STALE_AFTER)
            + tools("index_by", "filter", "map", "sorted"),
        ),
        slide(
            "audit",
            f"Функция 2. {mono('audit_feed')}",
            task(f"лента журнала аудита: новые события первыми, фильтры, ограничение количества, имя автора. Вызывается из {mono('AuditService')}.")
            + stacked(AUDIT_BEFORE, AUDIT_AFTER)
            + tools("index_by", "reversed", "filter", "islice", "map"),
        ),
        slide(
            "parse",
            f"Функция 3. {mono('dotenv.parse')}",
            task(f"разбор .env-файла в словарь. Вызывается из {mono('DotMage.push')} и {mono('DotMage.status')}.")
            + side_by_side(PARSE_BEFORE, PARSE_AFTER)
            + tools("map", "filter", "dict"),
        ),
        slide(
            "owner",
            f"Функции 4 и 5. {mono('owner_of')}, {mono('filter_where')}",
            task("поиск самого раннего активного владельца; отбор по критериям с сортировкой.")
            + stacked(OWNER_BEFORE, OWNER_AFTER, "owner_of")
            + stacked(WHERE_BEFORE, WHERE_AFTER, "filter_where")
            + tools("filter", "min", "sorted"),
        ),
        graph(
            "after",
            "Граф вызовов после изменений",
            "after",
            "Рамкой выделены собранные функции и index_by. Стрелок из собранных функций в конструкции языка нет.",
        ),
        slide(
            "table",
            "Функция, инструменты, что заменено",
            f"""<table class="block"><tr><th style="width:380px">Функция</th><th style="width:640px">Инструменты</th><th>Что заменено</th></tr>
<tr><td>{mono("stale_revisions")}</td><td>{mono("index_by, filter, map, sorted")}</td><td>цикл с обращением к чужим таблицам, append, sort по индексам кортежа</td></tr>
<tr><td>{mono("audit_feed")}</td><td>{mono("index_by, reversed, filter, islice, map")}</td><td>три включения и срез в трёх местах кода</td></tr>
<tr><td>{mono("dotenv.parse")}</td><td>{mono("map, filter, dict")}</td><td>цикл с тремя continue, срез, запись по ключу</td></tr>
<tr><td>{mono("owner_of")}</td><td>{mono("filter, min")}</td><td>генераторное выражение и next</td></tr>
<tr><td>{mono("filter_where")}</td><td>{mono("filter, sorted")}</td><td>включение и сортировка на месте</td></tr></table>
<p class="block">Различных инструментов: 8 ({mono("filter, map, sorted, reversed, islice, dict, min, index_by")}). Из них принимают функцию: 5.</p>
<p class="block">Длина цепочек: 4, 4 и 7 шагов. Каждая функция и инструмент оформлены отдельным коммитом.</p>""",
        ),
        slide(
            "compare",
            "Оценка изменений по графу вызовов",
            f"""<table class="block"><tr><th>Показатель</th><th class="r" style="width:200px">До</th><th class="r" style="width:200px">После</th></tr>
<tr><td>Стрелок из выбранных функций в конструкции языка</td><td class="r">12</td><td class="r">0</td></tr>
<tr><td>Функций с циклом, включением или генераторным выражением</td><td class="r">{package_before["functions_with_loops"]}</td><td class="r">{package_after["functions_with_loops"]}</td></tr>
<tr><td>Вызовов map и filter</td><td class="r">0</td><td class="r">{tool_calls["map"] + tool_calls["filter"]}</td></tr>
<tr><td>Функций на графе вокруг выбранных</td><td class="r">{before["focus"]["nodes"]}</td><td class="r">{after["focus"]["nodes"]}</td></tr>
<tr><td>Длинных стрелок при слоях, вычисленных по графу</td><td class="r">{before["layers"]["computed"]["long_arrows"]}</td><td class="r">{after["layers"]["computed"]["long_arrows"]}</td></tr></table>
<p class="block">Улучшения: собранные функции вызывают инструменты одного уровня вместо циклов и индексов; соединение данных перенесено из репозиториев в вычисления, которые тестируются без хранилища.</p>
<p class="block">Ухудшения: выросло число функций и узлов графа, путь до конструкций языка стал длиннее на один уровень.</p>""",
        ),
        slide(
            "summary",
            "Выводы",
            """<ol class="block"><li>Функциональные инструменты применимы там, где цикл выполняет роль запроса: отбор, упорядочивание, ограничение, соединение данных.</li>
<li>Собственный инструмент index_by использован в двух задачах; groupBy и pluck для них не подходят.</li>
<li>Циклы с побочными эффектами и однострочные включения оставлены без изменений: замена не улучшает читаемость.</li>
<li>В Python map и filter возвращают ленивые итераторы, промежуточный результат можно прочитать только один раз.</li></ol>""",
        ),
    ]


def page(body: str) -> str:
    return (
        '<!doctype html>\n<html lang="ru"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{TITLE}</title>"
        f'<style>{CSS}</style></head><body><div id="stage">{body}</div><div id="notes"></div>'
        f"<script>{SCRIPT}</script></body></html>\n"
    )


def build() -> tuple[str, str]:
    items = slides()
    return page("\n".join(item["html"] for item in items)), talk(items, QUESTIONS, minutes=10)


if __name__ == "__main__":
    page_html, talk_text = build()
    (HERE / "index.html").write_text(page_html)
    (HERE / "talk.md").write_text(talk_text)
