# Функциональные инструменты: изменения и сравнение

Состояние «до» описано в [05-functional-analysis.md](05-functional-analysis.md).
Граф после изменений: [`focus.svg`](graphs/functional/after/focus.svg). Пересобрать:

```bash
python3 -m tools.callgraph.focus dotmage_lite docs/graphs/functional/after/layers.json \
    docs/graphs/functional/after/focus.json docs/graphs/functional/after
```

## Что считается собранной функцией

Язык проекта — Python, поэтому правило задания прочитано строже буквы:

* включения и генераторные выражения считаются циклом `for`;
* в теле нет квадратных скобок вообще: ни индексов, ни срезов, ни записи по ключу;
* инструмент — вызов функции обработки данных: встроенной, из stdlib или своей. Колбэки
  (`partial`, `attrgetter`, лямбды, предикаты) не считаются, `list(...)` тоже: он только
  материализует результат.

Правило проверяет `tests/test_assembled.py` по AST для каждой функции из таблицы.

## Свой инструмент: `index_by`

```python
# dotmage_lite/functional.py
def index_by(items: Iterable[T], key: Callable[[T], K]) -> dict[K, T]:
    """`{key(item): item}`: the last item wins on equal keys."""
    return {key(item): item for item in items}
```

* **Откуда выделен.** Словарь «id → сущность» строился включением в `AuditRepository.user_names`
  и подразумевался в `list_stale`, где ревизия искала своё окружение и приложение по id.
* **Где используется.** Три вызова в двух задачах: окружения и приложения в `stale_revisions`,
  авторы событий в `audit_feed`.
* **Сравнение с лекцией 15.** `groupBy`, `frequenciesBy` и `index_by` устроены одинаково: коллекция
  и функция-ключ дают словарь. Разница — что делать с повтором ключа: `groupBy` добавляет в
  список, `frequenciesBy` прибавляет единицу, `index_by` заменяет. Ключи здесь уникальны (`id`),
  поэтому после `groupBy` пришлось бы каждый раз брать `[0]`. `pluck` достаёт поле в список, а
  `index_by` делает поле ключом и сохраняет весь объект. Готовый аналог — `_.keyBy` из lodash;
  библиотеку не подключаю, у проекта нет зависимостей.
* **Цикл внутри инструмента** оставлен, как `forEach` внутри `range` и `groupBy` в лекции: на
  графе включение вызывается из слоя инструментов, а не из правил и сервисов.

## Собранные функции

### 1. `domain.rotation.stale_revisions`

Задача: при ротации ключа найти ревизии аккаунта, ещё зашифрованные старым ключом, по
приложению, окружению и номеру. Вызывается из `RotationService.begin`, `status`, `complete`.

```python
# before: repositories.RevisionRepository.list_stale
rows = []
for rev in self.table.values():
    env = self.db.environments[rev.environment_id]
    app = self.db.apps[env.app_id]
    if app.account_id == account_id and rev.key_gen < new_gen:
        rows.append((rev, env.name, app.name))
rows.sort(key=lambda row: (row[2], row[1], row[0].rev_number))
return rows

# after
envs_by_id = index_by(envs, attrgetter("id"))
apps_by_id = index_by(apps, attrgetter("id"))
outdated = filter(lambda revision: revision.key_gen < new_gen, revisions)
placed = map(partial(_place, envs_by_id, apps_by_id), outdated)
owned = filter(lambda stale: stale.app.account_id == account_id, placed)
return sorted(owned, key=attrgetter("app.name", "env.name", "revision.rev_number"))
```

* `index_by` — соединение по ключу; `filter` — `WHERE`; `map` — каждая ревизия получает своё
  приложение и окружение; `sorted` с ключом — `ORDER BY` без изменения входа.
* `StaleRevision(app, env, revision)` заменил кортеж: `row[2]` стал `app.name`. Это «расширение
  данных» из лекции 15.
* Вычисление вынесено из действия: репозиторий ревизий больше не читает чужие таблицы, сервис
  читает три репозитория и передаёт значения. Срез `rows[:STALE_PAGE_LIMIT]` стал `islice`.

### 2. `domain.views.audit_feed`

Задача: лента аудита, новые сверху, фильтры по приложению и окружению, не больше `limit`
записей, имя автора вместо id. Вызывается из `AuditService.list_events`.

```python
# before: views.filter_events + AuditRepository.user_names + AuditService.list_events
selected = [e for e in reversed(events)
            if (app_name is None or e.app_name == app_name)
            and (env_name is None or e.env_name == env_name)]
events = selected[:limit]
names = {u.id: u.name for u in self.db.users.values() if u.account_id == account_id}
return {"events": [event_to_dict(e, names) for e in events]}

# after
authors = index_by(users, attrgetter("id"))
newest_first = reversed(events)
relevant = filter(_about(app_name, env_name), newest_first)
page = islice(relevant, limit)
return list(map(partial(event_to_dict, authors=authors), page))
```

* `reversed` — события хранятся в порядке записи, сортировать не нужно; `filter` с предикатом
  `_about` — условие получило имя; `islice` — `LIMIT`, который останавливает чтение, а не режет
  готовый список; `map` — событие в ответ.
* Три места, где собиралась лента, стали одной функцией. Репозиторий аудита больше не лезет в
  таблицу пользователей.

### 3. `dotenv.parse`

Задача: текст `.env` в словарь. Вызывается из `DotMage.push` и `DotMage.status`.

```python
# before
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

# after
lines = map(str.strip, text.splitlines())
statements = filter(_is_statement, lines)
bare = map(_without_export, statements)
parts = map(_split, bare)
assignments = filter(_is_assignment, parts)
pairs = map(_key_and_value, assignments)
return dict(pairs)
```

* Каждый `continue` стал `filter` с именованным предикатом (подсказка лекции «заменяйте условия
  вызовом `filter`»), каждое переписывание строки — `map`. `dict` собирает пары: последнее
  присваивание побеждает, как и в цикле.
* Минус: строк стало больше (15 в одной функции → 7 и пять помощников по одной-две строки).
  Старая и новая версии совпали на 30 000 случайных входах.

### 4. `domain.access.owner_of` и `domain.query.filter_where`

```python
# before
return next((u for u in users if u.role == "owner" and u.status == "active"), None)
# after
owners = filter(is_active_owner, users)
return min(owners, key=attrgetter("created_at"), default=None)
```

* `min` с ключом — стандартный аналог `maxKey` из лекции, `default` играет роль `init`. Старая
  версия была верна только на списке, уже отсортированном по дате; это неявное требование ушло.
  Предикат `is_active_owner` заменил копию условия в `team.other_active_owner_exists`.
* `filter_where` (за каждым `Repository.filter`): `filter` + `sorted` вместо включения и `.sort()`
  на месте.

## Таблица

| Функция | Инструменты | Что заменено (до → после) |
|---|---|---|
| `stale_revisions` | `index_by` ×2, `filter` ×2, `map`, `sorted` | `for` + поиск в чужих таблицах + `.append` + `.sort` по индексам кортежа → цепочка из 4 шагов над `StaleRevision` |
| `audit_feed` | `index_by`, `reversed`, `filter`, `islice`, `map` | включение + срез + dict-включение в репозитории + включение в сервисе → цепочка из 4 шагов |
| `dotenv.parse` | `map` ×4, `filter` ×2, `dict` | `for` с тремя `continue`, срез, запись по ключу → цепочка из 7 шагов |
| `owner_of` | `filter`, `min` | генератор + `next` на заранее отсортированном списке |
| `filter_where` | `filter`, `sorted` | включение + `.sort()` на месте |

Различных инструментов 8: `filter`, `map`, `sorted`, `reversed`, `islice`, `dict`, `min`,
`index_by`. Если считать только принимающие функцию — 5: `filter`, `map`, `sorted`, `min`,
`index_by`. `reduce` не использован: у каждой свёртки здесь есть свой инструмент (`sorted`, `min`,
`dict`), а голый `reduce` читался бы хуже.

## Сравнение графов

| Показатель | До | После |
|---|---|---|
| Функций с `for`, `while`, включением или генератором | 43 | 36 |
| Вызовов `map` / `filter` в пакете | 0 / 0 | 7 / 7 |
| Стрелок из выбранных функций в конструкции языка | 12 | 0 (кроме намеренного включения в `index_by`) |
| Уровень выбранных функций на графе | 1–3 | 2–4 |
| Узлов на графе вокруг них (функции + язык) | 34 + 13 | 46 + 18 |
| Функций и классов в пакете / стрелок | 278 / 516 | 289 / 530 |
| Длинных стрелок по слоям прошлого семинара | 16 | 16 |
| Длинных стрелок по слоям из графа (высота / лист под вызывающим) | 258 / 200 | 266 / 204 |

## Оценка: улучшило или ухудшило

Опора — граф [`focus.svg`](graphs/functional/after/focus.svg) против [«до»](graphs/functional/before/focus.svg).

* **Лучше.** Выбранные функции перестали ходить прямо в язык: на графе «до» из них 12 стрелок в
  цикл, индекс, срез и изменение на месте, «после» — ни одной, только синие стрелки в инструменты.
  Циклы остались в нижних функциях (`_unescape_double`, `index_by`) и в действиях верхних слоёв.
  По лекции это и есть цель: функция выше в графе говорит на языке задачи, а не итерирования.
* **Лучше.** Соединения таблиц ушли из репозиториев в вычисления `domain`: `stale_revisions` и
  `audit_feed` тестируются кортежами без базы (`test_calculations.py`). Репозитории снова только
  хранят.
* **Лучше.** `index_by` стоит на уровне 1, вызывается из двух разных задач, у него нет
  зависимостей от dotMage — его тестирование и повторное использование самые дешёвые.
* **Хуже.** Узлов больше (функций-помощников в `dotenv`, `_about`, `_place`, `StaleRevision`),
  граф вокруг функций вырос с 34 до 46 узлов, а путь от обработчика до языка стал длиннее на
  уровень. Метрика длинных стрелок по слоям из графа немного выросла (258 → 266): она наказывает
  каждую новую маленькую функцию.
* **Риск.** `map` и `filter` в Python ленивые: промежуточный шаг читается один раз, отладочный
  `print(list(step))` опустошает его.

Итог: для выбранных функций архитектура улучшилась — уровни стали однороднее (стрелки из
функции идут в инструменты одного уровня, а не вперемешку в язык и в проект), вычисления
отделились от хранения. Плата — больше мелких именованных функций.
