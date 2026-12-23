from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..automation.cloud import quote

# Справочные профили для экспериментов. CPU и RAM относятся к операции.
SERVICES = {
    "VM": ("Виртуальная машина", ["Ubuntu 24.04", "Debian 12"], 90, 4, 6, 180),
    "PostgreSQL": (
        "База данных PostgreSQL",
        ["PostgreSQL 16", "PostgreSQL 17"],
        30,
        2,
        3,
        90,
    ),
    "Docker": ("Docker-приложение", ["Nginx", "Redis"], 45, 3, 4, 100),
    "Git": ("Git-репозиторий", ["main", "develop"], 15, 1, 1, 75),
    "Linux": ("Linux-окружение", ["Python 3.12", "Node.js 24"], 60, 2, 2, 120),
}
PRIORITY = {"DEV": 1, "TEST": 2, "BUILD": 3, "STAGE": 4, "PROD": 5}


class Order(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    service: str
    name: str = Field(pattern=r"^[a-z][a-z0-9-]{1,39}$")
    project: str = Field(min_length=2, max_length=64)
    environment: Literal["DEV", "TEST", "BUILD", "STAGE", "PROD"]
    option: str
    reason: str = Field(default="", max_length=500)
    deployment_target: Literal["on_prem", "cloud"] = "on_prem"
    hours: int | None = Field(default=None, ge=1, le=744, strict=True)


def catalog(local_git):
    return [
        {
            "code": code,
            "version": 1,
            "title": title,
            "options": options,
            "estimate": estimate,
            "cpu": cpu,
            "ram": ram,
            "sla": sla,
            "mode": "local_git" if local_git and code == "Git" else "mock",
        }
        for code, (title, options, estimate, cpu, ram, sla) in SERVICES.items()
    ]


def profile(order, local_git):
    service = next((s for s in catalog(local_git) if s["code"] == order.service), None)
    if not service or order.option not in service["options"]:
        raise ValueError("Недопустимый профиль услуги")
    approval = order.environment in ("PROD", "STAGE")
    if approval and len(order.reason) < 5:
        raise ValueError("Опишите цель запроса для согласования (от 5 символов)")
    if order.deployment_target == "cloud":
        if order.service != "VM" or order.hours is None:
            raise ValueError("Для Cloud выберите ВМ и срок от 1 до 744 часов")
        service = {**service, "mode": "cloud_preview", "quote": quote(order.hours)}
    elif order.hours is not None:
        raise ValueError("Срок задаётся только для Cloud")
    return {**service, "approval": approval, "priority": PRIORITY[order.environment]}
