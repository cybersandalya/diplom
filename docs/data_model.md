# Логическая модель PostgreSQL

## Реализованная схема

[Первая миграция](../backend/migrations/versions/0001_portal.py) задаёт четыре таблицы. Идентификаторы пользователей, заявок и событий целочисленные. Время операций берётся в UTC из приложения.

| Таблица | Данные |
| --- | --- |
| users | Уникальная почта, хеш пароля, роль user, approver или admin. Администратору доступен мониторинг. |
| sessions | Хеш токена, ссылка на пользователя, время истечения в секундах Unix. |
| requests | Владелец, ключ повторной отправки, JSON параметров и снимка профиля, режим, статус, время создания и постановки в очередь, результат. |
| events | Ссылка на заявку, актор, время, статус и комментарий. Порядок внутри заявки определяется id события. |

[Вторая миграция](../backend/migrations/versions/0002_assignments.py) добавляет assignments. Для каждого фонового захвата записываются request_id (первичный и внешний ключ), batch (UUID запуска), policy, slot (1 или 2), ram_limit (6 либо 12 ГиБ), position и started в UTC. Пара batch и position уникальна. Ручной запуск и отмена до старта не создают назначение. В PostgreSQL роли приложения разрешены чтение и вставка в assignments.

Пара (owner, key) уникальна. При повторе с теми же данными API возвращает прежний id, с изменёнными — 409. Решения согласующего входят в журнал событий. Статус CREATED существует только в журнале. Первая запись самой заявки сразу содержит QUEUED либо PENDING_APPROVAL. Согласующий не может принять собственную заявку. После положительного решения возможна отмена до запуска. Состояние и событие сохраняются атомарно. У роли platform_app нет прав обновлять и удалять события.

[Миграция 0003](../backend/migrations/versions/0003_dispatch_state.py) создаёт dispatch_state с одной строкой для единственного пула. Свободному пулу соответствуют пустые batch, owner и spec, elapsed равен нулю. При захвате пула условный UPDATE сохраняет UUID запуска, ссылку на пользователя и проверенный снимок Batch в JSON (номера, политика, лимит RAM). Список ограничен 50 номерами и читается целиком. Статусы остаются в requests. Роль приложения может читать и обновлять строку.

При назначении elapsed получает число модельных секунд с начала запуска в той же транзакции, что и запись assignments. Следующая позиция определяется по максимальной позиции в этом запуске. Очистка снимка сохраняет историю заявок и назначений. Откат до 0002 удаляет снимок, поэтому перед откатом нужно дождаться окончания запуска.

[Миграция 0004](../backend/migrations/versions/0004_pool.py) добавляет признак distributed в dispatch_state и две таблицы. В workers находятся два слота, UUID текущего экземпляра и время последнего сигнала в секундах Unix. В reservations хранятся временные резервы, по одному на слот и заявку. Строка содержит batch, позицию, vCPU, ГиБ RAM, экземпляр и срок принятия. Встроенный режим записывает instance=local. Свободный слот не имеет резерва. Назначение в assignments появляется после принятия и остаётся в истории. Не принятый резерв можно снять без события RUNNING. Поэтому позиция выбора может иметь пропуски.

В JSON params новых заявок сохраняются deployment_target (on_prem или cloud) и hours. Отсутствие этих полей у старой заявки эквивалентно on_prem без срока. В profile сохраняется версия описания каталога и для cloud_preview снимок расчёта quote в копейках. В result.tfvars присутствуют только разрешённые параметры ВМ. Откат схемы допускается после остановки и завершения всех запусков.

## Целевая модель

Ниже приведён проект для обсуждения. По умолчанию id — UUID, ссылки *_id — внешние ключи, время — timestamptz в UTC по часам БД. Для событий и частых измерений применяем bigint identity. Все поля обязательны, кроме явно условных. Исторические записи не удаляются каскадно. Единицы измерения входят в имена полей.

```mermaid
erDiagram
  users ||--o{ user_roles : has
  users ||--o{ sessions : opens
  users ||--o{ requests : submits
  services ||--o{ requests : defines
  requests ||--|{ request_events : records
  requests ||--o| approvals : requires
  requests ||--o{ assignments : receives
  workers ||--o{ assignments : accepts
  workers ||--o{ worker_pools : uses
  pools ||--o{ worker_pools : shares
  pools ||--o{ reservations : limits
  assignments ||--o{ reservations : holds
  requests ||--o{ resources : produces
  assignments ||--o| operation_metrics : measures
  experiments o|--o{ requests : groups
  experiments ||--o{ simulation_runs : compares
```

## Этап 2. Доступ и заявки

| Таблица | Поля и ограничения |
| --- | --- |
| users | id, email (уникальный после нормализации), password_hash, active, created_at |
| user_roles | Составной PK (user_id, role), role ∈ user, approver, admin |
| sessions | id, user_id, token_hash UNIQUE, expires_at, revoked_at при отзыве |
| services | id, code, version, title, enabled, approval_required, limits JSONB, sla_s > 0, UNIQUE(code, version). Одна активная версия на код |
| requests | id, user_id, service_id, mode, params JSONB, priority smallint 1…5, status, created_at, queued_at, started_at, finished_at, sla_s, idempotency_key, result JSONB, error_code, error_message. UNIQUE(user_id, idempotency_key) |
| approvals | request_id PK, reviewer_id → users, decision (approve или reject), reason, decided_at. Строка появляется при решении, причина обязательна при отказе |
| request_events | id, request_id, from_status (пусто при создании), to_status, occurred_at, actor_id → users или системный источник, reason при отказе, отмене или ошибке |
| audit_log | id, occurred_at, actor, action, object_type, object_id, outcome, details JSONB без секретов. Только добавление для роли приложения |

Версия услуги после первого использования неизменна, отключение запрещает новые заказы. В заявке сохраняются фактический SLA и режим. Повтор ключа с тем же содержимым возвращает прежнюю заявку, с иным содержимым даёт HTTP 409. Параметры проверяются схемой версии услуги. Индексы по (user_id, created_at DESC), (request_id, id) для событий и частичный (queued_at, id) для QUEUED.

| Из | В | Кто и при каком условии |
| --- | --- | --- |
| CREATED | PENDING_APPROVAL или QUEUED | API в транзакции создания после проверки правил |
| PENDING_APPROVAL | QUEUED или REJECTED | Согласующий однократно фиксирует решение |
| CREATED, PENDING_APPROVAL, QUEUED | CANCELLED | Владелец или администратор до принятия исполнителем |
| QUEUED | RUNNING | Назначенный исполнитель принимает действующее назначение |
| RUNNING | COMPLETED или FAILED | Исполнитель или процедура сверки при подтверждённом исходе |

REJECTED отличает отказ согласующего от отмены и технической ошибки. Конечные состояния не имеют исходящих переходов. Каждое изменение и событие записываются вместе с условием на прежний статус. queued_at и started_at заполняются при первом переходе, finished_at только в конечном состоянии. Порядок непустых времён неубывающий. Успех требует result, сбой требует error_code и безопасного сообщения. До соответствующего события поля пусты.

## Этапы 3–4. Выполнение

| Таблица | Поля и ограничения |
| --- | --- |
| workers | id экземпляра, name, state, capabilities JSONB, capacity JSONB, load JSONB, heartbeat_at. Доступность вычисляется по состоянию, свежести и отсутствию активного назначения |
| pools | id, name UNIQUE, kind (host, hypervisor, storage), capacity JSONB, observed_load JSONB, sampled_at |
| worker_pools | PK (worker_id, pool_id) |
| assignments | id, request_id, worker_id, assigned_at, accept_until, accepted_at, closed_at, state, policy, policy_config JSONB, prediction JSONB, decision_ms |
| reservations | PK (assignment_id, pool_id), demand JSONB, released_at при освобождении |
| resources | id, request_id, provider, target, external_id, spec JSONB, state, created_at, deleted_at после очистки. Уникальность активного (provider, target, external_id) |

Два частичных уникальных индекса на assignments по request_id и отдельно по worker_id при closed_at IS NULL обеспечивают один активный слот с каждой стороны. Состояния назначения — offered, accepted, uncertain, expired, cancelled, finished. accepted_at пусто до принятия, closed_at пусто у первых трёх состояний. Только истёкшее непринятое предложение можно назначить заново без сверки. Дополнительный уникальный индекс по request_id при accepted_at IS NOT NULL допускает только один фактический старт в MVP. Текущий исполнитель и его операция получаются соединением с assignments.

Размерности векторов — vCPU, ram_mib, disk_gib, io_mib_s. Для каждого пула и измерения учитываем фон и активные резервы. Потребление уже учтённых задач нельзя прибавлять к измеренной полной нагрузке повторно. При отсутствии раздельного фона используем максимум полной нагрузки и суммы резервов с постоянными выделениями. Устаревший снимок реального пула блокирует новые назначения до обновления. В mock применяются явно заданные синтетические ёмкости.

## Этапы 5–7. Измерения и исследования

| Таблица | Поля и ограничения |
| --- | --- |
| experiments | id, name, mode, config JSONB, seed, split, revision, created_at. В requests добавляется необязательный experiment_id |
| operation_metrics | assignment_id PK, operation_start, operation_end, cpu_avg_cores, cpu_peak_cores, ram_avg_mib, ram_peak_mib, read_bytes, write_bytes, sample_count, source |
| load_samples | id, sampled_at, scope (worker, pool, operation, resource), соответствующая ссылка worker_id, pool_id, assignment_id или resource_id, показатели CPU, RAM, I/O. CHECK ровно одной ссылки нужного типа |
| profiles | id, service_id, mode, parameter_class, snapshot_at, sample_count, statistics JSONB, source_config JSONB с критериями отбора и хешем выборки |
| simulation_runs | id, experiment_id, policy, weights JSONB, stream_hash, summary JSONB, elapsed_ms |
| simulation_results | PK (run_id → simulation_runs, job_no), service_code, worker_no, priority, arrival_s, start_s, finish_s, sla_s, decision_ms |

Пропуски телеметрии хранятся как NULL с указанием источника. Индексы измерений по объекту и времени. Симулятор пишет CSV без подключения к БД, импорт выполняет backend. Синтетические задания не помещаются в рабочую очередь. Времена ожидания и обработки вычисляются по первичным отметкам, формулы приведены в [методике](experiment_methodology.md).
