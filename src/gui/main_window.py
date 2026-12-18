from __future__ import annotations

import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import List, Optional, Tuple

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

class MemSimApp:
    """Native Python Tkinter Desktop GUI for OS Memory Allocation & Fragmentation Simulator."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("OS Memory Allocation & Fragmentation Simulator (Python Tkinter)")
        self.root.geometry("1340x860")
        self.root.minsize(1040, 680)
        self.root.configure(bg="#F1F5F9")
        self._configure_styles()
        self.var_total_mem = tk.StringVar(value="1024")
        self.var_align = tk.StringVar(value="16")
        self.var_min_split = tk.StringVar(value="16")
        self.var_strategy = tk.StringVar(value="First Fit")
        self.var_coalesce = tk.BooleanVar(value=True)

        self.var_pid = tk.StringVar(value="P8")
        self.var_size = tk.StringVar(value="96")
        self.var_id_addr = tk.StringVar(value="")
        self.var_step_counter = tk.StringVar(value="Step 0 / 0")

        self.var_inspector = tk.StringVar(
            value="Select a memory block to inspect."
        )

        self.compare_results = []
        self._build_ui()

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

        ttk.Button(row1, text="Open CSV...", style="Accent.TButton").pack(side="left", padx=2)
        ttk.Button(row1, text="Export Workload").pack(side="left", padx=2)
        ttk.Button(row1, text="Export Trace CSV").pack(side="left", padx=2)
        ttk.Button(row1, text="Export Compare CSV").pack(side="left", padx=2)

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
        ttk.Button(row1, text="Load Preset").pack(side="left", padx=2)

        ttk.Separator(row1, orient="vertical").pack(side="left", fill="y", padx=8)
        ttk.Button(
            row1,
            text="Compare All 3 Strategies",
            style="Accent.TButton"
        ).pack(side="left", padx=2)

        # Row 1: Configuration & Playback toolbar
        row2 = ttk.Frame(self.root, padding=(8, 2, 8, 2))
        row2.grid(row=1, column=0, sticky="ew")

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
            values=["First Fit", "Best Fit", "Worst Fit"]
        )
        self.cmb_strategy.pack(side="left", padx=2)
        ttk.Checkbutton(row2, text="Coalesce", variable=self.var_coalesce).pack(side="left", padx=6)
        ttk.Button(row2, text="Apply & Reset", style="Accent.TButton").pack(
            side="left", padx=2
        )

        ttk.Separator(row2, orient="vertical").pack(side="left", fill="y", padx=8)

        self.btn_reset = ttk.Button(row2, text="|< Reset")
        self.btn_reset.pack(side="left", padx=2)
        self.btn_prev = ttk.Button(row2, text="< Prev")
        self.btn_prev.pack(side="left", padx=2)
        self.btn_step = ttk.Button(row2, text="Step >", style="Accent.TButton")
        self.btn_step.pack(side="left", padx=2)
        self.btn_run_all = ttk.Button(row2, text="Run All >>")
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

        ttk.Button(row3, text="+ Alloc", style="Accent.TButton").pack(
            side="left", padx=2
        )
        ttk.Button(row3, text="- Free" ).pack(side="left", padx=2)
        ttk.Button(row3, text="FreeAll PID").pack(
            side="left", padx=2
        )
        ttk.Button(row3, text="Compact").pack(side="left", padx=2)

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
