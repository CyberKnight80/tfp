"""Build presentation/index.html and presentation/talk.md: python3 presentation/build.py"""

from __future__ import annotations

import html
import json
from pathlib import Path

from deck import NBSP, code, page, svg, talk
from notes import NOTES, QUESTIONS

ROOT = Path(__file__).resolve().parent.parent
GRAPHS = ROOT / "docs" / "graphs"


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
<p class="legend">Перепрыгивают слой или больше (оранжевые и красные линии): 187 из 510 стрелок. Все {before["nodes"]} функций.</p>""",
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
            f"""<table class="plain"><tr><th style="width:620px">Метод</th><th style="width:200px">Категория</th><th>Почему</th></tr>
<tr><td class="mono">Repository.find, filter</td><td>действие</td><td>читают изменяемую таблицу, хотя сам поиск по условию чистая функция</td></tr>
<tr><td class="mono">auth.require_device_token</td><td>действие</td><td>называется проверкой, но пишет last_seen</td></tr>
<tr><td class="mono">models._new_uuid</td><td>действие</td><td>случайность спрятана в данных</td></tr>
<tr><td class="mono">settings.utc_now</td><td>действие</td><td>часы лежат рядом с чистыми данными</td></tr>
<tr><td class="mono">Api._request</td><td>действие</td><td>часы, проверка и запись last_seen</td></tr></table>
<div class="stats"><div><p class="big">{before["layers"]}</p><p class="cap">слоёв</p></div><div><p class="big">{before["max_arrow"]}</p><p class="cap">самая длинная стрелка, в слоях</p></div>
<div><p class="big">{before["long_arrows"]}</p><p class="cap">стрелок перепрыгивают слой, из {before["arrows"]}</p></div><div><p class="big">{before["functions_with_long_arrows"]}</p><p class="cap">функций, из которых они идут</p></div></div>""",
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
<p class="legend">Перепрыгивают слой или больше (оранжевые и красные линии): 16 из 516 стрелок. Все {after["nodes"]} функций.</p>""",
        ),
        slide(
            "compare",
            "3.2",
            "Сравнение графов",
            f"""<table class="plain"><tr><th style="width:780px">Показатель</th><th class="r" style="width:180px">До</th><th class="r" style="width:180px">После</th><th></th></tr>
<tr><td>Слоёв</td><td class="r">{before["layers"]}</td><td class="r">{after["layers"]}</td><td></td></tr>
<tr><td>Максимальная длина стрелки</td><td class="r">{before["max_arrow"]}</td><td class="r">{after["max_arrow"]}</td><td class="muted">только у create_api, остальные ≤ 2</td></tr>
<tr><td>Стрелок, перепрыгивающих слой</td><td class="r">{before["long_arrows"]}</td><td class="r">{after["long_arrows"]}</td><td></td></tr>
<tr><td>Функций, из которых они идут</td><td class="r">{before["functions_with_long_arrows"]}</td><td class="r">{after["functions_with_long_arrows"]}</td><td></td></tr>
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
<p class="note">Слои заданы мной. Если выводить слои из самого графа, улучшения нет: длинных стрелок столько же. Мои слои отвечают на другой вопрос: кто кого вправе вызывать.</p>""",
        ),
        slide(
            "summary",
            "3.4",
            "Выводы",
            """<div class="three"><div class="box"><h3>Сопровождение</h3><p>Нет слоя, который все обходят. Смена шифрования затрагивает <span class="mono">Session</span>, а не четыре метода клиента. Хранилище, часы и случайность выбираются в одной функции.</p></div>
<div class="box"><h3>Тестирование</h3><p><span class="mono">AccessService</span> и <span class="mono">Session</span> проверяются без Api и консоли. Систему с поддельными часами собирает строка <span class="mono">create_api(clock=...)</span>. Тестов 87 вместо 63, все проходят.</p></div>
<div class="box"><h3>Переиспользование</h3><p><span class="mono">domain.query</span> и <span class="mono">domain.envdiff</span> не тянут чужие правила. Клиентская логика отделена от серверной.</p></div></div>""",
        ),
    ]


def build() -> tuple[str, str]:
    items = slides()
    page_html = page("Применение стратифицированного дизайна", "\n".join(item["html"] for item in items))
    return page_html, talk(items, QUESTIONS, minutes=5)


if __name__ == "__main__":
    page, talk = build()
    (ROOT / "presentation" / "index.html").write_text(page)
    (ROOT / "presentation" / "talk.md").write_text(talk)
