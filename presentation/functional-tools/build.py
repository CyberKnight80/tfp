"""Build index.html and talk.md of this deck: python3 presentation/functional-tools/build.py"""

from __future__ import annotations

import html
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))

from deck import NBSP, code, page, svg, talk  # noqa: E402
from notes import NOTES, QUESTIONS  # noqa: E402

ROOT = HERE.parent.parent
GRAPHS = ROOT / "docs" / "graphs" / "functional"
TITLE = "Применение функциональных инструментов"

CSS = """
.stack{display:flex;flex-direction:column;gap:6px}
.stack .code{font-size:22px;line-height:1.35;padding:12px 20px}
.pair .code{font-size:22px;line-height:1.35;padding:12px 20px}
.why{display:flex;flex-direction:column;gap:4px}
.why p{font-size:28px}
.why b{font-family:'JetBrains Mono','Courier New',monospace;font-weight:600;font-size:.9em;color:var(--calc)}
.task{font-size:30px;color:var(--soft)}
table.plain.dense td,table.plain.dense th{font-size:28px}
.graph .legend{font-size:26px}
@media screen{
 html.dark{--bg:#1C1C1B;--ink:#EDECE7;--text:#D9D8D2;--soft:#C4C3BC;--cap:#A2A19A;--page:#8E8D86;--num:#8E8D86;--line:#3B3B38;--code:#272725;--calc:#86C795;--act:#EBA073}
 html.dark,html.dark body{background:#111110}
 html.dark .fig svg{filter:invert(.92) hue-rotate(180deg)}
}
"""

THEME = """
const root=document.documentElement;
const saved=(()=>{try{return localStorage.getItem('theme')}catch(e){return null}})();
root.classList.toggle('dark',saved!=='light');
addEventListener('keydown',e=>{if(e.key==='t'||e.key==='е'){root.classList.toggle('dark');try{localStorage.setItem('theme',root.classList.contains('dark')?'dark':'light')}catch(e){}}});
"""


def metrics(state: str) -> dict:
    return json.loads((GRAPHS / state / "metrics.json").read_text())


before, after = metrics("before"), metrics("after")


def slide(sid: str, number: str, title: str, body: str, klass: str = "") -> dict:
    notes = NOTES[sid]
    prefix = f'<span class="num">{number}</span>{NBSP}{NBSP}' if number else ""
    markup = (
        f'<section class="slide {klass}" id="{sid}"><h2>{prefix}{title}</h2>{body}'
        f'<p class="page"></p><aside>{html.escape(notes)}</aside></section>'
    )
    return {"id": sid, "title": f"{number} {title}".strip(), "html": markup, "notes": notes}


def why(*lines: tuple[str, str]) -> str:
    items = "".join(f"<p><b>{tool}</b> {html.escape(text)}</p>" for tool, text in lines)
    return f'<div class="why">{items}</div>'


def stacked(task: str, before_code: str, after_code: str, reasons: str) -> str:
    return (
        f'<p class="task">{task}</p><div class="stack"><p class="cap">до</p>{code(before_code)}'
        f'<p class="cap">после</p>{code(after_code, "new")}</div>{reasons}'
    )


STALE_BEFORE = """
rows = []
for rev in self.table.values():
    env = self.db.environments[rev.environment_id]
    app = self.db.apps[env.app_id]
    if app.account_id == account_id and rev.key_gen < new_gen:
        rows.append((rev, env.name, app.name))
rows.sort(key=lambda row: (row[2], row[1], row[0].rev_number))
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


def _is_statement(line: str) -> bool:
    return bool(line) and not line.startswith("#")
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


def graph_slide(sid: str, number: str, title: str, state: str, legend: str) -> dict:
    figure = svg(GRAPHS / state / "focus.svg", (1664, 740))
    body = f'<div class="fig wide">{figure}</div><p class="legend">{legend}</p>'
    return slide(sid, number, title, body, "graph")


def slides() -> list[dict]:
    loops_before = before["package"]["functions_with_loops"]
    loops_after = after["package"]["functions_with_loops"]
    calls_after = after["package"]["tool_calls"]
    return [
        {
            "id": "cover",
            "title": TITLE,
            "notes": NOTES["cover"],
            "html": f"""<section class="slide cover" id="cover"><div class="top"><h1>{TITLE}</h1><p class="sub">Цепочки из map, filter, sorted и собственный index_by в dotmage-lite</p></div>
<div class="foot"><p>Исходный код: yepIwt/tfp_seminar, ветка functional-tools</p></div><aside>{html.escape(NOTES["cover"])}</aside></section>""",
        },
        slide(
            "where",
            "1.1",
            "Где код обходит коллекции",
            f"""<div class="stats"><div><p class="big">{before["package"]["functions"]}</p><p class="cap">функций в пакете</p></div>
<div><p class="big">{loops_before}</p><p class="cap">с циклом, включением или генератором</p></div>
<div><p class="big">0</p><p class="cap">вызовов map, filter, reduce</p></div></div>
<table class="plain dense"><tr><th style="width:640px">Метод</th><th>Задача и конструкции языка</th></tr>
<tr><td class="mono">RevisionRepository.list_stale</td><td>ревизии со старым ключом: for, индексы, .append, .sort</td></tr>
<tr><td class="mono">views.filter_events, user_names</td><td>лента аудита: два включения, срез [:limit]</td></tr>
<tr><td class="mono">dotenv.parse</td><td>текст .env в словарь: for с тремя continue</td></tr>
<tr><td class="mono">access.owner_of, filter_where</td><td>владелец и отбор по критериям: генератор, .sort</td></tr></table>""",
        ),
        graph_slide(
            "before",
            "1.2",
            "Граф вызовов до",
            "before",
            "В толстой рамке методы, выбранные для замены. Красные: циклы, индексы, срезы, изменение на месте. "
            "Синие: функции стандартной библиотеки. Уровень считается из графа, язык — уровень 0.",
        ),
        slide(
            "tool",
            "2.1",
            "Свой инструмент: index_by",
            f"""{code(INDEX_BY, "new")}
<table class="plain dense"><tr><th style="width:360px">Инструмент</th><th style="width:560px">Повтор ключа</th><th>Здесь</th></tr>
<tr><td class="mono">groupBy</td><td>добавить в список</td><td>ключи уникальны, пришлось бы брать [0]</td></tr>
<tr><td class="mono">frequenciesBy</td><td>прибавить единицу</td><td>нужен объект, а не число</td></tr>
<tr><td class="mono">pluck</td><td>ключа нет, поле в список</td><td>теряется сам объект</td></tr>
<tr><td class="mono">index_by</td><td>заменить</td><td>поиск по id за один шаг</td></tr></table>
<p class="note">Выделен из включения в AuditRepository.user_names и поиска окружений и приложений по id в list_stale. Вызывается в двух задачах. Аналог: _.keyBy из lodash.</p>""",
        ),
        slide(
            "stale",
            "2.2",
            "stale_revisions",
            stacked(
                "Ревизии со старым ключом при ротации. Вызывает RotationService.",
                STALE_BEFORE,
                STALE_AFTER,
                why(
                    ("index_by", "соединение по id вместо поиска в чужих таблицах"),
                    ("filter, map, sorted", "WHERE, привязка к приложению, ORDER BY без .sort на месте; кортеж стал StaleRevision"),
                ),
            ),
        ),
        slide(
            "audit",
            "2.3",
            "audit_feed",
            stacked(
                "Лента аудита: новые сверху, фильтры, лимит, автор. Вызывает AuditService.",
                AUDIT_BEFORE,
                AUDIT_AFTER,
                why(
                    ("reversed", "события и так лежат в порядке записи, сортировка не нужна"),
                    ("filter, islice, map", "условие с именем; LIMIT, который перестаёт читать; событие в ответ"),
                ),
            ),
        ),
        slide(
            "parse",
            "2.4",
            "dotenv.parse",
            f"""<p class="task">Текст .env в словарь. Вызывают DotMage.push и DotMage.status.</p>
<div class="pair"><div><p class="cap">до</p>{code(PARSE_BEFORE)}</div><div><p class="cap">после</p>{code(PARSE_AFTER, "new")}</div></div>
{why(("filter", "каждый continue стал именованным предикатом"), ("map, dict", "каждое переписывание строки — шаг; dict: последнее присваивание побеждает"))}""",
        ),
        slide(
            "owner",
            "2.5",
            "owner_of и что не заменял",
            f"""<div class="pair"><div><p class="cap">до</p>{code(OWNER_BEFORE)}</div><div><p class="cap">после</p>{code(OWNER_AFTER, "new")}</div></div>
{why(("filter, min", "min с ключом — аналог maxKey; верно на любом порядке, а не только на отсортированном списке"))}
<ul class="list"><li>Тем же способом filter_where: filter и sorted вместо включения и .sort.</li>
<li>Не заменял циклы-действия (каскадное удаление, отзыв устройств, печать): колбэк был бы действием, это просто forEach.</li>
<li>Не заменял одношаговые включения и автомат _unescape_double: так читается лучше.</li></ul>""",
        ),
        graph_slide(
            "after",
            "3.1",
            "Граф вызовов после",
            "after",
            "В толстой рамке собранные функции и index_by. Из них нет ни одной красной стрелки, только синие в инструменты. "
            "Циклы остались в index_by и в нижних помощниках.",
        ),
        slide(
            "table",
            "3.2",
            "Функция, инструменты, что заменено",
            """<table class="plain dense"><tr><th style="width:400px">Функция</th><th style="width:560px">Инструменты</th><th>Что заменено</th></tr>
<tr><td class="mono">stale_revisions</td><td class="mono">index_by ×2, filter ×2, map, sorted</td><td>for, поиск в чужих таблицах, .append, .sort по индексам кортежа</td></tr>
<tr><td class="mono">audit_feed</td><td class="mono">index_by, reversed, filter, islice, map</td><td>два включения и срез в трёх местах</td></tr>
<tr><td class="mono">dotenv.parse</td><td class="mono">map ×4, filter ×2, dict</td><td>for с тремя continue, срез, запись по ключу</td></tr>
<tr><td class="mono">owner_of</td><td class="mono">filter, min</td><td>генератор и next на отсортированном списке</td></tr>
<tr><td class="mono">filter_where</td><td class="mono">filter, sorted</td><td>включение и .sort на месте</td></tr></table>
<p class="note">Различных инструментов 8: filter, map, sorted, reversed, islice, dict, min, index_by. Только принимающих функцию — 5. Цепочки из 4, 4 и 7 шагов. Каждая функция и index_by — отдельный коммит; правило проверяет tests/test_assembled.py.</p>""",
        ),
        slide(
            "compare",
            "3.3",
            "Оценка по графу",
            f"""<table class="plain dense"><tr><th style="width:900px">Показатель</th><th class="r" style="width:200px">До</th><th class="r" style="width:200px">После</th><th></th></tr>
<tr><td>Стрелок из выбранных функций в циклы, индексы, срезы</td><td class="r">12</td><td class="r">0</td><td></td></tr>
<tr><td>Функций с циклом, включением или генератором</td><td class="r">{loops_before}</td><td class="r">{loops_after}</td><td></td></tr>
<tr><td>Вызовов map / filter</td><td class="r">0 / 0</td><td class="r">{calls_after["map"]} / {calls_after["filter"]}</td><td></td></tr>
<tr><td>Узлов на графе вокруг функций</td><td class="r">{before["focus"]["nodes"]}</td><td class="r">{after["focus"]["nodes"]}</td><td class="muted">хуже</td></tr>
<tr><td>Длинных стрелок по слоям из графа</td><td class="r">{before["layers"]["computed"]["long_arrows"]}</td><td class="r">{after["layers"]["computed"]["long_arrows"]}</td><td class="muted">хуже</td></tr></table>
<div class="three"><div class="box"><h3>Лучше</h3><p>Функции говорят на языке задачи: стрелки идут в инструменты одного уровня, а не в цикл и индекс.</p></div>
<div class="box"><h3>Лучше</h3><p>Соединения таблиц ушли из репозиториев в вычисления domain и тестируются без базы.</p></div>
<div class="box"><h3>Хуже</h3><p>Больше мелких функций, путь до языка длиннее на уровень, метрика длинных стрелок чуть выросла.</p></div></div>""",
        ),
        slide(
            "summary",
            "3.4",
            "Выводы",
            """<ul class="list"><li>Инструменты окупились там, где цикл был запросом: соединение, отбор, порядок, лимит. Цепочка читается как SQL.</li>
<li>Свой index_by понадобился в двух задачах; groupBy и pluck из лекции здесь не подходят.</li>
<li>Плата — больше мелких функций. Одношаговые включения и циклы-действия оставил: инструмент там ничего не даёт.</li>
<li>В Python map и filter ленивые: шаг читается один раз, отладочный print(list(step)) его опустошает.</li></ul>""",
        ),
    ]


def build() -> tuple[str, str]:
    items = slides()
    body = "\n".join(item["html"] for item in items)
    return page(TITLE, body, CSS, THEME), talk(items, QUESTIONS, minutes=10)


if __name__ == "__main__":
    page_html, talk_text = build()
    (HERE / "index.html").write_text(page_html)
    (HERE / "talk.md").write_text(talk_text)
