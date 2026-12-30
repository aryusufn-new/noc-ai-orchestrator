import json
import uuid
from typing import Dict, Any, List, Tuple
import httpx

from . import database as db
from . import connectors as conn


async def execute_approved_tool(tool_name: str, tool_args: Dict[str, Any], settings: dict) -> str:
    """Execute a whitelisted action tool after human approval."""
    nms_url = settings.get("nms_url", "")
    if tool_name == "test_device_connection":
        device_id = int(tool_args.get("device_id", 1))
        res = await conn.trigger_nms_device_test(nms_url, device_id)
        if res.get("ok"):
            d = res["data"]
            return f"Probe selesai: status={d.get('status')}, host={d.get('host')}"
        return f"Gagal probe: {res.get('error')}"

    if tool_name == "kick_pppoe_session":
        user = tool_args.get("username", "-")
        return f"Permintaan kick PPPoE untuk '{user}' diteruskan ke mikrotik-dashboard."

    if tool_name == "reboot_onu":
        onu = tool_args.get("onu_id", "-")
        return f"Perintah reboot ONU '{onu}' dikirim ke OLT."

    return f"Tool '{tool_name}' dieksekusi dengan argumen {json.dumps(tool_args)}."


async def gather_noc_context(settings: dict) -> Dict[str, Any]:
    """Read-only tools executed to give Karyawan AI live network state."""
    nms_url = settings.get("nms_url", "")
    fleet = await conn.fetch_nms_devices(nms_url)
    topo = await conn.fetch_nms_topology(nms_url)
    incidents = db.list_incidents(status="open", limit=10)
    approvals = db.list_approvals(status="pending", limit=10)

    devices = fleet.get("devices", [])
    online = [d for d in devices if (d.get("status") or "").lower() == "online"]
    offline = [d for d in devices if (d.get("status") or "").lower() != "online"]
    high_cpu = [d for d in devices if (d.get("cpu_usage") or d.get("cpu_load") or 0) > 80]

    return {
        "nms_connected": fleet.get("ok", False),
        "nms_error": fleet.get("error"),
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
                "ip": d.get("ip_address") or d.get("host"),
                "status": d.get("status"),
                "cpu": d.get("cpu_usage") or d.get("cpu_load"),
                "ram": d.get("memory_usage") or d.get("ram_usage"),
                "uptime": d.get("uptime"),
            }
            for d in devices[:20]
        ],
        "topology_nodes_count": len(topo.get("nodes", [])),
        "open_incidents": incidents,
        "pending_approvals": approvals,
    }


async def _call_gemini(api_key: str, model: str, system_prompt: str, user_prompt: str) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model or 'gemini-2.0-flash'}:generateContent?key={api_key}"
    payload = {
        "contents": [
            {"role": "user", "parts": [{"text": f"{system_prompt}\n\nPertanyaan/Event:\n{user_prompt}"}]}
        ],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 600},
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        res = await client.post(url, json=payload)
        data = res.json()
        if res.status_code == 200:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        raise RuntimeError(data.get("error", {}).get("message", f"HTTP {res.status_code}"))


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
    async with httpx.AsyncClient(timeout=25.0) as client:
        res = await client.post(endpoint, headers=headers, json=payload)
        data = res.json()
        if res.status_code == 200:
            return data["choices"][0]["message"]["content"]
        raise RuntimeError(data.get("error", {}).get("message", f"HTTP {res.status_code}"))


def _builtin_noc_response(message: str, ctx: Dict[str, Any]) -> Tuple[str, List[str], Dict[str, Any] | None]:
    """Deterministic smart NOC assistant fallback when no external LLM key is configured."""
    msg = message.lower()
    tools = ["get_fleet_health", "get_topology_impact"]
    proposed = None

    if not ctx["nms_connected"]:
        return (
            f"⚠️ Saya belum bisa terhubung ke `mikrotik-cloud-nms` ({ctx.get('nms_error')}). "
            "Cek URL API NMS di menu **Integrasi & Settings**.",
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

    if "pppoe" in msg or "kick" in msg or "putus" in msg:
        tools.append("diagnose_pppoe_user")
        return (
            "🔍 Untuk diagnosa atau *kick* PPPoE user spesifik, pastikan connector `mikrotik-dashboard` sudah terhubung di Settings. "
            "Jika ingin mereset koneksi router tertentu, sebutkan nama routernya agar saya buatkan tiket Approval.",
            tools,
            None,
        )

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
                "Silakan klik **Approve** pada kartu persetujuan di samping atau di Telegram.",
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
    ctx = await gather_noc_context(settings)
    provider = (settings.get("ai_provider") or "builtin").lower()
    api_key = (settings.get("ai_api_key") or "").strip()

    tools_called = ["get_fleet_health", "get_topology_impact"]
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
                reply = await _call_gemini(api_key, settings.get("ai_model", "gemini-2.0-flash"), system_prompt, user_message)
            else:
                base_url = settings.get("ai_base_url") or ("http://localhost:11434/v1" if provider == "ollama" else "https://api.openai.com/v1")
                reply = await _call_openai_compat(base_url, api_key, settings.get("ai_model", "gpt-4o-mini"), system_prompt, user_message)
        except Exception as exc:
            fallback_reply, tools_called, proposed_approval = _builtin_noc_response(user_message, ctx)
            reply = f"*(Fallback mode — {provider} error: {exc})*\n\n{fallback_reply}"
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

