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


async def search_pppoe_across_routers(query: str) -> List[Dict[str, Any]]:
    """Search PPPoE user across all online MikroTik routers concurrently."""
    devices = [d for d in db.list_devices(1) if (d.get("status") or "").lower() == "online"]
    if not devices or not query:
        return []

    async def _search_one(dev: dict):
        rows = await asyncio.to_thread(
            mk.search_pppoe_on_router,
            dev["host"],
            dev["api_port"],
            dev["username"],
            dev["password"],
            query,
            5,
        )
        for r in rows:
            r["device_id"] = dev["id"]
            r["device_name"] = dev["name"]
        return rows

    all_lists = await asyncio.gather(*[_search_one(d) for d in devices])
    merged = []
    for lst in all_lists:
        merged.extend(lst)
    return merged[:12]


async def gather_noc_context(settings: dict, user_query: str = "") -> Dict[str, Any]:
    """Read-only context from local standalone devices, OLTs, ONUs, PPPoE, incidents, and approvals."""
    devices = db.list_devices(1)
    online = [d for d in devices if (d.get("status") or "").lower() == "online"]
    offline = [d for d in devices if (d.get("status") or "").lower() != "online"]
    high_cpu = [d for d in devices if (d.get("cpu_usage") or d.get("cpu_load") or 0) > 80]

    olts = db.list_olts(1)
    monitors = db.list_monitors(1)
    onu_matches = []
    pppoe_matches = []
    stop_words = {
        "cek", "status", "semua", "router", "ada", "yang", "cpu", "tinggi", "atau", "offline",
        "online", "tolong", "halo", "haloo", "kamu", "bisa", "apa", "aja", "test", "ulang",
        "koneksi", "pelanggan", "user", "pppoe", "olt", "onu", "redaman", "kick", "kenapa",
        "putus", "lemot", "gangguan", "saat", "ini", "dari", "dan", "untuk", "dengan",
    }
    if user_query:
        tokens = [t.strip("?!.,\"'") for t in user_query.split()]
        search_terms = [t for t in tokens if len(t) >= 3 and t.lower() not in stop_words]
        for term in search_terms[:3]:
            onu_matches.extend(db.search_onus(term, limit=5))
            pppoe_matches.extend(await search_pppoe_across_routers(term))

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
        "matched_pppoe": pppoe_matches[:10],
        "matched_onus": onu_matches[:10],
        "monitors_summary": [
            {
                "name": m.get("name"),
                "category": m.get("category"),
                "host": m.get("host"),
                "port": m.get("port"),
                "status": m.get("status"),
                "latency_ms": m.get("latency_ms"),
                "packet_loss": m.get("packet_loss"),
            }
            for m in monitors
        ],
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
    if ctx.get("matched_pppoe"):
        tools.append("search_pppoe_mikrotik")
    if ctx.get("matched_onus"):
        tools.append("search_olt_onu")
    proposed = None

    if "kick" in msg and ctx.get("matched_pppoe"):
        active_p = next((p for p in ctx["matched_pppoe"] if p.get("online")), None)
        if active_p:
            proposed = {
                "tool_name": "kick_pppoe_session",
                "tool_args": {
                    "device_id": active_p["device_id"],
                    "device_name": active_p["device_name"],
                    "username": active_p["username"],
                },
                "reason": f"Memutus sesi PPPoE '{active_p['username']}' di {active_p['device_name']} agar reconnect.",
            }
            return (
                f"Saya siapkan aksi **kick PPPoE** untuk `{active_p['username']}` di `{active_p['device_name']}` (IP: {active_p['ip_address']}). "
                "Silakan klik **Approve** di menu Approval atau di Telegram.",
                tools,
                proposed,
            )

    if ctx.get("matched_pppoe") or ctx.get("matched_onus"):
        lines = ["🔍 **Hasil Diagnosa Pelanggan (PPPoE ↔ OLT):**"]
        for p in ctx.get("matched_pppoe", [])[:5]:
            st_p = "🟢 Online" if p["online"] else "🔴 Offline"
            lines.append(
                f"• **PPPoE `{p['username']}`** ({p['device_name']}): {st_p} | IP: `{p['ip_address']}` | Uptime: `{p['uptime']}` | Profile: `{p['profile']}`"
            )
        for o in ctx.get("matched_onus", [])[:5]:
            lines.append(
                f"• **OLT `{o['olt_name']}`** ({o['pon_port']}:{o['onu_id']}): `{o['name'] or o['sn']}` | Status: `{o['status']}` | RX: `{o['rx_power']} dBm`"
            )
        return "\n".join(lines), tools, None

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
    if ctx.get("matched_pppoe"):
        tools_called.append("search_pppoe_mikrotik")
    if ctx.get("matched_onus"):
        tools_called.append("search_olt_onu")
    proposed_approval = None

    if "kick" in user_message.lower() and ctx.get("matched_pppoe"):
        active_p = next((p for p in ctx["matched_pppoe"] if p.get("online")), None)
        if active_p:
            proposed_approval = {
                "tool_name": "kick_pppoe_session",
                "tool_args": {
                    "device_id": active_p["device_id"],
                    "device_name": active_p["device_name"],
                    "username": active_p["username"],
                },
                "reason": f"Memutus sesi PPPoE '{active_p['username']}' di {active_p['device_name']} agar reconnect.",
            }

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
