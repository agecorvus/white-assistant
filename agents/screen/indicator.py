"""The indicator that is always visible while White looks."""

from __future__ import annotations

import queue


def indicator(watcher) -> None:
    """Small always-on-top window, top right. Click = stop looking."""
    import tkinter as tk
    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    try:
        root.attributes("-alpha", 0.9)
    except tk.TclError:
        pass
    root.configure(bg="#0b1420")
    stamp = tk.Label(root, text="… connecting", fg="#8a949e", bg="#0b1420", font=("Segoe UI", 10, "bold"),
                     padx=10, pady=4, cursor="hand2")
    stamp.pack(anchor="e")
    alert = tk.Label(root, text="", fg="#ffffff", bg="#3a1d1d", font=("Segoe UI", 10), wraplength=360,
                     justify="left", padx=10, pady=6)
    stamp.bind("<Button-1>", lambda e: watcher.stop())
    hide = {"id": None}

    def place():
        root.update_idletasks()
        root.geometry(f"+{root.winfo_screenwidth() - root.winfo_reqwidth() - 12}+8")

    def look_queue():
        try:
            while True:
                text, color, new = watcher.status.get_nowait()
                looking = text.endswith("is looking")
                stamp.config(text=text + "   (click or Ctrl+Alt+P: stop)" if looking else text, fg=color)
                if new:
                    alert.config(text=new)
                    alert.pack(anchor="e", fill="x")
                    if hide["id"]:
                        root.after_cancel(hide["id"])
                    hide["id"] = root.after(15000, alert.pack_forget)
                place()
        except queue.Empty:
            pass
        root.attributes("-topmost", True)
        root.after(400, look_queue)

    place()
    look_queue()
    root.mainloop()
