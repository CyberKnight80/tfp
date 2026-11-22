# Стратифицированный дизайн: состояние «до»

Исходный код — результат прошлого семинара (`2b6438e`). Граф строит `tools/callgraph`:

```bash
python3 -m tools.callgraph dotmage_lite docs/graphs/before/layers.json docs/graphs/before
```

Файлы: [`functions.svg`](graphs/before/functions.svg) (все 269 функций и классов),
[`modules.svg`](graphs/before/modules.svg) (по модулям, на стрелке — число вызовов),
[`layers.json`](graphs/before/layers.json) (слои и категории), `metrics.json` (цифры).
Красная стрелка — длиннее одного слоя, серая — на соседний слой или внутри слоя.

## Слои

Слой — уровень абстракции: что можно понять, не открывая нижний слой.

| № | Слой | Назначение | Модули |
|---|---|---|---|
| 8 | Консоль | разбор команд, вывод | `cli` |
| 7 | Клиент SDK | шифрование и сценарии «push/pull/rotate» поверх API | `client` |
| 6 | API | край системы: часы, генератор токенов, аутентификация запроса | `api` |
| 5 | Сервисы | бизнес-операции: прочитать, посчитать, сохранить | `services/*` |
| 4 | Общие действия и защита | то, что делят сервисы: поиск по именам, выдача устройства, токен и роль | `services.common`, `auth` |
| 3 | Репозитории | единственное место изменения состояния | `repositories` |
| 2 | Вычисления и конструкторы | чистая логика, шифрование, `.env`, токены | `calculations`, `constructors`, `crypto`, `dotenv`, `tokens` |
| 1 | Данные | сущности, хранилище, настройки | `models`, `db`, `settings` |

## Категории кода

* **действие** — читает или меняет состояние, время, случайность, вывод: `cli`, `client`, `api`, `services`,
  `auth`, `repositories`, `utc_now`, генераторы токенов, `_seal`, `encrypt_blob`;
* **вычисление** — результат зависит только от аргументов: `calculations`, `dotenv`, остальной `crypto`, `sha256_hash`;
* **данные** — структуры и конструкторы: `models`, `constructors`, `db`, `Settings`, `TokenGenerator`, исключения.

Всего: 172 действия, 66 вычислений, 31 данных.

## Спорные методы

| Метод | Решение | Почему |
|---|---|---|
| `Repository.find / filter` | действие, слой 3 | читают изменяемую таблицу, хотя сам отбор — чистый `find_where` |
| `auth.require_device_token` | действие, слой 4 | называется проверкой, но пишет `last_seen` через `save` |
| `models._new_uuid` | действие, слой 1 | случайность спрятана в данных: каждый конструктор неявно недетерминирован |
| `settings.utc_now` | действие, слой 1 | читает часы, но лежит рядом с чистыми данными |
| `Session.encrypt` | данные (`Session`) / действие внутри | сам `Session` неизменяем, но шифрование берёт случайный nonce |
| `tokens.sha256_hash` | вычисление в «модуле действий» | модуль смешивает хеш и генераторы случайности |
| `cli._pairs`, `cli._short` | вычисление в слое консоли | чистый разбор строк среди вывода |
| `InMemoryDB` | данные, слой 1 | только словари, но их изменяют репозитории |
| `Api._request` | действие, слой 6 | читает часы, вызывает `auth` и пишет `last_seen` |

## Структуры данных (до)

```mermaid
classDiagram
    class Account { id; bootstrap_secret_hash; bootstrap_used; current_key_gen; rotation_new_gen; created_at }
    class App { id; account_id; name; created_at; updated_at }
    class Environment { id; app_id; name; latest_rev; protected; created_at; updated_at }
    class Revision { id; environment_id; rev_number; blob; content_hash; parent_rev; rollback_of; key_gen; device_id; created_at }
    class Device { id; account_id; user_id; name; token_hash; refresh_hash; token_expires_at; last_seen_at; revoked_at; allowed_app; allowed_env }
    class User { id; account_id; name; role; status; key_gen; removed_at; created_at }
    class Invitation { id; account_id; created_by; name; role; status; redeem_hash; sealed_ak; key_gen; expires_at }
    class AuditLog { id; account_id; device_id; user_id; action; app_name; env_name; rev_number; meta; created_at }
    class Actor { account_id; device_id; user_id }
    class Session { account_key; key_gen }
    class InMemoryDB { accounts; apps; environments; revisions; devices; users; invitations; audit_log }
    Account "1" --> "*" App
    Account "1" --> "*" User
    Account "1" --> "*" Device
    Account "1" --> "*" Invitation
    Account "1" --> "*" AuditLog
    App "1" --> "*" Environment
    Environment "1" --> "*" Revision
    Device "1" --> "*" Revision : pushed by
    User "1" --> "*" Device
    User "1" --> "*" Invitation : created_by
    Device "1" --> "*" AuditLog
    Device ..> Actor : actor_of
    InMemoryDB o-- Account
    InMemoryDB o-- App
    InMemoryDB o-- Environment
    InMemoryDB o-- Revision
    InMemoryDB o-- Device
    InMemoryDB o-- User
    InMemoryDB o-- Invitation
    InMemoryDB o-- AuditLog
```

## Что видно на графе

| Показатель | Значение |
|---|---|
| Слоёв | 8 |
| Стрелок всего | 510 |
| Максимальная длина стрелки | 7 (`Console.__init__` → `InMemoryDB`) |
| Стрелок длиннее 1 | 187 |
| Функций с такими стрелками | 61 |
| Функций, которые напрямую зовут два нижних слоя через ≥1 слой | 56 |
| Стрелок вверх | 0 |

Откуда длинные стрелки (из слоя → в слой):

* сервисы → вычисления: 59, → репозитории: 52, → конструкторы: 30. Слой 4 («общие действия») почти никто не использует, сервисы идут мимо него;
* `client` → `crypto`, `dotenv`, `calculations`: клиент знает детали шифрования и разбора `.env`, хотя ему нужен один шаг «зашифровать/расшифровать»;
* `cli` → `api`, `crypto`, `db`: консоль минует клиента и сама собирает `Api(InMemoryDB())`;
* `api` → `repositories`, `settings`, `tokens`: край системы лезет в хранилище напрямую.

Те же метрики, но слои считаются из самого графа (высота функции = 1 + высота самой высокой вызываемой):
11 слоёв, максимальная стрелка 10, 256 длинных стрелок, 90 функций. Это независимая от моей разметки проверка.
