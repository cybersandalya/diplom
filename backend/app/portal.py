import logging
import os
import secrets
from contextlib import asynccontextmanager, nullcontext
from datetime import UTC, datetime
from hashlib import sha256
from time import time
from typing import Annotated, Literal
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr
from sqlalchemy import MetaData, delete, or_, select, update
from sqlalchemy.engine import RowMapping
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from .automation.cloud import TARIFF, prepare
from .automation.local_git import provision
from .catalog.services import PRIORITY, Order, catalog, profile
from .database import data_dir, database, dispatcher_lock, migrate
from .dispatch.monitor import assignments_csv, snapshot
from .dispatch.pool import free, lock_pool
from .dispatch.runtime import Batch, Dispatcher

router = APIRouter(prefix="/api")
hasher = PasswordHasher()
log = logging.getLogger(__name__)


def utc():
    return datetime.now(UTC)


def timestamp(value):
    return value.replace(tzinfo=UTC) if value and not value.tzinfo else value


@asynccontextmanager
async def lifespan(app):
    engine = database()
    try:
        with dispatcher_lock(engine):
            # Изменения PostgreSQL выполняет только оператор миграций.
            if engine.dialect.name == "sqlite":
                migrate(engine)
            meta = MetaData()
            meta.reflect(
                engine,
                only=[
                    "users",
                    "sessions",
                    "requests",
                    "events",
                    "assignments",
                    "dispatch_state",
                    "workers",
                    "reservations",
                ],
            )
            app.state.engine = engine
            app.state.tables = meta.tables
            app.state.local_git = os.getenv("INFRAFLOW_LOCAL_GIT") == "1"
            app.state.dispatcher = Dispatcher(app.state, transition, utc)
            try:
                app.state.dispatcher.restore()
                yield
            finally:
                app.state.dispatcher.close()
    finally:
        engine.dispose()


def writable(request: Request):
    if request.headers.get("X-InfraFlow") != "portal":
        raise HTTPException(403, "Нужен запрос от портала")
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "Недопустимый источник запроса")


write = [Depends(writable)]


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: SecretStr = Field(min_length=10, max_length=128)


def digest(token):
    return sha256(token.encode()).hexdigest()


def public(user):
    return {k: user[k] for k in ("id", "email", "role")}


def identity(request: Request):
    state = request.app.state
    users, sessions = state.tables["users"], state.tables["sessions"]
    with state.engine.connect() as conn:
        return (
            conn.execute(
                select(users)
                .join(sessions)
                .where(
                    sessions.c.token_hash
                    == digest(request.cookies.get("infraflow", "")),
                    sessions.c.expires > int(time()),
                )
            )
            .mappings()
            .first()
        )


SessionUser = Annotated[RowMapping | None, Depends(identity)]


def current(user: SessionUser):
    if not user:
        raise HTTPException(401, "Войдите в портал")
    return user


CurrentUser = Annotated[RowMapping, Depends(current)]


@router.get("/ready")
def readiness(request: Request):
    state = request.app.state
    with state.engine.connect() as conn:
        conn.execute(select(state.tables["dispatch_state"].c.id)).one()
    return {"ready": True}


def admin(user: CurrentUser):
    if user.role != "admin":
        raise HTTPException(403, "Нужна роль администратора")


@router.get("/admin/monitor", dependencies=[Depends(admin)])
def monitor(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return snapshot(request.app.state)


@router.get("/admin/assignments.csv", dependencies=[Depends(admin)])
def export_assignments(request: Request):
    return Response(
        content=assignments_csv(request.app.state),
        media_type="text/csv",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": "attachment; filename=mock-assignments.csv",
        },
    )


@router.get("/portal")
def portal(request: Request, response: Response, user: SessionUser):
    state = request.app.state
    active = state.dispatcher.current()
    response.headers["Cache-Control"] = "no-store"
    return {
        "account": public(user) if user else None,
        "dispatch": active if active and user and active["owner"] == user.id else None,
        "services": catalog(state.local_git),
        "tariff": TARIFF,
        "priorities": PRIORITY,
        "database": state.engine.dialect.name,
    }


@router.post("/auth/logout", dependencies=write)
def logout(request: Request, response: Response):
    state = request.app.state
    sessions = state.tables["sessions"]
    previous = digest(request.cookies.get("infraflow", ""))
    with state.engine.begin() as conn:
        conn.execute(delete(sessions).where(sessions.c.token_hash == previous))
    response.delete_cookie("infraflow")
    return {"ok": True}


@router.post("/auth/{action}", dependencies=write)
def auth(
    action: Literal["login", "register"],
    request: Request,
    response: Response,
    body: Credentials,
):
    state = request.app.state
    users, sessions = state.tables["users"], state.tables["sessions"]
    previous = digest(request.cookies.get("infraflow", ""))
    email = str(body.email).lower()
    password = body.password.get_secret_value()
    with state.engine.begin() as conn:
        if action == "register":
            try:
                conn.execute(
                    users.insert().values(
                        email=email, password_hash=hasher.hash(password), role="user"
                    )
                )
            except IntegrityError:
                raise HTTPException(409, "Эта почта уже зарегистрирована") from None
        user = (
            conn.execute(select(users).where(users.c.email == email)).mappings().first()
        )
        if action == "login":
            try:
                if not user or not hasher.verify(user.password_hash, password):
                    raise HTTPException(401, "Проверьте почту и пароль")
            except VerificationError:
                raise HTTPException(401, "Проверьте почту и пароль") from None
        token = secrets.token_urlsafe(32)
        conn.execute(
            delete(sessions).where(
                or_(
                    sessions.c.token_hash == previous, sessions.c.expires <= int(time())
                )
            )
        )
        conn.execute(
            sessions.insert().values(
                token_hash=digest(token), user_id=user.id, expires=int(time()) + 43200
            )
        )
    response.set_cookie(
        "infraflow",
        token,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
        max_age=43200,
    )
    return public(user)


@router.post("/dispatch", dependencies=write, status_code=202)
def dispatch(request: Request, body: Batch, user: CurrentUser):
    return request.app.state.dispatcher.start(user, body)


@router.get("/orders")
def orders(request: Request, response: Response, user: CurrentUser):
    state = request.app.state
    t = state.tables
    users, orders, events = t["users"], t["requests"], t["events"]
    response.headers["Cache-Control"] = "no-store"
    visible = orders.c.owner == user.id
    if user.role in ("approver", "admin"):
        visible = or_(
            visible,
            orders.c.status == "PENDING_APPROVAL",
            orders.c.id.in_(
                select(events.c.request_id).where(events.c.actor == user.id)
            ),
        )
    if user.role == "admin":
        visible = True
    with state.engine.connect() as conn:
        assignments = t["assignments"]
        rows = conn.execute(
            select(orders, users.c.email, assignments)
            .select_from(orders.join(users).outerjoin(assignments))
            .where(visible)
            .order_by(orders.c.id.desc())
        ).mappings()
        indexed = {}
        for row in rows:
            item = {column.name: row[column] for column in orders.c}
            item["email"] = row.email
            if row.batch:
                item["assignment"] = {c.name: row[c] for c in assignments.c}
                item["assignment"]["started"] = timestamp(row.started)
            item.pop("key")
            if row.owner != user.id and item["result"]:
                item["result"] = {"message": item["result"]["message"]}
            item.update(
                created=timestamp(row.created), queued=timestamp(row.queued), history=[]
            )
            indexed[row.id] = item
        if indexed:
            history = conn.execute(
                select(events, users.c.email)
                .join(users)
                .where(events.c.request_id.in_(indexed))
                .order_by(events.c.id)
            ).mappings()
            for event in history:
                indexed[event.request_id]["history"].append(
                    {
                        "status": event.status,
                        "at": timestamp(event.at),
                        "actor": event.email,
                        "note": event.note,
                    }
                )
    return list(indexed.values())


def record(conn, t, rid, user, status, note=""):
    conn.execute(
        t["events"]
        .insert()
        .values(request_id=rid, actor=user.id, status=status, at=utc(), note=note)
    )


@router.post("/orders", dependencies=write)
def create(
    body: Order,
    request: Request,
    idempotency_key: Annotated[UUID, Header()],
    user: CurrentUser,
):
    state = request.app.state
    t = state.tables
    orders = t["requests"]
    key = str(idempotency_key)
    try:
        spec = profile(body, state.local_git)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    status = "PENDING_APPROVAL" if spec["approval"] else "QUEUED"
    try:
        with state.engine.begin() as conn:
            rid = conn.scalar(
                orders.insert()
                .values(
                    owner=user.id,
                    key=key,
                    params=body.model_dump(),
                    profile=spec,
                    status=status,
                    created=utc(),
                    queued=utc() if status == "QUEUED" else None,
                    mode=spec["mode"],
                )
                .returning(orders.c.id)
            )
            record(conn, t, rid, user, "CREATED")
            record(conn, t, rid, user, status, "Правило окружения " + body.environment)
    except IntegrityError:
        with state.engine.connect() as conn:
            existing = (
                conn.execute(
                    select(orders).where(orders.c.owner == user.id, orders.c.key == key)
                )
                .mappings()
                .first()
            )
            if (
                not existing
                or {"deployment_target": "on_prem", "hours": None, **existing.params}
                != body.model_dump()
            ):
                raise HTTPException(
                    409, "Ключ уже использован для другой заявки"
                ) from None
            rid = existing.id
    return {"id": rid}


class Decision(BaseModel):
    note: str = Field(default="", max_length=500)


def transition(conn, t, rid, user, before, after, note="", **values):
    table = t["requests"]
    changed = conn.execute(
        update(table)
        .where(table.c.id == rid, table.c.status == before)
        .values(status=after, **values)
    )
    if changed.rowcount != 1:
        raise HTTPException(409, "Статус уже изменился. Обновите список.")
    record(conn, t, rid, user, after, note)


@router.post("/orders/{rid}/{action}", dependencies=write)
async def act(
    rid: int, action: str, body: Decision, request: Request, user: CurrentUser
):
    return await run_in_threadpool(
        perform, request.app.state, user, rid, action, body.note.strip()
    )


def perform(state, user, rid, action, note):
    t = state.tables
    table = t["requests"]
    dispatcher = state.dispatcher
    with (
        dispatcher.guard if action == "execute" else nullcontext(),
        state.engine.begin() as conn,
    ):
        if action == "cancel":
            lock_pool(conn, t)
        row = conn.execute(select(table).where(table.c.id == rid)).mappings().first()
        reviewer = user.role in ("approver", "admin")
        if not row or (row.owner != user.id and not reviewer):
            raise HTTPException(404, "Заявка не найдена")
        if action in ("approve", "reject"):
            if not reviewer or row.owner == user.id:
                raise HTTPException(403, "Требуется другой согласующий")
            if action == "reject" and not note:
                raise HTTPException(422, "Укажите причину отказа")
            target = "QUEUED" if action == "approve" else "REJECTED"
            transition(
                conn,
                t,
                rid,
                user,
                "PENDING_APPROVAL",
                target,
                note,
                queued=utc() if action == "approve" else None,
            )
            return {"status": target}
        if user.id != row.owner and (user.role != "admin" or action == "execute"):
            raise HTTPException(403, "Недостаточно прав")
        if action == "cancel":
            if row.status not in ("QUEUED", "PENDING_APPROVAL"):
                raise HTTPException(409, "Отмена доступна только до старта")
            transition(conn, t, rid, user, row.status, "CANCELLED", note)
            free(conn, t, rid)
            return {"status": "CANCELLED"}
        if action != "execute":
            raise HTTPException(404, "Неизвестное действие")
        saved = conn.scalar(select(t["dispatch_state"].c.spec))
        if saved and rid in saved["ids"]:
            raise HTTPException(409, "Эта заявка уже передана планировщику")
        if row.mode == "local_git" and not state.local_git:
            raise HTTPException(409, "Локальный Git отключён")
        transition(conn, t, rid, user, "QUEUED", "RUNNING", "Ручной запуск из портала")

    # Фиксируем RUNNING перед внешним вызовом. Повторный запуск проигрывает UPDATE.
    try:
        if row.mode == "local_git" and row.params["service"] == "Git":
            # В двух базах номера могут совпасть, у каждой заявки свой ключ.
            result = provision(
                data_dir() / "repositories", rid, UUID(row.key), row.params["option"]
            )
        elif row.mode == "cloud_preview":
            result = prepare(row.params, row.profile)
        elif row.mode == "mock":
            result = {
                "message": "Сценарий проверен в mock. Инфраструктурный ресурс не создан."
            }
        else:
            raise ValueError("Неизвестный режим")
        status = "COMPLETED"
    except Exception:
        log.exception("Ошибка исполнения заявки %s", rid)
        result = {"message": "Ошибка адаптера. Проверьте настройки услуги."}
        status = "FAILED"
    with state.engine.begin() as conn:
        transition(
            conn, t, rid, user, "RUNNING", status, result["message"], result=result
        )
    return {"status": status}
