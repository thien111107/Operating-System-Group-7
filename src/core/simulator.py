

from __future__ import annotations

from typing import List, Optional

from .models import (
    MemoryBlock,
    MemoryBlockLinkedList,
    MemoryBlockNode,
    OpType,
    SimConfig,
    SimulationSnapshot,
    StepMetrics,
    StepStatus,
    Strategy,
    StrategySummary,
    TraceEntry,
    ValidationResult,
    WorkloadOp,
)


class MemorySimulator:
    def __init__(self) -> None:
        self.config: SimConfig = SimConfig()
        self.blocks: MemoryBlockLinkedList = MemoryBlockLinkedList()
        self.last_touched_start: Optional[int] = None
        self._auto_id_counter: int = 0
        self.current_metrics: StepMetrics = StepMetrics()
        self.trace: List[TraceEntry] = []
        self.history: List[SimulationSnapshot] = []
        self.workload: List[WorkloadOp] = []
        self.current_step_index: int = 0

    @staticmethod
    def validate_config(cfg: SimConfig) -> ValidationResult:
        res = ValidationResult()
        if cfg.total_memory <= 0:
            res.ok = False
            res.errors.append("total_memory must be greater than 0.")
        if cfg.align_unit <= 0:
            res.ok = False
            res.errors.append("align_unit must be >= 1.")
        elif cfg.total_memory > 0 and cfg.align_unit > cfg.total_memory:
            res.ok = False
            res.errors.append("align_unit cannot exceed total_memory.")
        if cfg.min_split_size < 0:
            res.ok = False
            res.errors.append("min_split_size must be >= 0.")
        return res

    @staticmethod
    def compute_aligned_size(cfg: SimConfig, requested_size: int) -> int:
        if requested_size <= 0:
            return 0
        align = max(1, cfg.align_unit)
        return ((requested_size - 1) // align + 1) * align

    def reset(self, cfg: SimConfig) -> ValidationResult:
        val = self.validate_config(cfg)
        if not val.ok:
            return val

        self.config = SimConfig(
            total_memory=cfg.total_memory,
            align_unit=cfg.align_unit,
            min_split_size=cfg.min_split_size,
            strategy=cfg.strategy,
            coalesce=cfg.coalesce,
            seed=cfg.seed,
        )
        self.blocks.clear()
        self.blocks.append(MemoryBlock(start=0, size=self.config.total_memory, is_free=True))
        self.last_touched_start = None
        self._auto_id_counter = 0
        self.current_metrics = self._compute_metrics(self.blocks)
        self.trace = []
        self.history = [self._capture_snapshot(0, None)]
        self.current_step_index = 0
        return val
