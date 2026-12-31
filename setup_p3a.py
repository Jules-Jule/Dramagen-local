# -*- coding: utf-8 -*-
"""
setup_p3b.py — Cài đặt giao diện Tkinter 4 tab (ui.py) + RUN_UI.bat cho dramagen-local.
Chạy: python setup_p3b.py
"""
import os
import py_compile
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

FILES: dict[str, str] = {
    "RUN_UI.bat": r'''
@echo off
chcp 65001 > nul
cd /d "%~dp0"
python ui.py
if errorlevel 1 pause
'''.lstrip("\n"),

    "ui.py": r'''
# -*- coding: utf-8 -*-
"""
ui.py — Giao diện Tkinter 4 tab cho dramagen-local (Generate / Ingest / Resume / Config & Models).
"""
import codecs
import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import urllib.error
import urllib.request
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from core.casting import NARRATOR_CANDIDATES, VOICE_MODE_MONO, VOICE_MODE_MULTI
from core.length_controller import PRESET_SAME_SCALE, PRESET_STANDARD_LONG, PRESET_SUPER_LONG
from core.library_manager import BUCKETS, LibraryManager
from core.story_pipeline import MODE_CREATE, MODE_EXPAND

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config.json"
DRAMAGEN_CLI = ROOT / "dramagen_cli.py"
INGEST_CLI = ROOT / "ingest_cli.py"
BATCHES_DIR = ROOT / "batches"
RUNS_DIR = ROOT / "runs"
LIBRARY_DIR = ROOT / "library"

MODEL_ROLES = [
    ("ingest", "Ingest & Deconstruct (Bóc tách / Tóm tắt dài)"),
    ("brief", "Brief (Thiết kế ý tưởng & mở rộng)"),
    ("plan", "Plan Acts (Chia hồi & giữ nợ cảm xúc)"),
    ("write", "Write (Viết lời dẫn & thoại tiếng Nhật)"),
    ("qa", "QA (Soi logic, ranh giới bí mật, AI-ism)"),
    ("revise", "Revise (Sửa lỗi cục bộ từng hồi)"),
    ("state", "State Ledger (Cập nhật story_state.json)"),
]


class DramagenUI:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Dramagen Local v1.0 — Kando & Sukatto (Kakiniwa / VOICEVOX)")
        self.root.geometry("1040x860")
        self.root.minsize(880, 700)

        self.proc: subprocess.Popen | None = None
        self.log_queue: queue.Queue[str | None] = queue.Queue()
        self.cfg: dict = self._load_config_safe()

        self.gen_inputs: list[str] = []
        self.ingest_inputs: list[str] = []

        self._build_ui()
        self._populate_config_tab()
        self._refresh_resume_list()
        self._refresh_library_stats()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(60, self._poll_log_queue)

    def _load_config_safe(self) -> dict:
        if CONFIG_PATH.exists():
            try:
                return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            except Exception as exc:
                messagebox.showwarning("Config Warning", f"Không đọc được config.json:\n{exc}")
        return {
            "api_base": "http://127.0.0.1:8129/v1",
            "api_key": "",
            "timeout_sec": 300,
            "max_repairs_per_act": 2,
            "models": {role: "" for role, _ in MODEL_ROLES},
            "temperature": {
                "ingest": 0.35, "brief": 0.7, "plan": 0.6,
                "write": 0.75, "qa": 0.15, "revise": 0.45, "state": 0.1,
            },
        }

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=10)
        outer.pack(fill=tk.BOTH, expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(2, weight=1)

        self.notebook = ttk.Notebook(outer)
        self.notebook.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        self.tab_gen = ttk.Frame(self.notebook, padding=8)
        self.tab_ingest = ttk.Frame(self.notebook, padding=8)
        self.tab_resume = ttk.Frame(self.notebook, padding=8)
        self.tab_cfg = ttk.Frame(self.notebook, padding=8)

        self.notebook.add(self.tab_gen, text="1. Sinh Kịch bản")
        self.notebook.add(self.tab_ingest, text="2. Nạp Thư viện (Ingest)")
        self.notebook.add(self.tab_resume, text="3. Tiếp tục (Resume) & Kho")
        self.notebook.add(self.tab_cfg, text="4. Cấu hình & Model")

        self._build_tab_generate()
        self._build_tab_ingest()
        self._build_tab_resume()
        self._build_tab_config()

        # --- Shared Control Bar ---
        ctrl = ttk.Frame(outer)
        ctrl.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        self.stop_btn = ttk.Button(ctrl, text="■ Dừng tiến trình đang chạy", command=self._stop_proc, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(ctrl, text="Mở batches/", command=lambda: self._open_dir(BATCHES_DIR)).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(ctrl, text="Mở runs/", command=lambda: self._open_dir(RUNS_DIR)).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(ctrl, text="Mở library/", command=lambda: self._open_dir(LIBRARY_DIR)).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(ctrl, text="Xóa Log", command=self._clear_log).pack(side=tk.LEFT)

        self.status_var = tk.StringVar(value="Sẵn sàng")
        ttk.Label(ctrl, textvariable=self.status_var).pack(side=tk.RIGHT)

        # --- Live Log ---
        log_frame = ttk.LabelFrame(outer, text="Log trực tiếp", padding=6)
        log_frame.grid(row=2, column=0, sticky="nsew")
        log_frame.rowconfigure(0, weight=1)
        log_frame.columnconfigure(0, weight=1)
        self.log_text = scrolledtext.ScrolledText(log_frame, wrap=tk.WORD, font=("Consolas", 10), state=tk.DISABLED)
        self.log_text.grid(row=0, column=0, sticky="nsew")

    # ---------------- TAB 1: GENERATE ----------------
    def _build_tab_generate(self) -> None:
        t = self.tab_gen
        t.columnconfigure(1, weight=1)

        src_row = ttk.LabelFrame(t, text="Đầu vào (Chọn File/Thư mục HOẶC Ý tưởng trực tiếp)", padding=6)
        src_row.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        src_row.columnconfigure(1, weight=1)

        self.gen_src_type = tk.StringVar(value="idea")
        ttk.Radiobutton(
            src_row, text="Ý tưởng / Tiêu đề trực tiếp (mỗi dòng 1 ý tưởng):",
            variable=self.gen_src_type, value="idea", command=self._update_gen_states,
        ).grid(row=0, column=0, sticky="nw", pady=2)

        self.idea_text = scrolledtext.ScrolledText(src_row, height=3, wrap=tk.WORD, font=("Yu Gothic UI", 10))
        self.idea_text.grid(row=0, column=1, columnspan=2, sticky="ew", padx=(6, 0), pady=2)
        self.idea_text.insert(
            "1.0",
            "【離婚】「お願い…もうやめて…」結婚30年目の裏切りに夫の制裁は想像を絶する憎しみが込められていた…離婚届を見つめた娘の一言は私をさらに打ちのめし許される日は来ないと悟った…【シタ妻】",
        )

        ttk.Radiobutton(
            src_row, text="File / Thư mục (.txt/.srt):",
            variable=self.gen_src_type, value="files", command=self._update_gen_states,
        ).grid(row=1, column=0, sticky="nw", pady=2)

        fbox = ttk.Frame(src_row)
        fbox.grid(row=1, column=1, columnspan=2, sticky="ew", padx=(6, 0), pady=2)
        fbox.columnconfigure(0, weight=1)
        self.gen_listbox = tk.Listbox(fbox, height=3, selectmode=tk.EXTENDED)
        self.gen_listbox.grid(row=0, column=0, sticky="ew")
        fbtns = ttk.Frame(fbox)
        fbtns.grid(row=0, column=1, sticky="ns", padx=(6, 0))
        self.gen_add_file_btn = ttk.Button(fbtns, text="+ File", command=self._add_gen_files)
        self.gen_add_file_btn.pack(fill=tk.X, pady=(0, 2))
        self.gen_add_dir_btn = ttk.Button(fbtns, text="+ Thư mục", command=self._add_gen_dir)
        self.gen_add_dir_btn.pack(fill=tk.X, pady=(0, 2))
        self.gen_clr_btn = ttk.Button(fbtns, text="Xóa hết", command=self._clear_gen_files)
        self.gen_clr_btn.pack(fill=tk.X)

        opt = ttk.LabelFrame(t, text="Chế độ, Độ dài & Casting VOICEVOX", padding=6)
        opt.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 6))

        r0 = ttk.Frame(opt)
        r0.pack(fill=tk.X, pady=2)
        ttk.Label(r0, text="Chế độ:").pack(side=tk.LEFT)
        self.mode_var = tk.StringVar(value=MODE_CREATE)
        ttk.Radiobutton(r0, text="Tạo mới (nhảy ngách / từ ý tưởng)", variable=self.mode_var, value=MODE_CREATE).pack(side=tk.LEFT, padx=(4, 10))
        ttk.Radiobutton(r0, text="Mở rộng & Đào sâu (Phương án B)", variable=self.mode_var, value=MODE_EXPAND).pack(side=tk.LEFT, padx=(0, 18))

        ttk.Label(r0, text="Số kịch bản / input (B):").pack(side=tk.LEFT)
        self.branches_var = tk.IntVar(value=1)
        ttk.Spinbox(r0, from_=1, to=20, textvariable=self.branches_var, width=4).pack(side=tk.LEFT, padx=(4, 16))

        ttk.Label(r0, text="Giọng đầu ra:").pack(side=tk.LEFT)
        self.voice_mode_var = tk.StringVar(value=VOICE_MODE_MULTI)
        ttk.Radiobutton(r0, text="Multi (Kakiniwa 1+5 VA)", variable=self.voice_mode_var, value=VOICE_MODE_MULTI).pack(side=tk.LEFT, padx=(4, 8))
        ttk.Radiobutton(r0, text="Mono (Văn xuôi thuần)", variable=self.voice_mode_var, value=VOICE_MODE_MONO).pack(side=tk.LEFT)

        r1 = ttk.Frame(opt)
        r1.pack(fill=tk.X, pady=3)
        ttk.Label(r1, text="Mức độ dài:").pack(side=tk.LEFT)
        self.scale_var = tk.StringVar(value=PRESET_SAME_SCALE)
        ttk.Radiobutton(r1, text="Ngắn/Vừa (±15%, sàn >=3.000 chữ / 8p)", variable=self.scale_var, value=PRESET_SAME_SCALE, command=self._update_scale_warn).pack(side=tk.LEFT, padx=(4, 10))
        ttk.Radiobutton(r1, text="Mức Dài (12k–35k)", variable=self.scale_var, value=PRESET_STANDARD_LONG, command=self._update_scale_warn).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Radiobutton(r1, text="Siêu dài (<=80k)", variable=self.scale_var, value=PRESET_SUPER_LONG, command=self._update_scale_warn).pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(r1, text="Chữ Ý tưởng:").pack(side=tk.LEFT)
        self.idea_chars_var = tk.IntVar(value=5000)
        ttk.Spinbox(r1, from_=3000, to=15000, increment=500, textvariable=self.idea_chars_var, width=6).pack(side=tk.LEFT, padx=(4, 10))
        ttk.Label(r1, text="Hệ số nhân:").pack(side=tk.LEFT)
        self.ext_mult_var = tk.DoubleVar(value=2.0)
        ttk.Spinbox(r1, from_=1.3, to=4.0, increment=0.2, textvariable=self.ext_mult_var, width=5).pack(side=tk.LEFT, padx=(4, 0))

        r2 = ttk.Frame(opt)
        r2.pack(fill=tk.X, pady=3)
        ttk.Label(r2, text="Giới tính Narrator:").pack(side=tk.LEFT)
        self.narr_gender_var = tk.StringVar(value="auto")
        ttk.Combobox(r2, textvariable=self.narr_gender_var, values=["auto", "male", "female"], width=8, state="readonly").pack(side=tk.LEFT, padx=(4, 12))

        ttk.Label(r2, text="Ép VA Narrator (tùy chọn):").pack(side=tk.LEFT)
        all_narrs = [""] + NARRATOR_CANDIDATES["male"] + NARRATOR_CANDIDATES["female"]
        self.narr_va_var = tk.StringVar(value="")
        ttk.Combobox(r2, textvariable=self.narr_va_var, values=all_narrs, width=16).pack(side=tk.LEFT, padx=(4, 12))

        ttk.Label(r2, text="ymm4-characters.json:").pack(side=tk.LEFT)
        self.ymm4_path_var = tk.StringVar(value="")
        ttk.Entry(r2, textvariable=self.ymm4_path_var, width=24).pack(side=tk.LEFT, padx=(4, 4))
        ttk.Button(r2, text="Chọn...", command=self._browse_ymm4_json).pack(side=tk.LEFT)

        self.scale_warn_var = tk.StringVar(value="")
        ttk.Label(opt, textvariable=self.scale_warn_var, foreground="#B34700").pack(anchor="w")

        act_bar = ttk.Frame(t)
        act_bar.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.gen_run_btn = ttk.Button(act_bar, text="▶ Chạy Sinh Kịch bản", command=self._start_generate)
        self.gen_run_btn.pack(side=tk.LEFT)

        self._update_gen_states()
        self._update_scale_warn()

    # ---------------- TAB 2: INGEST ----------------
    def _build_tab_ingest(self) -> None:
        t = self.tab_ingest
        t.columnconfigure(0, weight=1)

        ttk.Label(t, text="Chọn file .txt sạch (từ SRT-to-TXT) hoặc .srt để bóc tách trừu tượng vào kho library/:").grid(row=0, column=0, sticky="w", pady=(0, 4))
        box = ttk.Frame(t)
        box.grid(row=1, column=0, sticky="ew")
        box.columnconfigure(0, weight=1)
        self.ing_listbox = tk.Listbox(box, height=5, selectmode=tk.EXTENDED)
        self.ing_listbox.grid(row=0, column=0, sticky="ew")
        btns = ttk.Frame(box)
        btns.grid(row=0, column=1, sticky="ns", padx=(6, 0))
        ttk.Button(btns, text="+ Thêm File", command=self._add_ingest_files).pack(fill=tk.X, pady=(0, 2))
        ttk.Button(btns, text="+ Thêm Thư mục", command=self._add_ingest_dir).pack(fill=tk.X, pady=(0, 2))
        ttk.Button(btns, text="Xóa hết", command=self._clear_ingest_files).pack(fill=tk.X)

        opts = ttk.Frame(t)
        opts.grid(row=2, column=0, sticky="w", pady=(8, 0))
        self.dry_split_var = tk.BooleanVar(value=False)
        self.force_ingest_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text="Chỉ kiểm tra tách Tổng tập (--dry-split, không gọi LLM)", variable=self.dry_split_var).pack(side=tk.LEFT, padx=(0, 14))
        ttk.Checkbutton(opts, text="Học lại từ đầu (--force)", variable=self.force_ingest_var).pack(side=tk.LEFT, padx=(0, 16))
        self.ing_run_btn = ttk.Button(opts, text="▶ Chạy Ingest vào Kho", command=self._start_ingest)
        self.ing_run_btn.pack(side=tk.LEFT)

    # ---------------- TAB 3: RESUME & LIBRARY ----------------
    def _build_tab_resume(self) -> None:
        t = self.tab_resume
        t.columnconfigure(0, weight=1)

        res_frame = ttk.LabelFrame(t, text="Chạy tiếp Batch / Run bị gián đoạn", padding=6)
        res_frame.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        res_frame.columnconfigure(0, weight=1)
        self.resume_var = tk.StringVar()
        self.resume_combo = ttk.Combobox(res_frame, textvariable=self.resume_var, state="readonly")
        self.resume_combo.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ttk.Button(res_frame, text="Làm mới", command=self._refresh_resume_list).grid(row=0, column=1, padx=(0, 6))
        self.res_run_btn = ttk.Button(res_frame, text="▶ Resume ngay", command=self._start_resume)
        self.res_run_btn.grid(row=0, column=2)

        lib_frame = ttk.LabelFrame(t, text="Thống kê Kho Thư viện hiện tại (library/*.json)", padding=6)
        lib_frame.grid(row=1, column=0, sticky="ew")
        lib_frame.columnconfigure(0, weight=1)
        self.lib_stats_var = tk.StringVar(value="")
        ttk.Label(lib_frame, textvariable=self.lib_stats_var, justify=tk.LEFT).grid(row=0, column=0, sticky="w")
        ttk.Button(lib_frame, text="Cập nhật thống kê", command=self._refresh_library_stats).grid(row=0, column=1, sticky="ne")

    # ---------------- TAB 4: CONFIG & MODELS ----------------
    def _build_tab_config(self) -> None:
        t = self.tab_cfg
        t.columnconfigure(1, weight=1)
        t.columnconfigure(3, weight=1)

        ttk.Label(t, text="API Base:").grid(row=0, column=0, sticky="w", pady=2)
        self.api_base_var = tk.StringVar()
        ttk.Entry(t, textvariable=self.api_base_var).grid(row=0, column=1, sticky="ew", padx=6, pady=2)

        ttk.Label(t, text="API Token:").grid(row=0, column=2, sticky="w", pady=2)
        tok_box = ttk.Frame(t)
        tok_box.grid(row=0, column=3, sticky="ew", padx=(6, 0), pady=2)
        tok_box.columnconfigure(0, weight=1)
        self.api_key_var = tk.StringVar()
        self.token_entry = ttk.Entry(tok_box, textvariable=self.api_key_var, show="*")
        self.token_entry.grid(row=0, column=0, sticky="ew")
        self.show_tok_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(tok_box, text="Hiện", variable=self.show_tok_var, command=lambda: self.token_entry.config(show="" if self.show_tok_var.get() else "*")).grid(row=0, column=1, padx=(4, 0))

        self.model_vars: dict[str, tk.StringVar] = {}
        self.model_combos: dict[str, ttk.Combobox] = {}
        for idx, (rkey, rlabel) in enumerate(MODEL_ROLES):
            row = 1 + (idx // 2)
            col = (idx % 2) * 2
            ttk.Label(t, text=f"{rlabel}:").grid(row=row, column=col, sticky="w", pady=2, padx=(0 if col == 0 else 10, 0))
            v = tk.StringVar()
            cb = ttk.Combobox(t, textvariable=v)
            cb.grid(row=row, column=col + 1, sticky="ew", padx=6, pady=2)
            self.model_vars[rkey] = v
            self.model_combos[rkey] = cb

        btns = ttk.Frame(t)
        btns.grid(row=5, column=0, columnspan=4, sticky="w", pady=(6, 0))
        ttk.Button(btns, text="Tải DS Model (LU API)", command=self._fetch_models).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(btns, text="Lưu config.json", command=self._save_config).pack(side=tk.LEFT)

    # ---------------- HELPERS & ACTIONS ----------------
    def _populate_config_tab(self) -> None:
        self.api_base_var.set(self.cfg.get("api_base", "http://127.0.0.1:8129/v1"))
        self.api_key_var.set(self.cfg.get("api_key", ""))
        models = self.cfg.get("models", {})
        for rkey, _ in MODEL_ROLES:
            self.model_vars[rkey].set(models.get(rkey, ""))

    def _save_config(self, silent: bool = False) -> bool:
        self.cfg["api_base"] = self.api_base_var.get().strip()
        self.cfg["api_key"] = self.api_key_var.get().strip()
        self.cfg.setdefault("models", {})
        for rkey, _ in MODEL_ROLES:
            self.cfg["models"][rkey] = self.model_vars[rkey].get().strip()
        try:
            CONFIG_PATH.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=2), encoding="utf-8")
            if not silent:
                self._append_log("[UI] Đã lưu config.json.\n")
            return True
        except Exception as exc:
            messagebox.showerror("Lỗi config.json", str(exc))
            return False

    def _fetch_models(self) -> None:
        base = self.api_base_var.get().strip().rstrip("/")
        key = self.api_key_var.get().strip()
        if not base:
            messagebox.showerror("Thiếu API Base", "Vui lòng nhập API Base.")
            return
        try:
            req = urllib.request.Request(base + "/models", headers={"Authorization": f"Bearer {key}"}, method="GET")
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            ids = sorted([item["id"] for item in data.get("data", []) if "id" in item])
            for cb in self.model_combos.values():
                cb["values"] = ids
            self._append_log(f"[UI] Đã tải {len(ids)} model từ {base}/models.\n")
        except Exception as exc:
            messagebox.showerror("Lỗi kết nối API", str(exc))

    def _update_gen_states(self) -> None:
        is_idea = self.gen_src_type.get() == "idea"
        self.idea_text.config(state=tk.NORMAL if is_idea else tk.DISABLED)
        fstate = tk.DISABLED if is_idea else tk.NORMAL
        self.gen_listbox.config(state=fstate)
        self.gen_add_file_btn.config(state=fstate)
        self.gen_add_dir_btn.config(state=fstate)
        self.gen_clr_btn.config(state=fstate)
        self._update_scale_warn()

    def _update_scale_warn(self) -> None:
        if self.scale_var.get() == PRESET_SUPER_LONG and self.gen_src_type.get() == "idea":
            self.scale_warn_var.set("Lưu ý: Preset Siêu dài (<=80k) từ ý tưởng ngắn 1 dòng có thể loãng mạch và mất 2-3 giờ/bài.")
        elif self.scale_var.get() == PRESET_SUPER_LONG:
            self.scale_warn_var.set("Lưu ý: Preset Siêu dài (35k–80k chữ) chạy rất lâu trên 12GB VRAM, khuyến nghị chạy qua đêm.")
        else:
            self.scale_warn_var.set("")

    def _add_gen_files(self) -> None:
        paths = filedialog.askopenfilenames(filetypes=[("Script/Subtitle", "*.txt *.srt"), ("All", "*.*")])
        for p in paths:
            if p not in self.gen_inputs:
                self.gen_inputs.append(p)
                self.gen_listbox.insert(tk.END, p)

    def _add_gen_dir(self) -> None:
        d = filedialog.askdirectory()
        if d and d not in self.gen_inputs:
            self.gen_inputs.append(d)
            self.gen_listbox.insert(tk.END, f"[DIR] {d}")

    def _clear_gen_files(self) -> None:
        self.gen_listbox.delete(0, tk.END)
        self.gen_inputs.clear()

    def _add_ingest_files(self) -> None:
        paths = filedialog.askopenfilenames(filetypes=[("Script/Subtitle", "*.txt *.srt"), ("All", "*.*")])
        for p in paths:
            if p not in self.ingest_inputs:
                self.ingest_inputs.append(p)
                self.ing_listbox.insert(tk.END, p)

    def _add_ingest_dir(self) -> None:
        d = filedialog.askdirectory()
        if d and d not in self.ingest_inputs:
            self.ingest_inputs.append(d)
            self.ing_listbox.insert(tk.END, f"[DIR] {d}")

    def _clear_ingest_files(self) -> None:
        self.ing_listbox.delete(0, tk.END)
        self.ingest_inputs.clear()

    def _browse_ymm4_json(self) -> None:
        p = filedialog.askopenfilename(filetypes=[("JSON", "*.json"), ("All", "*.*")])
        if p:
            self.ymm4_path_var.set(p)

    def _refresh_resume_list(self) -> None:
        vals: list[str] = []
        if BATCHES_DIR.exists():
            for d in sorted(BATCHES_DIR.iterdir(), key=lambda x: x.name, reverse=True):
                if d.is_dir():
                    vals.append(f"batches/{d.name}")
        if RUNS_DIR.exists():
            for d in sorted(RUNS_DIR.iterdir(), key=lambda x: x.name, reverse=True):
                if d.is_dir():
                    vals.append(f"runs/{d.name}")
        self.resume_combo["values"] = vals
        if vals and not self.resume_var.get():
            self.resume_var.set(vals[0])

    def _refresh_library_stats(self) -> None:
        try:
            mgr = LibraryManager(LIBRARY_DIR)
            lines = []
            total = 0
            for b in BUCKETS:
                cnt = len(mgr.load_bucket(b))
                total += cnt
                lines.append(f"  - {b}: {cnt} mục")
            lines.append(f"Tổng cộng: {total} mục tri thức trong kho.")
            self.lib_stats_var.set("\n".join(lines))
        except Exception as exc:
            self.lib_stats_var.set(f"Lỗi đọc library: {exc}")

    def _start_generate(self) -> None:
        if not self._save_config(silent=True):
            return
        cmd = [
            sys.executable, "-u", str(DRAMAGEN_CLI),
            "--mode", self.mode_var.get(),
            "--scale", self.scale_var.get(),
            "--voice-mode", self.voice_mode_var.get(),
            "--branches", str(self.branches_var.get()),
            "--idea-chars", str(self.idea_chars_var.get()),
            "--extend-mult", str(self.ext_mult_var.get()),
            "--narrator-gender", self.narr_gender_var.get(),
        ]
        if self.narr_va_var.get().strip():
            cmd.extend(["--narrator-va", self.narr_va_var.get().strip()])
        if self.ymm4_path_var.get().strip():
            cmd.extend(["--ymm4-chars", self.ymm4_path_var.get().strip()])

        if self.gen_src_type.get() == "idea":
            ideas = [ln.strip() for ln in self.idea_text.get("1.0", tk.END).splitlines() if ln.strip()]
            if not ideas:
                messagebox.showerror("Thiếu ý tưởng", "Vui lòng nhập ít nhất 1 ý tưởng/tiêu đề.")
                return
            cmd.extend(["--idea", *ideas])
        else:
            if not self.gen_inputs:
                messagebox.showerror("Thiếu file", "Vui lòng thêm ít nhất 1 file hoặc thư mục.")
                return
            cmd.extend(["--inputs", *self.gen_inputs])

        self._launch_subprocess(cmd)

    def _start_ingest(self) -> None:
        if not self.ingest_inputs:
            messagebox.showerror("Thiếu nguồn Ingest", "Vui lòng thêm file hoặc thư mục cần học.")
            return
        if not self.dry_split_var.get() and not self._save_config(silent=True):
            return
        cmd = [sys.executable, "-u", str(INGEST_CLI), "--inputs", *self.ingest_inputs]
        if self.dry_split_var.get():
            cmd.append("--dry-split")
        if self.force_ingest_var.get():
            cmd.append("--force")
        self._launch_subprocess(cmd)

    def _start_resume(self) -> None:
        target = self.resume_var.get().strip()
        if not target:
            messagebox.showerror("Thiếu thư mục", "Vui lòng chọn batch hoặc run cần resume.")
            return
        if not self._save_config(silent=True):
            return
        cmd = [sys.executable, "-u", str(DRAMAGEN_CLI)]
        if target.startswith("batches/"):
            cmd.extend(["--resume-batch", target])
        else:
            cmd.extend(["--resume", target])
        self._launch_subprocess(cmd)

    def _launch_subprocess(self, cmd: list[str]) -> None:
        if self.proc is not None:
            messagebox.showwarning("Đang chạy", "Một tiến trình khác đang chạy. Hãy đợi xong hoặc bấm Dừng.")
            return

        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"

        self._append_log(f"\n=== START: {' '.join(cmd)} ===\n")
        self._set_running_ui(True)

        try:
            self.proc = subprocess.Popen(
                cmd,
                cwd=str(ROOT),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                bufsize=0,
                env=env,
            )
        except Exception as exc:
            self.proc = None
            self._set_running_ui(False)
            messagebox.showerror("Lỗi khởi chạy", str(exc))
            return

        threading.Thread(target=self._reader_thread, args=(self.proc,), daemon=True).start()

    def _set_running_ui(self, running: bool) -> None:
        st_go = tk.DISABLED if running else tk.NORMAL
        self.gen_run_btn.config(state=st_go)
        self.ing_run_btn.config(state=st_go)
        self.res_run_btn.config(state=st_go)
        self.stop_btn.config(state=tk.NORMAL if running else tk.DISABLED)
        self.status_var.set("Đang chạy..." if running else "Sẵn sàng")

    def _reader_thread(self, proc: subprocess.Popen) -> None:
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        try:
            fd = proc.stdout.fileno()
            while True:
                chunk = os.read(fd, 256)
                if not chunk:
                    break
                text = decoder.decode(chunk, final=False)
                if text:
                    self.log_queue.put(text)
            tail = decoder.decode(b"", final=True)
            if tail:
                self.log_queue.put(tail)
            rc = proc.wait()
            self.log_queue.put(f"\n=== DONE (exit code: {rc}) ===\n")
        except Exception as exc:
            self.log_queue.put(f"\n[UI Reader Error] {exc}\n")
        finally:
            self.log_queue.put(None)

    def _poll_log_queue(self) -> None:
        while True:
            try:
                item = self.log_queue.get_nowait()
            except queue.Empty:
                break
            if item is None:
                self.proc = None
                self._set_running_ui(False)
                self._refresh_resume_list()
                self._refresh_library_stats()
            else:
                self._append_log(item)
        self.root.after(60, self._poll_log_queue)

    def _stop_proc(self) -> None:
        if self.proc is not None:
            self._append_log("\n[UI] Đang dừng tiến trình...\n")
            try:
                self.proc.terminate()
            except Exception:
                pass

    def _append_log(self, text: str) -> None:
        self.log_text.config(state=tk.NORMAL)
        self.log_text.insert(tk.END, text)
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

    def _clear_log(self) -> None:
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log_text.config(state=tk.DISABLED)

    def _open_dir(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        os.startfile(str(path))

    def _on_close(self) -> None:
        if self.proc is not None:
            if not messagebox.askyesno("Đang chạy", "Tiến trình vẫn đang chạy. Bạn muốn dừng và thoát không?"):
                return
            try:
                self.proc.terminate()
            except Exception:
                pass
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    DramagenUI(root)
    root.mainloop()
'''.lstrip("\n"),
}


def main() -> None:
    for rel_path, content in FILES.items():
        dst = ROOT / rel_path
        dst.write_text(content, encoding="utf-8", newline="\n")
        print(f"[Write] {rel_path}")

    py_compile.compile(str(ROOT / "ui.py"), doraise=True)
    print("[Compile OK] ui.py")

    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    res = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        cwd=str(ROOT),
        env=env,
    )
    sys.exit(res.returncode)


if __name__ == "__main__":
    main()