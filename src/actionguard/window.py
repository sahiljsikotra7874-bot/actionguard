import asyncio
import ctypes as c
from ctypes import wintypes as w
import os
from time import monotonic
import tkinter as tk

user = c.WinDLL("user32")
user.GetForegroundWindow.restype = w.HWND
user.GetAncestor.argtypes = [w.HWND, w.UINT]
user.GetAncestor.restype = w.HWND
user.WindowFromPoint.argtypes = [w.POINT]
user.WindowFromPoint.restype = w.HWND
user.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
user.SetProcessDPIAware()

INK, MUTED, GREEN, RED = "#102539", "#52667a", "#007664", "#b42335"


def button(parent, text, color, command):
    return tk.Button(parent, text=text, bg=color, fg="white", relief="flat",
                     font=("Segoe UI", 10, "bold"), padx=12, pady=7,
                     cursor="hand2", command=command)


def label(parent, text, size=10, color=INK):
    item = tk.Label(parent, text=text, bg="white", fg=color,
                    font=("Segoe UI", size, "bold" if size > 11 else "normal"))
    item.pack(pady=3)
    return item


class Window:
    def __init__(self):
        self.root = root = tk.Tk()
        root.title("ActionGuard | Session dashboard")
        root.configure(bg="white", padx=22, pady=16)
        root.resizable(False, False)
        self.closed = False
        self.dialog = None
        self.answer = None
        header = tk.Frame(root, bg="white")
        header.pack(fill="x")
        tk.Label(header, text="ActionGuard", bg="white", fg=INK,
                 font=("Segoe UI", 19, "bold")).pack(side="left")
        self.mode = tk.Label(header, bg="#e4f5ef", fg=GREEN, padx=12, pady=5,
                             font=("Segoe UI", 10, "bold"))
        self.mode.pack(side="right")
        body = tk.Frame(root, bg="white")
        body.pack(pady=14)
        left = tk.Frame(body, bg="white")
        left.pack(side="left", anchor="n")
        label(left, f"Windows test pad   /   PID {os.getpid()}", 10, MUTED)
        self.pad = tk.Canvas(left, width=320, height=200, highlightthickness=0,
                             bg=INK, borderwidth=0)
        self.pad.pack(pady=8)
        for x in range(10, 320, 20):
            for y in range(10, 200, 20):
                self.pad.create_rectangle(x, y, x+1, y+1, outline="#456078")
        self.actions = tk.Frame(left, bg="white")
        self.actions.pack()
        right = tk.Frame(body, bg="white")
        right.pack(side="right", anchor="n", padx=(24, 0))
        metrics = tk.Frame(right, bg="#f0f5f8")
        metrics.pack(fill="x", pady=(0, 10))
        self.metrics = []
        for col, (title, value, color) in enumerate([
            ("Completed", "0", GREEN), ("Blocked", "0", RED), ("Last risk / 100", "--", INK)
        ]):
            metrics.columnconfigure(col, weight=1, uniform="metric")
            tk.Label(metrics, text=title, bg="#f0f5f8", fg=MUTED,
                     font=("Segoe UI", 9)).grid(row=0, column=col, pady=(7, 0))
            metric = tk.Label(metrics, text=value, bg="#f0f5f8", fg=color,
                              font=("Segoe UI", 16, "bold"))
            metric.grid(row=1, column=col, pady=(0, 6))
            self.metrics.append(metric)
        self.completed = self.blocked = 0
        tk.Label(right, text="Recent activity", bg="white", fg=INK,
                 font=("Segoe UI", 11, "bold")).pack(anchor="w")
        self.history = tk.Listbox(right, width=47, height=8, bg="white", fg=INK,
                                  font=("Consolas", 10), borderwidth=0, highlightthickness=0)
        self.history.pack(pady=6)
        self.history.insert(0, "No actions yet")
        footer = tk.Frame(root, bg="white")
        footer.pack(fill="x")
        self.notice = tk.Label(footer, text="Ready", bg="white", fg=GREEN,
                               font=("Segoe UI", 10), anchor="w", width=54)
        self.notice.pack(side="left")
        self.footer = footer

    def record(self, event):
        if event["outcome"] == "stopped":
            self.mode.configure(text="Stopped", bg="#fff0ee", fg=RED)
            for control in self.actions.winfo_children():
                control.configure(state="disabled")
            return
        if self.completed + self.blocked == 0:
            self.history.delete(0)
        allowed = event["outcome"] == "completed"
        if allowed:
            self.completed += 1
        else:
            self.blocked += 1
        score = event["risk_score"]
        for metric, value in zip(self.metrics, (self.completed, self.blocked, score)):
            metric.configure(text=str(value))
        tool = "inspect" if event["tool"] == "inspect_target" else event["tool"]
        detail = "completed" if allowed else event["reason"].replace("_", " ")
        self.history.insert(0, f"{score:>3}   {tool:<8}  {detail}")
        self.history.itemconfigure(0, foreground=GREEN if allowed else RED)
        if self.history.size() > 50:
            self.history.delete(tk.END)
        self.history.see(0)

    def status(self, message):
        self.notice.configure(text=message, fg=RED if message.startswith(("Blocked", "Stopped")) else GREEN)

    def bind_controls(self, guard):
        def request():
            if not guard.busy and not guard.stopped:
                x, y = guard.chain.intent.point or (160, 100)
                asyncio.create_task(guard.handle("click", {"x": x, "y": y}))

        async def inspect():
            reply = await guard.handle("inspect_target", {})
            if not reply.isError and not guard.stopped:
                self.status(f"Inspected. Marks on pad: {guard.clicks}")

        def request_inspection():
            if not guard.busy and not guard.stopped:
                asyncio.create_task(inspect())

        def close():
            self.closed = True
            guard.stop()

        intent = guard.chain.intent
        mode = {"policy": "Policy", "inspect-only": "Inspect only", "click-once": "One click"}[intent.mode]
        if intent.require_inspection:
            mode += " / Inspect first"
        self.mode.configure(text=mode)
        button(self.actions, "Inspect", INK, request_inspection).pack(side="left", padx=4)
        if intent.mode != "inspect-only":
            button(self.actions, "Request click", GREEN, request).pack(side="left", padx=4)
        button(self.footer, "Emergency stop (Esc)", RED, guard.stop).pack(side="right")
        self.root.bind_all("<Escape>", lambda e: guard.stop())
        self.root.protocol("WM_DELETE_WINDOW", close)
        self.stop = guard.stop

    def detect(self, point, popup=False):
        pad = self.pad.winfo_id()
        root = user.GetAncestor(pad, 2)
        foreground = user.GetForegroundWindow()
        allowed = {root}
        if popup and self.dialog:
            allowed.add(user.GetAncestor(self.dialog.winfo_id(), 2))
        pid = w.DWORD()
        user.GetWindowThreadProcessId(root, c.byref(pid))
        x, y = self.pad.winfo_rootx()+point[0], self.pad.winfo_rooty()+point[1]
        if (root and foreground and foreground in allowed and pid.value == os.getpid()
                and user.WindowFromPoint(w.POINT(x, y)) == pad):
            return root, pid.value, pad, x, y
        return None

    def mark(self, point):
        x, y = point
        self.pad.create_oval(x-6, y-6, x+6, y+6, fill="#49e8bf", outline="white")

    def dismiss(self, reason):
        if self.answer and not self.answer.done():
            self.answer.set_result(reason)
        if self.dialog:
            self.dialog.destroy()
            self.dialog = None

    async def ask(self, point, target, deadline):
        self.answer = asyncio.get_running_loop().create_future()
        self.dialog = dialog = tk.Toplevel(self.root)
        dialog.transient(self.root)
        dialog.title("ActionGuard approval")
        dialog.configure(bg="white", padx=14, pady=10)
        dialog.resizable(False, False)
        dialog.protocol("WM_DELETE_WINDOW", lambda: self.dismiss("denied"))
        label(dialog, "Allow one click?", 15)
        label(dialog, f"Place a mark at {point} on the test pad.")
        label(dialog, f"ActionGuard   /   PID {target[1]}", 9, MUTED)
        timer = label(dialog, "", 10, GREEN)
        row = tk.Frame(dialog, bg="white")
        row.pack(pady=5)

        def approve():
            self.dismiss("approved" if self.detect(point, True) == target else "target_changed")

        button(row, "Deny", INK, lambda: self.dismiss("denied")).pack(side="left", padx=3)
        button(row, "Allow once", GREEN, approve).pack(side="left", padx=3)
        button(row, "Stop", RED, self.stop).pack(side="left", padx=3)
        dialog.update_idletasks()
        x = self.root.winfo_rootx()
        y = self.pad.winfo_rooty() + 234
        if y + dialog.winfo_reqheight() > dialog.winfo_screenheight():
            x = self.root.winfo_rootx() + self.root.winfo_width() + 12
            y = self.pad.winfo_rooty()
            if x + dialog.winfo_reqwidth() > dialog.winfo_screenwidth():
                x = self.root.winfo_rootx() - dialog.winfo_reqwidth() - 12
        dialog.geometry(f"+{x}+{y}")
        self.status("Waiting for your decision")
        while not self.answer.done():
            remaining = deadline - monotonic()
            if remaining <= 0:
                self.dismiss("expired")
            elif self.detect(point, True) != target:
                self.dismiss("target_changed")
            else:
                timer.configure(text=f"Expires in {int(remaining)+1} seconds")
                await asyncio.sleep(.04)
        return self.answer.result()
