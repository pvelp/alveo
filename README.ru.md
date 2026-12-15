![ALVEO](docs/assets/readme/alveo.svg)

[English](README.md) / **Русский** · [Старт](#быстрый-старт) · [Ревью](#ревью-кода) · [Команда](#команды-агентов)

**ALVEO — локальный инструмент для разработки с ИИ-агентами.** Опишите идею, подготовьте запрос в Markdown или выберите задачу в Spec Kit. ALVEO подберёт команду, соберёт контекст и покажет план работы.

Вы выбираете, какие файлы передать агентам, кому поручить ревью и какие изменения принять.

## Быстрый старт

### Старт в Codex с версией из исходников

[Установите ALVEO из локальной копии репозитория](docs/cli-guide.md#install-from-a-local-checkout). Откройте в Codex пустую папку или существующий проект и напишите в чат. Заранее устанавливать навык в проект не нужно.

Если в глобальной версии `alveo` нет команды `start`, укажите в чате полный путь к проверенной сборке из исходников и попросите Codex использовать его для всех команд ALVEO.

> Прочитай `alveo start --guide` и следуй инструкции в этом чате. Хочу статический блог, где новые записи идут первыми. Подготовь описание проекта, архитектуру и первую задачу. Предложи проверки для сайта и отдельные чаты для фронтенд-разработчика и ревьюера. Покажи план до внесения изменений.

Проверьте единый план настройки, включая загрузку инструментов и приветствия в чатах. Первое задание подтвердите отдельно, когда увидите список файлов и получателей. В режиме **Balanced** координатор запускает тесты, запрашивает независимое ревью, допускает не более одной доработки на задачу и повторно проверяет общий патч. В режиме **Guided** он спрашивает разрешение на каждом шаге. Применять ли патч, решаете вы.

[Старт из чата](docs/cli-guide.md#start-from-a-project-chat) · [Команда в Codex](docs/cli-guide.md#keep-a-team-in-separate-codex-chats) · [Python](docs/cli-guide.md#develop-a-python-change-from-chat) · [Статический сайт](docs/cli-guide.md#develop-a-web-project-from-chat) · [React и статический Next.js](docs/cli-guide.md#test-react-and-nextjs-with-playwright)

### Посмотрите, чем занята команда

> На чём мы остановились? Покажи офис, объясни, что мешает работе, и предложи исполнителя для следующей задачи.

[Координатор](docs/coordinator.md) читает журнал проекта. Спросите «Бэкенд всё ещё работает над нужной задачей?», чтобы [проверить контекст в том же чате](docs/coordinator.md#recover-context-in-the-same-chat). [Как мы измеряли отбор контекста](specs/008-knowledge/evidence/context-rot.md). В [пиксельном офисе](docs/office.md) можно выбрать сотрудника и посмотреть его задачи. Попробуйте на вымышленной команде без настройки проекта.

```sh
alveo team office --demo --output studio.html
```

Откройте `studio.html` в браузере. Для зарегистрированной команды попросите показывать изменения в журнале. В версии из исходников также доступны [проверка Astro](docs/astro.md), [скриншоты в браузере](docs/visual-checks.md), [приёмка патча](docs/accept.md), [связь с GitHub](docs/github.md) и [улучшение Skills](docs/daily-learning.md).

### Установка опубликованной версии alpha.2

Для установки [ALVEO Core v0.1.0-alpha.2](https://github.com/pvelp/alveo/releases/tag/v0.1.0-alpha.2) на macOS ARM64 или Linux ARM64 / x86-64 нужны Python 3.12+ и [uv](https://docs.astral.sh/uv/getting-started/installation/). Настройка работает локально, без Docker и аккаунтов ИИ-сервисов.

**1. Установите ALVEO**

```sh
uv tool install \
https://github.com/pvelp/alveo/releases/download/v0.1.0-alpha.2/alveo_cli-0.1.0a2-py3-none-any.whl
alveo --version
```

**2. Подключите новый или существующий проект**

Запустите мастер один раз в пустой папке или в каталоге существующего проекта.

```sh
alveo setup
```

Вводите по одному ответу на каждый вопрос мастера.

| Вопрос мастера | Ответ |
| :--- | :--- |
| Project kind | Нажмите Enter, чтобы выбрать `software` |
| Project identifier | Примите предложенное имя или введите `example` |
| Specification provider | Введите `starter`, чтобы выбрать команду разработки |

ALVEO сохранит существующий Spec Kit или продолжит без системы спецификаций. Если таких систем несколько, выберите, в какой из них вести задачи.

Проверьте **10 ролей** в разделе `team_preview` и подтвердите сохранение шаблона команды в `.alveo/project.json`. Чтобы поручить задачу конкретному агенту, [свяжите роли с исполнителем](docs/cli-guide.md#bind-a-workspace). Навыки и разрешения на запуск настраиваются отдельно.

<details>
<summary><strong>Только посмотреть план без сохранения</strong></summary>

```sh
alveo setup --dry-run --json
```

</details>

<details>
<summary><strong>Как поручить настройку ИИ-ассистенту</strong></summary>

В alpha.2 используется прежняя команда `bootstrap guide`. Получите инструкцию для Codex и передайте её ассистенту вместе с запросом.

```sh
alveo bootstrap guide --runtime codex
```

> Изучи репозиторий и предложи команду ALVEO для разработки продукта. Сохрани текущие спецификации и список задач. Покажи состав команды, запрашиваемые права и результат предварительной проверки. Остановись до применения изменений.

</details>

## Первая задача

Выберите один из двух способов. Для журнала понадобится отдельный закрытый каталог рядом с проектом. Создайте его один раз командой `mkdir -m 700 ../alveo-state`.

### Если задачи ведёте в Markdown

В проекте без системы спецификаций сохраните описание задачи в `change.md`. Например, так можно сформулировать ожидаемое поведение функции.

> Ограничь процент диапазоном от 0 до 100. Значения внутри диапазона, включая 0 и 100, должны оставаться без изменений.

```sh
alveo run plan --request change.md \
  --store ../alveo-state
```

### Если используете Spec Kit

Укажите каталог функции и номер открытой задачи из `tasks.md`. Требования, план и список задач остаются в Spec Kit.

```sh
alveo run plan \
  --feature specs/001-accounts \
  --task T001 --store ../alveo-state
```

Обе команды показывают план. Проверьте его перед [постановкой в очередь](docs/cli-guide.md#plan-work-without-a-specification-provider) или [подготовкой задания Spec Kit](docs/cli-guide.md#plan-work-from-spec-kit). На этом шаге ALVEO ничего не отправляет агентам.

## Ревью кода

На macOS **Codex** и **OpenBot Desktop** могут работать в паре. Один готовит патч на Python. ALVEO запускает `unittest` без сети в Docker, а затем передаёт второму агенту код, изменения и результат тестов.

![ALVEO запрашивает подтверждение перед каждым шагом. Первый агент готовит патч, Docker запускает тесты, второй агент проверяет код, вы решаете, применять ли изменения.](docs/assets/readme/workflow-ru.svg)

[Настроить клиентов и разрешения →](docs/client-delivery.md#review-a-python-change) · [Посмотреть результаты проверки](specs/006-runtimes/evidence/code-delivery.md)

> **Для запуска** назначьте задачу из Markdown агенту в Workspace, настройте оба клиента и подготовьте образ Docker. Сценарий доступен в проектах без системы спецификаций. Вызовы моделей могут быть платными. Патч остаётся отдельным файлом до вашего решения.

## Команды агентов

- **Solo** · Один агент и проверка человеком для небольшой правки.
- **Fixed** · Постоянный состав для повторяющихся задач.
- **Elastic** · Гибкий состав с лимитом агентов для разработки продукта.

Так распределены обязанности в стартовой команде `software-engineering`.

![Тимлид распределяет работу между аналитиком, архитектором, разработчиками и специалистами по качеству, безопасности, инфраструктуре и документации. Независимый ревьюер проверяет результат.](docs/assets/readme/team-ru.svg)

За основу мы взяли [две схемы Anthropic](https://www.anthropic.com/engineering/building-effective-agents). Тимлид распределяет работу, а ревьюер может вернуть её на доработку. Сейчас в ALVEO можно собрать команду и проверить её состав. Автоматический запуск всей команды остаётся в роадмапе.

<details>
<summary><strong>Пять готовых команд и создание собственной</strong></summary>

- `software-engineering` — выпустить новую функцию.
- `secure-engineering` — внести изменение с ревью AppSec.
- `security-research` — проверить безопасность своего продукта.
- `business-product-research` — исследовать продуктовое решение.
- `content-production` — подготовить документацию или описание релиза.

Посмотрите каталог, затем откройте мастер роли или команды.

```sh
alveo registry catalog --json
alveo agent create
alveo team create
```

Мастера подготовят черновики для проверки. В них видны версии ролей и недостающие возможности.

</details>

## Что доступно сегодня

| Инструмент | Применение |
| :--- | :--- |
| [Workspace](docs/cli-guide.md#bind-a-workspace) | Объединяйте репозитории и папки знаний. Задавайте права агента отдельно для каждого проекта. |
| [Контекст](docs/cli-guide.md#inspect-a-workspace-task-context) | Проверьте источники и оцените расход токенов до отправки задания. |
| [Skills и Powers](docs/power-catalog.md) | Соберите инструкции и инструменты для роли, проверьте запрашиваемые права. |
| [Evolution](docs/cli-guide.md#record-private-project-experience) | Сохраните опыт проекта и предложите улучшение навыка для проверки. |
| [MCP и AG-UI](docs/sidecar.md) | Читайте контекст и следите за работой агентов через локальный сервис. |

<details>
<summary><strong>Справка по CLI и диагностика</strong></summary>

Основные команды из `alveo --help` в сборке из исходников.

```text
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ connect       Preview project setup, compatible clients and suggested Skills │
│               from chat.                                                     │
│ start         Start from chat with --guide or a JSON request on stdin.       │
│ doctor        Check the local environment without launching runtimes.        │
│ status        Report registration state for the requested project root.      │
│ setup         Preview or apply a registration from a wizard or validated     │
│               manifest.                                                      │
│ project       Inspect canonical project context.                             │
│ run           Prepare and inspect local run plans.                           │
╰──────────────────────────────────────────────────────────────────────────────╯
```

```sh
alveo doctor --json
alveo runtime clients --json
```

Первая команда проверяет окружение и совместимость SQLite с журналом. Вторая показывает, какие клиенты установлены на Mac.

[Установка и обновление](docs/cli-guide.md#install-from-a-local-checkout) · [Проверки ALVEO Core](docs/releases/README.md#core-releases) · [Среды выполнения](docs/runtime-adapters.md)

</details>

## Роадмап

- [ ] Проверить полный цикл разработки на реальном проекте с Codex и OpenBot Desktop.
- [ ] Проверить обмен заданиями с ChatGPT Work и выполнение задач через Claude Code.
- [ ] Запускать зависимые задачи команды с отдельными правами и бюджетами.
- [ ] После приёмки обновлять статус задачи в исходном списке.
- [ ] Проверять новые версии Skills и Powers на задачах из разных проектов.

---

**ALVEO** · Agent Lifecycle, Verification, Evolution, and Orchestration

[Руководство по CLI](docs/cli-guide.md) · [Архитектура](specs/001-platform/plan.md) · [Безопасность](SECURITY.md) · [Участие в проекте](CONTRIBUTING.md) · [Apache 2.0](LICENSE)

Подробные руководства доступны на английском языке.
