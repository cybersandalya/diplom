"""Детерминированные исходы операций без внешних эффектов."""

import os
from math import isfinite

from ..catalog.services import SERVICES


def simulate(job, speed, wait):
    """wait возвращает True при прерывании. Сценарий задаёт только оператор."""
    if job.service not in SERVICES:
        raise ValueError("Неизвестный адаптер Mock")
    seconds = job.estimate / speed
    timeout = float(os.getenv("INFRAFLOW_MOCK_TIMEOUT", "60"))
    if not isfinite(timeout) or timeout <= 0:
        raise ValueError("Тайм-аут Mock должен быть положительным")
    if wait(min(seconds, timeout)):
        code, message = "INTERRUPTED", "Выполнение прервано остановкой стенда"
    elif seconds > timeout:
        code, message = "TIMEOUT", "Истекло время выполнения Mock"
    elif os.getenv("INFRAFLOW_MOCK_FAIL") == job.service:
        code, message = "SIMULATED_FAILURE", "Модельный отказ услуги " + job.service
    else:
        return "COMPLETED", {"message": "Mock завершён. Ресурс не выделялся."}
    return "FAILED", {"message": message, "code": code}
