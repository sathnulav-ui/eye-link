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

# Reverse proxy නැත්නම් :8765 තියන්න; reverse proxy තියෙනවා නම් "ws://vihans.center.lk" කරන්න
SERVER_URL = "ws://vihans.center.lk:8765"

pyautogui.FAILSAFE = False
CLIENT_ID = ''.join(random.choices(string.digits, k=9))
PASSWORD = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))

is_sharing = False
current_ws = None
loop = asyncio.new_event_loop()


async def send_screen(ws):
    global is_sharing
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        while is_sharing:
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


async def send_permission_result(ans):
    global is_sharing
    if current_ws is None:
        return
    if ans:
        is_sharing = True
        root.after(0, lambda: status_label.config(text="● Screen Shared", fg="#0052cc"))
        await current_ws.send(json.dumps({"action": "permission_granted"}))
        asyncio.create_task(send_screen(current_ws))
    else:
        is_sharing = False
        await current_ws.send(json.dumps({"action": "permission_denied"}))


def show_permission_popup():
    root.lift()
    root.attributes("-topmost", True)
    ans = messagebox.askyesno(
        "Eye Link - Permission Request",
        "Admin ඔබේ laptop එක පාලනය කිරීමට අවසර ඉල්ලයි.\n\nAccept කරනවාද?",
    )
    asyncio.run_coroutine_threadsafe(send_permission_result(ans), loop)


async def client_loop():
    global is_sharing, current_ws
    while True:
        try:
            root.after(0, lambda: status_label.config(text="● Connecting...", fg="orange"))
            async with websockets.connect(SERVER_URL, max_size=None) as ws:
                current_ws = ws
                await ws.send(json.dumps({"action": "register", "id": CLIENT_ID, "password": PASSWORD}))
                root.after(0, lambda: status_label.config(text="● Ready", fg="green"))

                async for message in ws:
                    data = json.loads(message)
                    if data["action"] == "ask_permission":
                        root.after(0, show_permission_popup)
                    elif data["action"] == "control" and is_sharing:
                        handle_control(data)
        except Exception:
            is_sharing = False
            current_ws = None
            root.after(0, lambda: status_label.config(text="● Reconnecting...", fg="red"))
            await asyncio.sleep(3)


def start_async():
    asyncio.set_event_loop(loop)
    loop.run_until_complete(client_loop())


root = tk.Tk()
root.title("Eye Link")
root.geometry("300x210")
root.resizable(False, False)
root.attributes("-topmost", True)

tk.Label(root, text="EYE LINK", font=("Arial", 13, "bold"), fg="#111").pack(pady=(10, 0))

tk.Label(root, text="Your ID", font=("Arial", 9, "bold"), fg="#555").pack(pady=(6, 0))
id_box = tk.Entry(root, font=("Arial", 15, "bold"), fg="#0052cc", justify="center", bd=0)
id_box.insert(0, CLIENT_ID)
id_box.config(state="readonly")
id_box.pack()

tk.Label(root, text="Password", font=("Arial", 9, "bold"), fg="#555").pack(pady=(6, 0))
pwd_box = tk.Entry(root, font=("Arial", 14, "bold"), fg="#00875a", justify="center", bd=0)
pwd_box.insert(0, PASSWORD)
pwd_box.config(state="readonly")
pwd_box.pack()

status_label = tk.Label(root, text="● Starting...", font=("Arial", 9, "bold"), fg="orange")
status_label.pack(pady=(12, 0))

threading.Thread(target=start_async, daemon=True).start()
root.mainloop()
