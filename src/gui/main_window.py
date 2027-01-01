from __future__ import annotations

import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import List, Optional, Tuple

if __package__ in (None, ""):
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
    from src.core.csv_io import CsvIO, WorkloadPreset
    from src.core.models import OpType, SimConfig, StepStatus, Strategy, StrategySummary, WorkloadOp
    from src.core.simulator import MemorySimulator
else:
    from ..core.csv_io import CsvIO, WorkloadPreset
    from ..core.models import OpType, SimConfig, StepStatus, Strategy, StrategySummary, WorkloadOp
    from ..core.simulator import MemorySimulator

PID_PALETTE = [
    "#3B82F6",  # Blue
    "#10B981",  # Emerald
    "#8B5CF6",  # Violet
    "#EC4899",  # Pink
    "#14B8A6",  # Teal
    "#6366F1",  # Indigo
    "#EA580C",  # Orange
    "#06B6D4",  # Cyan
    "#65A30D",  # Lime
    "#E11D48",  # Rose
]


def _color_for_pid(pid: str) -> str:
    h = 2166136261
    for ch in pid.encode("utf-8", errors="ignore"):
        h ^= ch
        h = (h * 16777619) & 0xFFFFFFFF
    return PID_PALETTE[h % len(PID_PALETTE)]


def _parse_int_field(raw: str) -> Optional[int]:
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


class MemSimApp:
    """Native Python Tkinter Desktop GUI for OS Memory Allocation & Fragmentation Simulator."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("OS Memory Allocation & Fragmentation Simulator (Python Tkinter)")
        self.root.geometry("1340x860")
        self.root.minsize(1040, 680)
        self.root.configure(bg="#F1F5F9")

        self.sim = MemorySimulator()
        self.compare_results: List[StrategySummary] = []
        self.is_playing = False
        self._play_after_id: Optional[str] = None
        self.selected_block_idx: Optional[int] = None
        self._block_hitboxes: List[Tuple[int, int, int, int, int]] = []
        self.current_source_label = "Preset: External Fragmentation Demo"

        self._configure_styles()
        self._build_ui()
        self._load_default_preset()

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("TFrame", background="#F1F5F9")
        style.configure("Card.TFrame", background="#FFFFFF", relief="solid", borderwidth=1)
        style.configure("TLabel", background="#F1F5F9", foreground="#1E293B", font=("Segoe UI", 9))
        style.configure("Card.TLabel", background="#FFFFFF", foreground="#1E293B", font=("Segoe UI", 9))
        style.configure("Header.TLabel", background="#FFFFFF", foreground="#0F172A", font=("Segoe UI", 10, "bold"))
        style.configure("Accent.TButton", font=("Segoe UI", 9, "bold"))
        style.configure("Treeview", font=("Segoe UI", 9), rowheight=22)
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))

    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(3, weight=2)
        self.root.rowconfigure(4, weight=3)

        # Row 0: File & Preset toolbar
        row1 = ttk.Frame(self.root, padding=(8, 6, 8, 2))
        row1.grid(row=0, column=0, sticky="ew")

        ttk.Button(row1, text="Open CSV...", style="Accent.TButton", command=self.on_open_csv).pack(side="left", padx=2)
        ttk.Button(row1, text="Export Workload", command=self.on_export_workload).pack(side="left", padx=2)
        ttk.Button(row1, text="Export Trace CSV", command=self.on_export_trace).pack(side="left", padx=2)
        ttk.Button(row1, text="Export Compare CSV", command=self.on_export_compare).pack(side="left", padx=2)

        ttk.Separator(row1, orient="vertical").pack(side="left", fill="y", padx=8)

        self.var_preset = tk.StringVar(value="Preset: External Frag Demo")
        self.cmb_preset = ttk.Combobox(
            row1,
            textvariable=self.var_preset,
            state="readonly",
            width=28,
            values=[
                "Preset: External Frag Demo",
                "Preset: Internal Frag Demo",
                "Preset: Error Handling Demo",
                "Preset: Random Mix (60 ops)",
            ],
        )
        self.cmb_preset.pack(side="left", padx=2)
        ttk.Button(row1, text="Load Preset", command=self.on_load_preset).pack(side="left", padx=2)

        ttk.Separator(row1, orient="vertical").pack(side="left", fill="y", padx=8)
        ttk.Button(
            row1,
            text="Compare All 3 Strategies",
            style="Accent.TButton",
            command=self.on_compare_all,
        ).pack(side="left", padx=2)

        # Row 1: Configuration & Playback toolbar
        row2 = ttk.Frame(self.root, padding=(8, 2, 8, 2))
        row2.grid(row=1, column=0, sticky="ew")

        self.var_total_mem = tk.StringVar(value="1024")
        self.var_align = tk.StringVar(value="16")
        self.var_min_split = tk.StringVar(value="16")
        self.var_strategy = tk.StringVar(value=Strategy.FIRST_FIT.value)
        self.var_coalesce = tk.BooleanVar(value=True)

        ttk.Label(row2, text="Total(B):").pack(side="left", padx=(0, 2))
        ttk.Entry(row2, textvariable=self.var_total_mem, width=8).pack(side="left", padx=2)
        ttk.Label(row2, text="Align(B):").pack(side="left", padx=(6, 2))
        ttk.Entry(row2, textvariable=self.var_align, width=6).pack(side="left", padx=2)
        ttk.Label(row2, text="MinSplit:").pack(side="left", padx=(6, 2))
        ttk.Entry(row2, textvariable=self.var_min_split, width=6).pack(side="left", padx=2)
        ttk.Label(row2, text="Strategy:").pack(side="left", padx=(6, 2))
        self.cmb_strategy = ttk.Combobox(
            row2,
            textvariable=self.var_strategy,
            state="readonly",
            width=12,
            values=[s.value for s in Strategy],
        )
        self.cmb_strategy.pack(side="left", padx=2)
        ttk.Checkbutton(row2, text="Coalesce", variable=self.var_coalesce).pack(side="left", padx=6)
        ttk.Button(row2, text="Apply & Reset", style="Accent.TButton", command=self.on_apply_config).pack(
            side="left", padx=2
        )

        ttk.Separator(row2, orient="vertical").pack(side="left", fill="y", padx=8)

        self.btn_reset = ttk.Button(row2, text="|< Reset", command=self.on_reset)
        self.btn_reset.pack(side="left", padx=2)
        self.btn_prev = ttk.Button(row2, text="< Prev", command=self.on_prev)
        self.btn_prev.pack(side="left", padx=2)
        self.btn_step = ttk.Button(row2, text="Step >", style="Accent.TButton", command=self.on_step)
        self.btn_step.pack(side="left", padx=2)
        self.btn_play = ttk.Button(row2, text="Play", command=self.on_toggle_play)
        self.btn_play.pack(side="left", padx=2)
        self.btn_run_all = ttk.Button(row2, text="Run All >>", command=self.on_run_all)
        self.btn_run_all.pack(side="left", padx=2)

        self.var_step_counter = tk.StringVar(value="Step 0 / 0")
        ttk.Label(row2, textvariable=self.var_step_counter, font=("Segoe UI", 9, "bold")).pack(
            side="left", padx=10
        )

        # Row 2: Live manual operation toolbar
        row3 = ttk.Frame(self.root, padding=(8, 2, 8, 6))
        row3.grid(row=2, column=0, sticky="ew")

        self.var_pid = tk.StringVar(value="P8")
        self.var_size = tk.StringVar(value="96")
        self.var_id_addr = tk.StringVar(value="")

        ttk.Label(row3, text="PID:").pack(side="left", padx=(0, 2))
        ttk.Entry(row3, textvariable=self.var_pid, width=7).pack(side="left", padx=2)
        ttk.Label(row3, text="Size(B):").pack(side="left", padx=(6, 2))
        ttk.Entry(row3, textvariable=self.var_size, width=8).pack(side="left", padx=2)
        ttk.Label(row3, text="ID / Addr:").pack(side="left", padx=(6, 2))
        ttk.Entry(row3, textvariable=self.var_id_addr, width=11).pack(side="left", padx=2)

        ttk.Button(row3, text="+ Alloc", style="Accent.TButton", command=lambda: self.on_manual_op(OpType.ALLOC)).pack(
            side="left", padx=2
        )
        ttk.Button(row3, text="- Free", command=lambda: self.on_manual_op(OpType.FREE)).pack(side="left", padx=2)
        ttk.Button(row3, text="FreeAll PID", command=lambda: self.on_manual_op(OpType.FREE_ALL)).pack(
            side="left", padx=2
        )
        ttk.Button(row3, text="Compact", command=lambda: self.on_manual_op(OpType.COMPACT)).pack(side="left", padx=2)

        self.lbl_banner = tk.Label(
            row3,
            text="Ready.",
            bg="#F1F5F9",
            fg="#1E40AF",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        )
        self.lbl_banner.pack(side="left", fill="x", expand=True, padx=(12, 0))

        # Row 3: Middle section (Memory Map + Live Metrics)
        mid_frame = ttk.Frame(self.root, padding=(8, 0, 8, 6))
        mid_frame.grid(row=3, column=0, sticky="nsew")
        mid_frame.columnconfigure(0, weight=7)
        mid_frame.columnconfigure(1, weight=3)
        mid_frame.rowconfigure(0, weight=1)

        # Left: Memory Map Card + Inspector
        map_container = ttk.Frame(mid_frame)
        map_container.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        map_container.columnconfigure(0, weight=1)
        map_container.rowconfigure(0, weight=1)

        self.canvas_map = tk.Canvas(
            map_container,
            bg="#FFFFFF",
            highlightthickness=1,
            highlightbackground="#CBD5E1",
        )
        self.canvas_map.grid(row=0, column=0, sticky="nsew")
        self.canvas_map.bind("<Configure>", lambda e: self._draw_memory_map())
        self.canvas_map.bind("<Button-1>", self.on_map_click)

        self.var_inspector = tk.StringVar(
            value="Click any block in the Memory Map above to inspect its exact bounds & fragmentation."
        )
        inspector_lbl = tk.Label(
            map_container,
            textvariable=self.var_inspector,
            bg="#F8FAFC",
            fg="#1E293B",
            font=("Consolas", 9),
            anchor="w",
            padx=8,
            pady=4,
            relief="solid",
            bd=1,
        )
        inspector_lbl.grid(row=1, column=0, sticky="ew", pady=(4, 0))

        # Right: Live Metrics Canvas Card
        self.canvas_metrics = tk.Canvas(
            mid_frame,
            bg="#FFFFFF",
            highlightthickness=1,
            highlightbackground="#CBD5E1",
            width=360,
        )
        self.canvas_metrics.grid(row=0, column=1, sticky="nsew")
        self.canvas_metrics.bind("<Configure>", lambda e: self._draw_metrics_panel())

        # Row 4: Bottom Notebook Tabs
        bot_frame = ttk.Frame(self.root, padding=(8, 0, 8, 8))
        bot_frame.grid(row=4, column=0, sticky="nsew")
        bot_frame.columnconfigure(0, weight=1)
        bot_frame.rowconfigure(0, weight=1)

        self.notebook = ttk.Notebook(bot_frame)
        self.notebook.grid(row=0, column=0, sticky="nsew")

        # Tab 0: Trace Log
        tab_trace = ttk.Frame(self.notebook, padding=4)
        self.notebook.add(tab_trace, text="Step-by-Step Trace Log")
        tab_trace.columnconfigure(0, weight=1)
        tab_trace.rowconfigure(0, weight=1)

        trace_cols = (
            ("step", "Step", 48, "e"),
            ("op", "Op", 75, "w"),
            ("pid", "PID", 55, "w"),
            ("req", "Req(B)", 65, "e"),
            ("aid", "AllocID", 75, "w"),
            ("status", "Status", 115, "w"),
            ("addr", "Addr", 72, "w"),
            ("actual", "Actual(B)", 70, "e"),
            ("ifrag", "IntFrag(B)", 72, "e"),
            ("efrag", "ExtFrag%", 72, "e"),
            ("probes", "Probes", 58, "e"),
            ("lat", "Time(us)", 68, "e"),
            ("msg", "Message", 360, "w"),
        )
        self.tree_trace = self._make_treeview(tab_trace, trace_cols)
        self.tree_trace.bind("<<TreeviewSelect>>", self.on_trace_select)

        # Tab 1: Strategy Comparison & Chart
        tab_cmp = ttk.Frame(self.notebook, padding=4)
        self.notebook.add(tab_cmp, text="Strategy Comparison & Chart")
        tab_cmp.columnconfigure(0, weight=1)
        tab_cmp.rowconfigure(0, weight=1)
        tab_cmp.rowconfigure(1, weight=2)

        cmp_cols = (
            ("strategy", "Strategy", 95, "w"),
            ("valid", "Valid", 52, "center"),
            ("reqs", "Allocs", 60, "e"),
            ("succ", "Success", 62, "e"),
            ("succ_pct", "Success%", 72, "e"),
            ("ext_fail", "ExtFragFail", 82, "e"),
            ("no_mem", "NoMemFail", 80, "e"),
            ("peak_u", "PeakUtil%", 78, "e"),
            ("avg_if", "AvgIntFrag%", 86, "e"),
            ("avg_ef", "AvgExtFrag%", 86, "e"),
            ("fin_ef", "FinalExtFrag%", 90, "e"),
            ("probes", "AvgProbes", 76, "e"),
            ("time_us", "TotalTime(us)", 92, "e"),
        )
        cmp_table_frame = ttk.Frame(tab_cmp)
        cmp_table_frame.grid(row=0, column=0, sticky="nsew", pady=(0, 6))
        cmp_table_frame.columnconfigure(0, weight=1)
        cmp_table_frame.rowconfigure(0, weight=1)
        self.tree_compare = self._make_treeview(cmp_table_frame, cmp_cols)

        self.canvas_chart = tk.Canvas(
            tab_cmp,
            bg="#FFFFFF",
            highlightthickness=1,
            highlightbackground="#CBD5E1",
        )
        self.canvas_chart.grid(row=1, column=0, sticky="nsew")
        self.canvas_chart.bind("<Configure>", lambda e: self._draw_compare_chart())

        # Tab 2: Current Memory Blocks
        tab_blks = ttk.Frame(self.notebook, padding=4)
        self.notebook.add(tab_blks, text="Current Memory Blocks")
        tab_blks.columnconfigure(0, weight=1)
        tab_blks.rowconfigure(0, weight=1)

        blk_cols = (
            ("idx", "#", 45, "e"),
            ("hex", "Start(Hex)", 85, "w"),
            ("dec", "Start(Dec)", 80, "e"),
            ("end", "End(Dec)", 80, "e"),
            ("size", "Size(B)", 80, "e"),
            ("state", "State", 90, "w"),
            ("pid", "PID", 70, "w"),
            ("aid", "AllocID", 95, "w"),
            ("req", "ReqSize(B)", 82, "e"),
            ("ifrag", "IntFrag(B)", 82, "e"),
            ("step", "AllocStep", 75, "e"),
        )
        self.tree_blocks = self._make_treeview(tab_blks, blk_cols)

    def _make_treeview(self, parent: ttk.Frame, cols) -> ttk.Treeview:
        tree = ttk.Treeview(parent, columns=[c[0] for c in cols], show="headings", selectmode="browse")
        vsb = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
        hsb = ttk.Scrollbar(parent, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        for col_id, heading, width, anchor in cols:
            tree.heading(col_id, text=heading)
            tree.column(col_id, width=width, anchor=anchor, stretch=(col_id == "msg"))
        return tree

    def _load_default_preset(self) -> None:
        cfg, ops = CsvIO.generate_preset(WorkloadPreset.EXTERNAL_FRAG_DEMO, seed=42)
        self.sim.load_workload(cfg, ops)
        self._sync_config_controls()
        self.compare_results = MemorySimulator.compare_all_strategies(cfg, ops)
        self._refresh_all_views()

    def _sync_config_controls(self) -> None:
        c = self.sim.config
        self.var_total_mem.set(str(c.total_memory))
        self.var_align.set(str(c.align_unit))
        self.var_min_split.set(str(c.min_split_size))
        self.var_strategy.set(c.strategy.value)
        self.var_coalesce.set(c.coalesce)

    def _try_read_config_from_ui(self) -> Optional[SimConfig]:
        total = _parse_int_field(self.var_total_mem.get())
        if total is None or total <= 0:
            messagebox.showerror("Invalid Configuration", "Total Memory must be a positive integer.")
            return None
        align = _parse_int_field(self.var_align.get())
        if align is None or align <= 0:
            messagebox.showerror("Invalid Configuration", "Align Unit must be a positive integer (>= 1).")
            return None
        min_split = _parse_int_field(self.var_min_split.get())
        if min_split is None or min_split < 0:
            messagebox.showerror("Invalid Configuration", "Min Split Size must be a non-negative integer.")
            return None

        st = CsvIO.try_parse_strategy(self.var_strategy.get()) or Strategy.FIRST_FIT
        cfg = SimConfig(
            total_memory=total,
            align_unit=align,
            min_split_size=min_split,
            strategy=st,
            coalesce=bool(self.var_coalesce.get()),
            seed=self.sim.config.seed,
        )
        val = MemorySimulator.validate_config(cfg)
        if not val.ok:
            messagebox.showerror("Configuration Validation Error", "\n".join(f"- {e}" for e in val.errors))
            return None
        if val.warnings:
            self._set_banner(f"Warning: {val.warnings[0]}", "#B45309")
        return cfg

    def _set_banner(self, text: str, color: str = "#1E40AF") -> None:
        self.lbl_banner.configure(text=text, fg=color)

    def _refresh_all_views(self, scroll_trace: bool = True) -> None:
        self.selected_block_idx = None
        self.var_inspector.set(
            f"{self.current_source_label}  |  Click any block in the Memory Map above to inspect its exact bounds & fragmentation."
        )
        self._refresh_trace_tree(scroll_trace)
        self._refresh_blocks_tree()
        self._refresh_compare_tree()
        self._update_playback_buttons()
        self._draw_memory_map()
        self._draw_metrics_panel()
        self._draw_compare_chart()

        idx = self.sim.current_step_index
        if 0 < idx <= len(self.sim.trace):
            t = self.sim.trace[idx - 1]
            msg = f"Step {t.step} [{t.status.value}]: {t.message}"
            if t.status == StepStatus.OK:
                self._set_banner(msg, "#166534")
            elif t.status in (StepStatus.FAILED_EXT_FRAG, StepStatus.FAILED_NO_MEM):
                self._set_banner(msg, "#B45309")
            else:
                self._set_banner(msg, "#B91C1C")
        elif idx == 0:
            self._set_banner("Step 0 (Initial state: all memory free).", "#1E40AF")

    def _refresh_trace_tree(self, scroll_to_current: bool) -> None:
        self.tree_trace.delete(*self.tree_trace.get_children())
        for i, t in enumerate(self.sim.trace):
            self.tree_trace.insert(
                "",
                "end",
                iid=str(i),
                values=(
                    t.step,
                    t.op.value,
                    t.pid,
                    t.requested_size if t.requested_size else "-",
                    t.alloc_id if t.alloc_id else "-",
                    t.status.value,
                    f"0x{t.address:X}" if t.address is not None else "-",
                    t.actual_size if t.actual_size else "-",
                    t.internal_frag,
                    f"{t.metrics.external_frag_pct:.1f}%",
                    t.search_steps,
                    f"{t.latency_us:.1f}",
                    t.message,
                ),
            )
        if scroll_to_current and 0 < self.sim.current_step_index <= len(self.sim.trace):
            iid = str(self.sim.current_step_index - 1)
            self.tree_trace.selection_set(iid)
            self.tree_trace.see(iid)

    def _refresh_blocks_tree(self) -> None:
        self.tree_blocks.delete(*self.tree_blocks.get_children())
        for i, b in enumerate(self.sim.blocks):
            self.tree_blocks.insert(
                "",
                "end",
                values=(
                    i,
                    f"0x{b.start:X}",
                    b.start,
                    b.start + b.size,
                    b.size,
                    "FREE" if b.is_free else "ALLOCATED",
                    "-" if b.is_free else b.pid,
                    "-" if b.is_free else b.alloc_id,
                    "-" if b.is_free else b.requested_size,
                    "-" if b.is_free else b.internal_frag,
                    "-" if b.is_free else b.alloc_step,
                ),
            )

    def _refresh_compare_tree(self) -> None:
        self.tree_compare.delete(*self.tree_compare.get_children())
        for s in self.compare_results:
            if not s.valid:
                self.tree_compare.insert(
                    "",
                    "end",
                    values=(s.strategy.value, "NO", "-", "-", "-", "-", "-", "-", "-", "-", "-", "-", s.error_message),
                )
            else:
                self.tree_compare.insert(
                    "",
                    "end",
                    values=(
                        s.strategy.value,
                        "YES",
                        s.alloc_requests,
                        s.alloc_success,
                        f"{s.success_rate_pct:.1f}%",
                        s.alloc_fail_extfrag,
                        s.alloc_fail_nomem,
                        f"{s.peak_utilization_pct:.1f}%",
                        f"{s.avg_internal_frag_pct:.1f}%",
                        f"{s.avg_external_frag_pct:.1f}%",
                        f"{s.final_external_frag_pct:.1f}%",
                        f"{s.avg_search_steps:.2f}",
                        f"{s.total_time_us:.1f}",
                    ),
                )

    def _update_playback_buttons(self) -> None:
        cur = self.sim.current_step_index
        total = max(len(self.sim.workload), len(self.sim.trace))
        self.var_step_counter.set(f"Step {cur} / {total}")
        self.btn_prev.configure(state=("normal" if cur > 0 else "disabled"))
        can_step = cur < len(self.sim.workload) or (cur + 1 < len(self.sim.history))
        self.btn_step.configure(state=("normal" if can_step else "disabled"))
        self.btn_run_all.configure(state=("normal" if can_step else "disabled"))
        self.btn_play.configure(
            text=("Pause" if self.is_playing else "Play"),
            state=("normal" if (can_step or self.is_playing) else "disabled"),
        )

    def _draw_memory_map(self) -> None:
        c = self.canvas_map
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 100 or h < 80:
            return

        cfg = self.sim.config
        header = (
            f"Memory Map  [{cfg.strategy.value} | Total: {cfg.total_memory} B | "
            f"Align: {cfg.align_unit} B | Coalesce: {'ON' if cfg.coalesce else 'OFF'}]"
        )
        c.create_text(14, 14, text=header, anchor="w", fill="#0F172A", font=("Segoe UI", 10, "bold"))

        pad = 16
        bar_x0 = pad
        bar_x1 = max(bar_x0 + 20, w - pad)
        bar_w = bar_x1 - bar_x0
        bar_y0 = 52
        bar_y1 = min(h - 40, bar_y0 + 76)
        if bar_y1 <= bar_y0 + 20:
            bar_y1 = bar_y0 + 50

        total = max(1, cfg.total_memory)

        # Address ruler
        for t in range(5):
            addr = (total * t) // 4
            tx = bar_x0 + (bar_w * t) // 4
            c.create_line(tx, bar_y0 - 6, tx, bar_y0, fill="#64748B")
            anchor = "w" if t == 0 else ("e" if t == 4 else "center")
            c.create_text(tx, bar_y0 - 15, text=f"0x{addr:X}", anchor=anchor, fill="#64748B", font=("Consolas", 8))

        self._block_hitboxes = []
        for idx, b in enumerate(self.sim.blocks):
            x0 = bar_x0 + int((b.start * bar_w) / total)
            x1 = bar_x0 + int(((b.start + b.size) * bar_w) / total)
            if x1 <= x0:
                x1 = x0 + 1
            self._block_hitboxes.append((idx, x0, bar_y0, x1, bar_y1))

            if b.is_free:
                c.create_rectangle(
                    x0, bar_y0, x1, bar_y1, fill="#F8FAFC", stipple="gray25", outline="#94A3B8", width=1
                )
                if x1 - x0 >= 38:
                    c.create_text(
                        (x0 + x1) // 2,
                        (bar_y0 + bar_y1) // 2,
                        text=f"FREE\n{b.size}B",
                        fill="#475569",
                        font=("Consolas", 8),
                    )
            else:
                base_col = _color_for_pid(b.pid)
                req_w = int((b.requested_size * (x1 - x0)) / max(1, b.size))
                if b.internal_frag > 0 and req_w >= (x1 - x0) and (x1 - x0) > 5:
                    req_w = (x1 - x0) - 4
                c.create_rectangle(x0, bar_y0, x0 + req_w, bar_y1, fill=base_col, outline="")
                if b.internal_frag > 0 and x0 + req_w < x1:
                    c.create_rectangle(x0 + req_w, bar_y0, x1, bar_y1, fill="#FDE047", outline="")
                    c.create_rectangle(
                        x0 + req_w, bar_y0, x1, bar_y1, fill="#B45309", stipple="gray25", outline=""
                    )
                c.create_rectangle(x0, bar_y0, x1, bar_y1, outline="#1E293B", width=1)
                if x1 - x0 >= 34:
                    c.create_text(
                        (x0 + x1) // 2,
                        (bar_y0 + bar_y1) // 2,
                        text=f"{b.pid}\n{b.size}B",
                        fill="#FFFFFF",
                        font=("Segoe UI", 8, "bold"),
                    )

            if self.selected_block_idx == idx:
                c.create_rectangle(x0, bar_y0, x1, bar_y1, outline="#DC2626", width=3)
            elif self.sim.last_touched_start is not None and b.start == self.sim.last_touched_start:
                c.create_rectangle(x0, bar_y0, x1, bar_y1, outline="#F59E0B", width=2)

        c.create_rectangle(bar_x0, bar_y0, bar_x1, bar_y1, outline="#334155", width=1)

        # Legend
        ly = bar_y1 + 22
        if ly + 14 < h:
            lx = bar_x0
            items = [
                ("#3B82F6", "Allocated Payload"),
                ("#FDE047", "Internal Frag (Waste)"),
                ("#E2E8F0", "Free Hole (Ext Frag)"),
                ("#F59E0B", "Last Touched / Selected"),
            ]
            for col, text in items:
                c.create_rectangle(lx, ly - 6, lx + 12, ly + 6, fill=col, outline="#64748B")
                c.create_text(lx + 17, ly, text=text, anchor="w", fill="#334155", font=("Segoe UI", 8))
                lx += 145

    def _draw_metrics_panel(self) -> None:
        c = self.canvas_metrics
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 120 or h < 100:
            return

        m = self.sim.current_metrics
        s = self.sim.compute_summary()

        x0 = 12
        x1 = w - 12
        y = 14
        c.create_text(x0, y, text="Live Metrics & Fragmentation", anchor="w", fill="#0F172A", font=("Segoe UI", 10, "bold"))
        y += 22

        def draw_bar(label: str, val_text: str, pct: float, color: str) -> None:
            nonlocal y
            c.create_text(x0, y, text=label, anchor="w", fill="#334155", font=("Segoe UI", 9))
            c.create_text(x1, y, text=val_text, anchor="e", fill="#0F172A", font=("Segoe UI", 9, "bold"))
            y += 14
            c.create_rectangle(x0, y, x1, y + 10, fill="#E2E8F0", outline="#CBD5E1")
            clamped = max(0.0, min(100.0, pct))
            fill_w = int((x1 - x0) * clamped / 100.0)
            if fill_w > 0:
                c.create_rectangle(x0, y, x0 + fill_w, y + 10, fill=color, outline="")
            y += 18

        draw_bar(
            "Payload Utilization:",
            f"{m.utilization_pct:.1f}% ({m.requested_bytes}/{m.total_memory} B)",
            m.utilization_pct,
            "#2563EB",
        )
        draw_bar(
            "Internal Fragmentation:",
            f"{m.internal_frag_bytes} B ({m.internal_frag_pct:.1f}% of alloc)",
            m.internal_frag_pct,
            "#D97706",
        )
        draw_bar(
            "External Fragmentation:",
            f"{m.external_frag_bytes} B ({m.external_frag_pct:.1f}% of free)",
            m.external_frag_pct,
            "#DC2626",
        )

        lines = [
            f"Free: {m.free_bytes} B | Holes: {m.free_block_count} | MaxHole: {m.largest_free_block} B",
            f"Allocs: {s.alloc_success}/{s.alloc_requests} ({s.success_rate_pct:.1f}%) | AvgProbes: {s.avg_search_steps:.1f}",
            f"Fails -> ExtFrag: {s.alloc_fail_extfrag} | NoMem: {s.alloc_fail_nomem} | Faults: {s.fault_count}",
        ]
        for line in lines:
            if y + 14 > h - 4:
                break
            c.create_text(x0, y, text=line, anchor="w", fill="#334155", font=("Consolas", 8))
            y += 16

    def _draw_compare_chart(self) -> None:
        c = self.canvas_chart
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 160 or h < 80:
            return

        c.create_text(
            12,
            12,
            text="Strategy Comparison Chart (Success Rate %  |  Avg Internal Frag %  |  Avg External Frag %)",
            anchor="w",
            fill="#0F172A",
            font=("Segoe UI", 9, "bold"),
        )
        if not self.compare_results:
            c.create_text(w // 2, h // 2, text="Click 'Compare All 3 Strategies' to run comparison.", fill="#64748B")
            return

        left = 46
        right = max(left + 80, w - 175)
        top = 30
        bottom = max(top + 30, h - 26)
        plot_w = right - left
        plot_h = bottom - top

        for p in (0, 50, 100):
            gy = bottom - int((plot_h * p) / 100)
            c.create_line(left, gy, right, gy, fill="#E2E8F0", dash=(2, 2))
            c.create_text(left - 6, gy, text=f"{p}%", anchor="e", fill="#64748B", font=("Consolas", 8))

        n = len(self.compare_results)
        group_w = plot_w / max(1, n)
        bar_w = max(8, min(26, int((group_w - 22) / 3)))
        colors = ("#2563EB", "#D97706", "#DC2626")

        for i, s in enumerate(self.compare_results):
            gx = left + i * group_w + (group_w - (bar_w * 3 + 6)) / 2
            if s.valid:
                vals = (s.success_rate_pct, s.avg_internal_frag_pct, s.avg_external_frag_pct)
                for k, v in enumerate(vals):
                    clamped = max(0.0, min(100.0, v))
                    bh = int((plot_h * clamped) / 100.0)
                    bx0 = int(gx + k * (bar_w + 3))
                    c.create_rectangle(bx0, bottom - bh, bx0 + bar_w, bottom, fill=colors[k], outline="")
            lbl = s.strategy.value if s.valid else f"{s.strategy.value} (N/A)"
            c.create_text(
                int(left + (i + 0.5) * group_w),
                bottom + 12,
                text=lbl,
                fill=("#1E293B" if s.valid else "#B91C1C"),
                font=("Segoe UI", 8, "bold"),
            )

        lx = right + 16
        ly = top + 12
        for col, lbl in (
            (colors[0], "Success Rate %"),
            (colors[1], "Avg Internal Frag %"),
            (colors[2], "Avg External Frag %"),
        ):
            c.create_rectangle(lx, ly - 5, lx + 12, ly + 7, fill=col, outline="")
            c.create_text(lx + 18, ly, text=lbl, anchor="w", fill="#1E293B", font=("Segoe UI", 8))
            ly += 22

    # --- Event handlers ---
    def _stop_play(self) -> None:
        if self._play_after_id is not None:
            self.root.after_cancel(self._play_after_id)
            self._play_after_id = None
        self.is_playing = False

    def on_open_csv(self) -> None:
        self._stop_play()
        path = filedialog.askopenfilename(
            title="Open Workload CSV",
            filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")],
        )
        if not path:
            return
        loaded = CsvIO.load_workload_csv(path)
        if not loaded.validation.ok:
            errs = "\n".join(f"- {e}" for e in loaded.validation.errors[:10])
            messagebox.showerror("CSV Validation Error", f"CSV validation failed:\n\n{errs}")
            return

        cfg = loaded.config if loaded.has_config else self._try_read_config_from_ui()
        if cfg is None:
            return
        val = self.sim.load_workload(cfg, loaded.ops)
        if not val.ok:
            messagebox.showerror("Config Error", "\n".join(f"- {e}" for e in val.errors))
            return

        self.current_source_label = f"CSV: {path}"
        self._sync_config_controls()
        self.compare_results = MemorySimulator.compare_all_strategies(cfg, loaded.ops)
        self._refresh_all_views()
        self._set_banner(f"Loaded {len(loaded.ops)} operations from CSV.", "#1E40AF")

    def _current_ops_for_export(self) -> List[WorkloadOp]:
        if self.sim.workload:
            return self.sim.workload
        return [
            WorkloadOp(
                step=t.step,
                op=t.op,
                pid=t.pid,
                size=t.requested_size,
                alloc_id=t.alloc_id,
                address=t.address,
            )
            for t in self.sim.trace
        ]

    def on_export_workload(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Export Workload CSV",
            defaultextension=".csv",
            initialfile="workload.csv",
            filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")],
        )
        if not path:
            return
        ok, err = CsvIO.export_workload_csv(path, self.sim.config, self._current_ops_for_export())
        if not ok:
            messagebox.showerror("Export Failed", err)
        else:
            self._set_banner("Exported workload CSV successfully.", "#166534")

    def on_export_trace(self) -> None:
        if not self.sim.trace:
            messagebox.showinfo("Export Trace", "No trace steps executed yet. Step or Run All first.")
            return
        path = filedialog.asksaveasfilename(
            title="Export Trace CSV",
            defaultextension=".csv",
            initialfile="trace_output.csv",
            filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")],
        )
        if not path:
            return
        ok, err = CsvIO.export_trace_csv(path, self.sim.config, self.sim.trace)
        if not ok:
            messagebox.showerror("Export Failed", err)
        else:
            self._set_banner(f"Exported trace CSV ({len(self.sim.trace)} steps).", "#166534")

    def on_export_compare(self) -> None:
        if not self.compare_results:
            self.compare_results = MemorySimulator.compare_all_strategies(
                self.sim.config, self._current_ops_for_export()
            )
        path = filedialog.asksaveasfilename(
            title="Export Strategy Comparison CSV",
            defaultextension=".csv",
            initialfile="strategy_comparison.csv",
            filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")],
        )
        if not path:
            return
        ok, err = CsvIO.export_comparison_csv(path, self.sim.config, self.compare_results)
        if not ok:
            messagebox.showerror("Export Failed", err)
        else:
            self._set_banner("Exported strategy comparison CSV.", "#166534")

    def on_load_preset(self) -> None:
        self._stop_play()
        idx = self.cmb_preset.current()
        if idx < 0:
            idx = 0
        preset = WorkloadPreset(idx)
        cfg, ops = CsvIO.generate_preset(preset, seed=42, random_op_count=60)
        self.sim.load_workload(cfg, ops)
        self._sync_config_controls()
        self.compare_results = MemorySimulator.compare_all_strategies(cfg, ops)
        self.current_source_label = self.var_preset.get()
        self._refresh_all_views()
        self._set_banner(f"Loaded {self.current_source_label}", "#1E40AF")

    def on_apply_config(self) -> None:
        self._stop_play()
        cfg = self._try_read_config_from_ui()
        if cfg is None:
            return
        ops = list(self.sim.workload)
        val = self.sim.load_workload(cfg, ops)
        if not val.ok:
            messagebox.showerror("Apply Error", val.errors[0])
            return
        self.compare_results = MemorySimulator.compare_all_strategies(cfg, ops)
        self._refresh_all_views(scroll_trace=False)
        self._set_banner(f"Applied {cfg.strategy.value} config and reset to step 0.", "#1E40AF")

    def on_compare_all(self) -> None:
        cfg = self._try_read_config_from_ui()
        if cfg is None:
            return
        self.compare_results = MemorySimulator.compare_all_strategies(cfg, self._current_ops_for_export())
        self._refresh_compare_tree()
        self._draw_compare_chart()
        self.notebook.select(1)

    def on_reset(self) -> None:
        self._stop_play()
        self.sim.reset_to_start()
        self._refresh_all_views(scroll_trace=False)

    def on_prev(self) -> None:
        self._stop_play()
        self.sim.step_backward()
        self._refresh_all_views(scroll_trace=True)

    def on_step(self) -> None:
        self._stop_play()
        self.sim.step_forward()
        self._refresh_all_views(scroll_trace=True)

    def on_run_all(self) -> None:
        self._stop_play()
        self.sim.run_all(record_snapshots=True)
        self._refresh_all_views(scroll_trace=True)

    def on_toggle_play(self) -> None:
        if self.is_playing:
            self._stop_play()
            self._update_playback_buttons()
        else:
            self.is_playing = True
            self._update_playback_buttons()
            self._tick_play()

    def _tick_play(self) -> None:
        if not self.is_playing:
            return
        if not self.sim.step_forward():
            self._stop_play()
            self._refresh_all_views(scroll_trace=True)
            return
        self._refresh_all_views(scroll_trace=True)
        self._play_after_id = self.root.after(420, self._tick_play)

    def on_manual_op(self, op_type: OpType) -> None:
        self._stop_play()
        pid = self.var_pid.get().strip()
        id_or_addr = self.var_id_addr.get().strip()
        w = WorkloadOp(op=op_type, pid=pid)

        if op_type == OpType.ALLOC:
            sz = _parse_int_field(self.var_size.get())
            if sz is None:
                messagebox.showwarning("Input Error", "Enter a valid integer size for ALLOC.")
                return
            w.size = sz
            w.alloc_id = id_or_addr
            w.pid = pid or "P1"
        elif op_type == OpType.FREE:
            addr = _parse_int_field(id_or_addr) if id_or_addr else None
            if addr is not None:
                w.address = addr
            else:
                w.alloc_id = id_or_addr
            if not w.alloc_id and w.address is None and not w.pid:
                messagebox.showwarning("Input Error", "Provide Alloc ID, Address, or PID to FREE.")
                return
        elif op_type == OpType.FREE_ALL:
            if not w.pid:
                messagebox.showwarning("Input Error", "Provide a PID for FREE_ALL.")
                return

        self.sim.execute_step(w, record_snapshot=True)
        self._refresh_all_views(scroll_trace=True)

    def on_map_click(self, event: tk.Event) -> None:
        for idx, x0, y0, x1, y1 in self._block_hitboxes:
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                self.selected_block_idx = idx
                b = self.sim.blocks[idx]
                if b.is_free:
                    self.var_inspector.set(
                        f"Block #{idx} | [0x{b.start:X} .. 0x{b.start + b.size:X}) ({b.size} B) | FREE HOLE"
                    )
                else:
                    self.var_pid.set(b.pid)
                    self.var_id_addr.set(b.alloc_id)
                    self.var_inspector.set(
                        f"Block #{idx} | [0x{b.start:X} .. 0x{b.start + b.size:X}) ({b.size} B) | "
                        f"ALLOC PID={b.pid} ID={b.alloc_id} Req={b.requested_size}B IntFrag={b.internal_frag}B"
                    )
                self._draw_memory_map()
                return

    def on_trace_select(self, _event: tk.Event) -> None:
        sel = self.tree_trace.selection()
        if not sel:
            return
        idx = int(sel[0])
        if 0 <= idx < len(self.sim.trace):
            self._stop_play()
            self.sim.jump_to_step(idx + 1)
            t = self.sim.trace[idx]
            self._refresh_blocks_tree()
            self._update_playback_buttons()
            self._draw_memory_map()
            self._draw_metrics_panel()
            self._set_banner(f"Viewing Step {t.step} [{t.status.value}]: {t.message}", "#1E40AF")


def run_app() -> None:
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    root = tk.Tk()
    MemSimApp(root)
    root.mainloop()


if __name__ == "__main__":
    run_app()
