from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Iterator, List, Optional, Tuple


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


class MemoryBlockNode:
    """Doubly linked list node holding a MemoryBlock partition."""

    __slots__ = ("block", "prev", "next")

    def __init__(
        self,
        block: MemoryBlock,
        prev_node: Optional[MemoryBlockNode] = None,
        next_node: Optional[MemoryBlockNode] = None,
    ) -> None:
        self.block: MemoryBlock = block
        self.prev: Optional[MemoryBlockNode] = prev_node
        self.next: Optional[MemoryBlockNode] = next_node


class MemoryBlockLinkedList:
    """Doubly linked list of contiguous memory partitions ordered by start address."""

    def __init__(self) -> None:
        self.head: Optional[MemoryBlockNode] = None
        self.tail: Optional[MemoryBlockNode] = None
        self._size: int = 0

    def clear(self) -> None:
        self.head = None
        self.tail = None
        self._size = 0

    def append(self, block: MemoryBlock) -> MemoryBlockNode:
        node = MemoryBlockNode(block)
        if self.tail is None:
            self.head = node
            self.tail = node
        else:
            node.prev = self.tail
            self.tail.next = node
            self.tail = node
        self._size += 1
        return node

    def insert_after(self, node: MemoryBlockNode, new_block: MemoryBlock) -> MemoryBlockNode:
        """Insert a new node immediately after `node` in O(1)."""
        new_node = MemoryBlockNode(new_block, prev_node=node, next_node=node.next)
        if node.next is not None:
            node.next.prev = new_node
        else:
            self.tail = new_node
        node.next = new_node
        self._size += 1
        return new_node

    def remove(self, node: MemoryBlockNode) -> None:
        """Unlink `node` from the doubly linked list in O(1)."""
        if node.prev is not None:
            node.prev.next = node.next
        else:
            self.head = node.next

        if node.next is not None:
            node.next.prev = node.prev
        else:
            self.tail = node.prev

        node.prev = None
        node.next = None
        self._size -= 1

    def iter_nodes(self) -> Iterator[MemoryBlockNode]:
        cur = self.head
        while cur is not None:
            nxt = cur.next
            yield cur
            cur = nxt

    def to_list(self) -> List[MemoryBlock]:
        return [node.block.copy() for node in self.iter_nodes()]

    def from_list(self, blocks: List[MemoryBlock]) -> None:
        self.clear()
        for blk in blocks:
            self.append(blk.copy())

    def check_link_integrity(self) -> Tuple[bool, str]:
        if self._size == 0:
            if self.head is not None or self.tail is not None:
                return False, "Empty linked list has non-None head/tail."
            return True, ""

        if self.head is None or self.tail is None:
            return False, "Non-empty linked list missing head or tail."
        if self.head.prev is not None:
            return False, "head.prev is not None."
        if self.tail.next is not None:
            return False, "tail.next is not None."

        count = 0
        cur = self.head
        prev_seen: Optional[MemoryBlockNode] = None
        while cur is not None:
            if cur.prev is not prev_seen:
                return False, f"Broken prev pointer at node #{count}."
            prev_seen = cur
            cur = cur.next
            count += 1
            if count > self._size + 1:
                return False, "Cycle detected in linked list."

        if prev_seen is not self.tail:
            return False, "Last node does not match tail."
        if count != self._size:
            return False, f"Linked list size mismatch: counted {count} != _size {self._size}."
        return True, ""

    def __len__(self) -> int:
        return self._size

    def __iter__(self) -> Iterator[MemoryBlock]:
        cur = self.head
        while cur is not None:
            yield cur.block
            cur = cur.next

    def __getitem__(self, index: int) -> MemoryBlock:
        if index < 0:
            index += self._size
        if index < 0 or index >= self._size:
            raise IndexError("MemoryBlockLinkedList index out of range")
        cur = self.head
        for _ in range(index):
            assert cur is not None
            cur = cur.next
        assert cur is not None
        return cur.block


@dataclass
class StepMetrics:
    total_memory: int = 0
    allocated_bytes: int = 0
    requested_bytes: int = 0
    free_bytes: int = 0
    internal_frag_bytes: int = 0
    external_frag_bytes: int = 0
    largest_free_block: int = 0
    allocated_block_count: int = 0
    free_block_count: int = 0
    utilization_pct: float = 0.0
    committed_pct: float = 0.0
    internal_frag_pct: float = 0.0
    external_frag_pct: float = 0.0


@dataclass
class TraceEntry:
    step: int = 0
    op: OpType = OpType.ALLOC
    pid: str = ""
    requested_size: int = 0
    alloc_id: str = ""
    status: StepStatus = StepStatus.OK
    address: Optional[int] = None
    actual_size: int = 0
    internal_frag: int = 0
    search_steps: int = 0
    latency_us: float = 0.0
    metrics: StepMetrics = field(default_factory=StepMetrics)
    message: str = ""


@dataclass
class SimulationSnapshot:
    step_index: int
    blocks: List[MemoryBlock]
    last_touched_start: Optional[int]
    metrics: StepMetrics
    trace: Optional[TraceEntry] = None


@dataclass
class StrategySummary:
    strategy: Strategy
    valid: bool = True
    error_message: str = ""
    total_ops: int = 0
    alloc_requests: int = 0
    alloc_success: int = 0
    alloc_fail_nomem: int = 0
    alloc_fail_extfrag: int = 0
    fault_count: int = 0
    success_rate_pct: float = 0.0
    peak_utilization_pct: float = 0.0
    avg_internal_frag_pct: float = 0.0
    avg_external_frag_pct: float = 0.0
    final_external_frag_pct: float = 0.0
    avg_search_steps: float = 0.0
    total_search_steps: int = 0
    total_time_us: float = 0.0


@dataclass
class ValidationResult:
    ok: bool = True
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
