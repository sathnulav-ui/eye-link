import asyncio
import base64
from io import BytesIO
import json
import os
import threading
import time
import tkinter as tk
from tkinter import messagebox
from PIL import Image, ImageTk
import websockets

SERVER_URL = "ws://vihans.center.lk:8765"
HISTORY_FILE = "eyelink_recent.json"

ws_conn = None
target_id = ""
is_connected = False
view_only = False
last_move_time = 0
frame_count = 0
fps_value = 0
loop = asyncio.new_event_loop()

render_rect = {"x": 0, "y": 0, "w": 1, "h": 1}


# --- Color Palette (Modern Dark Tech UI) ---
BG_DARK = "#0f172a"
BG_SIDEBAR = "#1e293b"
BG_INPUT = "#0f172a"
ACCENT_BLUE = "#3b82f6"
ACCENT_HOVER = "#2563eb"
ACCENT_RED = "#ef4444"
ACCENT_GREEN = "#10b981"
ACCENT_AMBER = "#f59e0b"
TEXT_PRIMARY = "#f8fafc"
TEXT_MUTED = "#94a3b8"
BORDER_COLOR = "#334155"


def load_recent():
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def save_recent(cid, pwd):
    items = [item for item in load_recent() if item.get("id") != cid]
    items.insert(0, {"id": cid, "password": pwd, "time": time.strftime("%H:%M")})
    items = items[:6]
    try:
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(items, f)
    except Exception:
        pass
    root.after(0, refresh_recent_list)


async def send_msg(msg):
    if ws_conn:
        try:
            await ws_conn.send(json.dumps(msg))
        except Exception:
            pass


def connect_btn_click(preset_id=None, preset_pwd=None):
    global target_id
    if preset_id and preset_pwd:
        id_entry.delete(0, tk.END)
        id_entry.insert(0, preset_id)
        pwd_entry.delete(0, tk.END)
        pwd_entry.insert(0, preset_pwd)

    target_id = id_entry.get().strip()
    pwd = pwd_entry.get().strip()
    if not target_id or not pwd:
        messagebox.showwarning("Eye Link", "Target ID සහ Password ඇතුළත් කරන්න.")
        return

    update_status("Waiting for client approval...", ACCENT_AMBER)
    connect_btn.config(state="disabled", text="Requesting...")
    asyncio.run_coroutine_threadsafe(
        send_msg({"action": "connect_request", "target_id": target_id, "password": pwd}),
        loop,
    )


def disconnect_session(notice_msg=None):
    global is_connected, view_only
    is_connected = False
    view_only = False
    view_mode_btn.config(text="Control: ON", bg=ACCENT_BLUE)
    screen_label.config(cursor="crosshair")
    show_dashboard_view()
    update_status("Server Online" if ws_conn else "Reconnecting Server...", ACCENT_GREEN if ws_conn else ACCENT_AMBER)
    connect_btn.config(state="normal", text="Connect Now")
    if notice_msg:
        messagebox.showinfo("Eye Link", notice_msg)


def toggle_view_only():
    global view_only
    view_only = not view_only
    if view_only:
        view_mode_btn.config(text="View Only: ON", bg=ACCENT_AMBER)
        screen_label.config(cursor="arrow")
    else:
        view_mode_btn.config(text="Control: ON", bg=ACCENT_BLUE)
        screen_label.config(cursor="crosshair")


def show_remote_view():
    dashboard_frame.pack_forget()
    remote_frame.pack(fill=tk.BOTH, expand=True)
    remote_title_lbl.config(text=f"Connected to ID: {target_id}")
    screen_label.focus_set()


def show_dashboard_view():
    remote_frame.pack_forget()
    dashboard_frame.pack(fill=tk.BOTH, expand=True, padx=28, pady=24)


def update_status(text, color):
    status_dot.config(fg=color)
    status_lbl.config(text=text, fg=color)


def get_rel_coords(event):
    rw = render_rect["w"]
    rh = render_rect["h"]
    rx_off = render_rect["x"]
    ry_off = render_rect["y"]

    if rw <= 0 or rh <= 0:
        return 0.0, 0.0

    rel_x = (event.x - rx_off) / rw
    rel_y = (event.y - ry_off) / rh
    return max(0.0, min(1.0, rel_x)), max(0.0, min(1.0, rel_y))


def can_send_control():
    return is_connected and not view_only


def on_mouse_move(event):
    global last_move_time
    if not can_send_control():
        return
    now = time.time()
    if now - last_move_time > 0.07:
        last_move_time = now
        rx, ry = get_rel_coords(event)
        asyncio.run_coroutine_threadsafe(
            send_msg({"action": "control", "target_id": target_id, "type": "move", "x": rx, "y": ry}),
            loop,
        )


def on_left_click(event):
    if not is_connected:
        return
    screen_label.focus_set()
    if view_only:
        return
    rx, ry = get_rel_coords(event)
    asyncio.run_coroutine_threadsafe(
        send_msg({"action": "control", "target_id": target_id, "type": "click", "x": rx, "y": ry}),
        loop,
    )


def on_right_click(event):
    if not can_send_control():
        return
    rx, ry = get_rel_coords(event)
    asyncio.run_coroutine_threadsafe(
        send_msg({"action": "control", "target_id": target_id, "type": "right_click", "x": rx, "y": ry}),
        loop,
    )


def on_double_click(event):
    if not can_send_control():
        return
    rx, ry = get_rel_coords(event)
    asyncio.run_coroutine_threadsafe(
        send_msg({"action": "control", "target_id": target_id, "type": "double_click", "x": rx, "y": ry}),
        loop,
    )


def on_mouse_scroll(event):
    if not can_send_control():
        return
    scroll_units = int(event.delta / 120) if event.delta else 0
    if scroll_units == 0 and event.delta:
        scroll_units = 1 if event.delta > 0 else -1
    asyncio.run_coroutine_threadsafe(
        send_msg({"action": "control", "target_id": target_id, "type": "scroll", "dy": scroll_units * 3}),
        loop,
    )


def on_key_press(event):
    if not can_send_control():
        return
    asyncio.run_coroutine_threadsafe(
        send_msg({"action": "control", "target_id": target_id, "type": "key", "key": event.keysym, "char": event.char}),
        loop,
    )


def send_special_key(key_name):
    if not can_send_control():
        return
    asyncio.run_coroutine_threadsafe(
        send_msg({"action": "control", "target_id": target_id, "type": "key", "key": key_name, "char": ""}),
        loop,
    )


def update_screen(img_b64):
    global frame_count
    frame_count += 1

    img_data = base64.b64decode(img_b64)
    img = Image.open(BytesIO(img_data))
    src_w, src_h = img.size

    box_w = max(screen_label.winfo_width(), 1)
    box_h = max(screen_label.winfo_height(), 1)

    scale = min(box_w / max(src_w, 1), box_h / max(src_h, 1))
    fit_w = max(1, int(src_w * scale))
    fit_h = max(1, int(src_h * scale))

    offset_x = (box_w - fit_w) // 2
    offset_y = (box_h - fit_h) // 2
    render_rect["x"] = offset_x
    render_rect["y"] = offset_y
    render_rect["w"] = fit_w
    render_rect["h"] = fit_h

    resized = img.resize((fit_w, fit_h), Image.Resampling.BILINEAR)
    canvas = Image.new("RGB", (box_w, box_h), (0, 0, 0))
    canvas.paste(resized, (offset_x, offset_y))

    photo = ImageTk.PhotoImage(canvas)
    screen_label.config(image=photo)
    screen_label.image = photo


def fps_monitor():
    global frame_count, fps_value
    fps_value = frame_count
    frame_count = 0
    if is_connected:
        fps_lbl.config(text=f"LIVE • {fps_value} FPS")
    else:
        fps_lbl.config(text="LIVE • 0 FPS")
    root.after(1000, fps_monitor)


async def admin_loop():
    global ws_conn, is_connected
    while True:
        try:
            async with websockets.connect(SERVER_URL, max_size=None) as ws:
                ws_conn = ws
                root.after(0, lambda: update_status("Server Online", ACCENT_GREEN))
                async for message in ws:
                    data = json.loads(message)
                    action = data.get("action")
                    if action == "error":
                        is_connected = False
                        root.after(0, show_dashboard_view)
                        root.after(0, lambda: connect_btn.config(state="normal", text="Connect Now"))
                        root.after(0, lambda: update_status("Connection Failed", ACCENT_RED))
                        root.after(0, lambda m=data["msg"]: messagebox.showerror("Eye Link", m))
                    elif action == "session_ended":
                        msg = data.get("msg", "Session ended.")
                        root.after(0, lambda m=msg: disconnect_session(m))
                    elif action == "connected":
                        is_connected = True
                        save_recent(target_id, pwd_entry.get().strip())
                        root.after(0, lambda: connect_btn.config(state="normal", text="Connect Now"))
                        root.after(0, lambda: update_status(f"Active: {target_id}", ACCENT_BLUE))
                        root.after(0, show_remote_view)
                    elif action == "screen_data" and is_connected:
                        b64_img = data["image"]
                        root.after(0, lambda s=b64_img: update_screen(s))
        except Exception:
            ws_conn = None
            is_connected = False
            root.after(0, show_dashboard_view)
            root.after(0, lambda: connect_btn.config(state="normal", text="Connect Now"))
            root.after(0, lambda: update_status("Reconnecting Server...", ACCENT_AMBER))
            await asyncio.sleep(3)


def start_loop():
    asyncio.set_event_loop(loop)
    loop.run_until_complete(admin_loop())


# --- Main Window Setup ---
root = tk.Tk()
root.title("Eye Link — Remote Control Dashboard")
root.geometry("1150x720")
root.minsize(960, 620)
root.configure(bg=BG_DARK)

# --- Left Sidebar ---
sidebar = tk.Frame(root, bg=BG_SIDEBAR, width=250)
sidebar.pack(side=tk.LEFT, fill=tk.Y)
sidebar.pack_propagate(False)

brand_frame = tk.Frame(sidebar, bg=BG_SIDEBAR, pady=24, padx=20)
brand_frame.pack(fill=tk.X)

tk.Label(brand_frame, text="EYE LINK", font=("Segoe UI", 18, "bold"), bg=BG_SIDEBAR, fg=TEXT_PRIMARY).pack(anchor="w")
tk.Label(brand_frame, text="REMOTE DESKTOP CONSOLE", font=("Segoe UI", 8, "bold"), bg=BG_SIDEBAR, fg=ACCENT_BLUE).pack(anchor="w", pady=(2, 0))

tk.Frame(sidebar, bg=BORDER_COLOR, height=1).pack(fill=tk.X, padx=16)

nav_frame = tk.Frame(sidebar, bg=BG_SIDEBAR, pady=16, padx=12)
nav_frame.pack(fill=tk.X)


def nav_button(parent, text, cmd, active=False):
    bg = ACCENT_BLUE if active else BG_SIDEBAR
    btn = tk.Button(
        parent,
        text=text,
        command=cmd,
        font=("Segoe UI", 10, "bold"),
        bg=bg,
        fg=TEXT_PRIMARY,
        activebackground=ACCENT_HOVER,
        activeforeground=TEXT_PRIMARY,
        bd=0,
        anchor="w",
        padx=14,
        pady=10,
        cursor="hand2",
    )
    btn.pack(fill=tk.X, pady=3)
    return btn


nav_button(nav_frame, "🖥   Dashboard", lambda: disconnect_session(), active=True)

server_card = tk.Frame(sidebar, bg=BG_DARK, padx=14, pady=14)
server_card.pack(side=tk.BOTTOM, fill=tk.X, padx=14, pady=18)

tk.Label(server_card, text="RELAY SERVER", font=("Segoe UI", 8, "bold"), bg=BG_DARK, fg=TEXT_MUTED).pack(anchor="w")
tk.Label(server_card, text="vihans.center.lk", font=("Segoe UI", 9, "bold"), bg=BG_DARK, fg=TEXT_PRIMARY).pack(anchor="w", pady=(2, 6))

status_row = tk.Frame(server_card, bg=BG_DARK)
status_row.pack(fill=tk.X)
status_dot = tk.Label(status_row, text="●", font=("Segoe UI", 10), bg=BG_DARK, fg=ACCENT_AMBER)
status_dot.pack(side=tk.LEFT)
status_lbl = tk.Label(status_row, text="Connecting...", font=("Segoe UI", 9, "bold"), bg=BG_DARK, fg=ACCENT_AMBER)
status_lbl.pack(side=tk.LEFT, padx=(5, 0))


# --- Main Content Area ---
main_area = tk.Frame(root, bg=BG_DARK)
main_area.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

dashboard_frame = tk.Frame(main_area, bg=BG_DARK)
dashboard_frame.pack(fill=tk.BOTH, expand=True, padx=28, pady=24)

header_box = tk.Frame(dashboard_frame, bg=BG_DARK)
header_box.pack(fill=tk.X, pady=(0, 20))
tk.Label(header_box, text="Remote Access Dashboard", font=("Segoe UI", 20, "bold"), bg=BG_DARK, fg=TEXT_PRIMARY).pack(anchor="w")
tk.Label(
    header_box,
    text="Enter the partner's 9-digit Eye Link ID and password to start a secure session.",
    font=("Segoe UI", 10),
    bg=BG_DARK,
    fg=TEXT_MUTED,
).pack(anchor="w", pady=(4, 0))

connect_card = tk.Frame(
    dashboard_frame,
    bg=BG_SIDEBAR,
    padx=24,
    pady=24,
    highlightbackground=BORDER_COLOR,
    highlightthickness=1,
)
connect_card.pack(fill=tk.X, pady=(0, 24))

tk.Label(connect_card, text="NEW REMOTE SESSION", font=("Segoe UI", 9, "bold"), bg=BG_SIDEBAR, fg=ACCENT_BLUE).pack(anchor="w", pady=(0, 14))

inputs_row = tk.Frame(connect_card, bg=BG_SIDEBAR)
inputs_row.pack(fill=tk.X)

id_col = tk.Frame(inputs_row, bg=BG_SIDEBAR)
id_col.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 14))
tk.Label(id_col, text="Partner Eye Link ID", font=("Segoe UI", 9, "bold"), bg=BG_SIDEBAR, fg=TEXT_MUTED).pack(anchor="w", pady=(0, 6))
id_entry = tk.Entry(
    id_col,
    font=("Consolas", 14, "bold"),
    bg=BG_INPUT,
    fg=TEXT_PRIMARY,
    insertbackground=TEXT_PRIMARY,
    bd=0,
    highlightthickness=1,
    highlightbackground=BORDER_COLOR,
    highlightcolor=ACCENT_BLUE,
)
id_entry.pack(fill=tk.X, ipady=10, padx=1)

pwd_col = tk.Frame(inputs_row, bg=BG_SIDEBAR)
pwd_col.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 14))
tk.Label(pwd_col, text="Session Password", font=("Segoe UI", 9, "bold"), bg=BG_SIDEBAR, fg=TEXT_MUTED).pack(anchor="w", pady=(0, 6))
pwd_entry = tk.Entry(
    pwd_col,
    font=("Consolas", 14, "bold"),
    bg=BG_INPUT,
    fg=TEXT_PRIMARY,
    insertbackground=TEXT_PRIMARY,
    bd=0,
    highlightthickness=1,
    highlightbackground=BORDER_COLOR,
    highlightcolor=ACCENT_BLUE,
)
pwd_entry.pack(fill=tk.X, ipady=10, padx=1)

btn_col = tk.Frame(inputs_row, bg=BG_SIDEBAR)
btn_col.pack(side=tk.LEFT)
tk.Label(btn_col, text=" ", font=("Segoe UI", 9), bg=BG_SIDEBAR).pack(pady=(0, 6))
connect_btn = tk.Button(
    btn_col,
    text="Connect Now",
    command=connect_btn_click,
    font=("Segoe UI", 11, "bold"),
    bg=ACCENT_BLUE,
    fg=TEXT_PRIMARY,
    activebackground=ACCENT_HOVER,
    activeforeground=TEXT_PRIMARY,
    bd=0,
    padx=26,
    pady=10,
    cursor="hand2",
)
connect_btn.pack()

recent_section = tk.Frame(dashboard_frame, bg=BG_DARK)
recent_section.pack(fill=tk.BOTH, expand=True)

tk.Label(recent_section, text="RECENT SESSIONS (1-CLICK RECONNECT)", font=("Segoe UI", 9, "bold"), bg=BG_DARK, fg=TEXT_MUTED).pack(anchor="w", pady=(0, 12))
recent_grid = tk.Frame(recent_section, bg=BG_DARK)
recent_grid.pack(fill=tk.BOTH, expand=True)


def refresh_recent_list():
    for widget in recent_grid.winfo_children():
        widget.destroy()

    items = load_recent()
    if not items:
        empty_card = tk.Frame(
            recent_grid,
            bg=BG_SIDEBAR,
            padx=20,
            pady=24,
            highlightbackground=BORDER_COLOR,
            highlightthickness=1,
        )
        empty_card.pack(fill=tk.X)
        tk.Label(
            empty_card,
            text="No recent connections yet. Connected devices will appear here automatically.",
            font=("Segoe UI", 10),
            bg=BG_SIDEBAR,
            fg=TEXT_MUTED,
        ).pack()
        return

    for idx, item in enumerate(items):
        card = tk.Frame(
            recent_grid,
            bg=BG_SIDEBAR,
            padx=18,
            pady=14,
            highlightbackground=BORDER_COLOR,
            highlightthickness=1,
        )
        card.grid(row=idx // 3, column=idx % 3, padx=(0, 14), pady=(0, 14), sticky="nsew")
        recent_grid.grid_columnconfigure(idx % 3, weight=1)

        tk.Label(card, text=f"ID: {item['id']}", font=("Consolas", 12, "bold"), bg=BG_SIDEBAR, fg=TEXT_PRIMARY).pack(anchor="w")
        tk.Label(card, text=f"Last connected: {item.get('time', '')}", font=("Segoe UI", 8), bg=BG_SIDEBAR, fg=TEXT_MUTED).pack(anchor="w", pady=(2, 10))
        tk.Button(
            card,
            text="Reconnect",
            command=lambda cid=item["id"], cpwd=item["password"]: connect_btn_click(cid, cpwd),
            font=("Segoe UI", 9, "bold"),
            bg=BG_DARK,
            fg=ACCENT_BLUE,
            activebackground=ACCENT_BLUE,
            activeforeground=TEXT_PRIMARY,
            bd=0,
            padx=12,
            pady=5,
            cursor="hand2",
        ).pack(anchor="w")


remote_frame = tk.Frame(main_area, bg="#000000")

remote_toolbar = tk.Frame(remote_frame, bg=BG_SIDEBAR, height=46, padx=14)
remote_toolbar.pack(fill=tk.X)
remote_toolbar.pack_propagate(False)

remote_title_lbl = tk.Label(remote_toolbar, text="Connected", font=("Segoe UI", 10, "bold"), bg=BG_SIDEBAR, fg=TEXT_PRIMARY)
remote_title_lbl.pack(side=tk.LEFT)

fps_lbl = tk.Label(remote_toolbar, text="LIVE • 0 FPS", font=("Consolas", 9, "bold"), bg=BG_DARK, fg=ACCENT_GREEN, padx=10, pady=4)
fps_lbl.pack(side=tk.LEFT, padx=16)

tk.Button(
    remote_toolbar,
    text="Disconnect",
    command=lambda: disconnect_session(),
    font=("Segoe UI", 9, "bold"),
    bg=ACCENT_RED,
    fg=TEXT_PRIMARY,
    bd=0,
    padx=14,
    pady=5,
    cursor="hand2",
).pack(side=tk.RIGHT, pady=8)

view_mode_btn = tk.Button(
    remote_toolbar,
    text="Control: ON",
    command=toggle_view_only,
    font=("Segoe UI", 9, "bold"),
    bg=ACCENT_BLUE,
    fg=TEXT_PRIMARY,
    bd=0,
    padx=12,
    pady=5,
    cursor="hand2",
)
view_mode_btn.pack(side=tk.RIGHT, padx=(0, 8), pady=8)

tk.Button(
    remote_toolbar,
    text="Send ESC",
    command=lambda: send_special_key("Escape"),
    font=("Segoe UI", 9, "bold"),
    bg=BG_DARK,
    fg=TEXT_PRIMARY,
    bd=0,
    padx=12,
    pady=5,
    cursor="hand2",
).pack(side=tk.RIGHT, padx=8, pady=8)

screen_label = tk.Label(remote_frame, bg="#000000", cursor="crosshair")
screen_label.pack(fill=tk.BOTH, expand=True)

screen_label.bind("<Motion>", on_mouse_move)
screen_label.bind("<Button-1>", on_left_click)
screen_label.bind("<Button-3>", on_right_click)
screen_label.bind("<Double-Button-1>", on_double_click)
screen_label.bind("<MouseWheel>", on_mouse_scroll)
screen_label.bind("<Key>", on_key_press)

refresh_recent_list()
fps_monitor()
threading.Thread(target=start_loop, daemon=True).start()
root.mainloop()
