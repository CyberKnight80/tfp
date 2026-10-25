# dotmage-lite

Учебный проект к семинару «Применение техник „Выделение вычислений“ и „Улучшение структуры действий“»
(курс «Введение в функциональное программирование», 2026).

**dotmage-lite** — менеджер секретов для `.env`-файлов со сквозным шифрованием:
приложения → окружения → ревизии зашифрованных снимков `.env`, устройства с токенами,
команда с ролями, приглашения, ротация ключа и журнал аудита. Все данные хранятся
в оперативной памяти, интерфейс — интерактивная консоль.

## Откуда код

Исходное состояние — перенос предметной логики двух репозиториев автора (yepIwt):

| Источник | Что взято |
|---|---|
| [`dotMage/server`](https://github.com/dotMage/server) @ `9617931` (FastAPI + SQLAlchemy + SQLite) | модели `src/models/base.py`, репозитории `src/core/db/repository/*`, сервисы `src/core/services/*`, исключения, токены, проверки доступа `src/api/dependencies/auth.py`, обработчики маршрутов `src/api/v1/*/routes.py` |
| [`dotMage/dotmage-python`](https://github.com/dotMage/dotmage-python) (SDK) | `dotenv.py`, `core/diffing.py`, `session.py`, `client.py`, формат `core/crypto/blob.py` |

Что изменено при переносе (и только это):

* **SQLAlchemy/SQLite → объекты в памяти.** Модели стали `@dataclass(eq=False)`, таблицы стали словарями
  `id → объект` в `InMemoryDB`, а SQL-запросы в репозиториях заменены обходом словарей. Публичные методы
  репозиториев остались прежними.
* **FastAPI → вызовы внутри процесса.** Обработчики маршрутов собраны в класс `Api`, зависимости
  `Depends(...)` заменены фабриками `get_*_service(db)`, HTTP-коды остались атрибутом `code` у исключений.
* **HTTP-клиент SDK → `Api` внутри процесса.**
* **XChaCha20-Poly1305 + Argon2id → учебная замена** (поток SHA-256 + HMAC) в `crypto.py`. Так проект
  обходится без зависимостей. Для настоящих секретов эта замена **не годится**.
* Убраны поля, нужные только для настоящей криптографии (соли, параметры Argon2, обёрнутые ключи).

Тела методов сервисов перенесены практически без изменений: именно их анализируем на семинаре.

## Запуск

Нужен Python ≥ 3.10, внешних зависимостей нет.

```bash
python -m dotmage_lite                    # интерактивная консоль
python -m dotmage_lite < demo/session.txt # демо-сценарий
python -m unittest discover -s tests      # тесты
```

## Предметная область

```mermaid
erDiagram
    Account ||--o{ App : apps
    Account ||--o{ User : users
    Account ||--o{ Device : devices
    Account ||--o{ Invitation : invitations
    Account ||--o{ AuditLog : audit_log
    App ||--o{ Environment : environments
    Environment ||--o{ Revision : revisions
    Device ||--o{ Revision : "pushed by"
    User ||--o{ Device : owns
    User ||--o{ Invitation : "created_by"
    Device ||--o{ AuditLog : "acted"
```

| Сущность | Смысл |
|---|---|
| `Account` | хранилище (одно на сервер): текущее поколение ключа, состояние ротации |
| `App`, `Environment` | приложение и его окружения (`prod`, `dev`, …), `latest_rev` |
| `Revision` | зашифрованный снимок `.env`: номер, `parent_rev`, `rollback_of`, `key_gen` |
| `Device` | устройство с токеном: срок, отзыв, область действия (CI-токены) |
| `User`, `Invitation` | участник команды с ролью `owner/editor/viewer`, приглашение с запечатанным ключом |
| `AuditLog` | журнал действий |

Операции: создание и удаление приложений и окружений; push с проверкой конфликта ревизий; pull;
история; откат; diff; проверка рассинхронизации; регистрация устройства по bootstrap-секрету и
enrollment-токену; CI-токены с ограниченной областью; отзыв устройств; приглашение и вход в команду
в два шага; смена роли с защитой последнего владельца; удаление участника с отзывом его устройств;
ротация ключа с перешифрованием всех ревизий; журнал аудита с фильтрами.

## Структура

```
dotmage_lite/
  models.py         сущности (изменяемые объекты, ссылки по id)
  db.py             InMemoryDB — «таблицы» в памяти
  repositories.py   репозитории поверх InMemoryDB
  services/         бизнес-логика (перенесена из dotMage/server)
  auth.py           проверки токена, роли, области действия
  api.py            бывшие обработчики маршрутов: проверки + вызов сервиса
  client.py         клиент SDK: шифрование, push/pull/set/diff/rotate
  crypto.py         учебное шифрование блобов
  dotenv.py         разбор и сериализация .env
  cli.py            консоль (cmd.Cmd)
demo/session.txt    демо-сценарий
```
