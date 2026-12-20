from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Strategy(str, Enum):
    FIRST_FIT = "First-Fit"
    BEST_FIT = "Best-Fit"
    WORST_FIT = "Worst-Fit"


class OpType(str, Enum):
    ALLOC = "ALLOC"
    FREE = "FREE"
    FREE_ALL = "FREE_ALL"
    COMPACT = "COMPACT"


class StepStatus(str, Enum):
    OK = "OK"
    FAILED_NO_MEM = "FAIL_NO_MEM"
    FAILED_EXT_FRAG = "FAIL_EXT_FRAG"
    FAULT_SIZE = "FAULT_SIZE"
    FAULT_DUP_ID = "FAULT_DUP_ID"
    FAULT_FREE = "FAULT_FREE"
    FAULT_UNSUPPORTED = "FAULT_UNSUPPORTED"


@dataclass
class SimConfig:
    total_memory: int = 1024
    align_unit: int = 16
    min_split_size: int = 16
    strategy: Strategy = Strategy.FIRST_FIT
    coalesce: bool = True
    seed: int = 42


@dataclass
class WorkloadOp:
    op: OpType = OpType.ALLOC
    pid: str = ""
    size: int = 0
    alloc_id: str = ""
    address: Optional[int] = None
    note: str = ""
    step: int = 0
    line_number: int = 0


@dataclass
class MemoryBlock:
    start: int
    size: int
    is_free: bool = True
    pid: str = ""
    alloc_id: str = ""
    requested_size: int = 0
    internal_frag: int = 0
    alloc_step: int = 0

    def copy(self) -> MemoryBlock:
        return MemoryBlock(
            start=self.start,
            size=self.size,
            is_free=self.is_free,
            pid=self.pid,
            alloc_id=self.alloc_id,
            requested_size=self.requested_size,
            internal_frag=self.internal_frag,
            alloc_step=self.alloc_step,
        )
