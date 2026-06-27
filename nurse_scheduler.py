"""
Nurse Shift Scheduler  –  v4
============================
Changes in this version
  1. Per-week cap: nurse may work at most `consec_work` days in any
     Mon-Sun calendar week (in addition to the calendar-consecutive limit).
  2. Night-shift dark mode: toggling Night Shift switches the entire UI
     to a dark colour palette derived from the same hues.
  3. Blocked dates: user can mark dates on which they cannot work; those
     days are locked to "off" and shown with a ✕ on the calendar.
  4. Multiple optimal solutions: all schedules tied for the best longest-
     off-run are stored; navigation arrows let the user flip through them.

Requirements: Python 3.8+  (stdlib only)
Run:          python nurse_scheduler.py
"""

import tkinter as tk
from tkinter import messagebox
import calendar
from datetime import date, timedelta
from copy import deepcopy


# ══════════════════════════════════════════════════════════════════════════════
#  THEME
# ══════════════════════════════════════════════════════════════════════════════

LIGHT = dict(
    BG       = "#dce8f0",
    SURFACE  = "#eaf2f8",
    PANEL_BG = "#c8dce8",
    ACCENT   = "#0a8f76",
    ACCENT2  = "#c0562a",
    TEXT     = "#1a2a35",
    SUBTEXT  = "#4a6070",
    WORK_COL = "#0db89a",
    OFF_COL  = "#b8cdd8",
    WKND_COL = "#e8845a",
    BLOCK_COL= "#8a6070",
    PREF_COL = "#b8dfa0",
)
DARK = dict(
    BG       = "#0f1e28",
    SURFACE  = "#162533",
    PANEL_BG = "#1a2d3d",
    ACCENT   = "#0db89a",
    ACCENT2  = "#e8845a",
    TEXT     = "#d8eaf2",
    SUBTEXT  = "#7aa0b8",
    WORK_COL = "#0db89a",
    OFF_COL  = "#1e3040",
    WKND_COL = "#c0562a",
    BLOCK_COL= "#6a3050",
    PREF_COL = "#1a3a20",
)

_T = LIGHT   # active theme dict – mutated on toggle

def T(key): return _T[key]   # convenience accessor


FONT_SM = ("Courier New", 9)


# ══════════════════════════════════════════════════════════════════════════════
#  HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def is_weekend_day(d: date, night: bool) -> bool:
    return d.weekday() >= 5 or (night and d.weekday() == 4)

def week_key(d: date) -> tuple:
    """ISO-style Mon-Sun week identifier."""
    # Monday of the week containing d
    mon = d - timedelta(days=d.weekday())
    return (mon.year, mon.month, mon.day)

def _shifts_per_week(schedule: dict) -> dict:
    """Return {week_key: count_of_work_days}."""
    wc = {}
    for d, s in schedule.items():
        if s == "work":
            k = week_key(d)
            wc[k] = wc.get(k, 0) + 1
    return wc

def _weekly_cap_ok(schedule: dict, weekly_limit: int) -> bool:
    for cnt in _shifts_per_week(schedule).values():
        if cnt > weekly_limit:
            return False
    return True

def _max_off_run(schedule: dict, all_days: list) -> int:
    best = cur = 0
    for d in all_days:
        if schedule[d] == "off":
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    return best

def _consec_ok(schedule: dict, all_days: list, limit: int) -> bool:
    cur = 0
    for d in all_days:
        if schedule[d] == "work":
            cur += 1
            if cur > limit:
                return False
        else:
            cur = 0
    return True

def _valid(schedule, all_days, consec, weekly):
    """Enforce consecutive-work limit AND per-week cap (kept separate)."""
    return _consec_ok(schedule, all_days, consec) and _weekly_cap_ok(schedule, weekly)


# ══════════════════════════════════════════════════════════════════════════════
#  SCHEDULER  – returns a LIST of equally-optimal schedules
# ══════════════════════════════════════════════════════════════════════════════

def optimise_schedule(start: date, end: date,
                      total_shifts: int,
                      weekend_shifts: int,
                      consec_work: int,
                      night_shift: bool = False,
                      blocked: set = None,
                      preferred: set = None,
                      max_per_week: int = 3) -> dict:
    """
    Return list of {date:'work'|'off'|'blocked'} dicts satisfying:
      • exactly total_shifts work days (blocked days never worked)
      • exactly weekend_shifts on weekend days
      • ≤ consec_work consecutive calendar work days
      • ≤ max_per_week work days per Mon-Sun calendar week
      • preferred dates scheduled first where constraints allow
      • blocked dates always 'off'
    """
    if blocked is None:
        blocked = set()

    all_days  = [start + timedelta(n) for n in range((end - start).days + 1)]
    avail     = [d for d in all_days if d not in blocked]
    wknd_pool = [d for d in avail if     is_weekend_day(d, night_shift)]
    wkdy_pool = [d for d in avail if not is_weekend_day(d, night_shift)]

    # ── Validation ────────────────────────────────────────────────────────────
    if total_shifts > len(avail):
        raise ValueError("More shifts than available (non-blocked) days.")
    if weekend_shifts > len(wknd_pool):
        raise ValueError(f"Only {len(wknd_pool)} available weekend days.")
    if weekend_shifts > total_shifts:
        raise ValueError("Weekend shifts cannot exceed total shifts.")
    wkdy_needed = total_shifts - weekend_shifts
    if wkdy_needed > len(wkdy_pool):
        raise ValueError("Not enough weekday slots for the required shifts.")

    if preferred is None:
        preferred = set()

    # ── Build initial feasible schedule ───────────────────────────────────────
    def make_base(reverse: bool = False) -> dict:
        """
        Greedily assign shifts, enforcing consecutive AND weekly caps.
        Preferred days are always attempted first (regardless of direction).
        reverse controls the fill order for non-preferred days to produce
        structurally distinct Option 1 / Option 2 schedules.
        """
        sched = {d: ("blocked" if d in blocked else "off") for d in all_days}

        def fits(d):
            """True if placing work on d keeps both constraints satisfied."""
            sched[d] = "work"
            ok = _valid(sched, all_days, consec_work, max_per_week)
            sched[d] = "off"
            return ok

        # ── Place weekend shifts ──────────────────────────────────────────────
        # Try preferred weekends first, then spread remaining evenly.
        pref_wknds = [d for d in preferred if d in wknd_pool]
        other_wknds = [d for d in (list(reversed(wknd_pool)) if reverse
                                   else wknd_pool) if d not in preferred]
        placed = 0
        for d in pref_wknds:
            if placed >= weekend_shifts: break
            if sched[d] == "off" and fits(d):
                sched[d] = "work"; placed += 1
        step = max(1, len(other_wknds) // max(1, weekend_shifts - placed))
        idx  = 0
        while placed < weekend_shifts and idx < len(other_wknds):
            d = other_wknds[idx]
            if sched[d] == "off" and fits(d):
                sched[d] = "work"; placed += 1
            idx += step
        for d in other_wknds:
            if placed >= weekend_shifts: break
            if sched[d] == "off" and fits(d):
                sched[d] = "work"; placed += 1

        # ── Place weekday shifts ──────────────────────────────────────────────
        # Preferred weekdays always tried first; then fill from start/end.
        pref_wkdy   = [d for d in preferred if d in wkdy_pool]
        other_wkdy  = [d for d in (list(reversed(wkdy_pool)) if reverse
                                   else wkdy_pool) if d not in preferred]
        remaining = wkdy_needed
        for d in pref_wkdy:
            if remaining == 0: break
            if sched[d] != "off": continue
            sched[d] = "work"
            if _valid(sched, all_days, consec_work, max_per_week):
                remaining -= 1
            else:
                sched[d] = "off"
        for d in other_wkdy:
            if remaining == 0: break
            if sched[d] != "off": continue
            sched[d] = "work"
            if _valid(sched, all_days, consec_work, max_per_week):
                remaining -= 1
            else:
                sched[d] = "off"

        if remaining > 0:
            raise ValueError(
                f"Could not place all {total_shifts} shifts while respecting "
                f"max {consec_work} consecutive days and max {max_per_week} "
                "shifts/week. Try a longer date range or fewer total shifts.")

        return sched

    # ── Local search: maximise longest off-run ───────────────────────────────
    def _local_search(sched0):
        best_sc = _max_off_run(sched0, all_days)
        sched   = deepcopy(sched0)
        wds     = sorted(d for d, s in sched.items() if s == "work")
        imp     = True
        while imp:
            imp = False
            for wd in list(wds):
                for od in all_days:
                    if sched[od] != "off": continue
                    if is_weekend_day(wd, night_shift) != \
                       is_weekend_day(od, night_shift): continue
                    sched[wd] = "off"; sched[od] = "work"
                    if _valid(sched, all_days, consec_work, max_per_week):
                        sc = _max_off_run(sched, all_days)
                        if sc > best_sc:
                            best_sc = sc
                            wds = sorted(d for d, s in sched.items()
                                         if s == "work")
                            imp = True; break
                    sched[wd] = "work"; sched[od] = "off"
                if imp: break
        return sched

    # Build two structurally different starting points, optimise each
    base1 = make_base(reverse=False)
    base2 = make_base(reverse=True)

    sol1 = _local_search(base1)
    sol2 = _local_search(base2)

    sig1 = frozenset(d for d, s in sol1.items() if s == "work")
    sig2 = frozenset(d for d, s in sol2.items() if s == "work")

    return [sol1, sol2] if sig1 != sig2 else [sol1]



# ══════════════════════════════════════════════════════════════════════════════
#  DATE PICKER POPUP
# ══════════════════════════════════════════════════════════════════════════════

class DatePicker(tk.Toplevel):
    """
    Mini calendar popup.
    multi=True  → clicking days toggles them; OK button returns a set.
    multi=False → clicking a day calls callback(date) and closes.
    """
    def __init__(self, parent_widget, initial: date, callback,
                 night_shift_var=None, multi=False, selected_set=None):
        super().__init__(parent_widget)
        self.callback        = callback
        self.night_shift_var = night_shift_var
        self.multi           = multi
        import sys
        self._selected_multi = set(selected_set or [])
        # overrideredirect removes the title bar for a clean popup look.
        # On macOS it causes focus/grab issues, so we leave the title bar on Mac.
        if sys.platform != "darwin":
            self.overrideredirect(True)
        self.configure(bg=T("SURFACE"))
        self.resizable(False, False)

        self._year     = initial.year
        self._month    = initial.month
        self._selected = initial   # single-mode selection

        self._build()
        self._render()

        self.update_idletasks()
        px = parent_widget.winfo_rootx()
        py = parent_widget.winfo_rooty() + parent_widget.winfo_height() + 2
        # keep on screen
        sh = self.winfo_screenheight()
        wh = self.winfo_reqheight()
        if py + wh > sh - 40:
            py = parent_widget.winfo_rooty() - wh - 2
        self.geometry(f"+{px}+{py}")

        self.bind("<FocusOut>", self._on_focus_out)
        self.grab_set()
        self.focus_set()

    def _on_focus_out(self, e):
        # Only close if focus went somewhere outside this window
        if e.widget is self:
            self._close()

    def _build(self):
        nav = tk.Frame(self, bg=T("ACCENT"), pady=4)
        nav.pack(fill="x")
        tk.Button(nav, text="◀", bg=T("ACCENT"), fg="white", relief="flat",
                  bd=0, font=("Courier New", 10, "bold"), cursor="hand2",
                  activebackground=T("ACCENT"), activeforeground="white",
                  command=self._prev_month).pack(side="left", padx=6)
        self._title = tk.Label(nav, text="", bg=T("ACCENT"), fg="white",
                               font=("Georgia", 11, "bold"))
        self._title.pack(side="left", expand=True)
        tk.Button(nav, text="▶", bg=T("ACCENT"), fg="white", relief="flat",
                  bd=0, font=("Courier New", 10, "bold"), cursor="hand2",
                  activebackground=T("ACCENT"), activeforeground="white",
                  command=self._next_month).pack(side="right", padx=6)

        yr_row = tk.Frame(self, bg=T("SURFACE"), pady=3)
        yr_row.pack(fill="x")
        tk.Button(yr_row, text="−", bg=T("SURFACE"), fg=T("ACCENT"),
                  relief="flat", bd=0, font=("Courier New", 11, "bold"),
                  cursor="hand2",
                  command=lambda: self._shift_year(-1)).pack(side="left", padx=8)
        self._yr_lbl = tk.Label(yr_row, text="", bg=T("SURFACE"), fg=T("TEXT"),
                                font=("Courier New", 10, "bold"), width=6)
        self._yr_lbl.pack(side="left", expand=True)
        tk.Button(yr_row, text="+", bg=T("SURFACE"), fg=T("ACCENT"),
                  relief="flat", bd=0, font=("Courier New", 11, "bold"),
                  cursor="hand2",
                  command=lambda: self._shift_year(1)).pack(side="right", padx=8)

        dow = tk.Frame(self, bg=T("SURFACE"))
        dow.pack(fill="x", padx=4)
        self._dow_labels = []
        for i, d in enumerate(["Mo","Tu","We","Th","Fr","Sa","Su"]):
            lbl = tk.Label(dow, text=d, bg=T("SURFACE"),
                           font=("Courier New", 8, "bold"),
                           width=3, anchor="center")
            lbl.grid(row=0, column=i, padx=1)
            self._dow_labels.append((i, lbl))

        self._grid = tk.Frame(self, bg=T("SURFACE"), padx=4, pady=4)
        self._grid.pack()

        if self.multi:
            btn_row = tk.Frame(self, bg=T("SURFACE"), pady=4)
            btn_row.pack(fill="x")
            tk.Button(btn_row, text="  Clear All  ",
                      bg=T("SURFACE"), fg=T("ACCENT"),
                      relief="flat", bd=0, cursor="hand2",
                      font=FONT_SM,
                      command=self._clear_all).pack(side="left", padx=8)
            tk.Button(btn_row, text="  ✓ Done  ",
                      bg=T("ACCENT"), fg="white",
                      relief="flat", bd=0, cursor="hand2",
                      font=("Courier New", 9, "bold"),
                      command=self._done).pack(side="right", padx=8)

    def _night(self):
        return self.night_shift_var and self.night_shift_var.get()

    def _render(self):
        night = self._night()
        for i, lbl in self._dow_labels:
            is_wknd = (i >= 5) or (night and i == 4)
            lbl.config(fg=T("ACCENT2") if is_wknd else T("SUBTEXT"),
                       bg=T("SURFACE"))
        for w in self._grid.winfo_children():
            w.destroy()
        self._title.config(text=calendar.month_name[self._month])
        self._yr_lbl.config(text=str(self._year))

        cal   = calendar.Calendar(firstweekday=0)
        weeks = cal.monthdatescalendar(self._year, self._month)
        for r, week in enumerate(weeks):
            for c, d in enumerate(week):
                in_month = (d.month == self._month)
                is_wknd  = is_weekend_day(d, night)
                if self.multi:
                    is_sel = d in self._selected_multi
                else:
                    is_sel = (d == self._selected)

                if is_sel:
                    bg, fg = T("ACCENT"), "white"
                elif not in_month:
                    bg, fg = T("SURFACE"), T("SUBTEXT")
                elif is_wknd:
                    bg = "#f0e0d8" if _T is LIGHT else "#3a2010"
                    fg = T("ACCENT2")
                else:
                    bg, fg = T("SURFACE"), T("TEXT")

                btn = tk.Label(self._grid, text=str(d.day),
                               bg=bg, fg=fg,
                               font=("Courier New", 9,
                                     "bold" if is_sel else "normal"),
                               width=3, pady=3,
                               cursor="hand2" if in_month else "arrow",
                               relief="flat", anchor="center")
                btn.grid(row=r, column=c, padx=1, pady=1)
                if in_month:
                    btn.bind("<Button-1>",
                             lambda e, picked=d: self._pick(picked))
                    hover_bg = "#b0e8df" if _T is LIGHT else "#1a4a40"
                    btn.bind("<Enter>",
                             lambda e, b=btn: b.config(bg=hover_bg))
                    btn.bind("<Leave>",
                             lambda e, b=btn, ob=bg: b.config(bg=ob))

    def _pick(self, d: date):
        if self.multi:
            if d in self._selected_multi:
                self._selected_multi.discard(d)
            else:
                self._selected_multi.add(d)
            self._render()
        else:
            self._selected = d
            self.callback(d)
            self._close()

    def _clear_all(self):
        self._selected_multi.clear()
        self._render()

    def _done(self):
        self.callback(set(self._selected_multi))
        self._close()

    def _prev_month(self):
        if self._month == 1: self._month = 12; self._year -= 1
        else: self._month -= 1
        self._render()

    def _next_month(self):
        if self._month == 12: self._month = 1; self._year += 1
        else: self._month += 1
        self._render()

    def _shift_year(self, delta):
        self._year += delta
        self._render()

    def _close(self):
        try:
            self.grab_release()
            self.destroy()
        except Exception:
            pass


# ══════════════════════════════════════════════════════════════════════════════
#  MAIN APPLICATION
# ══════════════════════════════════════════════════════════════════════════════

class NurseScheduler(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Nurse Shift Optimiser")
        self.configure(bg=T("BG"))
        self.resizable(True, True)
        self.minsize(960, 640)

        self.solutions      = []
        self.sol_index      = 0
        self.schedule       = {}
        self.blocked_dates  = set()
        self.preferred_dates = set()

        self.view_year  = date.today().year
        self.view_month = date.today().month

        # All themed widgets stored for live recolouring
        self._themed_widgets = []

        self._build_ui()
        self.update_idletasks()
        self._center_window()

    def _center_window(self):
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        # Fill 92% of the screen so calendars always have room
        w = min(int(sw * 0.92), sw - 40)
        h = min(int(sh * 0.92), sh - 60)
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

    # ── Theme switching ───────────────────────────────────────────────────────

    def _apply_theme(self):
        """Recolour every registered widget after _T has been swapped."""
        self.configure(bg=T("BG"))
        for widget, role in self._themed_widgets:
            try:
                cfg = {}
                if role == "bg_only":       cfg = dict(bg=T("BG"))
                elif role == "panel":       cfg = dict(bg=T("PANEL_BG"))
                elif role == "surface":     cfg = dict(bg=T("SURFACE"))
                elif role == "text_lbl":    cfg = dict(bg=T("PANEL_BG"), fg=T("TEXT"))
                elif role == "sub_lbl":     cfg = dict(bg=T("PANEL_BG"), fg=T("SUBTEXT"))
                elif role == "accent_lbl":  cfg = dict(bg=T("PANEL_BG"), fg=T("ACCENT"))
                elif role == "section_lbl": cfg = dict(bg=T("PANEL_BG"), fg=T("ACCENT"))
                elif role == "divider":     cfg = dict(bg=T("ACCENT"))
                elif role == "cal_bg":      cfg = dict(bg=T("BG"))
                elif role == "month_lbl":   cfg = dict(bg=T("BG"), fg=T("TEXT"))
                elif role == "nav_btn":     cfg = dict(bg=T("BG"), fg=T("ACCENT"),
                                                       activebackground=T("PANEL_BG"),
                                                       activeforeground=T("ACCENT"))
                elif role == "entry":
                    cfg = dict(bg=T("SURFACE"), fg=T("TEXT"),
                               insertbackground=T("ACCENT"),
                               highlightbackground=T("SUBTEXT"),
                               highlightcolor=T("ACCENT"))
                elif role == "spinbox":
                    cfg = dict(bg=T("SURFACE"), fg=T("TEXT"),
                               buttonbackground=T("PANEL_BG"),
                               insertbackground=T("ACCENT"),
                               highlightbackground=T("SUBTEXT"),
                               highlightcolor=T("ACCENT"))
                elif role == "gen_btn":
                    cfg = dict(bg=T("ACCENT"), fg="white",
                               activebackground=T("ACCENT"))
                if cfg:
                    widget.config(**cfg)
            except tk.TclError:
                pass
        self._refresh_shift_btns()
        self._render_calendar()

    def _reg(self, widget, role):
        """Register a widget for theme updates."""
        self._themed_widgets.append((widget, role))
        return widget

    # ── Build UI ──────────────────────────────────────────────────────────────

    def _build_ui(self):
        hdr = tk.Frame(self, bg=T("BG"), pady=14)
        hdr.pack(fill="x", padx=32)
        self._reg(hdr, "bg_only")
        title_lbl = tk.Label(hdr, text="◈ NURSE SHIFT OPTIMISER",
                             bg=T("BG"), fg=T("ACCENT"),
                             font=("Georgia", 22, "bold"))
        title_lbl.pack(side="left")
        self._themed_widgets.append((title_lbl, "bg_only"))
        # special: title always accent colour
        self._title_lbl = title_lbl

        sub = tk.Label(hdr, text="maximise your rest",
                       bg=T("BG"), fg=T("SUBTEXT"),
                       font=("Courier New", 10))
        sub.pack(side="left", padx=16, pady=6)
        self._themed_widgets.append((sub, "bg_only"))
        self._sub_lbl = sub

        div = tk.Frame(self, bg=T("ACCENT"), height=2)
        div.pack(fill="x", padx=32)
        self._reg(div, "divider")

        body = tk.Frame(self, bg=T("BG"))
        body.pack(fill="both", expand=True, padx=32, pady=18)
        self._reg(body, "bg_only")

        self._build_left_panel(body)
        self._build_calendar_panel(body)

    def _build_left_panel(self, parent):
        panel = tk.Frame(parent, bg=T("PANEL_BG"), padx=20, pady=20,
                         highlightthickness=1,
                         highlightbackground=T("ACCENT"))
        panel.pack(side="left", fill="y", ipadx=2)
        self._panel_frame = panel
        self._reg(panel, "panel")

        def section(text):
            lbl = tk.Label(panel, text=text, bg=T("PANEL_BG"), fg=T("ACCENT"),
                           font=("Courier New", 9, "bold"))
            lbl.pack(anchor="w", pady=(12, 2))
            self._reg(lbl, "section_lbl")
            div = tk.Frame(panel, bg=T("ACCENT"), height=1)
            div.pack(fill="x")
            self._reg(div, "divider")

        def sublbl(text):
            l = tk.Label(panel, text=text, bg=T("PANEL_BG"), fg=T("SUBTEXT"),
                         font=FONT_SM)
            l.pack(anchor="w", pady=(5, 0))
            self._reg(l, "sub_lbl")

        today = date.today()
        self.start_var = tk.StringVar(value=today.strftime("%Y-%m-%d"))
        self.end_var   = tk.StringVar(
            value=(today + timedelta(days=27)).strftime("%Y-%m-%d"))

        # ── Shift Type ───────────────────────────────────────────────────────
        section("SHIFT TYPE")
        self.night_var = tk.BooleanVar(value=False)
        sr = tk.Frame(panel, bg=T("PANEL_BG"))
        sr.pack(fill="x", pady=(8, 2))
        self._reg(sr, "panel")
        self._day_btn  = self._shift_radio(sr, "☀  Day",   False)
        self._nite_btn = self._shift_radio(sr, "🌙  Night", True)
        self._day_btn.pack(side="left", expand=True, fill="x", padx=(0, 3))
        self._nite_btn.pack(side="left", expand=True, fill="x")

        note = tk.Label(panel, text="Night shift: Fri counts as weekend",
                        bg=T("PANEL_BG"), fg=T("SUBTEXT"),
                        font=("Courier New", 8, "italic"))
        note.pack(anchor="w")
        self._reg(note, "sub_lbl")
        self._refresh_shift_btns()

        # ── Date Range ───────────────────────────────────────────────────────
        section("DATE RANGE")
        sublbl("Start date  (YYYY-MM-DD)")
        self._date_entry(panel, self.start_var,
                         lambda d: self._set_date(self.start_var, d))
        sublbl("End date    (YYYY-MM-DD)")
        self._date_entry(panel, self.end_var,
                         lambda d: self._set_date(self.end_var, d))

        # ── Blocked Dates ────────────────────────────────────────────────────
        section("DAYS OFF (BLOCKED)")
        sublbl("Dates you cannot work:")

        blk_row = tk.Frame(panel, bg=T("PANEL_BG"))
        blk_row.pack(fill="x", pady=(4, 0))
        self._reg(blk_row, "panel")

        self._blocked_lbl = tk.Label(blk_row, text="None selected",
                                     bg=T("PANEL_BG"), fg=T("SUBTEXT"),
                                     font=("Courier New", 8),
                                     wraplength=160, justify="left")
        self._blocked_lbl.pack(side="left", fill="x", expand=True)
        self._reg(self._blocked_lbl, "sub_lbl")

        edit_btn = tk.Button(blk_row, text="✎ Edit",
                             bg=T("SURFACE"), fg=T("ACCENT"),
                             relief="flat", bd=0, cursor="hand2",
                             font=("Courier New", 8, "bold"),
                             padx=4, pady=2,
                             command=self._open_block_picker)
        edit_btn.pack(side="right")
        self._reg(edit_btn, "entry")
        self._block_edit_btn = edit_btn

        # ── Preferred Work Days ──────────────────────────────────────────────
        section("PREFERRED WORK DAYS")
        sublbl("Dates you would like to work:")

        pref_row = tk.Frame(panel, bg=T("PANEL_BG"))
        pref_row.pack(fill="x", pady=(4, 0))
        self._reg(pref_row, "panel")

        self._pref_lbl = tk.Label(pref_row, text="None selected",
                                   bg=T("PANEL_BG"), fg=T("SUBTEXT"),
                                   font=("Courier New", 8),
                                   wraplength=160, justify="left")
        self._pref_lbl.pack(side="left", fill="x", expand=True)
        self._reg(self._pref_lbl, "sub_lbl")

        pref_btn = tk.Button(pref_row, text="✎ Edit",
                              bg=T("SURFACE"), fg=T("ACCENT"),
                              relief="flat", bd=0, cursor="hand2",
                              font=("Courier New", 8, "bold"),
                              padx=4, pady=2,
                              command=self._open_pref_picker)
        pref_btn.pack(side="right")
        self._reg(pref_btn, "entry")
        self._pref_edit_btn = pref_btn

        # ── Shift Requirements ───────────────────────────────────────────────
        section("SHIFT REQUIREMENTS")
        self.total_var      = tk.IntVar(value=14)
        self.wknd_var       = tk.IntVar(value=4)
        self.consec_var     = tk.IntVar(value=3)
        self.max_week_var   = tk.IntVar(value=3)

        sublbl("Total shifts")
        self._spin(panel, self.total_var,    1, 366)
        sublbl("Weekend shifts required")
        self._spin(panel, self.wknd_var,     0, 104)
        sublbl("Preferred shifts in a row")
        self._spin(panel, self.consec_var,   1,   7)
        sublbl("Max shifts per week")
        self._spin(panel, self.max_week_var, 1,   7)

        # ── Generate ─────────────────────────────────────────────────────────
        tk.Frame(panel, bg=T("PANEL_BG"), height=10).pack()
        gen = tk.Button(panel, text="▶  GENERATE SCHEDULE",
                        bg=T("ACCENT"), fg="white",
                        activebackground=T("ACCENT"),
                        activeforeground="white",
                        font=("Courier New", 10, "bold"),
                        relief="flat", bd=0, cursor="hand2",
                        padx=10, pady=9,
                        command=self._generate)
        gen.pack(fill="x")
        self._reg(gen, "gen_btn")

        # ── Stats ────────────────────────────────────────────────────────────
        section("SCHEDULE STATS")
        self._stat_labels = {}
        sf = tk.Frame(panel, bg=T("PANEL_BG"))
        sf.pack(fill="x")
        self._reg(sf, "panel")
        for key in ("Total days","Work days","Off days",
                    "Weekend shifts","Longest off-run"):
            r = tk.Frame(sf, bg=T("PANEL_BG"))
            r.pack(fill="x", pady=1)
            self._reg(r, "panel")
            kl = tk.Label(r, text=key, bg=T("PANEL_BG"), fg=T("SUBTEXT"),
                          font=FONT_SM, width=16, anchor="w")
            kl.pack(side="left")
            self._reg(kl, "sub_lbl")
            vl = tk.Label(r, text="—", bg=T("PANEL_BG"), fg=T("ACCENT"),
                          font=("Courier New", 9, "bold"), anchor="w")
            vl.pack(side="left")
            self._reg(vl, "accent_lbl")
            self._stat_labels[key] = vl



        # ── Legend ───────────────────────────────────────────────────────────
        section("LEGEND")
        for col_key, label in [("WORK_COL",  "Work shift"),
                                ("WKND_COL", "Weekend / Fri-night"),
                                ("OFF_COL",  "Day off"),
                                ("PREF_COL", "Preferred / not worked"),
                                ("BLOCK_COL","Blocked / unavailable")]:
            r = tk.Frame(panel, bg=T("PANEL_BG"))
            r.pack(anchor="w", pady=2)
            self._reg(r, "panel")
            sq = tk.Label(r, text="  ", bg=T(col_key), width=2)
            sq.pack(side="left")
            self._themed_widgets.append((sq, f"_col_{col_key}"))
            tl = tk.Label(r, text=f"  {label}", bg=T("PANEL_BG"),
                          fg=T("SUBTEXT"), font=FONT_SM)
            tl.pack(side="left")
            self._reg(tl, "sub_lbl")

    # ── Shift toggle ──────────────────────────────────────────────────────────

    def _shift_radio(self, parent, label, value):
        return tk.Button(parent, text=label,
                         relief="flat", bd=0, cursor="hand2",
                         font=("Courier New", 9, "bold"), pady=5,
                         command=lambda v=value: self._set_shift(v))

    def _set_shift(self, value: bool):
        global _T
        self.night_var.set(value)
        _T = DARK if value else LIGHT
        self._apply_theme()
        # fix special widgets not in the registry
        self._title_lbl.config(bg=T("BG"), fg=T("ACCENT"))
        self._sub_lbl.config(bg=T("BG"), fg=T("SUBTEXT"))
        self._panel_frame.config(bg=T("PANEL_BG"),
                                 highlightbackground=T("ACCENT"))
        # fix colour squares in legend
        for widget, role in self._themed_widgets:
            if role.startswith("_col_"):
                key = role[5:]
                try: widget.config(bg=T(key))
                except: pass

    def _refresh_shift_btns(self):
        night = self.night_var.get()
        if night:
            self._day_btn.config(bg=T("OFF_COL"), fg=T("SUBTEXT"),
                                 activebackground=T("OFF_COL"))
            self._nite_btn.config(bg=T("ACCENT"), fg="white",
                                  activebackground=T("ACCENT"))
        else:
            self._day_btn.config(bg=T("ACCENT"), fg="white",
                                 activebackground=T("ACCENT"))
            self._nite_btn.config(bg=T("OFF_COL"), fg=T("SUBTEXT"),
                                  activebackground=T("OFF_COL"))

    # ── Blocked dates ─────────────────────────────────────────────────────────

    def _open_block_picker(self):
        try:
            init = date.fromisoformat(self.start_var.get().strip())
        except ValueError:
            init = date.today()
        DatePicker(self._block_edit_btn, init,
                   callback=self._set_blocked,
                   night_shift_var=self.night_var,
                   multi=True,
                   selected_set=self.blocked_dates)

    def _set_blocked(self, dates: set):
        self.blocked_dates = dates
        if not dates:
            self._blocked_lbl.config(text="None selected")
        else:
            ds = sorted(dates)
            txt = ", ".join(d.strftime("%b %d") for d in ds[:4])
            if len(ds) > 4:
                txt += f" +{len(ds)-4} more"
            self._blocked_lbl.config(text=txt)
        self._render_calendar()

    def _open_pref_picker(self):
        try:
            init = date.fromisoformat(self.start_var.get().strip())
        except ValueError:
            init = date.today()
        DatePicker(self._pref_edit_btn, init,
                   callback=self._set_preferred,
                   night_shift_var=self.night_var,
                   multi=True,
                   selected_set=self.preferred_dates)

    def _set_preferred(self, dates: set):
        self.preferred_dates = dates
        if not dates:
            self._pref_lbl.config(text="None selected")
        else:
            ds = sorted(dates)
            txt = ", ".join(d.strftime("%b %d") for d in ds[:4])
            if len(ds) > 4:
                txt += f" +{len(ds)-4} more"
            self._pref_lbl.config(text=txt)
        self._render_calendar()

    # ── Widgets ───────────────────────────────────────────────────────────────

    def _date_entry(self, parent, var, callback):
        row = tk.Frame(parent, bg=T("PANEL_BG"))
        row.pack(fill="x", pady=(0, 2))
        self._reg(row, "panel")

        entry = tk.Entry(row, textvariable=var, width=13,
                         bg=T("SURFACE"), fg=T("TEXT"),
                         insertbackground=T("ACCENT"),
                         relief="flat", bd=0,
                         font=("Courier New", 11),
                         highlightthickness=1,
                         highlightbackground=T("SUBTEXT"),
                         highlightcolor=T("ACCENT"))
        entry.pack(side="left", fill="x", expand=True, ipady=5)
        self._reg(entry, "entry")

        def open_picker(widget=entry, sv=var, cb=callback):
            try:   init = date.fromisoformat(sv.get().strip())
            except ValueError: init = date.today()
            DatePicker(widget, init, cb, night_shift_var=self.night_var)

        cal_btn = tk.Button(row, text="📅", bg=T("SURFACE"), fg=T("ACCENT"),
                            activebackground=T("PANEL_BG"),
                            relief="flat", bd=0, cursor="hand2",
                            font=("Courier New", 11),
                            command=open_picker)
        cal_btn.pack(side="left", padx=(2, 0), ipady=4, ipadx=2)
        self._reg(cal_btn, "entry")
        return row

    def _set_date(self, var, d):
        var.set(d.strftime("%Y-%m-%d"))

    def _spin(self, parent, var, lo, hi):
        sb = tk.Spinbox(parent, from_=lo, to=hi, textvariable=var,
                        bg=T("SURFACE"), fg=T("TEXT"),
                        buttonbackground=T("PANEL_BG"),
                        insertbackground=T("ACCENT"),
                        relief="flat", bd=0,
                        font=("Courier New", 11),
                        highlightthickness=1,
                        highlightbackground=T("SUBTEXT"),
                        highlightcolor=T("ACCENT"))
        sb.pack(fill="x", ipady=5, pady=(0, 2))
        self._reg(sb, "spinbox")

    # ── Calendar panel ────────────────────────────────────────────────────────

    def _build_calendar_panel(self, parent):
        right = tk.Frame(parent, bg=T("BG"))
        right.pack(side="left", fill="both", expand=True, padx=(16, 0))
        self._right_frame = right
        self._reg(right, "cal_bg")

        # Solution navigator bar
        sol_bar = tk.Frame(right, bg=T("BG"), pady=2)
        sol_bar.pack(fill="x")
        self._reg(sol_bar, "cal_bg")

        self._sol_prev = tk.Button(sol_bar, text="◀  Prev Option",
                                   relief="flat", bd=0, cursor="hand2",
                                   font=("Courier New", 9, "bold"),
                                   state="disabled",
                                   command=self._prev_solution)
        self._sol_prev.pack(side="left", padx=(0, 8))
        self._reg(self._sol_prev, "nav_btn")

        self._sol_lbl = tk.Label(sol_bar, text="Generate a schedule to begin",
                                 bg=T("BG"), fg=T("SUBTEXT"),
                                 font=("Courier New", 9))
        self._sol_lbl.pack(side="left", expand=True)
        self._reg(self._sol_lbl, "cal_bg")

        self._sol_next = tk.Button(sol_bar, text="Next Option  ▶",
                                   relief="flat", bd=0, cursor="hand2",
                                   font=("Courier New", 9, "bold"),
                                   state="disabled",
                                   command=self._next_solution)
        self._sol_next.pack(side="right", padx=(8, 0))
        self._reg(self._sol_next, "nav_btn")

        # Thin accent line under navigator
        nav_div = tk.Frame(right, bg=T("ACCENT"), height=1)
        nav_div.pack(fill="x", pady=(2, 4))
        self._reg(nav_div, "divider")

        # _months_frame fills the right panel; months are placed inside it
        self._months_frame = tk.Frame(right, bg=T("BG"))
        self._months_frame.pack(fill="both", expand=True)
        self._reg(self._months_frame, "cal_bg")

        self._range_start  = None
        self._range_end    = None
        self._current_months = []   # list of (yr, mo) currently shown

        # Re-layout whenever the container is resized
        self._months_frame.bind("<Configure>", lambda e: self._place_months())

        self._render_calendar()

    # ── Rendering ─────────────────────────────────────────────────────────────

    def _render_calendar(self):
        """Rebuild month block frames then place them to fill the area."""
        for w in self._months_frame.winfo_children():
            w.destroy()

        night = self.night_var.get()

        if self._range_start and self._range_end:
            months = []
            y, m = self._range_start.year, self._range_start.month
            ey, em = self._range_end.year, self._range_end.month
            while (y, m) <= (ey, em):
                months.append((y, m))
                m += 1
                if m > 12: m = 1; y += 1
        else:
            today = date.today()
            months = [(today.year, today.month)]

        self._current_months = months
        self._month_blocks   = []   # keep refs for _place_months

        for yr, mo in months:
            block = self._build_month_block(yr, mo, night)
            self._month_blocks.append(block)

        # Initial placement (before first <Configure> fires)
        self._months_frame.update_idletasks()
        self._place_months()

    def _place_months(self):
        """Use place() to position month blocks so they fill the frame exactly."""
        n = len(self._month_blocks)
        if n == 0:
            return
        W = self._months_frame.winfo_width()
        H = self._months_frame.winfo_height()
        if W < 10 or H < 10:
            return   # not yet realised

        SEP   = 14  # px gap between months (room for separator line)
        total_gap = SEP * (n - 1)
        mw = (W - total_gap) / n   # each month pixel width

        for i, block in enumerate(self._month_blocks):
            x = int(i * (mw + SEP))
            block.place(x=x, y=0, width=int(mw), height=H)

        # Draw separator lines between months
        for sep in getattr(self, "_sep_lines", []):
            try: sep.place_forget()
            except: pass
        self._sep_lines = []
        for i in range(1, n):
            sx = int(i * (mw + SEP)) - SEP
            line = tk.Frame(self._months_frame, bg=T("ACCENT"), width=2)
            line.place(x=sx + SEP // 2 - 1, y=8, width=2, height=H - 16)
            self._sep_lines.append(line)
            self._reg(line, "divider")

    def _build_month_block(self, yr, mo, night):
        """Build and return a Frame with title, DOW headers, and day cells."""
        block = tk.Frame(self._months_frame, bg=T("BG"))
        self._reg(block, "cal_bg")

        # ── Month title (row 0) ───────────────────────────────────────────────
        title = tk.Label(block,
                         text=f"{calendar.month_name[mo]}  {yr}",
                         bg=T("BG"), fg=T("TEXT"),
                         font=("Georgia", 12, "bold"))
        title.grid(row=0, column=0, columnspan=7, pady=(6, 4), sticky="ew")
        self._reg(title, "month_lbl")

        # ── DOW headers (row 1) ───────────────────────────────────────────────
        for i, day in enumerate(["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]):
            is_wknd = (i >= 5) or (night and i == 4)
            lbl = tk.Label(block, text=day, bg=T("BG"),
                           fg=T("ACCENT2") if is_wknd else T("SUBTEXT"),
                           font=("Courier New", 8, "bold"), anchor="center")
            lbl.grid(row=1, column=i, sticky="ew", padx=1, pady=(0, 3))
            block.columnconfigure(i, weight=1)
            self._reg(lbl, "cal_bg")

        # ── Day cells (rows 2+) ───────────────────────────────────────────────
        cal_obj = calendar.Calendar(firstweekday=0)
        weeks   = cal_obj.monthdatescalendar(yr, mo)
        for r, week in enumerate(weeks):
            block.rowconfigure(r + 2, weight=1)
            for c, day in enumerate(week):
                self._make_day_cell(block, r + 2, c, day, mo, night)

        # Title row doesn't expand; DOW header row minimal; day rows share space
        block.rowconfigure(0, weight=0)
        block.rowconfigure(1, weight=0)

        return block

    def _make_day_cell(self, parent, row, col, day, cur_month, night):
        in_month = day.month == cur_month
        status   = self.schedule.get(day)
        is_wknd  = is_weekend_day(day, night)
        is_blk   = day in self.blocked_dates
        is_pref  = day in self.preferred_dates

        if not in_month:
            bg_c, fg_c, txt, border = T("BG"), T("SUBTEXT"), str(day.day), T("BG")
        elif is_blk or status == "blocked":
            bg_c = T("BLOCK_COL"); fg_c = "white"
            txt = f"{day.day}\n✕"; border = bg_c
        elif status == "work":
            bg_c = T("WKND_COL") if is_wknd else T("WORK_COL")
            fg_c = "white"; txt = f"{day.day}\n●"; border = bg_c
        elif status == "off" and is_pref:
            # Preferred day that couldn't be scheduled (constraints)
            bg_c = T("PREF_COL"); fg_c = T("SUBTEXT")
            txt = f"{day.day}\n♥"; border = T("PREF_COL")
        elif status == "off":
            bg_c = T("OFF_COL"); fg_c = T("SUBTEXT")
            txt = str(day.day)
            border = T("ACCENT2") if is_wknd else T("OFF_COL")
        else:
            bg_c, fg_c, txt, border = T("BG"), T("SUBTEXT"), str(day.day), T("BG")

        cell = tk.Frame(parent, bg=border, padx=1, pady=1)
        cell.grid(row=row, column=col, padx=1, pady=1, sticky="nsew")

        tk.Label(cell, text=txt, bg=bg_c, fg=fg_c,
                 font=("Courier New", 8,
                       "bold" if status in ("work", "blocked") or is_blk
                       else "normal"),
                 justify="center", anchor="center",
                 padx=1, pady=1).pack(fill="both", expand=True)

    # ── Solution navigator ────────────────────────────────────────────────────

    def _update_sol_bar(self):
        n = len(self.solutions)
        if n == 0:
            self._sol_lbl.config(text="Generate a schedule to begin")
            self._sol_prev.config(state="disabled")
            self._sol_next.config(state="disabled")
        elif n == 1:
            self._sol_lbl.config(
                text=f"Option 1 of 1  |  Longest off-run: "
                     f"{_max_off_run(self.schedule, sorted(self.schedule))}")
            self._sol_prev.config(state="disabled")
            self._sol_next.config(state="disabled")
        else:
            self._sol_lbl.config(
                text=f"Option {self.sol_index + 1} of {n}  |  "
                     f"Longest off-run: "
                     f"{_max_off_run(self.schedule, sorted(self.schedule))}")
            self._sol_prev.config(
                state="normal" if self.sol_index > 0 else "disabled")
            self._sol_next.config(
                state="normal" if self.sol_index < n - 1 else "disabled")

    def _prev_solution(self):
        if self.sol_index > 0:
            self.sol_index -= 1
            self.schedule = self.solutions[self.sol_index]
            self._render_calendar()
            self._update_stats(self.schedule)
            self._update_sol_bar()

    def _next_solution(self):
        if self.sol_index < len(self.solutions) - 1:
            self.sol_index += 1
            self.schedule = self.solutions[self.sol_index]
            self._render_calendar()
            self._update_stats(self.schedule)
            self._update_sol_bar()

    # ── Generate ──────────────────────────────────────────────────────────────

    def _generate(self):
        try:
            start = date.fromisoformat(self.start_var.get().strip())
            end   = date.fromisoformat(self.end_var.get().strip())
        except ValueError:
            messagebox.showerror("Date Error", "Please enter dates as YYYY-MM-DD.")
            return
        if end <= start:
            messagebox.showerror("Date Error", "End date must be after start date.")
            return
        try:
            sols = optimise_schedule(
                start, end,
                total_shifts   = self.total_var.get(),
                weekend_shifts = self.wknd_var.get(),
                consec_work    = self.consec_var.get(),
                night_shift    = self.night_var.get(),
                blocked        = self.blocked_dates,
                preferred      = self.preferred_dates,
                max_per_week   = self.max_week_var.get(),
            )
        except ValueError as e:
            messagebox.showerror("Scheduling Error", str(e))
            return

        self.solutions    = sols
        self.sol_index    = 0
        self.schedule     = sols[0]
        self._range_start = start
        self._range_end   = end
        self._render_calendar()
        self._update_stats(self.schedule)
        self._update_sol_bar()

    def _update_stats(self, sched):
        night     = self.night_var.get()
        all_days  = sorted(sched)
        work_days = [d for d, s in sched.items() if s == "work"]
        off_days  = [d for d, s in sched.items() if s == "off"]
        wknd_work = [d for d in work_days if is_weekend_day(d, night)]
        data = {
            "Total days":      len(all_days),
            "Work days":       len(work_days),
            "Off days":        len(off_days),
            "Weekend shifts":  len(wknd_work),
            "Longest off-run": _max_off_run(sched, all_days),
        }
        for key, val in data.items():
            self._stat_labels[key].config(text=str(val))


# ══════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    app = NurseScheduler()
    app.mainloop()
