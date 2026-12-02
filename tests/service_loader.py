"""Isolate top-level `app` imports when running multiple FastAPI apps in one pytest process."""

from __future__ import annotations

import importlib
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

ROOT_DIR = Path(__file__).resolve().parents[1]


@contextmanager
def loaded_service_app(service_dir: str) -> Iterator[tuple[Any, Any]]:
    """Temporarily load `app.core.config.settings` and `app.main.app` from `apps/<service_dir>`."""
    target_path = str((ROOT_DIR / "apps" / service_dir).resolve())
    app_dirs = {
        str((ROOT_DIR / "apps" / "lms-api").resolve()),
        str((ROOT_DIR / "apps" / "analytics-api").resolve()),
    }
    saved_modules = {k: v for k, v in sys.modules.items() if k == "app" or k.startswith("app.")}
    saved_sys_path = list(sys.path)
    try:
        for mod_name in list(saved_modules):
            del sys.modules[mod_name]
        sys.path[:] = [target_path] + [p for p in saved_sys_path if p not in app_dirs]
        cfg_mod = importlib.import_module("app.core.config")
        main_mod = importlib.import_module("app.main")
        yield cfg_mod.settings, main_mod.app
    finally:
        for mod_name in list(sys.modules):
            if mod_name == "app" or mod_name.startswith("app."):
                del sys.modules[mod_name]
        sys.modules.update(saved_modules)
        sys.path[:] = saved_sys_path
