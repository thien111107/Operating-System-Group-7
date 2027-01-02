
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


def _try_parse_int(raw: str) -> Optional[int]:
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


def _try_parse_bool(raw: str) -> Optional[bool]:
    s = raw.strip().lower()
    if s in ("1", "true", "yes", "on"):
        return True
    if s in ("0", "false", "no", "off"):
        return False
    return None


class CsvIO:
    """CSV reader, validator, exporter, and deterministic preset generator."""

    @staticmethod
    def try_parse_strategy(raw: str) -> Optional[Strategy]:
        s = raw.strip().lower()
        mapping = {
            "first-fit": Strategy.FIRST_FIT,
            "firstfit": Strategy.FIRST_FIT,
            "first_fit": Strategy.FIRST_FIT,
            "ff": Strategy.FIRST_FIT,
            "best-fit": Strategy.BEST_FIT,
            "bestfit": Strategy.BEST_FIT,
            "best_fit": Strategy.BEST_FIT,
            "bf": Strategy.BEST_FIT,
            "worst-fit": Strategy.WORST_FIT,
            "worstfit": Strategy.WORST_FIT,
            "worst_fit": Strategy.WORST_FIT,
            "wf": Strategy.WORST_FIT,
        }
        return mapping.get(s)

    @staticmethod
    def try_parse_op(raw: str) -> Optional[OpType]:
        s = raw.strip().lower()
        mapping = {
            "alloc": OpType.ALLOC,
            "malloc": OpType.ALLOC,
            "allocate": OpType.ALLOC,
            "free": OpType.FREE,
            "dealloc": OpType.FREE,
            "release": OpType.FREE,
            "free_all": OpType.FREE_ALL,
            "freeall": OpType.FREE_ALL,
            "kill": OpType.FREE_ALL,
            "terminate": OpType.FREE_ALL,
            "compact": OpType.COMPACT,
            "compaction": OpType.COMPACT,
        }
        return mapping.get(s)

    @classmethod
    def load_workload_csv(cls, file_path: str) -> CsvLoadResult:
        try:
            with open(file_path, "r", encoding="utf-8-sig", newline="") as f:
                content = f.read()
        except OSError as exc:
            res = CsvLoadResult()
            res.validation.ok = False
            res.validation.errors.append(f"Cannot open file '{file_path}': {exc}")
            return res
        return cls.parse_workload_csv_string(content)

    @classmethod
    def parse_workload_csv_string(cls, content: str) -> CsvLoadResult:
        res = CsvLoadResult()
        if content.startswith("\ufeff"):
            content = content[1:]

        header_found = False
        col_idx: Dict[str, int] = {}

        for line_num, raw_line in enumerate(content.splitlines(), start=1):
            trimmed = raw_line.strip()
            if not trimmed:
                continue

            if trimmed.startswith("#"):
                body = trimmed[1:].strip()
                parts = [p.strip() for p in next(csv.reader([body]))] if body else []
                if parts and parts[0].lower() == "config":
                    if len(parts) < 3:
                        res.validation.ok = False
                        res.validation.errors.append(
                            f"Line {line_num}: Invalid # CONFIG directive (expected # CONFIG,key,value)."
                        )
                        continue
                    key = parts[1].lower()
                    val = parts[2]
                    res.has_config = True
                    if key == "total_memory":
                        parsed = _try_parse_int(val)
                        if parsed is None:
                            res.validation.ok = False
                            res.validation.errors.append(f"Line {line_num}: Invalid total_memory '{val}'.")
                        else:
                            res.config.total_memory = parsed
                    elif key == "align_unit":
                        parsed = _try_parse_int(val)
                        if parsed is None:
                            res.validation.ok = False
                            res.validation.errors.append(f"Line {line_num}: Invalid align_unit '{val}'.")
                        else:
                            res.config.align_unit = parsed
                    elif key == "min_split_size":
                        parsed = _try_parse_int(val)
                        if parsed is None:
                            res.validation.ok = False
                            res.validation.errors.append(f"Line {line_num}: Invalid min_split_size '{val}'.")
                        else:
                            res.config.min_split_size = parsed
                    elif key == "strategy":
                        st = cls.try_parse_strategy(val)
                        if st is None:
                            res.validation.ok = False
                            res.validation.errors.append(f"Line {line_num}: Unknown strategy '{val}'.")
                        else:
                            res.config.strategy = st
                    elif key == "coalesce":
                        b = _try_parse_bool(val)
                        if b is None:
                            res.validation.ok = False
                            res.validation.errors.append(f"Line {line_num}: Invalid coalesce flag '{val}'.")
                        else:
                            res.config.coalesce = b
                    elif key == "seed":
                        parsed = _try_parse_int(val)
                        if parsed is None:
                            res.validation.ok = False
                            res.validation.errors.append(f"Line {line_num}: Invalid seed '{val}'.")
                        else:
                            res.config.seed = parsed
                    else:
                        res.validation.warnings.append(
                            f"Line {line_num}: Unknown CONFIG key '{key}' ignored."
                        )
                continue

            cols = [c.strip() for c in next(csv.reader([raw_line]))]
            if not header_found:
                header_found = True
                for i, name in enumerate(cols):
                    col_idx[name.lower()] = i
                for req in ("op", "pid", "size"):
                    if req not in col_idx:
                        res.validation.ok = False
                        res.validation.errors.append(
                            f"Line {line_num}: Missing required CSV header column '{req}'."
                        )
                if not res.validation.ok:
                    return res
                continue

            def get_col(name: str) -> str:
                idx = col_idx.get(name)
                if idx is None or idx >= len(cols):
                    return ""
                return cols[idx]

            op = WorkloadOp(line_number=line_num)

            step_str = get_col("step")
            if step_str:
                parsed_step = _try_parse_int(step_str)
                if parsed_step is None:
                    res.validation.ok = False
                    res.validation.errors.append(f"Line {line_num}: Invalid step '{step_str}'.")
                    continue
                op.step = parsed_step
            else:
                op.step = len(res.ops) + 1

            op_str = get_col("op")
            parsed_op = cls.try_parse_op(op_str)
            if parsed_op is None:
                res.validation.ok = False
                res.validation.errors.append(f"Line {line_num}: Invalid op '{op_str}'.")
                continue
            op.op = parsed_op

            op.pid = get_col("pid")
            op.alloc_id = get_col("alloc_id")
            op.note = get_col("note")

            size_str = get_col("size")
            if op.op == OpType.ALLOC:
                parsed_size = _try_parse_int(size_str) if size_str else None
                if parsed_size is None:
                    res.validation.ok = False
                    res.validation.errors.append(
                        f"Line {line_num}: ALLOC requires a non-negative integer size."
                    )
                    continue
                if not op.pid:
                    res.validation.ok = False
                    res.validation.errors.append(f"Line {line_num}: ALLOC requires a non-empty pid.")
                    continue
                op.size = parsed_size
            elif size_str:
                parsed_size = _try_parse_int(size_str)
                if parsed_size is None:
                    res.validation.ok = False
                    res.validation.errors.append(f"Line {line_num}: Invalid size '{size_str}'.")
                    continue
                op.size = parsed_size

            addr_str = get_col("address")
            if addr_str:
                parsed_addr = _try_parse_int(addr_str)
                if parsed_addr is None:
                    res.validation.ok = False
                    res.validation.errors.append(f"Line {line_num}: Invalid address '{addr_str}'.")
                    continue
                op.address = parsed_addr

            if op.op == OpType.FREE and not op.alloc_id and op.address is None and not op.pid:
                res.validation.ok = False
                res.validation.errors.append(
                    f"Line {line_num}: FREE must specify at least one of alloc_id, address, or pid."
                )
                continue

            res.ops.append(op)

        if not header_found:
            res.validation.ok = False
            res.validation.errors.append("CSV file is empty or missing header row.")
        elif not res.ops and res.validation.ok:
            res.validation.warnings.append("CSV contains header only and 0 operations.")
        return res

    @staticmethod
    def _write_config_header(writer_buf: io.StringIO, cfg: SimConfig, include_strategy: bool = True) -> None:
        writer_buf.write(f"# CONFIG,total_memory,{cfg.total_memory}\n")
        writer_buf.write(f"# CONFIG,align_unit,{cfg.align_unit}\n")
        writer_buf.write(f"# CONFIG,min_split_size,{cfg.min_split_size}\n")
        if include_strategy:
            writer_buf.write(f"# CONFIG,strategy,{cfg.strategy.value}\n")
        writer_buf.write(f"# CONFIG,coalesce,{1 if cfg.coalesce else 0}\n")
        if include_strategy:
            writer_buf.write(f"# CONFIG,seed,{cfg.seed}\n")
