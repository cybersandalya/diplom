"""Учебный расчёт фиксированного размера ВМ. Не обращается к провайдеру."""

TARIFF = {
    "version": "demo-1",
    "hourly_kopecks": 450,
    "cpu": 2,
    "ram_gib": 4,
    "disk_gib": 20,
}


def quote(hours):
    return {**TARIFF, "hours": hours, "total_kopecks": TARIFF["hourly_kopecks"] * hours}


def prepare(params, profile):
    """Только разрешённые переменные JSON. Нет генерации HCL из строк заявки."""
    vm = profile["quote"]
    return {
        "message": "Подготовлены переменные Terraform. ВМ не создавалась, списаний нет.",
        "tfvars": {
            "vm_name": params["name"],
            "os_image": params["option"],
            "vcpu": vm["cpu"],
            "ram_gib": vm["ram_gib"],
            "disk_gib": vm["disk_gib"],
            "hours": vm["hours"],
            "hourly_kopecks": vm["hourly_kopecks"],
        },
    }
