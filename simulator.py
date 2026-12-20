#dựng khung cơ bản logic 
#đoạn code dưới bỏ vào file simulator.py


from __future__ import annotations

from typing import List, Optional

from src.core.models import ( # type: ignore
    MemoryBlock,
    MemoryBlockLinkedList,
    SimConfig,
    SimulationSnapshot,
    StepMetrics,
    TraceEntry,
    ValidationResult,
    WorkloadOp,
)


class EngineSkeleton:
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
        self.config = cfg
        self.blocks.clear()
        self.blocks.append(MemoryBlock(start=0, size=self.config.total_memory, is_free=True))
        self.last_touched_start = None
        self._auto_id_counter = 0
        self.trace = []
        self.history = []
        self.current_step_index = 0
        return val
