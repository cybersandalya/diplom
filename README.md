# InfraFlow · Самообслуживание пользователей IT-инфраструктуры

Бакалаврская ВКР по направлению «Прикладная математика и информатика». Тема «Разработка программной системы автоматизации предоставления IT-услуг с оптимизацией процессов обработки пользовательских запросов».

**Рабочий прототип для локального стенда.** Портал принимает заявки на пять услуг, сохраняет их и показывает историю. Отдельная учётная запись согласует запросы на STAGE и PROD. Из очереди пользователя можно запустить сравнение FIFO, SJF, Priority, Weighted и Combined в SimPy. Лаборатория работает с копией очереди. Исполнение в портале запускает владелец вручную.

## Быстрый запуск

На подготовленном Windows-ПК откройте Docker Desktop, запустите `demo-git.cmd` и перейдите в [портал](http://127.0.0.1:8001). Если сервер уже запущен, достаточно открыть страницу. [Сценарий показа, формулы и проверенные числа](docs/demo.md).

| Запуск | Что произойдёт |
| --- | --- |
| `demo.cmd` | Все услуги по умолчанию в mock. Нужна доступная БД, если ранее подключили PostgreSQL. |
| `demo-git.cmd` | Поднимает ранее настроенный PostgreSQL, включает локальный Git. Для Git нужен установленный git в PATH. Остальные услуги в mock. |
| `demo-offline-git.cmd` | Резервный запуск с локальным Git и отдельной SQLite в `%USERPROFILE%\.infraflow\offline`. В этом режиме собственные аккаунты и заявки. |

Запускайте один вариант за раз. Остановка сервера в терминале через Ctrl+C. В режиме Git заявка создаёт пустой bare-репозиторий в каталоге данных только по кнопке «Создать репозиторий». Адрес работает на этом компьютере. Подключение GitHub для заказанных ресурсов не требуется.

Для первой установки из GitHub нужны Python 3.12 и Node.js 24 с npm. Из корня проекта в PowerShell выполнить

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
.\.venv\Scripts\python.exe -m pytest -q
.\demo.cmd
```

Для Linux или macOS

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m pytest -q
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001
```

Собранный интерфейс обслуживает FastAPI. После изменения frontend повторите сборку или запустите `npm --prefix frontend run dev` параллельно с API. [Swagger UI](http://127.0.0.1:8001/docs) содержит схему API. Для изменения данных портала нужен заголовок `X-InfraFlow: portal`, для POST /api/orders также `Idempotency-Key` со значением UUID. Лаборатория ограничена 200 заявками и 1–4 исполнителями. Её черновик и результаты хранятся в памяти вкладки до выхода из лаборатории. Экспорт CSV сохраняет входные данные и результаты.

## Хранение заявок и роли

На чистой установке без настроек используется SQLite. Для подключения PostgreSQL 17 запустите Docker с Linux-контейнерами и Compose v2, затем из корня проекта выполните в активном окружении Python

```sh
python -m backend.bootstrap
python -m backend.reviewer
```

Первая команда создаёт отдельный проект Compose `infraflow-portal`, том PostgreSQL, роли и применяет Alembic. Порт 55432 слушает на 127.0.0.1. Повторный запуск сохраняет данные. Вторая команда нужна только для согласования. Она запрашивает новый адрес и пароль скрытым вводом. На Windows есть `reviewer.cmd`. Регистрация в браузере всегда создаёт обычного пользователя.

Каталог по умолчанию — `~/.infraflow`. Файл `postgres.json` содержит локальные пароли, храните его приватно и отдельно от исходников. При наличии этого файла портал ожидает PostgreSQL. Перенос из SQLite автоматически не выполняется. Для отдельного каталога задайте `INFRAFLOW_HOME`. Явный `INFRAFLOW_DATABASE_URL` имеет приоритет, для внешней БД выполните `python -m alembic upgrade head` с правами миграций, затем запускайте приложение с ограниченной ролью. Локальный Git включается переменной `INFRAFLOW_LOCAL_GIT=1` до запуска API.

Проверки в активном окружении PowerShell

```powershell
python -m pytest -q
$env:INFRAFLOW_TEST_GIT = '1'
python -m pytest -q
python -m backend.check_postgres
Remove-Item Env:INFRAFLOW_TEST_GIT
```

Обычные тесты изолированы от стенда. Флаг добавляет вызов git во временном каталоге. Последняя проверка требует выполненного `backend.bootstrap`. Она создаёт отдельную БД `infraflow_test`, проверяет upgrade → downgrade → upgrade, выдаёт права роли приложения, запускает тесты портала и удаляет созданную БД. Если такая база уже есть, команда прервётся до внесения изменений.

Стенд рассчитан на доверенный компьютер. Нет защиты от массовой регистрации, фоновых исполнителей, автоматической сверки после сбоя и очистки репозиториев. Профили времени и ресурсоёмкости модельные. Для публикации в сети требуется отдельная подготовка.

## Независимый планировщик

Отдельно пакет можно установить через `python -m pip install ./scheduling`. Для вычислений ему нужен только SimPy. Пример после установки

```python
from scheduling.policies import Job, Config
from scheduling.simulation import compare

jobs = [Job(1, "VM", 0, 2, 90, 4, 6, 180), Job(2, "Git", 0, 4, 15, 1, 1, 75)]
for run in compare(jobs, Config(), worker_count=1):
    print(run["name"], run["metrics"]["weighted"])
```

Для ВКР выбран один физический стенд — основной ПК с Ryzen 7 7700 и 32 ГБ DDR5. Его запускают на время работы и опытов. Условия сравнения алгоритмов описаны в [методике](docs/experiment_methodology.md).

## С чего начать

1. [Архитектура и сценарий обработки](docs/architecture.md) объясняют, кто выбирает заявку и как избежать двойного назначения.
2. [Модель данных](docs/data_model.md) определяет таблицы, ключи и правила переходов.
3. [Методика экспериментов](docs/experiment_methodology.md) задаёт измерения и критерии сравнения.
4. [План разработки](docs/roadmap.md) содержит порядок работ и условия приёмки.

## Только проверка каркаса

Целевая версия Python 3.12. Из корня проекта в PowerShell или Linux с установленным Python выполните

```sh
python -m venv .venv
```

В PowerShell активируйте окружение командой `.\.venv\Scripts\Activate.ps1`, в Bash выполните `source .venv/bin/activate`. Затем запустите

```sh
python -m pip install -r requirements-check.txt
python -m pytest -q tests/test_scaffold.py
```

## Отдельная проверка Compose с Redis

Этот вариант поднимает отдельный проект Compose для будущей очереди. Портал и показ алгоритмов работают без Redis.

Нужны Docker с Linux-контейнерами и Compose v2. Один раз скопируйте шаблон командой `Copy-Item .env.example .env` в PowerShell или `cp .env.example .env` в Linux. Задайте в .env уникальное непустое значение POSTGRES_PASSWORD. Не используйте пароль от внешней системы. При занятых портах измените POSTGRES_PORT или REDIS_PORT.

```sh
docker compose config --quiet
docker compose up -d --wait
docker compose ps
docker compose exec redis redis-cli ping
docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT 1"'
docker compose down
```

Ожидаются два здоровых контейнера, PONG и строка со значением 1. Остановка сохраняет том PostgreSQL. Параметры инициализации действуют при первом создании базы. Смена пароля в файле не изменит уже созданную роль.

Порты привязаны к 127.0.0.1. Redis работает без пароля. Учётная запись PostgreSQL из шаблона предназначена для инициализации. Параметры режима, политики и числа исполнителей в шаблоне зарезервированы для будущих этапов.
