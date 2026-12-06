import asyncio
import base64
from io import BytesIO
import json
import random
import string
import threading
import tkinter as tk
from tkinter import messagebox
import mss
from PIL import Image
import pyautogui
import websockets

SERVER_URL = "ws://vihans.center.lk:8765"

pyautogui.FAILSAFE = False
CLIENT_ID = "".join(random.choices(string.digits, k=9))
PASSWORD = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))

is_sharing = False
current_ws = None
loop = asyncio.new_event_loop()

# --- Color Palette (Matches Admin Dark UI) ---
BG_DARK = "#0f172a"
BG_CARD = "#1e293b"
ACCENT_BLUE = "#3b82f6"
ACCENT_GREEN = "#10b981"
ACCENT_RED = "#ef4444"
TEXT_PRIMARY = "#f8fafc"
TEXT_MUTED = "#94a3b8"
BORDER_COLOR = "#334155"


def copy_to_clipboard(text, btn, label_text):
    root.clipboard_clear()
    root.clipboard_append(text)
    btn.config(text="Copied!", bg=ACCENT_GREEN, fg=TEXT_PRIMARY)
    root.after(1500, lambda: btn.config(text=label_text, bg=BG_DARK, fg=ACCENT_BLUE))


async def send_screen(ws):
    global is_sharing
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        while is_sharing and current_ws is ws:
            try:
                sct_img = sct.grab(monitor)
                img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
                img = img.resize((1280, 720), Image.Resampling.LANCZOS)

                buffer = BytesIO()
                img.save(buffer, format="JPEG", quality=45)
                img_str = base64.b64encode(buffer.getvalue()).decode("utf-8")

                await ws.send(json.dumps({"action": "screen_data", "image": img_str}))
                await asyncio.sleep(0.06)
            except Exception:
                is_sharing = False
                root.after(0, update_sharing_ui)
                break


def handle_control(data):
    cmd = data.get("type")
    screen_w, screen_h = pyautogui.size()

    if cmd in ["move", "click", "right_click", "double_click"]:
        real_x = int(data["x"] * screen_w)
        real_y = int(data["y"] * screen_h)
        if cmd == "move":
            pyautogui.moveTo(real_x, real_y)
        elif cmd == "click":
            pyautogui.click(real_x, real_y)
        elif cmd == "right_click":
            pyautogui.rightClick(real_x, real_y)
        elif cmd == "double_click":
            pyautogui.doubleClick(real_x, real_y)

    elif cmd == "scroll":
        pyautogui.scroll(data["dy"])

    elif cmd == "key":
        key = data["key"]
        special_keys = {
            "Return": "enter",
            "BackSpace": "backspace",
            "Tab": "tab",
            "Escape": "esc",
            "Delete": "delete",
            "Up": "up",
            "Down": "down",
            "Left": "left",
            "Right": "right",
            "space": "space",
        }
        if key in special_keys:
            pyautogui.press(special_keys[key])
        elif len(data.get("char", "")) == 1:
            pyautogui.write(data["char"])


def update_status(text, color):
    status_dot.config(fg=color)
    status_label.config(text=text, fg=color)


def update_sharing_ui():
    if is_sharing:
        update_status("Screen Shared (Live)", ACCENT_BLUE)
        stop_btn.pack(fill=tk.X, pady=(12, 0))
    else:
        stop_btn.pack_forget()
        if current_ws is not None:
            update_status("Ready for Connection", ACCENT_GREEN)


def stop_sharing_click():
    global is_sharing
    is_sharing = False
    update_sharing_ui()
    if current_ws is not None:
        asyncio.run_coroutine_threadsafe(
            current_ws.send(json.dumps({"action": "stop_sharing"})),
            loop,
        )


async def send_permission_result(ans):
    global is_sharing
    if current_ws is None:
        return
    if ans:
        is_sharing = True
        root.after(0, update_sharing_ui)
        await current_ws.send(json.dumps({"action": "permission_granted"}))
        asyncio.create_task(send_screen(current_ws))
    else:
        is_sharing = False
        root.after(0, update_sharing_ui)
        await current_ws.send(json.dumps({"action": "permission_denied"}))


def show_permission_popup():
    root.lift()
    root.attributes("-topmost", True)
    ans = messagebox.askyesno(
        "Eye Link — Permission Request",
        "Admin ඔබේ laptop එක පාලනය කිරීමට අවසර ඉල්ලයි.\n\nAccept කරනවාද?",
    )
    asyncio.run_coroutine_threadsafe(send_permission_result(ans), loop)


async def client_loop():
    global is_sharing, current_ws
    while True:
        try:
            root.after(0, lambda: update_status("Connecting to server...", "#f59e0b"))
            async with websockets.connect(SERVER_URL, max_size=None) as ws:
                current_ws = ws
                is_sharing = False
                await ws.send(json.dumps({"action": "register", "id": CLIENT_ID, "password": PASSWORD}))
                root.after(0, update_sharing_ui)

                async for message in ws:
                    data = json.loads(message)
                    action = data.get("action")
                    if action == "ask_permission":
                        root.after(0, show_permission_popup)
                    elif action == "control" and is_sharing:
                        handle_control(data)
                    elif action in ["session_ended", "error"]:
                        is_sharing = False
                        root.after(0, update_sharing_ui)
        except Exception:
            is_sharing = False
            current_ws = None
            root.after(0, update_sharing_ui)
            root.after(0, lambda: update_status("Reconnecting...", ACCENT_RED))
            await asyncio.sleep(3)


def start_async():
    asyncio.set_event_loop(loop)
    loop.run_until_complete(client_loop())


# --- Main Dark UI Window ---
root = tk.Tk()
root.title("Eye Link — Client")
root.geometry("360x320")
root.resizable(False, False)
root.configure(bg=BG_DARK)
root.attributes("-topmost", True)

container = tk.Frame(root, bg=BG_DARK, padx=22, pady=20)
container.pack(fill=tk.BOTH, expand=True)

# Header
tk.Label(container, text="EYE LINK", font=("Segoe UI", 16, "bold"), bg=BG_DARK, fg=TEXT_PRIMARY).pack(anchor="w")
tk.Label(container, text="REMOTE DESKTOP CLIENT", font=("Segoe UI", 8, "bold"), bg=BG_DARK, fg=ACCENT_BLUE).pack(anchor="w", pady=(1, 14))

# ID Card
id_card = tk.Frame(container, bg=BG_CARD, padx=14, pady=10, highlightbackground=BORDER_COLOR, highlightthickness=1)
id_card.pack(fill=tk.X, pady=(0, 10))

id_left = tk.Frame(id_card, bg=BG_CARD)
id_left.pack(side=tk.LEFT, fill=tk.X, expand=True)
tk.Label(id_left, text="YOUR EYE LINK ID", font=("Segoe UI", 8, "bold"), bg=BG_CARD, fg=TEXT_MUTED).pack(anchor="w")
tk.Label(id_left, text=CLIENT_ID, font=("Consolas", 15, "bold"), bg=BG_CARD, fg=TEXT_PRIMARY).pack(anchor="w", pady=(2, 0))

copy_id_btn = tk.Button(
    id_card, text="Copy",
    command=lambda: copy_to_clipboard(CLIENT_ID, copy_id_btn, "Copy"),
    font=("Segoe UI", 9, "bold"), bg=BG_DARK, fg=ACCENT_BLUE,
    activebackground=ACCENT_BLUE, activeforeground=TEXT_PRIMARY,
    bd=0, padx=12, pady=6, cursor="hand2"
)
copy_id_btn.pack(side=tk.RIGHT)

# Password Card
pwd_card = tk.Frame(container, bg=BG_CARD, padx=14, pady=10, highlightbackground=BORDER_COLOR, highlightthickness=1)
pwd_card.pack(fill=tk.X, pady=(0, 14))

pwd_left = tk.Frame(pwd_card, bg=BG_CARD)
pwd_left.pack(side=tk.LEFT, fill=tk.X, expand=True)
tk.Label(pwd_left, text="SESSION PASSWORD", font=("Segoe UI", 8, "bold"), bg=BG_CARD, fg=TEXT_MUTED).pack(anchor="w")
tk.Label(pwd_left, text=PASSWORD, font=("Consolas", 15, "bold"), bg=BG_CARD, fg=ACCENT_GREEN).pack(anchor="w", pady=(2, 0))

copy_pwd_btn = tk.Button(
    pwd_card, text="Copy",
    command=lambda: copy_to_clipboard(PASSWORD, copy_pwd_btn, "Copy"),
    font=("Segoe UI", 9, "bold"), bg=BG_DARK, fg=ACCENT_BLUE,
    activebackground=ACCENT_BLUE, activeforeground=TEXT_PRIMARY,
    bd=0, padx=12, pady=6, cursor="hand2"
)
copy_pwd_btn.pack(side=tk.RIGHT)

# Status Bar
status_frame = tk.Frame(container, bg=BG_DARK)
status_frame.pack(fill=tk.X)

status_dot = tk.Label(status_frame, text="●", font=("Segoe UI", 11), bg=BG_DARK, fg="#f59e0b")
status_dot.pack(side=tk.LEFT)
status_label = tk.Label(status_frame, text="Starting...", font=("Segoe UI", 9, "bold"), bg=BG_DARK, fg="#f59e0b")
status_label.pack(side=tk.LEFT, padx=(6, 0))

# Stop Sharing Button (visible only while screen is shared)
stop_btn = tk.Button(
    container, text="Stop Screen Sharing", command=stop_sharing_click,
    font=("Segoe UI", 9, "bold"), bg=ACCENT_RED, fg=TEXT_PRIMARY,
    bd=0, pady=8, cursor="hand2"
)

threading.Thread(target=start_async, daemon=True).start()
root.mainloop()
