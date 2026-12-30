from typing import Optional, Dict, Any, List
import httpx


async def fetch_nms_devices(nms_url: str) -> Dict[str, Any]:
    if not nms_url:
        return {"ok": False, "devices": [], "error": "NMS URL belum diatur"}
    url = f"{nms_url.rstrip('/')}/devices"
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            res = await client.get(url)
            if res.status_code == 200:
                data = res.json()
                devices = data.get("devices", []) if isinstance(data, dict) else data
                return {"ok": True, "devices": devices}
            return {"ok": False, "devices": [], "error": f"HTTP {res.status_code}"}
    except Exception as exc:
        return {"ok": False, "devices": [], "error": str(exc)}


async def fetch_nms_topology(nms_url: str) -> Dict[str, Any]:
    if not nms_url:
        return {"ok": False, "nodes": [], "edges": []}
    url = f"{nms_url.rstrip('/')}/topology"
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            res = await client.get(url)
            if res.status_code == 200:
                data = res.json()
                return {
                    "ok": True,
                    "nodes": data.get("nodes", []),
                    "edges": data.get("edges", []),
                }
            return {"ok": False, "nodes": [], "edges": [], "error": f"HTTP {res.status_code}"}
    except Exception as exc:
        return {"ok": False, "nodes": [], "edges": [], "error": str(exc)}


async def trigger_nms_device_test(nms_url: str, device_id: int) -> Dict[str, Any]:
    if not nms_url:
        return {"ok": False, "error": "NMS URL belum diatur"}
    url = f"{nms_url.rstrip('/')}/devices/{device_id}/test"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.post(url)
            if res.status_code == 200:
                return {"ok": True, "data": res.json()}
            return {"ok": False, "error": f"HTTP {res.status_code}: {res.text[:200]}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


async def check_dashboard_health(dashboard_url: str, token: str = "") -> Dict[str, Any]:
    if not dashboard_url:
        return {"ok": False, "error": "Dashboard URL belum diatur"}
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    base = dashboard_url.rstrip("/")
    for path in ("/health", "/routers", "/olt/list"):
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                res = await client.get(f"{base}{path}", headers=headers)
                if res.status_code in (200, 401):
                    return {"ok": True, "status_code": res.status_code, "endpoint": path}
        except Exception:
            continue
    return {"ok": False, "error": "Tidak dapat menjangkau mikrotik-dashboard API"}


async def query_dashboard_pppoe(dashboard_url: str, token: str, query: str) -> Dict[str, Any]:
    if not dashboard_url:
        return {"ok": False, "error": "Dashboard URL belum diatur"}
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    base = dashboard_url.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            res = await client.get(f"{base}/pppoe/active", headers=headers)
            if res.status_code == 200:
                data = res.json()
                items = data if isinstance(data, list) else data.get("items", data.get("active", []))
                q_low = query.lower()
                matched = [
                    x for x in items
                    if q_low in str(x.get("name", "")).lower() or q_low in str(x.get("address", "")).lower()
                ]
                return {"ok": True, "matches": matched[:10], "total_active": len(items)}
            return {"ok": False, "error": f"HTTP {res.status_code}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


async def send_telegram_message(
    bot_token: str,
    chat_id: str,
    text: str,
    approval_id: Optional[str] = None,
) -> Dict[str, Any]:
    if not bot_token or not chat_id:
        return {"ok": False, "error": "Telegram Bot Token atau Chat ID belum diisi"}

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload: Dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
    }
    if approval_id:
        payload["reply_markup"] = {
            "inline_keyboard": [
                [
                    {"text": "✅ Approve", "callback_data": f"approve:{approval_id}"},
                    {"text": "❌ Tolak", "callback_data": f"reject:{approval_id}"},
                ]
            ]
        }

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            res = await client.post(url, json=payload)
            data = res.json()
            if res.status_code == 200 and data.get("ok"):
                return {"ok": True, "message_id": data["result"]["message_id"]}
            return {"ok": False, "error": data.get("description", f"HTTP {res.status_code}")}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

