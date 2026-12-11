# ALVEO

[English](README.md) · **Русский**

ALVEO расшифровывается как Agent Lifecycle, Verification, Evolution, and Orchestration.
Это переносимая система для работы с AI-DLC и командами ИИ-агентов. Локальный CLI
анализирует проекты, регистрирует их по проверенным манифестам, читает требования и задачи Spec Kit
и ведёт приватный финансовый журнал в автономном режиме.

## Что уже работает

Текущая версия разработки — `0.1.0.dev0`. CLI можно установить из исходников или собранного wheel.

| Возможность | Текущее состояние |
|---|---|
| Подключение проекта | Анализ существующего репозитория, возобновляемые мастера, проверка манифеста, регистрация по одобренному плану, экспорт и отключение. |
| Spec Kit и AI-DLC | Чтение канонических требований и задач, просмотр этапов AI-DLC, проверка шаблонов, планирование, постановка в очередь и отмена запусков в локальном журнале. |
| Агенты, команды, Skills и Powers | Подготовка определений, проверка зависимостей и разрешений, проверка подписей и подготовка пакетов, управление версиями локальных lock-файлов. |
| Знания и Evolution | Поиск по актуальным источникам проекта, проверка происхождения черновиков, ручной сбор разрешённых записей Learning Loop из AI-DLC и Collaborative AI-DLC. |
| Автономный финансовый журнал | Учёт и сверка операций, импорт и экспорт CSV, месячные отчёты и ограниченное выполнение расписаний. |
| Локальные протоколы | Опциональный HTTP API с аутентификацией и просмотр событий через AG-UI на loopback. MCP stdio предоставляет контекст проекта и предварительную настройку. |

Сквозные запуски с подтверждённой изоляцией в Codex, Claude Code и CopilotKit/OpenBot, автоматический
запуск workflow и Evolution, полная проверка платформ и выпуск стабильной версии ещё в работе.
[Канонический план и задачи](docs/project/index.md#backlog-and-dependency-graph) ·
[Результаты локальной проверки](specs/011-release/evidence/alveo-identity.md)

## Установка

Установите CLI из корня локальной копии репозитория.

```sh
uv tool install .
alveo --version
alveo doctor --json
alveo completion zsh
```

CLI запускается без Docker, фонового сервиса и учётной записи провайдера. Команды журнала требуют
Python со сборкой SQLite, содержащей [исправление WAL](https://sqlite.org/wal.html#the_wal_reset_bug).
Посмотрите фактическую версию через `alveo doctor --json`. На Linux проверена связка uv 0.13.14
и CPython 3.13.18. Эту сборку можно выбрать явно командой
`uv tool install --managed-python --python 3.13.18 .`.

Соберите пакет командой `uv build`. Для установки готового wheel укажите путь к файлу.

```sh
uv tool install ./dist/alveo_cli-0.1.0.dev0-py3-none-any.whl
```

Команда `uv tool uninstall alveo-cli` удаляет CLI. Регистрации проектов и приватные журналы
хранятся отдельно.

## Подключение проекта

Команда `alveo setup --dry-run` открывает мастер. Enter принимает подсказку, `back` возвращает
к предыдущему вопросу, `skip` выбирает значение по умолчанию. Чтобы продолжить после прерывания,
передайте `--session NEW_DIRECTORY` внутри приватного каталога. Для возобновления используйте
`--resume DIRECTORY`, для пересмотра ответов добавьте `--revise`. Завершённую сессию можно использовать
в режиме `--non-interactive --resume DIRECTORY`.

Сохраните этот минимальный манифест в корне выбранного проекта под именем `project.yaml`.

```yaml
schema_version: 1
project:
  id: example
  kind: software
  roots: ['.']
```

```sh
alveo config validate project.yaml --json
alveo inspect --json
alveo diff --config project.yaml --json
alveo bootstrap draft example --kind software --preview
alveo bootstrap guide --runtime codex --json
alveo setup --config project.yaml --dry-run --non-interactive --json
```

`bootstrap draft` готовит манифест для мастера, агента или CI через общий компилятор. Предпросмотр
показывает провайдера, workflow, путь регистрации и контрольную сумму плана. После проверки повторите
`setup` без `--dry-run`, передав digest через `--approve-plan`. Текущая регистрация поддерживает
один корень и записывается в `.alveo/project.json`. Канонические файлы проекта остаются
у своего провайдера. Состояние можно проверить командой `alveo status --json`.

### Экспорт и восстановление регистрации

```sh
alveo export --root ./existing > project.bundle.json
alveo import project.bundle.json --root ./destination --dry-run
alveo detach --root ./existing --dry-run
```

Для импорта и отключения нужен digest проверенного плана. Экспорт переносит конфигурацию и выбор
провайдера. Файлы проекта, история запусков, описание и ссылки на учётные данные остаются локальными.
При отключении активная регистрация переносится в архив внутри `.alveo`. Возьмите имя и SHA-256
из отчёта, чтобы подготовить восстановление.

```sh
alveo project restore "$archive_name" --sha256 "$archive_sha256" --root ./existing --dry-run
```

При разрешённом восстановлении используется `--approve-plan`. После отключения и повторной
регистрации перезапустите Sidecar или MCP, чтобы сервис получил актуальную привязку.

### Переход с предварительной версии AgentFactory

В корне существующего проекта подготовьте переносимые настройки, затем подтвердите план.

```sh
alveo project migrate-legacy --dry-run
alveo project migrate-legacy --approve-plan '<digest из предпросмотра>'
```

Команда создаёт `.alveo/project.json`. Старая папка `.agentfactory` и канонические документы
сохраняются. Для новой регистрации потребуется привязать ссылки на учётные данные и создать
приватный журнал для новых workflow. Одобрения запусков и разрешения реестра связаны со старой
регистрацией. Финансовый журнал можно читать из существующего каталога в том же проекте. ALVEO
также принимает CSV, экспортированный прежней командой.

## Планирование работы со Spec Kit

```sh
alveo workflow profile --json
alveo project context --feature specs/001-platform --json
alveo project references --feature specs/001-platform
alveo workflow route --config project.yaml --work planned-work --risk standard --json
alveo workflow template spec-driven --json
```

Профиль показывает этапы AI-DLC, зависимости, условия пропуска и этап Evolution. Spec Kit остаётся
источником требований, архитектурных планов и задач. Контекст перечисляет пути и SHA-256 файлов.
Также доступны чтение контекста OpenSpec, cc-sdd, собственного манифеста и автономный режим без
провайдера. При конкурирующих источниках понадобится явный выбор провайдера.

В зарегистрированном проекте Spec Kit выберите открытую задачу и создайте приватный каталог журнала
вне рабочего дерева.

```sh
mkdir -m 700 ../alveo-state
alveo run plan --feature specs/001-platform --task T001 --store ../alveo-state --json
alveo run enqueue --feature specs/001-platform --task T001 --store ../alveo-state \
  --approve-plan '<digest плана>' --json
alveo run show '<идентификатор запуска>' --store ../alveo-state --json
alveo run check '<идентификатор запуска>' --store ../alveo-state --json
alveo run cancel '<идентификатор запуска>' --store ../alveo-state --json
```

Подставьте путь к фиче и идентификатор задачи своего проекта. Постановка в очередь фиксирует план
в журнале. Запуск исполнителя требует отдельной проверки runtime и изоляции.

Команда `workflow advise workflow.json --inputs observations.json --json` оценивает зависимости,
параллелизм и последовательную альтернативу по проверенным входным наблюдениям. `run package`
фиксирует состав исходных данных, ограничения и критерии приёмки. `run check-package` сверяет пакет
с текущим проектом. `audit read` показывает ограниченную выборку записей аудита, а `recovery backup`
и `recovery restore` сохраняют и проверяют снимок для последующей сверки.
[Декларативные хуки журнала](docs/journal-hooks.md)

## Агенты, команды, Skills и Powers

```sh
alveo agent create
alveo team create
alveo registry catalog --json
alveo registry author preview draft.json --root .
alveo runtime profiles --json
```

Мастера формируют предварительные определения для проверки. Для возобновления доступны `--session`
и `--resume`. Для CI передайте `--config proposal.json --non-interactive`. Слоты команд ссылаются
на точные версии ролей. Предпросмотр перечисляет проверенные зависимости и недостающие возможности.
Предоставление прав и активация выполняются отдельно.

Для проверки подписей Ed25519 установите опциональную зависимость через `uv tool install '.[registry]'`.
Команды `registry powers validate`, `package`, `inspect`, `test`, `sign` и `register` работают с
точными версиями пакета и lock-файла. `sign` проверяет внешнюю подпись. `registry locks` поддерживает
локальное обновление, снятие, откат и отзыв версий. `registry portable` переносит определения между
зарегистрированными проектами по отдельным разрешениям.
[Каталог Powers](docs/power-catalog.md) · [Формат проверяемого пакета](docs/bundle-intake.md)

## Знания и Evolution

```sh
alveo knowledge query requirements --feature specs/001-platform
alveo knowledge index --store STATE
alveo knowledge search "literal words" --store STATE
alveo knowledge reconcile --store STATE --check
alveo learning evolution context --store STATE
```

Для `--store STATE` укажите существующий приватный каталог соответствующего журнала. Поиск сверяет
текущие файлы и разрешённую область. `knowledge generate` готовит черновики с привязкой к исходным
требованиям. Публичные материалы требуют доверенного подтверждения публикации исходных фактов.

Чтобы собрать локальный опыт, включите `learning.enabled: true` в манифесте. `learning sources`,
`learning capture` и `learning records` работают с разрешёнными событиями журнала. Для Evolution
владелец отдельно утверждает точный SHA-256 файла `evolution-authority.json` и digest предпросмотра.
Команда `learning evolution capture` сохраняет приватную запись со ссылкой на проверенный источник.
Исходные записи остаются в проекте. Продвижение Skill или Power проходит отдельные проверки и
согласование через `skills preview` и `skills apply`.

## Автономный финансовый журнал

Для финансового проекта используйте `kind: standalone` и создайте приватный журнал командой
`mkdir -m 700 ../finance-state`. Сохраните пример расхода в файле `expense.json`.

```json
{
  "source_ref": "invoice-42",
  "date": "2026-12-10",
  "account": "cash",
  "currency": "USD",
  "amount_minor": 425,
  "direction": "expense"
}
```

```sh
alveo solo record expense.json --store ../finance-state --idempotency-key invoice-42 --json
alveo solo monthly 2026-12 USD --store ../finance-state --json
alveo solo reconcile --store ../finance-state --json
alveo solo export-csv --store ../finance-state > ledger.csv
alveo solo import-csv ledger.csv --store ../finance-state --json
```

Сумма задаётся целым числом в минимальных единицах валюты. Для применения импорта или перевода
подтвердите digest через `--approve`. Отчёты поддерживают ручной `tick`, заданный часовой пояс
и ограниченный запуск расписания через `solo schedule run`.

## Локальный API и интеграции

Sidecar поддерживает аутентифицированные HTTP-запросы, события журнала и наблюдение за запусками
через AG-UI на loopback. MCP stdio читает тот же контекст и формирует предварительные планы
подключения. Команды OpenBot проверяют выбранную версию CopilotKit/OpenBot и анализируют локальный
пакет или предлагают определение бота. [Настройка Sidecar и MCP](docs/sidecar.md) ·
[Границы интеграции OpenBot](docs/openbot-integration.md)

## Разработка и лицензия

```sh
uv sync --locked --extra sidecar --extra mcp
uv run --locked --extra sidecar --extra mcp ruff check src tests scripts
uv run --locked --extra sidecar --extra mcp mypy
uv run --locked --extra sidecar --extra mcp pytest
sh scripts/check_distribution.sh dist
```

Для проверки дистрибутивов нужен пустой выходной каталог. Скрипт собирает wheel и sdist, создаёт
SBOM и контрольные суммы и проверяет чистую установку обоих пакетов через uv.
[Участие в разработке](CONTRIBUTING.md) · [Инструменты Spec Kit](.specify/tooling/README.md) ·
[Безопасность](SECURITY.md)

Код ALVEO распространяется по [Apache-2.0](LICENSE). В репозитории сохранён
[лицензионный текст Spec Kit](.specify/LICENSE.upstream). Сторонние компоненты описаны
в [аудите интеграций](docs/project/integrations.md).
