# 1. Исходное состояние

## Назначение кода

dotMage — self-hosted менеджер `.env`-секретов со сквозным шифрованием: сервер хранит только
зашифрованные блобы, а шифрует и расшифровывает клиент. Исходный сервер написан на
FastAPI + SQLAlchemy + SQLite. В этом репозитории его предметная логика перенесена в консольное
приложение с данными в памяти (см. README, «Откуда код»).

## Связи данных

```mermaid
erDiagram
    Account ||--o{ App : "account_id"
    Account ||--o{ User : "account_id"
    Account ||--o{ Device : "account_id"
    Account ||--o{ Invitation : "account_id"
    Account ||--o{ AuditLog : "account_id"
    App ||--o{ Environment : "app_id"
    Environment ||--o{ Revision : "environment_id"
    Device ||--o{ Revision : "device_id"
    User ||--o{ Device : "user_id"
    User ||--o{ Invitation : "created_by"
```

* Сущности — **изменяемые** объекты (`@dataclass(eq=False)`), связаны внешними ключами (`*_id`).
* Одной сущности соответствует ровно один объект: репозиторий при каждом поиске отдаёт тот же
  экземпляр (аналог identity map в ORM). Изменение через любую ссылку видно всем.
* `Environment.latest_rev` — **денормализованное** поле: оно дублирует максимум
  `Revision.rev_number` и поддерживается вручную в `push` и `rollback`.
* `Account` — единственная запись; её поля `current_key_gen` и `rotation_new_gen` влияют на
  поведение почти всех операций записи.

## Связи методов (пример: `set shop prod KEY=V`)

```mermaid
flowchart TD
    CLI["Console.do_set"] --> SET["DotMage.set"]
    SET --> PULL["DotMage.pull"] --> AGR["Api.get_revision"]
    AGR --> RDT["require_device_token"] --> DR1[("DeviceRepository")]
    AGR --> CDS["check_device_scope"]
    AGR --> RSG["RevisionService.get_revision"] --> RE["_resolve_env"] --> AR[("App/EnvRepository")]
    RSG --> RR1[("RevisionRepository")]
    RSG --> AL1["AuditRepository.log"] --> DR2[("db.devices — скрытое чтение user_id")]
    SET --> PUSH["DotMage.push"] --> LR["_latest_rev → Api.list_envs → AppService.list_envs"]
    PUSH --> ENC["Session.encrypt"]
    PUSH --> APR["Api.push_revision"] --> RDT
    APR --> RED["require_editor → acting_user"] --> UR[("UserRepository")]
    APR --> RSP["RevisionService.push"] --> GR["_guard_rotation"] --> ACR[("AccountRepository.get_account")]
    RSP --> AR
    RSP --> RR2[("RevisionRepository.create")]
    RSP --> MUT["environment.latest_rev = …<br/>app.updated_at = …"]
    RSP --> AL2["AuditRepository.log"]
```

Слои: **Console → DotMage (клиент) → Api (маршруты) → auth (проверки) → *Service → *Repository → InMemoryDB**.
Каждый сервис получает в конструкторе 4–6 репозиториев и сам решает, что из них прочитать и что
записать. Поэтому по сигнатуре метода нельзя понять, от чего он зависит и что изменит.

## Неявные входы и выходы ключевых методов

Обозначения: **вход** — данные, которые метод получает не через аргументы; **выход** — эффекты,
которые не попадают в возвращаемое значение.

### `RevisionService.push(device, app_name, env_name, *, blob, content_hash, parent_rev) -> dict`

| Неявные входы | Неявные выходы |
|---|---|
| `datetime.now()` — текущее время | `revision_repo.create(rev)` — запись в таблицу ревизий |
| `account_repo.get_account()` — глобальное состояние ротации и поколения ключа | `environment.latest_rev = …`, `environment.updated_at = …` — мутация общего объекта |
| состояние `app_repo` / `env_repo` (поиск по имени) | `app.updated_at = …` — мутация общего объекта |
| `environment.latest_rev` — разделяемое изменяемое поле | `audit_repo.log(...)` — запись в журнал |
| `uuid4()` в значении по умолчанию `Revision.id` | исключения `RotationInProgressError`, `AppOrEnvNotFoundError`, `RevisionConflictError` |
| `device.user_id`, который `AuditRepository.log` сам ищет в `db.devices` | |

Сюда же смешаны вычисления: проверка конфликта `parent_rev != latest_rev`, номер новой ревизии
`latest_rev + 1`, правило `parent_rev if parent_rev > 0 else None`, форматирование ответа.

### `RevisionService.rollback(...)` и `RevisionService.get_revision(...)`

Те же неявные входы (`now`, `get_account()`, репозитории). Логика создания новой ревизии
дублирует `push`. `get_revision` — чтение, но с неявным выходом: каждый pull пишет событие в аудит.
Разбор `"last" | int` и проверка «0 — ревизий нет» спрятаны внутри действия.

### `UserService._valid_invitation(invitation_id, redeem_secret)` / `redeem` / `complete`

| Неявные входы | Неявные выходы |
|---|---|
| `datetime.now()` внутри проверки срока | `invitation.status = "redeeming"/"used"`, `invitation.expires_at = …`, `invitation.sealed_ak = None` — мутации |
| `invitation_repo`, `user_repo`, `account_repo.get_account()` | `user_repo.create`, `device_repo.create` |
| `secrets.token_hex` в `generate_device_token()` | `audit_repo.log(...)` |
| `self.settings.token_ttl_seconds` | |

Без подмены часов срок приглашения проверить тестом нельзя: время берётся внутри метода.

### `UserService.remove_user(device, user_id)` и `change_role`

Неявные входы: `now`, список пользователей и устройств из репозиториев.
Неявные выходы: мутации `target.status`, `target.removed_at`, `target.role`, `dev.revoked_at` в цикле,
запись в аудит. Правило «нельзя убрать последнего владельца» (`_other_active_owner_exists`)
читает репозиторий, хотя по сути это функция от списка пользователей.

### `RotationService.begin / put_blob / complete`

Неявные входы: `get_account()`, `now`, обход всех ревизий для подсчёта устаревших.
Неявные выходы: мутации `account.rotation_new_gen`, `account.current_key_gen`, `revision.blob`,
`revision.key_gen`, `user.key_gen`; запись в аудит. Логика выбора пользователя-ротатора
(`device.user_id` или первый владелец) повторена третий раз: после `auth.acting_user` и
`UserService._acting_user`.

### `require_device_token(raw_token, device_repo) -> Device`

Проверка токена (хеш, отзыв, срок) — это вычисление, но внутри стоит `datetime.now()` и
неявный выход `device.last_seen_at = now`: мутация при **проверке доступа**.

### `AuditRepository.log(...)`

Если `user_id` не передан, сам ищет устройство в `db.devices`: скрытое чтение. Если не передано
`created_at`, сам вызывает `datetime.now()`.

### Клиент: `DotMage.set / unset / rotate`

`set` мутирует словарь, полученный из `pull` (`current.update(updates)`), `unset` — через
`current.pop`. `rotate` перемешивает генерацию ключа (случайность), сетевые вызовы, перешифрование
(вычисление) и мутацию сессии `Session.set_key`.

## Итог анализа

1. **Время, случайность и настройки** читаются внутри бизнес-методов, поэтому они недетерминированы
   и плохо тестируются.
2. **Глобальное состояние** (`get_account()`, `db.devices` в `AuditRepository.log`) читается в обход
   аргументов.
3. **Мутации разделяемых объектов** разбросаны по сервисам. Кто и когда меняет `Environment`,
   `Device`, `User`, видно только при чтении всего кода.
4. **Вычисления смешаны с действиями:** проверки конфликтов, сроков, ролей и форматирование ответов
   нельзя переиспользовать или протестировать отдельно.
5. **Дублирование:** две разные `_parse_ttl` (одна возвращает `int` секунд через регулярное
   выражение, другая `timedelta` через `endswith`), три копии поиска «действующего пользователя»,
   три копии поиска «приложение + окружение», две копии создания ревизии.
