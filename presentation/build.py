"""Build presentation/index.html: python3 presentation/build.py"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GRAPHS = ROOT / "docs" / "graphs"


def svg(path: Path) -> str:
    text = path.read_text()
    text = text[text.index("<svg") :]
    return re.sub(r'<svg width="[^"]*" height="[^"]*"', "<svg", text, count=1)


def code(source: str) -> str:
    return f"<pre><code>{html.escape(source.strip())}</code></pre>"


def metrics(state: str) -> dict:
    return json.loads((GRAPHS / state / "metrics.json").read_text())


def slide(title: str, body: str, klass: str = "") -> str:
    return f'<section class="slide {klass}"><h2>{title}</h2>{body}</section>'


def change(number: int, title: str, pattern: str, motive: str, before: str, after: str) -> str:
    return f"""<div class="change"><h3>{number}. {title} <span class="tag">{pattern}</span></h3>
<p>{motive}</p><div class="cols">{code(before)}{code(after)}</div></div>"""


before, after = metrics("before"), metrics("after")


def build() -> str:
    slides = [
        slide(
            "Применение стратифицированного дизайна",
            """<p class="lead">dotmage-lite: менеджер секретов для <code>.env</code> со сквозным шифрованием</p>
<p>Курс «Введение в функциональное программирование», семинар 2. Репозиторий: <code>tfp_seminar</code>, ветка <code>stratified-design</code>.</p>
<p class="muted">Исходный код: результат прошлого семинара (выделены вычисления, копирование при записи, конструкторы).</p>""",
            "title",
        ),
        slide(
            "Приложение и структуры данных",
            f"""<div class="cols wide2"><div><ul>
<li>8 сущностей, 3000 строк, {before["nodes"]} функций и классов;</li>
<li>шифрование на клиенте: сервер видит только blob;</li>
<li>слои: консоль, клиент, API, сервисы, репозитории, вычисления, данные.</ul>
<p><b>До и после:</b> сущности предметной области не менялись. Добавилась одна структура: <span class="blue">Services</span> (голубой блок), набор сервисов, который строит <code>build_services</code>.</p></div>
<div class="fig">{svg(GRAPHS / "data.svg")}</div></div>""",
        ),
        slide(
            "Граф вызовов до",
            f"""<div class="fig wide">{svg(GRAPHS / "before" / "modules.svg")}</div>
<p class="legend"><i class="a"></i>действие <i class="c"></i>вычисление <i class="d"></i>данные &nbsp;
<i class="long"></i>стрелка длиннее одного слоя. Число на стрелке — вызовов. Полный граф всех {before["nodes"]} функций: <code>docs/graphs/before/functions.svg</code></p>""",
        ),
        slide(
            "Слои и категории кода",
            """<table><tr><th>№</th><th>Слой</th><th>Назначение</th></tr>
<tr><td>8</td><td>Консоль</td><td>разбор команд, вывод</td></tr>
<tr><td>7</td><td>Клиент SDK</td><td>шифрование и сценарии push/pull/rotate</td></tr>
<tr><td>6</td><td>API</td><td>край системы: часы, токены, аутентификация</td></tr>
<tr><td>5</td><td>Сервисы</td><td>прочитать, посчитать, сохранить</td></tr>
<tr><td>4</td><td>Общие действия и защита</td><td>то, что делят сервисы; токен и роль</td></tr>
<tr><td>3</td><td>Репозитории</td><td>единственное место изменения состояния</td></tr>
<tr><td>2</td><td>Вычисления и конструкторы</td><td>чистая логика, шифрование, <code>.env</code></td></tr>
<tr><td>1</td><td>Данные</td><td>сущности, хранилище, настройки</td></tr></table>
<p>Слой = уровень абстракции: понятен без чтения нижнего. Категории: <b>172 действия</b> (состояние, время, случайность, вывод),
<b>66 вычислений</b> (только аргументы), <b>31 данные</b> (структуры и конструкторы).</p>""",
        ),
        slide(
            "Спорные методы и проблемы",
            f"""<table><tr><th>Метод</th><th>Решение</th><th>Почему</th></tr>
<tr><td><code>Repository.find / filter</code></td><td>действие</td><td>читают изменяемую таблицу, хотя отбор чистый</td></tr>
<tr><td><code>auth.require_device_token</code></td><td>действие</td><td>называется проверкой, но пишет <code>last_seen</code></td></tr>
<tr><td><code>models._new_uuid</code></td><td>действие</td><td>случайность спрятана в данных</td></tr>
<tr><td><code>settings.utc_now</code></td><td>действие</td><td>часы лежат рядом с чистыми данными</td></tr>
<tr><td><code>Api._request</code></td><td>действие</td><td>часы + проверка + запись last_seen</td></tr></table>
<p><b>Метрики до:</b> {before["layers"]} слоёв, максимальная стрелка {before["max_arrow"]}, стрелок длиннее 1 — <b>{before["long_arrows"]}</b>
из {before["arrows"]}, функций с такими стрелками — <b>{before["functions_with_long_arrows"]}</b>.
Сервисы обходят слой «общие действия»: 59 стрелок в вычисления, 52 в репозитории, 30 в конструкторы. Клиент и консоль знают о <code>crypto</code>.</p>""",
        ),
        slide(
            "Изменения 1–2",
            change(
                1,
                "Разбить calculations на пакет domain",
                "3. Минимальный интерфейс",
                "508 строк мешали поиск, права, ревизии, команду, представление. Репозиторий ради двух функций зависел от всего.",
                "from dotmage_lite.calculations import filter_where, find_where",
                "from dotmage_lite.domain.query import filter_where, find_where",
            )
            + change(
                2,
                "AccessService вместо auth.py и Api._request",
                "4. Удобные слои",
                "Проверка запроса жила в трёх местах, Api знал о репозиториях и правилах.",
                'actor, now = self._request(token, role="editor", scope=(app, env))',
                'actor, now = self.services.access.authorize(token, role="editor", scope=(app, env))',
            ),
        ),
        slide(
            "Изменения 3–4",
            change(
                3,
                "Собирать сервисы вне Api",
                "2. Барьер из абстракций",
                "Api строил 8 репозиториев и 8 сервисов. Теперь он видит один объект Services.",
                "accounts, apps, envs = AccountRepository(db), AppRepository(db), ...\nself.account_service = AccountService(accounts, self.users, audit, tokens)\n# ... ещё семь сервисов",
                "self.services = build_services(db, clock=clock, settings=settings, tokens=tokens)",
            )
            + change(
                4,
                "Клиент зовёт crypto только через Session",
                "2. Барьер из абстракций",
                "DotMage вызывал crypto и sha256 в семи местах, консоль лезла в crypto и client.api.",
                "redeem_hash=sha256_hash(redeem_secret),\nsealed_ak=crypto.seal_account_key(\n    self._session.account_key, redeem_secret),",
                "redeem_hash, sealed_ak = self._session.invitation(redeem_secret)",
            ),
        ),
        slide(
            "Изменения 5–6",
            change(
                5,
                "Корень композиции для консоли",
                "4. Удобные слои",
                "Консоль сама создавала InMemoryDB и Api. Выбор хранилища теперь в одной функции.",
                "self.api = Api(InMemoryDB())",
                "self.api = create_api()",
            )
            + change(
                6,
                "Часы, настройки и токены приходят из корня",
                "1. Несложная реализация",
                "Значения по умолчанию заставляли Api импортировать settings и tokens снизу. Обработчик стал «авторизовать и вызвать сервис».",
                "clock: Callable[[], datetime] = utc_now,\nsettings: Settings = Settings(),\ntokens: TokenGenerator = TokenGenerator(),",
                "clock: Callable[[], datetime],\nsettings: Settings,\ntokens: TokenGenerator,",
            ),
        ),
        slide(
            "Граф вызовов после",
            f"""<div class="fig wide">{svg(GRAPHS / "after" / "modules.svg")}</div>
<p class="legend">Репозитории, правила, конструкторы, шифрование — один слой под сервисами. Красные стрелки: в основном корень композиции <code>bootstrap</code>.
Полный граф: <code>docs/graphs/after/functions.svg</code></p>""",
        ),
        slide(
            "Сравнение графов",
            f"""<table><tr><th>Показатель</th><th>До</th><th>После</th></tr>
<tr><td>Слоёв</td><td>{before["layers"]}</td><td>{after["layers"]}</td></tr>
<tr><td>Максимальная длина стрелки</td><td>{before["max_arrow"]}</td><td>{after["max_arrow"]} (только bootstrap, без него 2)</td></tr>
<tr><td>Стрелок длиннее 1</td><td>{before["long_arrows"]}</td><td>{after["long_arrows"]}</td></tr>
<tr><td>Функций с длинными стрелками</td><td>{before["functions_with_long_arrows"]}</td><td>{after["functions_with_long_arrows"]}</td></tr>
<tr><td>Функций, зовущих нижние слои через ≥1 слой</td><td>{before["functions_calling_bottom_directly"]}</td><td>{after["functions_calling_bottom_directly"]}</td></tr></table>
<p><b>Устранены:</b> сервисы → вычисления, репозитории, конструкторы (141 стрелка длиной 2–3 стали длиной 1);
клиент → <code>crypto</code> (7 стрелок длиной 5); консоль → <code>crypto</code>, <code>db</code> (до 7); API → репозитории, настройки, токены.</p>""",
        ),
        slide(
            "Что осталось и чего метрика не показывает",
            """<ul>
<li><code>bootstrap.create_api</code> → <code>db</code>, <code>settings</code>, <code>tokens</code>: 4 стрелки длиной 4–5. Корень композиции видит всё по определению;</li>
<li><code>Session</code> → <code>crypto</code>: 8 стрелок длиной 2, закрытые барьером;</li>
<li><code>Console.do_init</code> → <code>Api.init_account</code>: создание владельца минует клиент;</li>
<li><code>models._new_uuid</code> всё ещё прячет случайность в данных: не тронуто.</li>
</ul>
<p>Метрика «слои из самого графа» (высота функции) не улучшилась: 256 → 258 длинных стрелок. Она наказывает любой вызов листовой функции вроде <code>required</code>
и не отличает прыжок через слой от вспомогательной функции. Цифры выше опираются на явно заданные слои.</p>""",
        ),
        slide(
            "Выводы",
            """<ul>
<li><b>Сопровождение.</b> Нет слоя, который все обходят. Смена шифрования затрагивает <code>Session</code>, а не семь методов клиента. Хранилище, часы и случайность выбираются в одной функции.</li>
<li><b>Тестирование.</b> <code>AccessService</code> и <code>Session</code> проверяются без Api и консоли. Систему с поддельными часами собирает одна строка <code>create_api(clock=...)</code>. Тестов стало 84 (было 69), все проходят.</li>
<li><b>Переиспользование.</b> <code>domain.query</code> и <code>domain.envdiff</code> не тянут чужие правила; клиентская логика отделена от серверной.</li>
</ul>
<p class="muted">Ветка <code>stratified-design</code>: 7 коммитов, каждое изменение отдельно. Граф строится <code>python3 -m tools.callgraph</code>.</p>""",
        ),
    ]
    return TEMPLATE.replace("{{SLIDES}}", "\n".join(slides))


TEMPLATE = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Стратифицированный дизайн dotmage-lite</title>
<style>
:root{--bg:#fff;--fg:#1c2330;--muted:#5d6676;--line:#d5d9e0;--code:#f3f5f8;--accent:#2b5fd9}
@media (prefers-color-scheme: dark){:root{--bg:#161a22;--fg:#e8ebf0;--muted:#9aa3b2;--line:#2c3340;--code:#1f2530;--accent:#7aa2ff}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:22px/1.4 -apple-system,"Helvetica Neue",Arial,sans-serif}
.slide{width:1280px;height:720px;padding:36px 56px;overflow:hidden;display:none;position:relative}
.slide.active{display:block}
h2{font-size:34px;margin:0 0 18px;color:var(--accent)}
h3{font-size:21px;margin:0 0 4px}
p,li{margin:6px 0}
ul{padding-left:24px}
.lead{font-size:28px}
.title{display:none;flex-direction:column;justify-content:center}
.title.active{display:flex}
.title h2{font-size:48px}
.muted{color:var(--muted)}
.blue{background:#c6e3f7;color:#1c2330;padding:0 4px;border-radius:3px}
code{font:16px ui-monospace,Menlo,monospace}
pre{background:var(--code);border:1px solid var(--line);border-radius:6px;padding:10px 12px;margin:6px 0;overflow:hidden;white-space:pre-wrap}
pre code{font-size:17px}
table{border-collapse:collapse;width:100%;font-size:20px;margin-bottom:10px}
th,td{border-bottom:1px solid var(--line);padding:5px 10px;text-align:left}
th{color:var(--muted);font-weight:600}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:20px;align-items:start}
.change{margin-bottom:22px}
.wide2{grid-template-columns:2fr 3fr}
.change p{margin:0 0 4px;color:var(--muted);font-size:20px}
.tag{font-size:14px;background:var(--accent);color:#fff;padding:2px 8px;border-radius:10px;margin-left:8px;font-weight:500}
.fig svg{width:100%;height:auto;max-height:540px;background:#fff;border-radius:6px}
.fig.wide svg{max-height:560px}
.legend{font-size:16px;color:var(--muted)}
.legend i{display:inline-block;width:14px;height:14px;border-radius:3px;margin:0 4px 0 12px;vertical-align:-2px}
.a{background:#f8c9c4}.c{background:#c6e3f7}.d{background:#fbefb4}.long{background:#d62728;height:3px!important;border-radius:0!important}
.num{position:absolute;right:24px;bottom:12px;font-size:14px;color:var(--muted)}
@media print{
 @page{size:1280px 720px;margin:0}
 .slide{display:block!important;page-break-after:always;break-after:page}
 .title{display:flex!important}
 :root{--bg:#fff;--fg:#1c2330;--muted:#5d6676;--line:#d5d9e0;--code:#f3f5f8;--accent:#2b5fd9}
 .num{display:none}
}
</style></head><body>
{{SLIDES}}
<script>
const slides=[...document.querySelectorAll('.slide')];let i=0;
slides.forEach((s,k)=>{const n=document.createElement('div');n.className='num';n.textContent=(k+1)+' / '+slides.length;s.appendChild(n)});
const show=k=>{i=Math.max(0,Math.min(slides.length-1,k));slides.forEach((s,j)=>s.classList.toggle('active',j===i));location.hash=i+1};
addEventListener('keydown',e=>{if(['ArrowRight','PageDown',' '].includes(e.key))show(i+1);if(['ArrowLeft','PageUp'].includes(e.key))show(i-1)});
addEventListener('click',e=>show(e.clientX>innerWidth/2?i+1:i-1));
show((parseInt(location.hash.slice(1))||1)-1);
</script></body></html>
"""

if __name__ == "__main__":
    (ROOT / "presentation" / "index.html").write_text(build())
