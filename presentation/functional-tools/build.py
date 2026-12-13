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
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;600&family=IBM+Plex+Mono:wght@400;600&display=swap');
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
def list_stale(self, account_id: str, new_gen: int) -> list[tuple[Revision, str, str]]:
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
def stale_revisions(revisions, envs, apps, account_id, new_gen) -> list[StaleRevision]:
    # окружения и приложения по id
    envs_by_id = index_by(envs, attrgetter("id"))
    apps_by_id = index_by(apps, attrgetter("id"))
    # ревизии со старым ключом
    outdated = filter(lambda revision: revision.key_gen < new_gen, revisions)
    # к каждой ревизии её окружение и приложение
    placed = map(partial(_place, envs_by_id, apps_by_id), outdated)
    # только ревизии этого аккаунта
    owned = filter(lambda stale: stale.app.account_id == account_id, placed)
    return sorted(owned, key=attrgetter("app.name", "env.name", "revision.rev_number"))
"""
AUDIT_BEFORE = """
# views.filter_events
selected = [e for e in reversed(events)
            if (app_name is None or e.app_name == app_name)
            and (env_name is None or e.env_name == env_name)]
return selected[:limit]
# AuditRepository.user_names
return {u.id: u.name for u in self.db.users.values() if u.account_id == account_id}
# AuditService.list_events
return {"events": [event_to_dict(e, names) for e in events]}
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


def _is_statement(line: str) -> bool:
    return bool(line) and not line.startswith("#")
"""
INDEX_BY = """
def index_by(items: Iterable[T], key: Callable[[T], K]) -> dict[K, T]:
    return {key(item): item for item in items}


users = [User(id="u1", name="alice"), User(id="u2", name="bob")]
index_by(users, attrgetter("id"))
# {'u1': User(name='alice'), 'u2': User(name='bob')}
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


def text(*paragraphs: str) -> str:
    return "".join(f'<p class="block">{paragraph}</p>' for paragraph in paragraphs)


def code(source: str) -> str:
    return f'<div class="block">{pre(source)}</div>'


def side_by_side(before_code: str, after_code: str) -> str:
    return (
        f'<div class="duo block"><div><p class="cap">Было</p>{pre(before_code)}</div>'
        f'<div><p class="cap">Стало</p>{pre(after_code)}</div></div>'
    )


def stacked(before_code: str, after_code: str) -> str:
    return (
        f'<div class="stack block"><p class="cap">Было</p>{pre(before_code)}'
        f'<p class="cap">Стало</p>{pre(after_code)}</div>'
    )


def graph(sid: str, title: str, state: str, caption: str) -> dict:
    figure = svg(GRAPHS / state / "focus.svg", (1680, 760))
    return slide(sid, title, f'<div class="fig">{figure}</div><p class="legend block">{caption}</p>')


def cover() -> dict:
    notes = NOTES["cover"]
    markup = f"""<section class="slide cover" id="cover"><h1>{TITLE}</h1>
<p class="sub">Технологии функционального программирования в современных ИС. Семинар 3</p>
<p class="meta">Проект dotmage-lite. Репозиторий yepIwt/tfp_seminar, ветка functional-tools</p>
<aside>{html.escape(notes)}</aside></section>"""
    return {"id": "cover", "title": TITLE, "html": markup, "notes": notes}


def slides() -> list[dict]:
    package_before, package_after = before["package"], after["package"]
    return [
        cover(),
        slide(
            "task",
            "Задача",
            text(
                f"В проекте {package_before['functions']} функций, в {package_before['functions_with_loops']} из них есть цикл, включение или генераторное выражение. "
                "Функции map, filter и reduce не используются ни разу.",
                "Нужно было найти циклы, которые можно заменить цепочкой функциональных инструментов, переписать их "
                "и по графу вызовов проверить, что изменилось.",
                f"Выбраны места, где цикл отбирает, сортирует или соединяет данные: поиск ревизий со старым ключом "
                f"({mono('list_stale')}), лента журнала аудита ({mono('filter_events')}) и разбор .env-файла ({mono('dotenv.parse')}).",
            ),
        ),
        graph(
            "before",
            "Граф вызовов до изменений",
            "before",
            "Рамкой выделены методы, которые будут заменены. Внизу конструкции языка (красные) и функции стандартной библиотеки (синие).",
        ),
        slide(
            "tool",
            mono("index_by"),
            code(INDEX_BY)
            + text(
                f"Собственный инструмент: по коллекции и функции-ключу строит словарь «ключ → элемент». "
                f"Выделен из {mono('AuditRepository.user_names')}, где словарь пользователей строился включением, "
                f"и из {mono('list_stale')}, где окружение и приложение искались по id.",
            )
            + f"""<table class="block"><tr><th style="width:420px">Из занятия 15</th><th>Почему не подошёл</th></tr>
<tr><td>{mono("groupBy")}</td><td>по ключу кладёт список; id уникальные, пришлось бы каждый раз брать [0]</td></tr>
<tr><td>{mono("frequenciesBy")}</td><td>по ключу кладёт количество, а нужен сам элемент</td></tr>
<tr><td>{mono("pluck")}</td><td>возвращает список значений поля, элемент теряется</td></tr></table>""",
        ),
        slide(
            "stale1",
            mono("stale_revisions"),
            code(STALE_BEFORE)
            + text(
                "Метод репозитория ревизий, вызывается при ротации ключа. Обходит все ревизии, для каждой ищет окружение "
                "и приложение в других таблицах, подходящие складывает в список кортежей и сортирует его по row[2], row[1].",
            ),
        ),
        slide(
            "stale2",
            mono("stale_revisions"),
            code(STALE_AFTER)
            + text(
                f"Теперь это функция в {mono('domain/rotation.py')}, её вызывает {mono('RotationService')}. "
                f"Кортеж заменён на {mono('StaleRevision(app, env, revision)')}.",
            ),
        ),
        slide(
            "audit",
            mono("audit_feed"),
            stacked(AUDIT_BEFORE, AUDIT_AFTER)
            + text(
                "Раньше лента аудита собиралась в трёх местах. islice берёт первые limit событий "
                "и дальше список не читает.",
            ),
        ),
        slide(
            "parse",
            mono("dotenv.parse"),
            side_by_side(PARSE_BEFORE, PARSE_AFTER)
            + text("Каждый continue заменён на filter с предикатом, остальные действия над строкой на map."),
        ),
        graph(
            "after",
            "Граф вызовов после изменений",
            "after",
            "Рамкой выделены новые функции и index_by. Из них нет стрелок в циклы и индексы.",
        ),
        slide(
            "table",
            "Функция, инструменты, что заменено",
            f"""<table class="block"><tr><th style="width:380px">Функция</th><th style="width:600px">Инструменты</th><th>Что заменено</th></tr>
<tr><td>{mono("stale_revisions")}</td><td>{mono("index_by, filter, map, sorted")}</td><td>{mono("RevisionRepository.list_stale")}: цикл, append, sort</td></tr>
<tr><td>{mono("audit_feed")}</td><td>{mono("index_by, reversed, filter, islice, map")}</td><td>{mono("filter_events")}, {mono("user_names")}, включение в сервисе</td></tr>
<tr><td>{mono("dotenv.parse")}</td><td>{mono("map, filter, dict")}</td><td>цикл с тремя continue</td></tr>
<tr><td>{mono("owner_of")}</td><td>{mono("filter, min")}</td><td>генератор и next</td></tr></table>"""
            + text(
                f"Так же переписана {mono('filter_where')} (filter и sorted). Каждая функция и index_by в отдельном коммите.",
            ),
        ),
        slide(
            "compare",
            "Что изменилось",
            text(
                "До изменений из выбранных методов шло 12 стрелок в циклы, индексы, срезы и изменение списков на месте. "
                "После ни одной: новые функции вызывают только инструменты.",
                f"Функций с циклами в проекте стало {package_after['functions_with_loops']} вместо {package_before['functions_with_loops']}. "
                "Поиск ревизий и лента аудита перестали обращаться к чужим таблицам из репозиториев, их можно проверять "
                "тестами без хранилища.",
                f"Хуже стало то, что функций больше: граф вокруг них вырос с {before['focus']['nodes']} до {after['focus']['nodes']} узлов, "
                "а dotenv.parse из одной функции стал шестью.",
            ),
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
