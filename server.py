import asyncio
import json
import os
import websockets

clients = {}

async def handler(websocket):
    client_id = None
    try:
        async for message in websocket:
            data = json.loads(message)
            action = data.get("action")

            if action == "register":
                client_id = data["id"]
                clients[client_id] = {
                    "ws": websocket,
                    "password": data["password"],
                    "admin": None
                }
                print(f"[Eye Link] Client registered: {client_id}")

            elif action == "connect_request":
                target_id = data["target_id"]
                password = data["password"]
                if target_id in clients and clients[target_id]["password"] == password:
                    clients[target_id]["admin"] = websocket
                    await clients[target_id]["ws"].send(json.dumps({"action": "ask_permission"}))
                else:
                    await websocket.send(json.dumps({"action": "error", "msg": "ID හෝ Password වැරදියි!"}))

            elif action == "permission_granted":
                if client_id in clients and clients[client_id]["admin"]:
                    await clients[client_id]["admin"].send(json.dumps({"action": "connected"}))

            elif action == "permission_denied":
                if client_id in clients and clients[client_id]["admin"]:
                    await clients[client_id]["admin"].send(json.dumps({"action": "error", "msg": "Client ඉල්ලීම ප්‍රතික්ෂේප කළා."}))

            elif action == "screen_data":
                if client_id in clients and clients[client_id]["admin"]:
                    try:
                        await clients[client_id]["admin"].send(message)
                    except Exception:
                        pass

            elif action == "control":
                target_id = data["target_id"]
                if target_id in clients:
                    try:
                        await clients[target_id]["ws"].send(message)
                    except Exception:
                        pass

    except Exception as e:
        print("[Eye Link] Disconnected:", e)
    finally:
        if client_id and client_id in clients:
            del clients[client_id]

async def main():
    port = int(os.environ.get("PORT", 8765))
    async with websockets.serve(handler, "0.0.0.0", port, max_size=None):
        print(f"[Eye Link] Server running on port {port}...")
        await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())
