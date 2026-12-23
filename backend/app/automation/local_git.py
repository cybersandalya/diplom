"""Разрешён только локальный bare-репозиторий в выделенном каталоге."""

import os
import subprocess
from pathlib import Path
from uuid import UUID


def provision(root: Path, request_id: int, key: UUID, branch: str):
    if branch not in {"main", "develop"}:
        raise ValueError("Недопустимая ветка")
    target = root / f"request-{request_id}-{key.hex}.git"
    root.mkdir(exist_ok=True, parents=True, mode=0o700)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

    def git(*args):
        return subprocess.run(
            ["git", *args],
            capture_output=True,
            check=True,
            timeout=10,
            env=env,
            text=True,
        ).stdout.strip()

    if target.is_symlink() or target.is_junction():
        raise ValueError("Недопустимый путь")
    if not target.exists():
        target.mkdir(mode=0o700)
        git("init", "--bare", "--template=", "--initial-branch=" + branch, str(target))
    if (
        git("-C", str(target), "rev-parse", "--is-bare-repository") != "true"
        or git("-C", str(target), "symbolic-ref", "HEAD") != "refs/heads/" + branch
    ):
        raise ValueError("Ошибка проверки репозитория")
    return {
        "message": "Локальный Git-репозиторий создан и проверен",
        "path": (
            f"./.infraflow/repositories/{target.name}"
            if os.getenv("INFRAFLOW_GIT_BIND") == "1"
            else target.as_uri()
        ),
    }
