import asyncio
import json
import os
import websockets

# Registered clients: { client_id: {"ws": client_ws, "password": pwd, "admin_ws": admin_ws_or_None} }
clients = {}


async def safe_send(ws, payload):
    if ws is None:
        return False
    try:
        await ws.send(json.dumps(payload))
        return True
    except Exception as e:
        print(f"[Eye Link] Send failed: {e}")
        return False


async def handler(websocket, path=None):
    registered_client_id = None
    remote_addr = getattr(websocket, "remote_address", None)
    print(f"[Eye Link] New socket connected: {remote_addr}")

    try:
        async for message in websocket:
            try:
                data = json.loads(message)
            except json.JSONDecodeError:
                print("[Eye Link] Invalid JSON received")
                continue

            action = data.get("action")

            # 1. Client registers with ID and Password
            if action == "register":
                cid = str(data.get("id", "")).strip()
                pwd = str(data.get("password", "")).strip()

                if not cid or not pwd:
                    await safe_send(websocket, {"action": "error", "msg": "Invalid ID or Password"})
                    continue

                registered_client_id = cid
                clients[cid] = {
                    "ws": websocket,
                    "password": pwd,
                    "admin_ws": None,
                }
                print(f"[Eye Link] Client REGISTERED -> ID: {cid}")

            # 2. Admin requests connection to a Client
            elif action == "connect_request":
                target_id = str(data.get("target_id", "")).strip()
                pwd = str(data.get("password", "")).strip()
                print(f"[Eye Link] Connect request from Admin for ID: {target_id}")

                if target_id not in clients:
                    print(f"[Eye Link] Target ID not found: {target_id}")
                    await safe_send(websocket, {
                        "action": "error",
                        "msg": f"ID {target_id} online නැහැ හෝ වැරදියි."
                    })
                    continue

                client_entry = clients[target_id]
                if client_entry["password"] != pwd:
                    print(f"[Eye Link] Wrong password for ID: {target_id}")
                    await safe_send(websocket, {
                        "action": "error",
                        "msg": "Password වැරදියි!"
                    })
                    continue

                client_entry["admin_ws"] = websocket
                sent = await safe_send(client_entry["ws"], {"action": "ask_permission"})
                if sent:
                    print(f"[Eye Link] Permission prompt sent to Client {target_id}")
                else:
                    client_entry["admin_ws"] = None
                    await safe_send(websocket, {
                        "action": "error",
                        "msg": "Client සමඟ සම්බන්ධ වීමට නොහැක."
                    })

            # 3. Client accepts permission
            elif action == "permission_granted":
                if registered_client_id and registered_client_id in clients:
                    admin_ws = clients[registered_client_id].get("admin_ws")
                    print(f"[Eye Link] Permission GRANTED by Client {registered_client_id}")
                    await safe_send(admin_ws, {"action": "connected"})

            # 4. Client denies permission
            elif action == "permission_denied":
                if registered_client_id and registered_client_id in clients:
                    admin_ws = clients[registered_client_id].get("admin_ws")
                    clients[registered_client_id]["admin_ws"] = None
                    print(f"[Eye Link] Permission DENIED by Client {registered_client_id}")
                    await safe_send(admin_ws, {
                        "action": "error",
                        "msg": "Client ඉල්ලීම ප්‍රතික්ෂේප කළා."
                    })

            # 4b. Client stops active screen sharing
            elif action == "stop_sharing":
                if registered_client_id and registered_client_id in clients:
                    admin_ws = clients[registered_client_id].get("admin_ws")
                    clients[registered_client_id]["admin_ws"] = None
                    print(f"[Eye Link] Screen sharing STOPPED by Client {registered_client_id}")
                    await safe_send(admin_ws, {
                        "action": "session_ended",
                        "msg": "Client screen sharing නතර කළා."
                    })

            # 5. Client streams screen frames to Admin
            elif action == "screen_data":
                if registered_client_id and registered_client_id in clients:
                    admin_ws = clients[registered_client_id].get("admin_ws")
                    if admin_ws is not None:
                        try:
                            await admin_ws.send(message)
                        except Exception:
                            clients[registered_client_id]["admin_ws"] = None

            # 6. Admin sends mouse/keyboard control events to Client
            elif action == "control":
                target_id = str(data.get("target_id", "")).strip()
                if target_id in clients:
                    client_ws = clients[target_id].get("ws")
                    if client_ws is not None:
                        try:
                            await client_ws.send(message)
                        except Exception:
                            pass

    except websockets.exceptions.ConnectionClosed:
        print(f"[Eye Link] Socket closed: {remote_addr} (Client: {registered_client_id})")
    except Exception as e:
        print(f"[Eye Link] Handler error: {e}")
    finally:
        if registered_client_id and registered_client_id in clients:
            admin_ws = clients[registered_client_id].get("admin_ws")
            if admin_ws is not None:
                await safe_send(admin_ws, {
                    "action": "error",
                    "msg": "Client disconnect වුණා."
                })
            del clients[registered_client_id]
            print(f"[Eye Link] Removed Client {registered_client_id} from active list")

        for cid, info in list(clients.items()):
            if info.get("admin_ws") == websocket:
                info["admin_ws"] = None
                print(f"[Eye Link] Admin detached from Client {cid}")


async def main():
    port = int(os.environ.get("PORT", 8765))
    async with websockets.serve(handler, "0.0.0.0", port, max_size=None, ping_interval=20, ping_timeout=20):
        print(f"[Eye Link] Relay Server started on 0.0.0.0:{port}")
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
