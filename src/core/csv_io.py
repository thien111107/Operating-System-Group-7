from __future__ import annotations

import csv
import io
import random
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple

from .models import (
    OpType,
    SimConfig,
    Strategy,
    StrategySummary,
    TraceEntry,
    ValidationResult,
    WorkloadOp,
)


class WorkloadPreset(int, Enum):
    EXTERNAL_FRAG_DEMO = 0
    INTERNAL_FRAG_DEMO = 1
    ERROR_HANDLING_DEMO = 2
    SEEDED_RANDOM_MIX = 3


@dataclass
class CsvLoadResult:
    config: SimConfig = field(default_factory=SimConfig)
    has_config: bool = False
    ops: List[WorkloadOp] = field(default_factory=list)
    validation: ValidationResult = field(default_factory=ValidationResult)


def try_parse_int(raw: str) -> Optional[int]:
    s = raw.strip()
    if not s or s.startswith("-"):
        return None
    try:
        if s.lower().startswith("0x"):
            return int(s, 16)
        if not s.isdigit():
            return None
        return int(s, 10)
    except ValueError:
        return None


def try_parse_bool(raw: str) -> Optional[bool]:
    s = raw.strip().lower()
    if s in ("1", "true", "yes", "on"):
        return True
    if s in ("0", "false", "no", "off"):
        return False
    return None


def try_parse_strategy(raw: str) -> Optional[Strategy]:
    mapping = {
        "first-fit": Strategy.FIRST_FIT,
        "firstfit": Strategy.FIRST_FIT,
        "ff": Strategy.FIRST_FIT,
        "best-fit": Strategy.BEST_FIT,
        "bestfit": Strategy.BEST_FIT,
        "bf": Strategy.BEST_FIT,
        "worst-fit": Strategy.WORST_FIT,
        "worstfit": Strategy.WORST_FIT,
        "wf": Strategy.WORST_FIT,
    }
    return mapping.get(raw.strip().lower())


def try_parse_op(raw: str) -> Optional[OpType]:
    mapping = {
        "alloc": OpType.ALLOC,
        "malloc": OpType.ALLOC,
        "free": OpType.FREE,
        "dealloc": OpType.FREE,
        "free_all": OpType.FREE_ALL,
        "freeall": OpType.FREE_ALL,
        "compact": OpType.COMPACT,
    }
    return mapping.get(raw.strip().lower())
