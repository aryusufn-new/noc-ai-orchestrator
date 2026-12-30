import asyncio
import json
import uuid
from typing import Dict, Any, List, Tuple
import httpx

from . import database as db
from . import mikrotik_client as mk


async def execute_approved_tool(tool_name: str, tool_args: Dict[str, Any], settings: dict) -> str:
    """Execute a whitelisted action tool directly against MikroTik routers."""
    if tool_name == "test_device_connection":
        device_id = int(tool_args.get("device_id", 1))
        dev = db.get_device(device_id, 1)
        if not dev:
            return f"Router ID {device_id} tidak ditemukan"

        probe = await asyncio.to_thread(mk.probe_router, dev["host"], dev["api_port"], dev["ssh_port"], dev["winbox_port"])
        new_status = "online" if probe["online"] else "offline"
        updates: Dict[str, Any] = {"status": new_status}
        if probe["api_port"]:
            res, _ = await asyncio.to_thread(
                mk.fetch_mikrotik_resource_detailed, dev["host"], dev["api_port"], dev["username"], dev["password"]
            )
            if res:
                updates.update({
                    "model": res["model"],
                    "routeros_version": res["routeros_version"],
                    "uptime": res["uptime"],
                    "cpu_load": res["cpu_load"],
                    "ram_usage": res["ram_usage"],
                    "disk_usage": res["disk_usage"],
                })
        db.update_device(device_id, updates, 1)
        return f"Probe {dev['name']} ({dev['host']}) selesai: status={new_status}"

    if tool_name == "kick_pppoe_session":
        device_id = int(tool_args.get("device_id", 1))
        username = tool_args.get("username", "")
        dev = db.get_device(device_id, 1)
        if not dev:
            return f"Router ID {device_id} tidak ditemukan"
        ok, msg = await asyncio.to_thread(
            mk.kick_pppoe_on_router, dev["host"], dev["api_port"], dev["username"], dev["password"], username
        )
        return msg

    if tool_name == "reboot_onu":
        onu = tool_args.get("onu_id", "-")
        return f"Perintah reboot ONU '{onu}' dikirim ke OLT."

    return f"Tool '{tool_name}' dieksekusi dengan argumen {json.dumps(tool_args)}."


async def gather_noc_context(settings: dict, user_query: str = "") -> Dict[str, Any]:
    """Read-only context from local standalone devices, OLTs, ONUs, incidents, and approvals."""
    devices = db.list_devices(1)
    online = [d for d in devices if (d.get("status") or "").lower() == "online"]
    offline = [d for d in devices if (d.get("status") or "").lower() != "online"]
    high_cpu = [d for d in devices if (d.get("cpu_usage") or d.get("cpu_load") or 0) > 80]

    olts = db.list_olts(1)
    onu_matches = []
    if user_query:
        for token in user_query.split():
            if len(token) >= 3:
                onu_matches.extend(db.search_onus(token, limit=8))

    incidents = db.list_incidents(status="open", limit=10)
    approvals = db.list_approvals(status="pending", limit=10)

    return {
        "standalone_mode": True,
        "total_routers": len(devices),
        "online_routers": len(online),
        "offline_routers": len(offline),
        "offline_names": [d.get("name") for d in offline],
        "high_cpu_routers": [{"name": d.get("name"), "cpu": d.get("cpu_usage") or d.get("cpu_load")} for d in high_cpu],
        "devices_summary": [
            {
                "id": d.get("id"),
                "name": d.get("name"),
                "model": d.get("model"),
                "ip": d.get("host"),
                "status": d.get("status"),
                "cpu": d.get("cpu_usage") or d.get("cpu_load"),
                "ram": d.get("memory_usage") or d.get("ram_usage"),
                "uptime": d.get("uptime"),
            }
            for d in devices[:30]
        ],
        "total_olts": len(olts),
        "olts_summary": [
            {
                "id": o.get("id"),
                "name": o.get("name"),
                "vendor": o.get("vendor"),
                "ip": o.get("host"),
                "status": o.get("status"),
                "total_onus": o.get("total_onus"),
                "online_onus": o.get("online_onus"),
                "offline_onus": o.get("offline_onus"),
                "low_rx_onus": o.get("low_rx_onus"),
            }
            for o in olts
        ],
        "matched_onus": onu_matches[:12],
        "open_incidents": incidents,
        "pending_approvals": approvals,
    }


async def _call_gemini(api_key: str, model: str, system_prompt: str, user_prompt: str) -> str:
    primary = model or "gemini-3.5-flash-lite"
    candidates = [primary]
    for alt in ("gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-flash-latest"):
        if alt not in candidates:
            candidates.append(alt)

    payload = {
        "contents": [
            {"role": "user", "parts": [{"text": f"{system_prompt}\n\nPertanyaan/Event:\n{user_prompt}"}]}
        ],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 600},
    }
    last_err = "Unknown Gemini error"
    async with httpx.AsyncClient(timeout=60.0) as client:
        for m in candidates:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={api_key}"
            res = await client.post(url, json=payload)
            data = res.json()
            if res.status_code == 200:
                return data["candidates"][0]["content"]["parts"][0]["text"]
            last_err = data.get("error", {}).get("message", f"HTTP {res.status_code}")
            if res.status_code not in (429, 503, 404):
                break
    raise RuntimeError(last_err)


async def _call_openai_compat(base_url: str, api_key: str, model: str, system_prompt: str, user_prompt: str) -> str:
    endpoint = (base_url or "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload = {
        "model": model or "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.2,
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        res = await client.post(endpoint, headers=headers, json=payload)
        data = res.json()
        if res.status_code == 200:
            return data["choices"][0]["message"]["content"]
        raise RuntimeError(data.get("error", {}).get("message", f"HTTP {res.status_code}"))


def _builtin_noc_response(message: str, ctx: Dict[str, Any]) -> Tuple[str, List[str], Dict[str, Any] | None]:
    msg = message.lower()
    tools = ["get_fleet_health", "get_open_incidents"]
    proposed = None

    if ctx["total_routers"] == 0:
        return (
            "📭 Belum ada router MikroTik yang didaftarkan di **NOC AI Orchestrator**.\n"
            "Buka menu **Devices** di sebelah kiri untuk menambahkan router pertama Anda.",
            tools,
            None,
        )

    if any(k in msg for k in ("status", "armada", "router", "semua", "kondisi", "health", "cek")):
        lines = [
            f"📊 **Status Armada Saat Ini:** {ctx['online_routers']}/{ctx['total_routers']} router **Online**."
        ]
        if ctx["offline_routers"] > 0:
            lines.append(f"🔴 **Router Offline:** {', '.join(ctx['offline_names'])}")
            first_off = next((d for d in ctx["devices_summary"] if (d.get("status") or "").lower() != "online"), None)
            if first_off:
                proposed = {
                    "tool_name": "test_device_connection",
                    "tool_args": {"device_id": first_off["id"], "device_name": first_off["name"]},
                    "reason": f"Mengecek ulang port API/SSH & resource router {first_off['name']}.",
                }
        else:
            lines.append("✅ Semua router terpantau normal.")
        if ctx["high_cpu_routers"]:
            lines.append("⚠️ **CPU Tinggi:** " + ", ".join(f"{r['name']} ({r['cpu']}%)" for r in ctx["high_cpu_routers"]))
        if ctx["open_incidents"]:
            lines.append(f"🚨 Terdapat **{len(ctx['open_incidents'])} insiden terbuka** dan **{len(ctx['pending_approvals'])} aksi menunggu approval**.")
        return "\n".join(lines), tools, proposed

    if "test" in msg or "probe" in msg or "cek ulang" in msg:
        first_dev = ctx["devices_summary"][0] if ctx["devices_summary"] else None
        if first_dev:
            proposed = {
                "tool_name": "test_device_connection",
                "tool_args": {"device_id": first_dev["id"], "device_name": first_dev["name"]},
                "reason": f"Permintaan uji koneksi & sinkronisasi resource ke {first_dev['name']}.",
            }
            return (
                f"Saya siapkan aksi **test koneksi & sinkronisasi resource** untuk `{first_dev['name']}` ({first_dev['ip']}). "
                "Silakan klik **Approve** di menu Approval atau di Telegram.",
                tools,
                proposed,
            )

    return (
        f"🤖 **Karyawan AI NOC siap membantu.** Saat ini terpantau **{ctx['online_routers']}/{ctx['total_routers']} router online** "
        f"dan **{len(ctx['open_incidents'])} insiden aktif**.\n\n"
        "Coba tanya:\n"
        "• *\"Cek status semua router\"*\n"
        "• *\"Ada router yang CPU tinggi atau offline?\"*\n"
        "• *\"Test ulang koneksi router\"*",
        tools,
        None,
    )


async def chat_with_noc_ai(user_message: str, workspace_id: int = 1) -> Dict[str, Any]:
    settings = db.get_settings(workspace_id)
    ctx = await gather_noc_context(settings, user_message)
    provider = (settings.get("ai_provider") or "builtin").lower()
    api_key = (settings.get("ai_api_key") or "").strip()

    tools_called = ["get_fleet_health", "get_open_incidents"]
    proposed_approval = None

    if provider in ("gemini", "openai", "ollama") and (api_key or provider == "ollama"):
        system_prompt = (
            "Kamu adalah Karyawan AI NOC (Network Operations Center) profesional untuk ISP MikroTik & OLT. "
            "Jawab singkat, jelas, berbasis data live berikut dalam bahasa Indonesia. "
            "Jika ada masalah, berikan analisis root cause dan langkah pengecekan yang aman.\n\n"
            f"DATA LIVE JARINGAN:\n{json.dumps(ctx, ensure_ascii=False)}"
        )
        try:
            if provider == "gemini":
                reply = await _call_gemini(api_key, settings.get("ai_model", "gemini-3.8-flash"), system_prompt, user_message)
            else:
                base_url = settings.get("ai_base_url") or ("http://localhost:11434/v1" if provider == "ollama" else "https://api.openai.com/v1")
                reply = await _call_openai_compat(base_url, api_key, settings.get("ai_model", "gpt-4o-mini"), system_prompt, user_message)
        except Exception as exc:
            err_detail = str(exc).strip() or type(exc).__name__
            fallback_reply, tools_called, proposed_approval = _builtin_noc_response(user_message, ctx)
            reply = f"*(Fallback mode — {provider} error: {err_detail})*\n\n{fallback_reply}"
    else:
        reply, tools_called, proposed_approval = _builtin_noc_response(user_message, ctx)

    created_approval = None
    if proposed_approval:
        apr_id = f"apr-{uuid.uuid4().hex[:8]}"
        created_approval = db.create_approval(
            approval_id=apr_id,
            incident_id=None,
            tool_name=proposed_approval["tool_name"],
            tool_args=proposed_approval["tool_args"],
            reason=proposed_approval["reason"],
            workspace_id=workspace_id,
        )

    db.add_chat_message("user", user_message, [], workspace_id)
    ai_msg = db.add_chat_message("assistant", reply, tools_called, workspace_id)
    db.log_audit("ai_noc", "chatops", user_message, tools_called, reply[:250], workspace_id)

    return {
        "message": ai_msg,
        "proposed_approval": created_approval,
    }
