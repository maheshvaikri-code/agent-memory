"""Data access for the fresh split: its own worlds and tasks, read with the parser of tests/eval/bench."""
import json
from pathlib import Path
from typing import List

from tests.eval.bench import model

BENCH2 = Path(__file__).parent
WORLD_DIR = BENCH2 / "worlds"
TASK_DIR = BENCH2 / "tasks"
RUNS = BENCH2 / "runs"
WORLDS = ("embedded", "gameserver", "compiler")


def present() -> List[str]:
    return [w for w in WORLDS if (WORLD_DIR / f"{w}.json").exists()]


def load_world(name: str) -> model.World:
    path = WORLD_DIR / f"{name}.json"
    return model.parse_world(name, json.loads(path.read_text(encoding="utf-8")))


def load_tasks() -> List[model.Task]:
    worlds = {name: load_world(name) for name in present()}
    tasks: List[model.Task] = []
    for name in WORLDS:
        path = TASK_DIR / f"test-{name}.json"
        if path.exists():
            tasks.extend(model.parse_tasks(json.loads(path.read_text(encoding="utf-8")), worlds))
    return tasks
