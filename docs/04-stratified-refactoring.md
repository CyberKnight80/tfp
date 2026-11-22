# Стратифицированный дизайн: изменения и сравнение

Состояние «до» описано в [03-stratified-analysis.md](03-stratified-analysis.md).
Графы после изменений: [`functions.svg`](graphs/after/functions.svg), [`modules.svg`](graphs/after/modules.svg),
слои — [`layers.json`](graphs/after/layers.json). Пересобрать:

```bash
python3 -m tools.callgraph dotmage_lite docs/graphs/after/layers.json docs/graphs/after
```

## Слои «после»

| № | Слой | Модули |
|---|---|---|
| 6 | Консоль и сборка | `cli`, `bootstrap` |
| 5 | Клиент SDK | `client.DotMage` |
| 4 | API и инструменты клиента | `api`, `client.Session`, `domain.envdiff`, `dotenv` |
| 3 | Сервисы | `services/*` (включая `AccessService` и `common`) |
| 2 | Правила, хранение, шифрование | `repositories`, `domain/*`, `constructors`, `tokens`, `crypto` |
| 1 | Данные и хранилище | `models`, `db`, `settings` |

Репозитории, правила предметной области и конструкторы теперь лежат на одном слое прямо под сервисами:
ни одно из них не вызывает другое «сверху вниз», потому что `repositories` зависит только от `domain.query`.

## Изменения

| № | Коммит | Шаблон | Мотив |
|---|---|---|---|
| 1 | Split calculations into domain modules | 3. Минимальный интерфейс | `calculations.py` (508 строк) смешивал поиск, права, ревизии, команду, обновления, представление и клиентскую логику. Репозиторий ради двух функций поиска зависел от всего модуля и стоял над ним |
| 2 | AccessService replaces the auth guards and `Api._request` | 4. Удобные слои | Проверка запроса жила в `auth.py`, `calculations` и приватном методе `Api`, поэтому `Api` знал о репозиториях и правилах. Слой «общие действия и защита» обходили 52 вызова сервисов |
| 3 | Build the service layer outside Api | 2. Барьер из абстракций | `Api.__init__` собирал 8 репозиториев и 9 сервисов. Теперь `Api` видит один объект `Services` |
| 4 | Client talks to crypto only through Session | 2. Барьер из абстракций | `DotMage` звал `crypto`, `sha256` и генератор ключей в 6 местах, консоль лезла в `crypto` и `client.api`. Знание о шифровании закрыто в `Session` |
| 5 | Composition root for the console | 4. Удобные слои | Консоль сама создавала `InMemoryDB` и `Api`. Выбор хранилища теперь в одной функции |
| 6 | Api gets its clock, settings and tokens from the composition root | 1. Несложная реализация | Значения по умолчанию заставляли `Api` импортировать `settings` и `tokens` с самого низа. Теперь обработчик — это «авторизовать и вызвать сервис» |

### Код до и после

Изменение 2, `Api.push_revision`:

```python
# before: Api knows how a request is checked
actor, now = self._request(token, role="editor", scope=(app, env))

# after: one call to the service layer
actor, now = self.services.access.authorize(token, role="editor", scope=(app, env))
```

Изменение 3, `Api.__init__`:

```python
# before
accounts, apps, envs = AccountRepository(db), AppRepository(db), EnvironmentRepository(db)
...
self.account_service = AccountService(accounts, self.users, audit, tokens)
# eight more services

# after
self.services = build_services(db, clock=clock, settings=settings, tokens=tokens)
```

Изменение 4, `DotMage.invite`:

```python
# before
redeem_hash=sha256_hash(redeem_secret),
sealed_ak=crypto.seal_account_key(self._session.account_key, redeem_secret),

# after
redeem_hash, sealed_ak = self._session.invitation(redeem_secret)
```

## Структуры данных (после)

Сущности предметной области не менялись, диаграмма из [03](03-stratified-analysis.md) остаётся верной.
Добавилась одна структура: `Services` — неизменяемый набор сервисов, который строит `build_services`.

```mermaid
classDiagram
    class Services { access; account; auth; app; revision; device; user; rotation; audit }
    class Api { services; clock }
    Api --> Services
    Services o-- AccessService
    Services o-- AccountService
    Services o-- AuthService
    Services o-- AppService
    Services o-- RevisionService
    Services o-- DeviceService
    Services o-- UserService
    Services o-- RotationService
    Services o-- AuditService
```

## Сравнение графов

| Показатель | До | После |
|---|---|---|
| Слоёв | 8 | 6 |
| Функций и классов на графе | 269 | 278 |
| Стрелок | 510 | 516 |
| Максимальная длина стрелки | 7 | 5 (только `bootstrap`; без него 2) |
| Стрелок длиннее 1 | 187 | 16 |
| Функций с такими стрелками | 61 | 11 |
| Функций, которые через ≥1 слой зовут два нижних слоя | 56 | 10 |
| Стрелок вверх | 0 | 0 |

Устранённые длинные стрелки (из слоя → в слой, «до»):

* сервисы → `calculations`, `repositories`, `constructors`: 59 + 52 + 30 стрелок длиной 2–3 стали длиной 1;
* `client` → `crypto`: 7 стрелок длиной 5, теперь они ведут в `Session`;
* `cli` → `crypto`, `db`, `Api.__init__`: длиной до 7, теперь ведёт в `bootstrap` и `client`;
* `api` → `repositories`, `settings`, `tokens`: длиной 2–5, остался один вызов `build_services`.

Что осталось длинным:

* `bootstrap.create_api` → `db`, `settings`, `tokens`: 4 стрелки длиной 4–5. Корень композиции по определению видит всё, это одна функция;
* `Session` → `crypto`, `domain.envdiff` → `crypto.content_hash`: 8 стрелок длиной 2, закрытые барьером;
* `cli.Console.do_init` → `Api.init_account`: 1 стрелка длиной 2, создание владельца минует клиент;
* `AccountService.init_account` и `UserService.complete` создают `Actor` из `models`: 2 стрелки длиной 2.

### Проверка без ручных слоёв

Слои в таблице выше заданы мной в `layers.json`, и результат от них зависит. Поэтому те же графы проверены двумя способами, где слои выводятся из самого графа (оба считает `tools/callgraph`):

| Способ | Длинных стрелок до → после | Функций с ними до → после |
|---|---|---|
| высота функции = 1 + высота самой высокой вызываемой | 256 → 258 | 90 → 92 |
| «функция без вызовов стоит сразу под тем, кто её вызывает», остальные по высоте | 200 → 200 | 81 → 83 |

Улучшения нет. Эти метрики наказывают любой вызов маленькой листовой функции вроде `required` и считают глубину цепочек вызовов, а рефакторинг менял другое: кто кого вправе вызывать. Для полноты: на уровне модулей (узел = модуль) длинных стрелок по правилу «лист под вызывающим» 37 → 49, потому что после разбиения модулей стало больше (22 → 31), а не потому что связи ухудшились. Вывод для защиты: заявленные 187 → 16 верны для заданных слоёв, а объективная метрика, не зависящая от моей разметки, их не подтверждает.

## Выводы

* **Сопровождение.** Нет слоя, который все обходят: сервисы видят ровно репозитории, правила и конструкторы. Изменение формата ключей или шифрования затрагивает `Session`, а не четыре метода клиента. Выбор хранилища, часов и случайности — одна функция `create_api`.
* **Тестирование.** `AccessService` и `Session` тестируются без `Api` и консоли (`test_access_service.py`, `test_session.py`). `build_services` и `create_api` позволяют собрать систему с поддельными часами и токенами одной строкой. Модули `domain/*` тестируются без базы, как и раньше.
* **Переиспользование.** `domain.query` и `domain.envdiff` не тянут за собой чужие правила. Клиентская логика больше не лежит в серверной части `domain`: `envdiff` можно взять отдельно.
