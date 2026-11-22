"""Build presentation/index.html and presentation/talk.md: python3 presentation/build.py"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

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


def slide(sid: str, number: str, title: str, body: str, notes: str, klass: str = "") -> dict:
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
            "notes": "Здравствуйте. Я применил шаблоны стратифицированного дизайна к своему проекту dotmage-lite. Это менеджер секретов для env-файлов со сквозным шифрованием. Код тот же, что на прошлом семинаре: в нём уже выделены вычисления, конструкторы и копирование при записи. Все изменения лежат в репозитории отдельными коммитами.",
            "html": """<section class="slide cover" id="cover"><div class="top"><h1>Применение стратифицированного дизайна</h1><p class="sub">Слои и граф вызовов dotmage-lite</p></div>
<div class="foot"><p>Семинар по курсу «Введение в функциональное программирование», 2026</p><p>Исходный код: yepIwt/tfp_seminar, ветка stratified-design</p></div></section>""",
        },
        slide(
            "about",
            "1.1",
            "Приложение и структуры данных",
            f"""<div class="split"><div class="col text"><p>dotmage-lite хранит <span class="mono">.env</span>-файлы команды. Шифрование на клиенте, сервер видит только зашифрованный blob.</p>
<p>Восемь сущностей, {before["nodes"]} функций и классов, около трёх тысяч строк.</p>
<p><b>До и после.</b> Сущности предметной области не менялись. Добавилась одна структура: <span class="calc">Services</span>, неизменяемый набор сервисов, который строит <span class="mono">build_services</span>.</p></div>
<div class="col fig">{svg(GRAPHS / "data.svg", (960, 640))}</div></div>""",
            "Приложение хранит env-файлы команды. Значения шифруются на клиенте, сервер видит только blob. В модели восемь сущностей: аккаунт, приложения, окружения, ревизии, устройства, пользователи, приглашения и журнал аудита. На схеме они связаны так же, как и до изменений. Единственная новая структура на схеме выделена зелёным: это Services, неизменяемый набор сервисов. Остальные структуры данных я не менял, потому что задача была про слои, а не про модель.",
        ),
        slide(
            "before",
            "1.2",
            "Граф вызовов до",
            f"""<div class="fig wide">{svg(GRAPHS / "before" / "modules.svg", (1664, 690))}</div>
<p class="legend"><i class="a"></i>действие<i class="c"></i>вычисление<i class="d"></i>данные<i class="l"></i>стрелка длиннее одного слоя. Число на серой стрелке: сколько вызовов. Граф всех {before["nodes"]} функций: <span class="mono">docs/graphs/before/functions.svg</span></p>""",
            "Это граф вызовов до изменений. Для читаемости функции сгруппированы по модулям, на стрелке число вызовов. Полный граф всех двухсот шестидесяти девяти функций лежит в репозитории. Цвет узла показывает категорию: оранжевый действие, зелёный вычисление, серый данные. Красные стрелки идут через один слой или больше. Их много: сервисы идут мимо слоя общих действий прямо в репозитории и вычисления, клиент и консоль знают про crypto.",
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
            "Слой это уровень абстракции: его можно понять, не читая нижний. Консоль разбирает команды. Клиент шифрует и ходит в API. API это край системы, там часы и токены. Сервисы читают данные, считают и сохраняют. Ниже общие действия и проверка доступа, затем репозитории, они единственное место, где меняется состояние. Дальше вычисления и конструкторы, и внизу данные. Всего на графе сто семьдесят два действия, шестьдесят шесть вычислений и тридцать одна единица данных. Действие это всё, что читает или меняет состояние, время, случайность или вывод.",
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
            "Несколько методов я не смог отнести к категории сразу. Репозиторные find и filter читают изменяемую таблицу, поэтому это действия, хотя сам отбор чистый и вынесен отдельно. Проверка токена называется проверкой, но записывает время последнего визита. Генерация идентификатора спрятана внутри данных, поэтому каждый конструктор неявно недетерминирован. Часы лежат рядом с чистыми данными. Метрики до: восемь слоёв, самая длинная стрелка идёт через семь слоёв, а длиннее одного слоя сто восемьдесят семь стрелок из пятисот десяти. Они выходят из шестидесяти одной функции.",
        ),
        slide(
            "changes1",
            "2.1",
            "Изменения 1 и 2",
            change(
                1,
                "Разбить calculations на пакет domain",
                "3. Минимальный интерфейс",
                "508 строк мешали поиск, права, ревизии, команду и представление. Репозиторий ради двух функций зависел от всего.",
                "from dotmage_lite.calculations import filter_where, find_where",
                "from dotmage_lite.domain.query import filter_where, find_where",
            )
            + change(
                2,
                "AccessService вместо auth.py и Api._request",
                "4. Удобные слои",
                "Проверка запроса жила в трёх местах, Api знал о репозиториях и правилах.",
                'actor, now = self._request(token, role="editor", scope=(app, env))',
                'actor, now = self.services.access.authorize(\n    token, role="editor", scope=(app, env))',
            ),
            "Первое изменение. В модуле calculations было пятьсот восемь строк, где смешаны поиск, права, ревизии, команда, обновления и представление. Репозиторий ради двух функций поиска зависел от всего модуля и при этом стоял над ним. Я разбил модуль на пакет domain, у каждой части узкий интерфейс. Это шаблон минимального интерфейса. Второе изменение. Проверка запроса была размазана по auth, calculations и приватному методу Api. Теперь это один сервис в слое сервисов, и Api просто просит у него актора и время запроса. Это шаблон удобных слоёв.",
        ),
        slide(
            "changes2",
            "2.2",
            "Изменения 3 и 4",
            change(
                3,
                "Собирать сервисы вне Api",
                "2. Барьер из абстракций",
                "Api строил 8 репозиториев и 8 сервисов. Теперь он видит один объект Services.",
                "accounts = AccountRepository(db)\nself.account_service = AccountService(\n    accounts, self.users, audit, tokens)\n# ещё семь сервисов",
                "self.services = build_services(\n    db, clock=clock, settings=settings, tokens=tokens)",
            )
            + change(
                4,
                "Клиент зовёт crypto только через Session",
                "2. Барьер из абстракций",
                "DotMage вызывал crypto и sha256 в семи местах, консоль лезла в crypto и client.api.",
                "redeem_hash=sha256_hash(redeem_secret),\nsealed_ak=crypto.seal_account_key(\n    self._session.account_key, redeem_secret)",
                "redeem_hash, sealed_ak = (\n    self._session.invitation(redeem_secret))",
            ),
            "Третье изменение. Api сам строил восемь репозиториев и восемь сервисов, то есть знал о каждом слое под собой. Теперь функция build_services собирает слой сервисов и возвращает один объект Services, а Api видит только его. Это барьер из абстракций. Четвёртое изменение. Клиент вызывал crypto и хеш в семи местах, а консоль лезла в crypto и через клиент в Api. Теперь знание о шифровании закрыто в Session: генерация ключа, запечатывание для приглашения, проверка хеша и перешифрование. Это тоже барьер из абстракций.",
        ),
        slide(
            "changes3",
            "2.3",
            "Изменения 5 и 6",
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
                "Значения по умолчанию заставляли Api импортировать settings и tokens снизу.",
                "clock: Callable[[], datetime] = utc_now,\nsettings: Settings = Settings(),\ntokens: TokenGenerator = TokenGenerator(),",
                "clock: Callable[[], datetime],\nsettings: Settings,\ntokens: TokenGenerator,",
            ),
            "Пятое изменение. Консоль сама создавала хранилище и Api. Теперь это делает функция create_api в корне композиции, консоль зависит только от неё и от клиента. Шестое изменение. У Api были значения по умолчанию для часов, настроек и генератора токенов, поэтому он импортировал settings и tokens с самого низа системы. Теперь они приходят из корня композиции, а обработчик Api делает две вещи: авторизует запрос и вызывает сервис. Это шаблон несложной реализации.",
        ),
        slide(
            "after",
            "3.1",
            "Граф вызовов после",
            f"""<div class="fig wide">{svg(GRAPHS / "after" / "modules.svg", (1664, 690))}</div>
<p class="legend"><i class="a"></i>действие<i class="c"></i>вычисление<i class="d"></i>данные<i class="l"></i>стрелка длиннее одного слоя. Репозитории, правила, конструкторы и шифрование лежат на одном слое под сервисами. Полный граф: <span class="mono">docs/graphs/after/functions.svg</span></p>""",
            "Это тот же граф после изменений. Слоёв стало шесть. Репозитории, правила предметной области, конструкторы и шифрование лежат на одном слое прямо под сервисами, и сервисы теперь не обходят промежуточный слой. Красных стрелок почти нет. Те, что остались, идут в основном от корня композиции bootstrap: он по определению видит все слои.",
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
<div class="removed"><p class="cap">устранены длинные стрелки</p>
<p>сервисы <span class="arrow">→</span> вычисления, репозитории, конструкторы: 141 стрелка стала короче</p>
<p>клиент <span class="arrow">→</span> <span class="mono">crypto</span>: 7 стрелок длиной 5</p>
<p>консоль <span class="arrow">→</span> <span class="mono">crypto</span>, <span class="mono">db</span>: до 7</p>
<p>API <span class="arrow">→</span> репозитории, настройки, токены</p></div>""",
            "Сравнение графов. Слоёв было восемь, стало шесть. Максимальная стрелка была семь, теперь пять, и только у корня композиции, а без него два. Стрелок длиннее одного слоя было сто восемьдесят семь, стало шестнадцать. Функций с такими стрелками было шестьдесят одна, стало одиннадцать. Устранены сто сорок одна стрелка от сервисов к вычислениям, репозиториям и конструкторам, семь стрелок от клиента к crypto, стрелки от консоли к crypto и базе, а также от API к репозиториям, настройкам и токенам.",
        ),
        slide(
            "left",
            "3.3",
            "Что осталось и чего метрика не показывает",
            """<ul class="list"><li><span class="mono">bootstrap.create_api</span> видит <span class="mono">db</span>, <span class="mono">settings</span>, <span class="mono">tokens</span>: 4 стрелки длиной 4–5. Корень композиции видит всё по определению.</li>
<li><span class="mono">Session</span> <span class="arrow">→</span> <span class="mono">crypto</span>: 8 стрелок длиной 2, закрытые барьером.</li>
<li><span class="mono">Console.do_init</span> <span class="arrow">→</span> <span class="mono">Api.init_account</span>: создание владельца минует клиента.</li>
<li><span class="mono">models._new_uuid</span> всё ещё прячет случайность в данных. Я не трогал.</li></ul>
<p class="note">Вторая метрика, где слои считаются из самого графа, не улучшилась: 256 → 258 длинных стрелок. Она наказывает любой вызов маленькой листовой функции вроде <span class="mono">required</span> и не отличает прыжок через слой от вспомогательной функции. Цифры выше опираются на слои, которые я задал явно.</p>""",
            "Что осталось длинным. Корень композиции видит базу, настройки и токены, это одна функция, и так и должно быть. Session зовёт crypto через два слоя, но это восемь стрелок, закрытых барьером. Консоль при создании владельца вызывает Api напрямую. И случайность в идентификаторах сущностей по-прежнему спрятана в данных, я это не трогал. Ещё одно ограничение. Если считать слои из самого графа, то есть высоту каждой функции, метрика не улучшилась: она наказывает любой вызов маленькой вспомогательной функции. Мои цифры опираются на слои, которые я задал явно, это честнее сказать сразу.",
        ),
        slide(
            "summary",
            "3.4",
            "Выводы",
            """<div class="three"><div class="box"><h3>Сопровождение</h3><p>Нет слоя, который все обходят. Смена шифрования затрагивает <span class="mono">Session</span>, а не семь методов клиента. Хранилище, часы и случайность выбираются в одной функции.</p></div>
<div class="box"><h3>Тестирование</h3><p><span class="mono">AccessService</span> и <span class="mono">Session</span> проверяются без Api и консоли. Систему с поддельными часами собирает строка <span class="mono">create_api(clock=...)</span>. Тестов 84 вместо 69, все проходят.</p></div>
<div class="box"><h3>Переиспользование</h3><p><span class="mono">domain.query</span> и <span class="mono">domain.envdiff</span> не тянут чужие правила. Клиентская логика отделена от серверной.</p></div></div>
<p class="note">Ветка <span class="mono">stratified-design</span>: каждое изменение отдельным коммитом. Граф строит <span class="mono">python3 -m tools.callgraph</span>.</p>""",
            "Выводы. Сопровождение: нет слоя, который все обходят, смена шифрования затрагивает один класс Session, а не семь методов клиента, а хранилище, часы и случайность выбираются в одной функции. Тестирование: access-сервис и Session проверяются без Api и консоли, систему с поддельными часами собирает одна строка. Тестов стало восемьдесят четыре вместо шестидесяти девяти, все проходят. Переиспользование: запросы и разбор env-файлов больше не тянут чужие правила, клиентская логика отделена от серверной. Спасибо, готов ответить на вопросы.",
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
    talk = "# Текст выступления (10 минут)\n\n" + "\n\n".join(
        f"## Слайд {number}. {item['title']}\n\n{item['notes']}" for number, item in enumerate(items, 1)
    )
    return page, talk + "\n"


if __name__ == "__main__":
    page, talk = build()
    (ROOT / "presentation" / "index.html").write_text(page)
    (ROOT / "presentation" / "talk.md").write_text(talk)
