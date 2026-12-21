# InfraFlow · Самообслуживание пользователей IT-инфраструктуры

Бакалаврская ВКР по направлению «Прикладная математика и информатика». Тема «Разработка программной системы автоматизации предоставления IT-услуг с оптимизацией процессов обработки пользовательских запросов».

**Промежуточный показ ВКР.** Работает сравнение FIFO, SJF, Priority, Weighted и Combined на одной синтетической очереди. React и TypeScript отображают расписания, FastAPI проверяет входные данные, Python и SimPy рассчитывают их независимо для каждой политики. Реальных инфраструктурных вызовов, авторизации и хранения прогонов пока нет.

## Быстрый запуск

На подготовленном Windows-ПК запустить `demo.cmd` и открыть [InfraFlow](http://127.0.0.1:8001). Сервер работает до закрытия окна терминала. Встроенный пример рассчитывается при открытии страницы. [Сценарий выступления, формулы и проверенные числа](docs/demo.md).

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

Собранный интерфейс обслуживает FastAPI. После изменения frontend повторите сборку или запустите `npm --prefix frontend run dev` параллельно с API. [Swagger UI](http://127.0.0.1:8001/docs) содержит схему POST /api/compare. Интерфейс ограничен 200 заявками и 1–4 исполнителями. Изменения хранятся в памяти вкладки до перезагрузки. Экспорт CSV сохраняет входные данные и результаты.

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

## PostgreSQL и Redis для следующих этапов

Для показа алгоритмов этот раздел можно пропустить.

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

Порты привязаны к 127.0.0.1. Этот стенд рассчитан на доверенную локальную машину. Redis работает без пароля. Учётная запись PostgreSQL из шаблона предназначена для инициализации. До подключения приложения потребуется отдельная роль с ограниченными правами. Параметры режима, политики и числа исполнителей в шаблоне зарезервированы для этапов 2–3.
