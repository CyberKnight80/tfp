# 2. Применение техник

Шаги совпадают с коммитами в истории:

| Коммит | Шаг |
|---|---|
| `040580f` | исходное состояние |
| `1e3dc4b` | тесты-характеристики (24 теста, дальше не меняются) |
| `5a4d1f6` | анализ исходного состояния (`docs/01-initial-state.md`) |
| `c5d74b4` | **выделение вычислений** |
| `3f7189a` | **улучшение действий:** данные через аргументы, сигнатуры |
| `3904eec` | исправление `iso()` — следствие выделения вычислений |
| `593fd38` | **выделение конструкторов** |
| `37066e3` | **копирование при записи** |
| `5a1216d` | **обобщение** |

## 2.1. Выделение вычислений

**Что сделано.** Из сервисов, проверок доступа и клиента вынесены чистые функции в `calculations.py`.
Неявный вход «текущее время» заменён аргументом `now`.

**Пример — `RevisionService.push`.** До (`040580f`):

```python
def push(self, device, app_name, env_name, *, blob, content_hash, parent_rev) -> dict:
    current_gen = self._guard_rotation()            # скрыто читает account_repo
    app = self.app_repo.get_by_account_and_name(device.account_id, app_name)
    if app is None:
        raise AppOrEnvNotFoundError()
    environment = self.env_repo.get_by_app_and_name(app.id, env_name)
    if environment is None:
        raise AppOrEnvNotFoundError()
    if parent_rev != environment.latest_rev:         # вычисление
        raise RevisionConflictError(environment.latest_rev, parent_rev)
    now = datetime.now(timezone.utc)                 # неявный вход
    new_rev_number = environment.latest_rev + 1      # вычисление
    rev = Revision(..., parent_rev=parent_rev if parent_rev > 0 else None, ...)
    self.revision_repo.create(rev)
    environment.latest_rev = new_rev_number          # мутация общего объекта
    environment.updated_at = now
    app.updated_at = now
    self.audit_repo.log(AuditAction.PUSH, device.account_id, device.id, ...)
    return {"rev_number": new_rev_number, "created_at": now.isoformat() + "Z", ...}
```

После выделения вычислений вся логика решений — в функциях без побочных эффектов:

```python
def writable_key_gen(account: Account | None) -> int:
    if account is None:
        return 1
    if account.rotation_new_gen is not None:
        raise RotationInProgressError()
    return account.current_key_gen

def next_rev_number(latest_rev: int, parent_rev: int) -> int:
    if parent_rev != latest_rev:
        raise RevisionConflictError(latest_rev, parent_rev)
    return latest_rev + 1
```

**Пример — неявный вход «время».** До: `_valid_invitation` сама вызывала `datetime.now()`, поэтому срок
приглашения нельзя было проверить тестом без подмены стандартной библиотеки. После:

```python
def check_invitation(invitation: Invitation | None, redeem_secret: str, now: datetime) -> Invitation:
    if invitation is None or not is_pending(invitation):
        raise InvitationInvalidError()
    if invitation.expires_at < now:
        raise InvitationInvalidError()
    if sha256_hash(redeem_secret) != invitation.redeem_hash:
        raise InvitationInvalidError()
    return invitation
```

```python
def test_invitation_expiry_is_testable_with_explicit_now(self):
    inv = self.invitation()
    self.assertEqual(calc.invitation_status(inv, NOW), "pending")
    self.assertEqual(calc.invitation_status(inv, NOW + timedelta(hours=2)), "expired")
```

Всего выделено 53 функции: проверки ревизий, токенов, ролей, приглашений, ротации, фильтрация
аудита (уехала из репозитория), представление `*_to_dict`, `merge_env` / `without_keys` (клиентский
`set` больше не мутирует словарь из `pull`).

**Почему так лучше.**

* Вычисление зависит только от аргументов. Его можно проверить за миллисекунды без базы и
  подготовки (`tests/test_calculations.py`), переиспользовать и понять, не читая остальной код.
* Действие стало коротким: по нему видно, *что* оно читает и *что* меняет. Решения принимаются
  в вычислениях.
* Побочный эффект: форматирование времени оказалось в одном месте (`iso`), и тест на
  подменяемых часах показал ошибку из исходного кода. `now.isoformat() + "Z"` для времени
  с часовым поясом даёт `…+00:00Z`. Исправление — одна функция вместо 25 копий (`3904eec`).

## 2.2. Улучшение структуры действий: аргументы и сигнатуры

| Было | Стало | Что изменилось |
|---|---|---|
| `push(device, app, env, *, blob, content_hash, parent_rev)` | `push(actor, app, env, *, blob, content_hash, parent_rev, now)` | время — аргумент; вместо всего `Device` (хеши токенов, срок, область) — `Actor(account_id, device_id, user_id)` |
| `AuditRepository.log(action, account_id, device_id=None, …, created_at=None, user_id=None)` с поиском `user_id` в `db.devices` и `datetime.now()` по умолчанию | `audit_event(action, actor, *, now, …)` + `audit.save(event)` | ни скрытого чтения, ни скрытых часов |
| `generate_device_token()` внутри сервисов | `TokenGenerator` в конструкторе | случайность — явная зависимость |
| `self.settings.token_ttl_seconds`, глобальные `get_settings()` / `get_db()` с `lru_cache` | `token_ttl: timedelta` в конструкторе, `InMemoryDB` создаётся на краю | нет глобального состояния |
| `require_device_token(token, repo)` с `datetime.now()` внутри | `require_device_token(token, devices, now)` | время приходит снаружи |

Часы читаются ровно в одном месте — `settings.utc_now`, внедрённом в `Api`. Было 26 вызовов
`datetime.now()`. Теперь сценарии со временем проверяются подменой часов (`tests/test_time.py`):

```python
self.clock.advance(minutes=59); self.alice.list_apps()      # токен ещё жив
self.clock.advance(minutes=2)
with self.assertRaises(TokenExpiredError):
    self.alice.list_apps()
```

**Почему так лучше.** Сигнатура метода стала честной: по ней видно всё, от чего метод зависит.
Узкий `Actor` вместо `Device` не даёт сервису случайно опереться на детали токена. Он отделяет
«кто вызывает» (решает `Api`) от «что сделать» (решает сервис).

## 2.3. Выделение конструкторов

Сервисы собирали `Revision(...)`, `Device(...)`, `AuditLog(...)` прямо в коде, и правила
дублировались. Теперь все новые сущности строятся в `constructors.py`:

```python
def rollback_revision(env: Environment, source: Revision, actor: Actor, *, now: datetime) -> Revision:
    """A copy of `source` placed on top of `env` (history is never rewritten)."""
    return Revision(environment_id=env.id, rev_number=env.latest_rev + 1, blob=source.blob,
                    content_hash=source.content_hash, parent_rev=env.latest_rev,
                    device_id=actor.device_id, rollback_of=source.rev_number,
                    key_gen=source.key_gen, created_at=now)
```

`pushed_revision`, `new_device`, `enrollment_device`, `ci_device`, `new_invitation`, `audit_event` и др.
У моделей убраны значения по умолчанию `created_at = datetime.now()`.

**Почему так лучше.** Правило создания сущности записано один раз и проверяется отдельно
(`tests/test_constructors.py`). Пример пользы: `meta` в аудите собиралась f-строкой
`f'{{"name": "{name}"}}'` и ломалась на имени с кавычкой. В конструкторе теперь `json.dumps`.

## 2.4. Копирование при записи (copy-on-write)

Все сущности стали `@dataclass(frozen=True)`. Каждое изменение «на месте» (было 24 присваивания
атрибутов в сервисах) заменено на «новая версия → `save`». До:

```python
target.status = "removed"
target.removed_at = now
revoked = 0
for dev in self.device_repo.list_by_account(account.id):
    if dev.user_id == target.id and dev.revoked_at is None:
        dev.revoked_at = now
        revoked += 1
```

После:

```python
self.users.save(removed(target, now))
to_revoke = devices_to_revoke(self.devices.filter(account_id=account.id), target.id)
for dev in to_revoke:
    self.devices.save(revoked(dev, now))
```

где `removed`, `revoked` — вычисления, возвращающие новое значение:

```python
def revoked(device: Device, now: datetime) -> Device:
    return replace(device, revoked_at=now)
```

**Как COW обеспечивает неизменяемость.** Старое значение никто не меняет, поэтому любой
полученный объект — стабильный снимок. Его можно безопасно передать в вычисление, закешировать,
сравнить с новым. В исходном коде действовал принцип «одна сущность — один разделяемый объект»
(как identity map в ORM): `environment.latest_rev = …` в `push` мгновенно меняло объект у всех, кто
держал на него ссылку. Теперь состояние меняется в одном месте — `Repository.save`, и это видно по коду.
`frozen=True` ловит случайные мутации сам: при переходе на COW упали ровно два теста, которые
меняли объекты напрямую.

```python
(env_before,) = api.db.environments.values()
alice.push("shop", "prod", {"A": "1"})
(env_after,) = api.db.environments.values()
assert env_before.latest_rev == 0 and env_after.latest_rev == 1   # снимок не изменился
```

## 2.5. Обобщение

| Было | Стало |
|---|---|
| 8 классов репозиториев с `get_by_account_and_name`, `get_by_app_and_name`, `list_by_account`… (248 строк) | `Repository[T]` с `find(**criteria)` / `filter(order_by, **criteria)` (106 строк вместе со специальными запросами) |
| 2 разные `_parse_ttl`: одна возвращает `int` секунд через регулярное выражение (`"2 h"` можно, `"2H"` нельзя), другая — `timedelta` через `endswith` (`"2H"` можно, `"2 h"` нельзя) | одна `parse_ttl`, понимает оба формата |
| 3 копии поиска «от чьего имени действует устройство» | `acting_user(user_id, users)` |
| 3 копии поиска «приложение + окружение» (`_resolve_env`, inline в `push`, inline в `put_blob`) | `resolve_env(...)` |
| 12 блоков `x = repo.get(...); if x is None: raise …` | `required(value, error)` |
| 4 места выдачи токенов устройству | `issue_device(tokens, devices, build)` — функция высшего порядка, `build` — любой конструктор (`new_device`, `ci_device`) |
| одинаковые хвосты `push` и `rollback` | `RevisionService._append` |
| «часы → токен → роль → область» в каждом из 23 обработчиков `Api`, которым нужен токен | `Api._request(token, role=…, scope=…)` |

**Почему обобщение повышает переиспользуемость.** Обобщённая функция параметризуется тем, чем
различались копии: критериями поиска, конструктором устройства, ролью. Новый сценарий
(например, ещё один вид токена) — это новый аргумент, а не новая копия. Расхождения между копиями
(как с двумя `_parse_ttl`) исчезают вместе с копиями.

## 2.6. Структура методов до и после

```mermaid
flowchart LR
    subgraph before["До"]
        direction TB
        A1["Api-маршрут"] --> S1["Service.push"]
        S1 -->|"datetime.now()"| T1(("часы"))
        S1 --> R1[("account_repo")]
        S1 --> R2[("app_repo / env_repo")]
        S1 --> R3[("revision_repo")]
        S1 -->|"env.latest_rev = …<br/>app.updated_at = …"| M1(["общие изменяемые объекты"])
        S1 --> L1["audit_repo.log"] -->|"скрытое чтение"| R4[("db.devices")]
        L1 -->|"datetime.now()"| T1
    end
    subgraph after["После"]
        direction TB
        A2["Api._request<br/>(часы, токен, роль, область)"] -->|"actor, now"| S2["Service.push<br/>(действие)"]
        S2 --> C1["writable_key_gen<br/>pushed_revision<br/>with_latest_rev / touched<br/>audit_event"]
        S2 -->|"save(новое значение)"| R5[("Repository[T]")]
        C1 -.->|"чистые функции"| C1
    end
```

| Слой | До | После |
|---|---|---|
| Данные | изменяемые объекты с общими ссылками | неизменяемые значения (`frozen`), `Actor`, `Session` |
| Вычисления | смешаны с действиями | `calculations.py` (53 функции), `constructors.py` (11), `dotenv.py` |
| Действия | везде: часы, случайность, мутации, глобальное состояние | край системы: `Api` (часы, случайность), сервисы (чтение и `save`), репозитории (хранилище), клиент и консоль (ввод-вывод) |

## 2.7. Итоговые числа

| Метрика | До (`040580f`) | После (`5a1216d`) |
|---|---|---|
| вызовов `datetime.now()` | 26 | 1 (`settings.utc_now`) |
| присваиваний атрибутов сущностей в сервисах | 24 | 0 |
| копий `isoformat() + "Z"` | 25 | 1 (`iso`) |
| `meta` в аудите, собранных f-строкой | 9 | 0 |
| определений `_parse_ttl` | 2 (несовместимых) | 1 |
| строк в сервисах | 1235 | 792 |
| строк в репозиториях | 248 | 106 |
| тестов | 24 | 63 |

## 2.8. Что осталось действием и почему

* `uuid4()` в `default_factory` для `id` — неявная случайность в конструкторах. Её можно вынести
  так же, как `TokenGenerator`, но на детерминированность логики это не влияет.
* `crypto.encrypt_blob` использует случайный nonce. Это требование шифрования, а не недостаток.
  `decrypt_blob`, `content_hash`, `dotenv.parse` — вычисления.
* Репозитории намеренно изменяемы: это единственное место, где живёт состояние.
* `Api` читает часы, консоль печатает: это край системы, действия здесь и должны остаться.
