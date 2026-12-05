import asyncio
import base64
from io import BytesIO
import json
import threading
import time
import tkinter as tk
from tkinter import messagebox
from PIL import Image, ImageTk
import websockets

# Reverse proxy නැත්නම් :8765 තියන්න; reverse proxy තියෙනවා නම් "ws://vihans.center.lk" කරන්න
SERVER_URL = "ws://vihans.center.lk:8765"

ws_conn = None
target_id = ""
is_connected = False
last_move_time = 0
loop = asyncio.new_event_loop()


async def send_msg(msg):
    if ws_conn:
        try:
            await ws_conn.send(json.dumps(msg))
        except Exception:
            pass


def connect_btn_click():
    global target_id
    target_id = id_entry.get().strip()
    pwd = pwd_entry.get().strip()
    if not target_id or not pwd:
        messagebox.showwarning("Eye Link", "ID සහ Password ඇතුළත් කරන්න.")
        return
    status_lbl.config(text="Waiting for Accept...", fg="orange")
    asyncio.run_coroutine_threadsafe(
        send_msg({"action": "connect_request", "target_id": target_id, "password": pwd}), loop
    )


def get_rel_coords(event):
    w = screen_label.winfo_width()
    h = screen_label.winfo_height()
    return event.x / max(w, 1), event.y / max(h, 1)


def on_mouse_move(event):
    global last_move_time
    if not is_connected:
        return
    now = time.time()
    if now - last_move_time > 0.08:
        last_move_time = now
        rx, ry = get_rel_coords(event)
        asyncio.run_coroutine_threadsafe(
            send_msg({"action": "control", "target_id": target_id, "type": "move", "x": rx, "y": ry}), loop
        )


def on_left_click(event):
    if not is_connected:
        return
    screen_label.focus_set()
    rx, ry = get_rel_coords(event)
    asyncio.run_coroutine_threadsafe(
        send_msg({"action": "control", "target_id": target_id, "type": "click", "x": rx, "y": ry}), loop
    )


def on_right_click(event):
    if not is_connected:
        return
    rx, ry = get_rel_coords(event)
    asyncio.run_coroutine_threadsafe(
        send_msg({"action": "control", "target_id": target_id, "type": "right_click", "x": rx, "y": ry}), loop
    )


def on_double_click(event):
    if not is_connected:
        return
    rx, ry = get_rel_coords(event)
    asyncio.run_coroutine_threadsafe(
        send_msg({"action": "control", "target_id": target_id, "type": "double_click", "x": rx, "y": ry}), loop
    )


def on_mouse_scroll(event):
    if not is_connected:
        return
    asyncio.run_coroutine_threadsafe(
        send_msg({"action": "control", "target_id": target_id, "type": "scroll", "dy": event.delta}), loop
    )


def on_key_press(event):
    if not is_connected:
        return
    asyncio.run_coroutine_threadsafe(
        send_msg({"action": "control", "target_id": target_id, "type": "key", "key": event.keysym, "char": event.char}),
        loop,
    )


def update_screen(img_b64):
    img_data = base64.b64decode(img_b64)
    img = Image.open(BytesIO(img_data))
    w = max(screen_label.winfo_width(), 960)
    h = max(screen_label.winfo_height(), 540)
    img = img.resize((w, h), Image.Resampling.BILINEAR)
    photo = ImageTk.PhotoImage(img)
    screen_label.config(image=photo)
    screen_label.image = photo


async def admin_loop():
    global ws_conn, is_connected
    while True:
        try:
            async with websockets.connect(SERVER_URL, max_size=None) as ws:
                ws_conn = ws
                root.after(0, lambda: status_lbl.config(text="Server Ready", fg="green"))
                async for message in ws:
                    data = json.loads(message)
                    if data["action"] == "error":
                        is_connected = False
                        root.after(0, lambda: status_lbl.config(text="Disconnected", fg="red"))
                        root.after(0, lambda m=data["msg"]: messagebox.showerror("Eye Link", m))
                    elif data["action"] == "connected":
                        is_connected = True
                        root.after(0, lambda: status_lbl.config(text=f"Controlling {target_id}", fg="blue"))
                    elif data["action"] == "screen_data":
                        b64_img = data["image"]
                        root.after(0, lambda s=b64_img: update_screen(s))
        except Exception:
            is_connected = False
            root.after(0, lambda: status_lbl.config(text="Reconnecting...", fg="red"))
            await asyncio.sleep(3)


def start_loop():
    asyncio.set_event_loop(loop)
    loop.run_until_complete(admin_loop())


root = tk.Tk()
root.title("Eye Link - Admin")
root.geometry("1024x660")

top_frame = tk.Frame(root, bg="#f0f2f5", pady=8)
top_frame.pack(fill=tk.X)

tk.Label(top_frame, text="Target ID:", bg="#f0f2f5", font=("Arial", 10, "bold")).pack(side=tk.LEFT, padx=(15, 5))
id_entry = tk.Entry(top_frame, width=15, font=("Arial", 12))
id_entry.pack(side=tk.LEFT, padx=5)

tk.Label(top_frame, text="Password:", bg="#f0f2f5", font=("Arial", 10, "bold")).pack(side=tk.LEFT, padx=(10, 5))
pwd_entry = tk.Entry(top_frame, width=12, font=("Arial", 12))
pwd_entry.pack(side=tk.LEFT, padx=5)

tk.Button(
    top_frame,
    text="Connect",
    command=connect_btn_click,
    bg="#0052cc",
    fg="white",
    font=("Arial", 10, "bold"),
    padx=15,
).pack(side=tk.LEFT, padx=15)

status_lbl = tk.Label(top_frame, text="Connecting...", bg="#f0f2f5", font=("Arial", 10, "bold"), fg="orange")
status_lbl.pack(side=tk.RIGHT, padx=15)

screen_label = tk.Label(root, bg="black")
screen_label.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

screen_label.bind("<Motion>", on_mouse_move)
screen_label.bind("<Button-1>", on_left_click)
screen_label.bind("<Button-3>", on_right_click)
screen_label.bind("<Double-Button-1>", on_double_click)
screen_label.bind("<MouseWheel>", on_mouse_scroll)
screen_label.bind("<Key>", on_key_press)

threading.Thread(target=start_loop, daemon=True).start()
root.mainloop()
