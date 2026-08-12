"""Полное сохранение и загрузка состояния мультивселенной в JSON."""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Optional

import config
from universe import Multiverse


def _ensure_dir() -> str:
    os.makedirs(config.STATES_DIR, exist_ok=True)
    return config.STATES_DIR


def default_name(prefix: str = "state") -> str:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{prefix}_{stamp}.json"


def save_state(mv: Multiverse, path: Optional[str] = None) -> str:
    _ensure_dir()
    if path is None:
        path = os.path.join(config.STATES_DIR, default_name())
    elif not os.path.dirname(path):
        path = os.path.join(config.STATES_DIR, path)
    payload = mv.to_dict()
    payload["_meta"] = {
        "saved_at": datetime.now().isoformat(timespec="seconds"),
        "format": 1,
        "project": "Emotion-Driven Multiverse",
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    return path


def load_state(path: str) -> Multiverse:
    if not os.path.exists(path) and not os.path.dirname(path):
        path = os.path.join(config.STATES_DIR, path)
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    data.pop("_meta", None)
    return Multiverse.from_dict(data)


def list_states() -> list:
    _ensure_dir()
    files = [
        os.path.join(config.STATES_DIR, name)
        for name in os.listdir(config.STATES_DIR)
        if name.endswith(".json")
    ]
    files.sort(key=os.path.getmtime, reverse=True)
    return files
