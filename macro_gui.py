#!/usr/bin/env python3
import json
import random
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

from pynput import mouse, keyboard

from mouse_humanizer import (
    HAS_PYAUTOGUI,
    humanized_click,
    humanized_type,
)

if HAS_PYAUTOGUI:
    import pyautogui


SPECIAL_KEY_NAMES = {
    keyboard.Key.tab: "tab",
    keyboard.Key.backspace: "backspace",
    keyboard.Key.esc: "esc",
    keyboard.Key.delete: "delete",
    keyboard.Key.up: "up",
    keyboard.Key.down: "down",
    keyboard.Key.left: "left",
    keyboard.Key.right: "right",
    keyboard.Key.home: "home",
    keyboard.Key.end: "end",
    keyboard.Key.page_up: "pageup",
    keyboard.Key.page_down: "pagedown",
}

BUTTON_NAMES = {
    mouse.Button.left: "left",
    mouse.Button.right: "right",
    mouse.Button.middle: "middle",
}

LOOP_HOTKEY_OPTIONS = ["F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F10", "F11", "F12"]
FUNCTION_KEY_MAP = {name: getattr(keyboard.Key, name.lower()) for name in LOOP_HOTKEY_OPTIONS}

LOOP_MAX_STEPS = 10


class MacroRecorderApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Mouse & Keyboard Macro Recorder")
        self.root.geometry("680x700")

        self.events = []
        self.loop_events = []
        self.recording = False
        self.playing = False
        self.looping = False
        self.record_start_time = None
        self._char_buffer = ""
        self._char_buffer_start = None
        self._win_bounds = (0, 0, 0, 0)

        self._active_list = self.events
        self._active_tree = None

        self.mouse_listener = None
        self.keyboard_listener = None
        self._last_f9_time = 0.0
        self._last_loop_hotkey_time = 0.0

        self._build_ui()
        self._update_bounds()
        self._start_keyboard_listener()

        if not HAS_PYAUTOGUI:
            messagebox.showwarning(
                "pyautogui unavailable",
                "pyautogui isn't available (no display?). Recording will still work, "
                "but playback will be disabled.",
            )

    def _build_ui(self):
        top = ttk.Frame(self.root, padding=8)
        top.pack(fill="x")

        self.status_var = tk.StringVar(value="Status: Idle (0 steps)")
        ttk.Label(top, textvariable=self.status_var, font=("", 11, "bold")).pack(side="left")

        btns = ttk.Frame(self.root, padding=(8, 0, 8, 8))
        btns.pack(fill="x")

        self.record_btn = ttk.Button(btns, text="Start Recording (F9)", command=self.toggle_recording)
        self.record_btn.pack(side="left", padx=(0, 6))

        self.play_btn = ttk.Button(btns, text="Play Macro", command=self.play_macro)
        self.play_btn.pack(side="left", padx=6)

        ttk.Button(btns, text="Add Typed Text...", command=self.add_typed_text).pack(side="left", padx=6)
        ttk.Button(btns, text="Delete Selected", command=self.delete_selected).pack(side="left", padx=6)
        ttk.Button(btns, text="Clear", command=self.clear_macro).pack(side="left", padx=6)
        ttk.Button(btns, text="Save...", command=self.save_macro).pack(side="left", padx=6)
        ttk.Button(btns, text="Load...", command=self.load_macro).pack(side="left", padx=6)

        target_row = ttk.Frame(self.root, padding=(8, 0, 8, 4))
        target_row.pack(fill="x")
        ttk.Label(target_row, text="Recording target:").pack(side="left")
        self.record_target = tk.StringVar(value="macro")
        ttk.Radiobutton(target_row, text="Full Macro", variable=self.record_target, value="macro").pack(side="left", padx=(6, 0))
        ttk.Radiobutton(target_row, text=f"Quick Loop (max {LOOP_MAX_STEPS})", variable=self.record_target, value="loop").pack(side="left", padx=(6, 0))

        opts = ttk.Frame(self.root, padding=(8, 0, 8, 8))
        opts.pack(fill="x")

        self.preserve_timing_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            opts, text="Preserve recorded pacing between steps", variable=self.preserve_timing_var
        ).pack(side="left")

        ttk.Label(opts, text="   Speed:").pack(side="left")
        self.speed_var = tk.DoubleVar(value=1.6)
        ttk.Scale(opts, from_=0.25, to=4.0, variable=self.speed_var, orient="horizontal", length=140).pack(side="left")

        cols = ("idx", "type", "details", "t")
        self.tree = ttk.Treeview(self.root, columns=cols, show="headings", height=10)
        for c, w, heading in (
            ("idx", 40, "#"),
            ("type", 80, "Type"),
            ("details", 340, "Details"),
            ("t", 70, "t (s)"),
        ):
            self.tree.heading(c, text=heading)
            self.tree.column(c, width=w, anchor="w")
        self.tree.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        hint = (
            "Click anywhere on screen to record a waypoint. Type to record text. "
            "F9 toggles recording from anywhere; clicks inside this window are ignored while recording. "
            "If live key capture doesn't work on your display, use \"Add Typed Text...\" instead."
        )
        ttk.Label(self.root, text=hint, wraplength=660, foreground="#666").pack(fill="x", padx=8, pady=(0, 4))

        ttk.Separator(self.root, orient="horizontal").pack(fill="x", padx=8, pady=6)
        self._build_loop_ui()

        self.root.bind("<Configure>", lambda e: self._update_bounds())

    def _build_loop_ui(self):
        header = ttk.Frame(self.root, padding=(8, 0, 8, 4))
        header.pack(fill="x")
        ttk.Label(header, text="Quick Loop", font=("", 11, "bold")).pack(side="left")
        self.loop_status_var = tk.StringVar(value=f"Loop: stopped (0/{LOOP_MAX_STEPS} steps)")
        ttk.Label(header, textvariable=self.loop_status_var).pack(side="left", padx=(10, 0))

        loop_btns = ttk.Frame(self.root, padding=(8, 0, 8, 4))
        loop_btns.pack(fill="x")

        self.loop_hotkey_var = tk.StringVar(value="F6")
        hotkey_combo = ttk.Combobox(
            loop_btns, textvariable=self.loop_hotkey_var, values=LOOP_HOTKEY_OPTIONS, width=4, state="readonly"
        )
        hotkey_combo.pack(side="left")
        hotkey_combo.bind("<<ComboboxSelected>>", lambda e: self._refresh_loop_btn_label())
        ttk.Label(loop_btns, text="  ").pack(side="left")

        self.loop_btn = ttk.Button(loop_btns, text="Start Loop (F6)", command=self.toggle_loop)
        self.loop_btn.pack(side="left", padx=6)

        ttk.Button(loop_btns, text="Clear Loop", command=self.clear_loop).pack(side="left", padx=6)

        ttk.Label(loop_btns, text="   Loop speed:").pack(side="left")
        self.loop_speed_var = tk.DoubleVar(value=1.5)
        self._loop_speed = self.loop_speed_var.get()
        ttk.Scale(
            loop_btns, from_=0.25, to=20.0, variable=self.loop_speed_var, orient="horizontal", length=140,
            command=self._on_loop_speed_change,
        ).pack(side="left")

        loop_cols = ("idx", "type", "details", "t")
        self.loop_tree = ttk.Treeview(self.root, columns=loop_cols, show="headings", height=5)
        for c, w, heading in (
            ("idx", 40, "#"),
            ("type", 80, "Type"),
            ("details", 340, "Details"),
            ("t", 70, "t (s)"),
        ):
            self.loop_tree.heading(c, text=heading)
            self.loop_tree.column(c, width=w, anchor="w")
        self.loop_tree.pack(fill="both", expand=False, padx=8, pady=(0, 8))

        loop_hint = (
            f"Set \"Recording target\" to Quick Loop above, then record up to {LOOP_MAX_STEPS} clicks/keys the same way "
            "as the full macro. Press the loop hotkey anywhere to start/stop playing those steps on repeat. "
            "Loop playback is raw/instant (no humanized movement) so it can run as fast as possible."
        )
        ttk.Label(self.root, text=loop_hint, wraplength=660, foreground="#666").pack(fill="x", padx=8, pady=(0, 8))

    def _update_bounds(self):
        self.root.update_idletasks()
        self._win_bounds = (
            self.root.winfo_rootx(),
            self.root.winfo_rooty(),
            self.root.winfo_width(),
            self.root.winfo_height(),
        )
        self.root.after(300, self._update_bounds)

    def _point_in_app_window(self, x, y):
        wx, wy, ww, wh = self._win_bounds
        return wx <= x <= wx + ww and wy <= y <= wy + wh

    def _append_row(self, ev, tree=None):
        tree = tree if tree is not None else self.tree
        idx = len(tree.get_children()) + 1
        if ev["type"] == "click":
            details = f"({ev['x']:.0f}, {ev['y']:.0f}) [{ev['button']}]"
        elif ev["type"] == "type":
            text = ev["text"] if len(ev["text"]) <= 50 else ev["text"][:47] + "..."
            details = repr(text)
        else:
            details = ev["key"]
        item = tree.insert("", "end", values=(idx, ev["type"], details, f"{ev['t']:.2f}"))
        tree.see(item)

    def _refresh_tree(self):
        self.tree.delete(*self.tree.get_children())
        for ev in self.events:
            self._append_row(ev, self.tree)

    def _refresh_loop_tree(self):
        self.loop_tree.delete(*self.loop_tree.get_children())
        for ev in self.loop_events:
            self._append_row(ev, self.loop_tree)

    def _refresh_loop_btn_label(self):
        verb = "Stop" if self.looping else "Start"
        self.loop_btn.config(text=f"{verb} Loop ({self.loop_hotkey_var.get()})")

    def toggle_recording(self):
        if self.playing or self.looping:
            return
        if self.recording:
            self.stop_recording()
        else:
            self.start_recording()

    def start_recording(self):
        target = self.record_target.get()
        if target == "loop":
            self.loop_events = []
            self._active_list = self.loop_events
            self._active_tree = self.loop_tree
            self._refresh_loop_tree()
        else:
            self.events = []
            self._active_list = self.events
            self._active_tree = self.tree
            self._refresh_tree()

        self.recording = True
        self.record_start_time = time.perf_counter()
        self._char_buffer = ""
        self._char_buffer_start = None
        label = "Quick Loop" if target == "loop" else "Full Macro"
        self.status_var.set(f"Status: Recording {label}... (F9 to stop)")
        self.record_btn.config(text="Stop Recording (F9)")
        self.play_btn.config(state="disabled")
        self.loop_btn.config(state="disabled")

        self.mouse_listener = mouse.Listener(on_click=self._on_click)
        self.mouse_listener.start()

    def stop_recording(self):
        self._flush_char_buffer()
        if self.mouse_listener:
            self.mouse_listener.stop()
            self.mouse_listener = None
        self.recording = False
        self.record_btn.config(text="Start Recording (F9)")
        self.play_btn.config(state="normal")
        self.loop_btn.config(state="normal")
        self.status_var.set(f"Status: Idle ({len(self.events)} steps)")
        self.loop_status_var.set(f"Loop: stopped ({len(self.loop_events)}/{LOOP_MAX_STEPS} steps)")

    def _flush_char_buffer(self, before_t=None):
        if not self._char_buffer:
            return
        t = self._char_buffer_start if self._char_buffer_start is not None else (before_t or 0.0)
        ev = {"type": "type", "text": self._char_buffer, "t": t}
        self._active_list.append(ev)
        self.root.after(0, self._append_row, ev, self._active_tree)
        self._char_buffer = ""
        self._char_buffer_start = None
        self._check_loop_cap()

    def _check_loop_cap(self):
        if self.record_target.get() == "loop" and len(self._active_list) >= LOOP_MAX_STEPS:
            self.root.after(0, self.stop_recording)

    def _on_click(self, x, y, button, pressed):
        if not pressed or not self.recording:
            return
        if self._point_in_app_window(x, y):
            return
        t = time.perf_counter() - self.record_start_time
        self._flush_char_buffer(before_t=t)
        if not self.recording:
            return
        ev = {"type": "click", "x": x, "y": y, "button": BUTTON_NAMES.get(button, "left"), "t": t}
        self._active_list.append(ev)
        self.root.after(0, self._append_row, ev, self._active_tree)
        self._check_loop_cap()

    def _start_keyboard_listener(self):
        self.keyboard_listener = keyboard.Listener(on_press=self._on_key_press)
        self.keyboard_listener.start()

    def _on_key_press(self, key):
        if key == keyboard.Key.f9:
            now = time.perf_counter()
            if now - self._last_f9_time < 0.5:
                return
            self._last_f9_time = now
            self.root.after(0, self.toggle_recording)
            return

        if key == FUNCTION_KEY_MAP.get(self.loop_hotkey_var.get()):
            now = time.perf_counter()
            if now - self._last_loop_hotkey_time < 0.5:
                return
            self._last_loop_hotkey_time = now
            self.root.after(0, self.toggle_loop)
            return

        if not self.recording:
            return

        char = None
        if key == keyboard.Key.space:
            char = " "
        elif key == keyboard.Key.enter:
            char = "\n"
        else:
            char = getattr(key, "char", None)

        if char is not None:
            if self._char_buffer_start is None:
                self._char_buffer_start = time.perf_counter() - self.record_start_time
            self._char_buffer += char
            return

        keyname = SPECIAL_KEY_NAMES.get(key)
        if keyname is None:
            return

        t = time.perf_counter() - self.record_start_time
        self._flush_char_buffer(before_t=t)
        if not self.recording:
            return
        ev = {"type": "key", "key": keyname, "t": t}
        self._active_list.append(ev)
        self.root.after(0, self._append_row, ev, self._active_tree)
        self._check_loop_cap()

    def _perform_event(self, ev):
        if ev["type"] == "click":
            humanized_click(ev["x"], ev["y"], button=ev["button"])
        elif ev["type"] == "type":
            humanized_type(ev["text"])
        elif ev["type"] == "key":
            pyautogui.press(ev["key"])

    def _perform_event_raw(self, ev):
        if ev["type"] == "click":
            pyautogui.moveTo(ev["x"], ev["y"], duration=0, _pause=False)
            pyautogui.click(button=ev["button"], _pause=False)
        elif ev["type"] == "type":
            pyautogui.write(ev["text"], interval=0, _pause=False)
        elif ev["type"] == "key":
            pyautogui.press(ev["key"], _pause=False)

    def play_macro(self):
        if self.recording or self.playing or self.looping or not self.events:
            return
        if not HAS_PYAUTOGUI:
            messagebox.showerror("Cannot play", "pyautogui is unavailable, so playback can't control the real cursor/keyboard.")
            return
        self.playing = True
        self.play_btn.config(state="disabled")
        self.record_btn.config(state="disabled")
        self.loop_btn.config(state="disabled")
        self.status_var.set("Status: Playing...")
        speed = max(0.1, self.speed_var.get())
        preserve_timing = self.preserve_timing_var.get()
        threading.Thread(target=self._play_thread, args=(speed, preserve_timing), daemon=True).start()

    def _play_thread(self, speed, preserve_timing):
        prev_t = 0.0
        for ev in self.events:
            gap = ev["t"] - prev_t
            prev_t = ev["t"]
            if preserve_timing:
                time.sleep(max(0.0, min(gap, 1.2)) / speed)
            else:
                time.sleep(random.uniform(0.05, 0.15) / speed)
            self._perform_event(ev)

        self.root.after(0, self._on_play_done)

    def _on_play_done(self):
        self.playing = False
        self.play_btn.config(state="normal")
        self.record_btn.config(state="normal")
        self.loop_btn.config(state="normal")
        self.status_var.set(f"Status: Idle ({len(self.events)} steps)")

    def toggle_loop(self):
        if self.recording or self.playing:
            return
        if self.looping:
            self.stop_loop()
        else:
            self.start_loop()

    def start_loop(self):
        if not self.loop_events:
            messagebox.showinfo(
                "Quick Loop",
                f"No Quick Loop steps recorded yet. Set \"Recording target\" to Quick Loop, "
                f"then record up to {LOOP_MAX_STEPS} clicks/keys.",
            )
            return
        if not HAS_PYAUTOGUI:
            messagebox.showerror("Cannot loop", "pyautogui is unavailable, so playback can't control the real cursor/keyboard.")
            return
        self.looping = True
        self._refresh_loop_btn_label()
        self.record_btn.config(state="disabled")
        self.play_btn.config(state="disabled")
        self.loop_status_var.set(f"Loop: running ({len(self.loop_events)}/{LOOP_MAX_STEPS} steps)")
        threading.Thread(target=self._loop_playback_thread, daemon=True).start()

    def stop_loop(self):
        self.looping = False
        self._refresh_loop_btn_label()
        self.record_btn.config(state="normal")
        self.play_btn.config(state="normal")
        self.loop_status_var.set(f"Loop: stopped ({len(self.loop_events)}/{LOOP_MAX_STEPS} steps)")

    def _on_loop_speed_change(self, value):
        self._loop_speed = max(0.1, float(value))

    def _loop_playback_thread(self):
        while self.looping:
            for ev in self.loop_events:
                if not self.looping:
                    break
                time.sleep(random.uniform(0.02, 0.06) / self._loop_speed)
                self._perform_event_raw(ev)

    def clear_loop(self):
        if self.recording or self.playing or self.looping:
            return
        if self.loop_events and not messagebox.askyesno("Clear Quick Loop", "Discard all recorded loop steps?"):
            return
        self.loop_events = []
        self._refresh_loop_tree()
        self.loop_status_var.set(f"Loop: stopped (0/{LOOP_MAX_STEPS} steps)")

    def add_typed_text(self):
        if self.recording or self.playing:
            return
        text = simpledialog.askstring("Add Typed Text", "Text to type at this point in the macro:", parent=self.root)
        if not text:
            return
        last_t = self.events[-1]["t"] if self.events else 0.0
        ev = {"type": "type", "text": text, "t": last_t + 1.0}
        self.events.append(ev)
        self._append_row(ev)
        self.status_var.set(f"Status: Idle ({len(self.events)} steps)")

    def delete_selected(self):
        if self.recording or self.playing:
            return
        sel = self.tree.selection()
        if not sel:
            return
        indices = sorted((self.tree.index(item) for item in sel), reverse=True)
        for i in indices:
            del self.events[i]
        self._refresh_tree()
        self.status_var.set(f"Status: Idle ({len(self.events)} steps)")

    def clear_macro(self):
        if self.recording or self.playing:
            return
        if self.events and not messagebox.askyesno("Clear macro", "Discard all recorded steps?"):
            return
        self.events = []
        self._refresh_tree()
        self.status_var.set("Status: Idle (0 steps)")

    def save_macro(self):
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Macro JSON", "*.json")])
        if not path:
            return
        with open(path, "w") as f:
            json.dump(self.events, f, indent=2)

    def load_macro(self):
        if self.recording or self.playing:
            return
        path = filedialog.askopenfilename(filetypes=[("Macro JSON", "*.json")])
        if not path:
            return
        with open(path) as f:
            self.events = json.load(f)
        self._refresh_tree()
        self.status_var.set(f"Status: Idle ({len(self.events)} steps)")


def main():
    root = tk.Tk()
    MacroRecorderApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
