import asyncio
import difflib
import hashlib
import uuid
from datetime import datetime, timedelta
from typing import Dict, Any

from . import database as db
from . import connectors as conn
from . import mikrotik_client as mk
from . import olt_client as olt_cli
from . import ai_agent

poller_state: Dict[str, Any] = {
    "last_run_at": None,
    "last_status": "idle",
    "last_error": None,
    "total_polls": 0,
    "telegram_offset": 0,
}


def _in_cooldown(last_triggered: str | None, cooldown_min: int) -> bool:
    if not last_triggered:
        return False
    try:
        dt = datetime.strptime(last_triggered, "%Y-%m-%d %H:%M:%S")
        return datetime.now() - dt < timedelta(minutes=cooldown_min)
    except Exception:
        return False


def _probe_and_update_single_device(dev: dict, workspace_id: int) -> dict:
    probe = mk.probe_router(dev["host"], dev["api_port"], dev["ssh_port"], dev["winbox_port"])
    new_status = "online" if probe["online"] else "offline"
    updates: Dict[str, Any] = {"status": new_status}

    if probe["api_port"]:
        res, _ = mk.fetch_mikrotik_resource_detailed(
            dev["host"],
            port=dev["api_port"],
            username=dev["username"],
            password=dev["password"],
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

    updated = db.update_device(dev["id"], updates, workspace_id)
    return updated or dev


def _probe_and_scan_single_olt(olt: dict, workspace_id: int) -> dict:
    probe = olt_cli.test_olt_connection(
        host=olt["host"],
        snmp_port=olt["snmp_port"],
        snmp_community=olt["snmp_community"],
    )
    if not probe.get("reachable"):
        return db.update_olt(olt["id"], {"status": "offline"}, workspace_id) or olt

    onus = olt_cli.scan_olt_onus({
        "host": olt["host"],
        "snmp_port": olt["snmp_port"],
        "snmp_community": olt["snmp_community"],
        "brand": olt["vendor"],
        "name": olt["name"],
    })
    db.replace_olt_onus(olt["id"], onus)
    online_cnt = sum(1 for o in onus if (o.get("status") or "").lower() in ("online", "normal", "warning", "critical"))
    offline_cnt = len(onus) - online_cnt
    low_rx_cnt = sum(1 for o in onus if o.get("rx_power") is not None and -35.0 < float(o["rx_power"]) < -27.0)

    return db.update_olt(olt["id"], {
        "status": "online",
        "sys_descr": probe.get("sys_descr", ""),
        "total_onus": len(onus),
        "online_onus": online_cnt,
        "offline_onus": offline_cnt,
        "low_rx_onus": low_rx_cnt,
    }, workspace_id) or olt


def _probe_and_update_single_monitor(mon: dict, workspace_id: int) -> dict:
    res = mk.probe_universal_target(mon["host"], mon.get("port", 0))
    new_status = "online" if res["online"] else "offline"
    db.add_monitor_sample(mon["id"], res["latency_ms"], res["packet_loss"], res["online"])
    # Background MTR sample so clicking any host shows instant accumulated hops
    mtr_res = mk.run_mtr_probe(mon["host"], count=1)
    if mtr_res.get("ok") and mtr_res.get("hops"):
        db.upsert_monitor_mtr_hops(mon["id"], mtr_res["hops"])
    return db.update_monitor(mon["id"], new_status, res["latency_ms"], res["packet_loss"], workspace_id) or mon


async def run_poll_cycle(workspace_id: int = 1) -> Dict[str, Any]:
    settings = db.get_settings(workspace_id)
    poller_state["last_run_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    poller_state["total_polls"] += 1

    raw_devices = db.list_devices(workspace_id)
    raw_olts = db.list_olts(workspace_id)
    raw_monitors = db.list_monitors(workspace_id)

    # Probe all MikroTik routers, OLTs, & Universal Monitors concurrently
    devices = await asyncio.gather(
        *[asyncio.to_thread(_probe_and_update_single_device, d, workspace_id) for d in raw_devices]
    ) if raw_devices else []

    olts = await asyncio.gather(
        *[asyncio.to_thread(_probe_and_scan_single_olt, o, workspace_id) for o in raw_olts]
    ) if raw_olts else []

    monitors = await asyncio.gather(
        *[asyncio.to_thread(_probe_and_update_single_monitor, m, workspace_id) for m in raw_monitors]
    ) if raw_monitors else []

    rules = [r for r in db.list_rules(workspace_id) if r.get("is_active")]
    open_incidents = db.list_incidents(status="open", limit=50, workspace_id=workspace_id)
    open_device_ids = {i.get("root_device_id") for i in open_incidents}
    open_names = {i.get("device_name") for i in open_incidents}

    incidents_created = 0

    for olt in olts:
        olt_name = olt.get("name", f"OLT-{olt['id']}")
        if (olt.get("status") or "").lower() != "online" and olt_name not in open_names:
            diag = f"🤖 AI NOC: OLT {olt_name} ({olt['host']}) tidak merespons SNMP UDP/{olt['snmp_port']}."
            db.create_incident({
                "device_name": olt_name,
                "severity": "critical",
                "category": "olt_down",
                "summary": f"OLT {olt_name} Offline / Unreachable",
                "ai_diagnosis": diag,
                "affected_count": olt.get("total_onus") or 1,
            }, workspace_id)
            incidents_created += 1
            open_names.add(olt_name)
            if settings.get("telegram_bot_token") and settings.get("telegram_chat_id"):
                await conn.send_telegram_message(
                    settings["telegram_bot_token"],
                    settings["telegram_chat_id"],
                    f"🚨 <b>OLT OFFLINE</b>\n• OLT: <b>{olt_name}</b> ({olt['host']})\n• {diag}",
                )
        elif (olt.get("status") or "").lower() == "online":
            # Check mass LOS on any PON port (>= 4 offline ONUs on same PON)
            pon_rule = next((r for r in rules if r["metric"] == "olt_pon_los"), None)
            if pon_rule:
                onus = db.list_olt_onus(olt["id"])
                pon_off = {}
                for o in onus:
                    if (o.get("status") or "").lower() in ("los", "offline", "down"):
                        p = o.get("pon_port") or "PON"
                        pon_off[p] = pon_off.get(p, 0) + 1
                for pon_port, cnt in pon_off.items():
                    label = f"{olt_name} ({pon_port})"
                    if cnt >= 4 and label not in open_names:
                        diag = f"🤖 AI NOC: Terdeteksi {cnt} ONU offline bersamaan di {olt_name} port {pon_port}. Indikasi kabel feeder/ODP putus."
                        db.create_incident({
                            "device_name": label,
                            "severity": "critical",
                            "category": "fiber_cut",
                            "summary": f"Mass LOS ({cnt} ONU) di {label}",
                            "ai_diagnosis": diag,
                            "affected_count": cnt,
                        }, workspace_id)
                        incidents_created += 1
                        open_names.add(label)
                        if settings.get("telegram_bot_token") and settings.get("telegram_chat_id"):
                            await conn.send_telegram_message(
                                settings["telegram_bot_token"],
                                settings["telegram_chat_id"],
                                f"🔴 <b>INDIKASI FIBER PUTUS (MASS LOS)</b>\n• OLT: <b>{label}</b>\n• Terdampak: <b>{cnt} ONU</b>\n• {diag}",
                            )

    for mon in monitors:
        m_name = mon.get("name", f"Host-{mon['id']}")
        if (mon.get("status") or "").lower() != "online" and m_name not in open_names:
            proto = f"TCP/{mon['port']}" if mon.get("port", 0) > 0 else "ICMP Ping"
            diag = f"🤖 AI NOC: Host {m_name} ({mon['host']}) tidak merespons {proto} (Packet loss {mon.get('packet_loss', 100)}%)."
            db.create_incident({
                "device_name": m_name,
                "severity": "critical",
                "category": "host_down",
                "summary": f"{m_name} ({mon['category'].upper()}) Down / Unreachable",
                "ai_diagnosis": diag,
                "affected_count": 1,
            }, workspace_id)
            incidents_created += 1
            open_names.add(m_name)
            if settings.get("telegram_bot_token") and settings.get("telegram_chat_id"):
                await conn.send_telegram_message(
                    settings["telegram_bot_token"],
                    settings["telegram_chat_id"],
                    f"🚨 <b>HOST DOWN ({mon['category'].upper()})</b>\n• Target: <b>{m_name}</b> ({mon['host']})\n• {diag}",
                )

    for dev in devices:
        dev_id = dev.get("id")
        dev_name = dev.get("name", f"Router-{dev_id}")
        status = (dev.get("status") or "online").lower()
        cpu = int(dev.get("cpu_usage") or dev.get("cpu_load") or 0)

        # Rule 1: Router Offline
        offline_rule = next((r for r in rules if r["metric"] == "router_status"), None)
        if offline_rule and status != "online" and dev_id not in open_device_ids:
            if not _in_cooldown(offline_rule.get("last_triggered_at"), offline_rule.get("cooldown_minutes", 5)):
                diagnosis = (
                    f"🤖 AI NOC: Router {dev_name} ({dev.get('host')}) tidak merespons probe API/SSH/WinBox. "
                    "Disarankan verifikasi ulang koneksi atau cek jalur upstream."
                )
                inc = db.create_incident({
                    "root_device_id": dev_id,
                    "device_name": dev_name,
                    "severity": "critical",
                    "category": "router_down",
                    "summary": f"Router {dev_name} berstatus Offline",
                    "ai_diagnosis": diagnosis,
                    "affected_count": 1,
                }, workspace_id)
                incidents_created += 1
                open_device_ids.add(dev_id)

                apr_id = f"apr-{uuid.uuid4().hex[:8]}"
                db.create_approval(
                    apr_id,
                    inc["id"],
                    "test_device_connection",
                    {"device_id": dev_id, "device_name": dev_name},
                    f"Uji ulang konektivitas & sync resource {dev_name}",
                    workspace_id,
                )

                if settings.get("telegram_bot_token") and settings.get("telegram_chat_id"):
                    tg_text = (
                        f"🚨 <b>NOC ALERT: ROUTER OFFLINE</b>\n"
                        f"• Router: <b>{dev_name}</b> ({dev.get('host')})\n"
                        f"• Diagnosis: {diagnosis}\n\n"
                        f"Klik tombol di bawah untuk test ulang koneksi:"
                    )
                    await conn.send_telegram_message(
                        settings["telegram_bot_token"],
                        settings["telegram_chat_id"],
                        tg_text,
                        approval_id=apr_id,
                    )

                db.log_audit("poller", "rule_triggered", offline_rule["name"], ["probe_router"], f"Incident #{inc['id']} dibuat untuk {dev_name}", workspace_id)

        # Rule 2: High CPU
        cpu_rule = next((r for r in rules if r["metric"] == "cpu_usage"), None)
        if cpu_rule and status == "online" and cpu > 85 and dev_id not in open_device_ids:
            if not _in_cooldown(cpu_rule.get("last_triggered_at"), cpu_rule.get("cooldown_minutes", 15)):
                diagnosis = f"🤖 AI NOC: Beban CPU {dev_name} mencapai {cpu}%. Cek interface traffic / queue / serangan DDoS."
                inc = db.create_incident({
                    "root_device_id": dev_id,
                    "device_name": dev_name,
                    "severity": "warning",
                    "category": "high_cpu",
                    "summary": f"CPU tinggi ({cpu}%) pada {dev_name}",
                    "ai_diagnosis": diagnosis,
                    "affected_count": 1,
                }, workspace_id)
                incidents_created += 1
                if settings.get("telegram_bot_token") and settings.get("telegram_chat_id"):
                    await conn.send_telegram_message(
                        settings["telegram_bot_token"],
                        settings["telegram_chat_id"],
                        f"⚠️ <b>HIGH CPU ({cpu}%)</b>\n• Router: <b>{dev_name}</b>\n• {diagnosis}",
                    )

    poller_state["last_status"] = "ok"
    poller_state["last_error"] = None
    return {"ok": True, "devices_checked": len(devices), "incidents_created": incidents_created}


async def poll_telegram_callbacks(workspace_id: int = 1):
    import httpx
    settings = db.get_settings(workspace_id)
    token = (settings.get("telegram_bot_token") or "").strip()
    if not token:
        return

    url = f"https://api.telegram.org/bot{token}/getUpdates"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            res = await client.get(url, params={"offset": poller_state["telegram_offset"], "timeout": 1})
            if res.status_code != 200:
                return
            updates = res.json().get("result", [])
            for upd in updates:
                poller_state["telegram_offset"] = upd["update_id"] + 1
                if "callback_query" in upd:
                    cb = upd["callback_query"]
                    data = cb.get("data", "")
                    user_handle = cb.get("from", {}).get("username") or "telegram_user"
                    if ":" in data:
                        action, apr_id = data.split(":", 1)
                        if action in ("approve", "reject"):
                            new_status = "approved" if action == "approve" else "rejected"
                            existing = next((a for a in db.list_approvals("pending", 50, workspace_id) if a["id"] == apr_id), None)
                            if existing:
                                exec_res = ""
                                if new_status == "approved":
                                    exec_res = await ai_agent.execute_approved_tool(existing["tool_name"], existing["tool_args"], settings)
                                db.decide_approval(apr_id, new_status, f"@{user_handle}", exec_res, workspace_id)
                                db.log_audit(f"@{user_handle}", "telegram_approval", f"{new_status} {apr_id}", [existing["tool_name"]], exec_res or "Ditolak via Telegram", workspace_id)
                                chat_id = cb.get("message", {}).get("chat", {}).get("id")
                                if chat_id:
                                    msg = f"✅ <b>Approved</b> oleh @{user_handle}\nHasil: {exec_res}" if new_status == "approved" else f"❌ <b>Ditolak</b> oleh @{user_handle}"
                                    await conn.send_telegram_message(token, str(chat_id), msg)
                elif "message" in upd and upd["message"].get("text"):
                    text = upd["message"]["text"]
                    chat_id = str(upd["message"]["chat"]["id"])
                    if not text.startswith("/start"):
                        resp = await ai_agent.chat_with_noc_ai(text, workspace_id)
                        await conn.send_telegram_message(token, chat_id, resp["message"]["content"])
    except Exception:
        pass


def _normalize_export_for_hash(cfg: str) -> str:
    """Strip volatile RouterOS timestamp comments like '# 2026-12-30 02:00:00 by RouterOS ...'."""
    lines = []
    for line in cfg.splitlines():
        if line.startswith("#") and "by RouterOS" in line:
            continue
        lines.append(line)
    return "\n".join(lines).strip()


async def backup_single_device(dev: dict, workspace_id: int = 1) -> Dict[str, Any]:
    cfg, err = await asyncio.to_thread(
        mk.export_router_config, dev["host"], dev["ssh_port"], dev["username"], dev["password"]
    )
    if not cfg:
        return {"device_id": dev["id"], "device_name": dev["name"], "ok": False, "error": err}

    norm_new = _normalize_export_for_hash(cfg)
    new_hash = hashlib.sha256(norm_new.encode("utf-8")).hexdigest()
    prev = db.get_latest_backup_for_device(dev["id"], workspace_id)

    drift = False
    diff_summary = ""
    if prev and prev.get("config_hash") != new_hash:
        drift = True
        norm_old = _normalize_export_for_hash(prev.get("config_text", ""))
        diff_lines = list(
            difflib.unified_diff(
                norm_old.splitlines(),
                norm_new.splitlines(),
                fromfile="previous",
                tofile="current",
                lineterm="",
                n=2,
            )
        )
        diff_summary = "\n".join(diff_lines[:60])

    saved = db.add_backup(dev["id"], dev["name"], cfg, new_hash, drift, diff_summary, workspace_id)
    if drift:
        db.log_audit("backup_worker", "config_drift", f"Perubahan config di {dev['name']}", ["export_router_config"], diff_summary[:250], workspace_id)
        db.create_incident({
            "root_device_id": dev["id"],
            "device_name": dev["name"],
            "severity": "warning",
            "category": "config_drift",
            "summary": f"Perubahan konfigurasi (Config Drift) terdeteksi pada {dev['name']}",
            "ai_diagnosis": "🤖 AI NOC: Hash konfigurasi RouterOS berbeda dari backup sebelumnya. Periksa diff di menu Backup & Drift.",
            "affected_count": 1,
        }, workspace_id)
        settings = db.get_settings(workspace_id)
        if settings.get("telegram_bot_token") and settings.get("telegram_chat_id"):
            await conn.send_telegram_message(
                settings["telegram_bot_token"],
                settings["telegram_chat_id"],
                f"📝 <b>CONFIG DRIFT TERDETEKSI</b>\n• Router: <b>{dev['name']}</b> ({dev['host']})\n• Terdapat perubahan konfigurasi dibanding backup sebelumnya.\n\n<pre>{diff_summary[:600]}</pre>",
            )
    else:
        db.log_audit("backup_worker", "config_backup", f"Backup {dev['name']}", ["export_router_config"], "Config tersimpan (tidak ada perubahan)", workspace_id)

    return {"device_id": dev["id"], "device_name": dev["name"], "ok": True, "backup_id": saved["id"], "drift": drift}


async def run_backup_cycle(workspace_id: int = 1) -> Dict[str, Any]:
    devices = [d for d in db.list_devices(workspace_id) if (d.get("status") or "").lower() == "online"]
    if not devices:
        return {"ok": True, "total": 0, "results": []}
    results = await asyncio.gather(*[backup_single_device(d, workspace_id) for d in devices])
    return {"ok": True, "total": len(results), "results": results}


async def generate_and_send_daily_report(workspace_id: int = 1, send_tg: bool = True) -> Dict[str, Any]:
    """Generate daily NOC shift summary & weak-RX preventive maintenance list."""
    settings = db.get_settings(workspace_id)
    devices = db.list_devices(workspace_id)
    olts = db.list_olts(workspace_id)
    incidents = db.list_incidents("all", 100, workspace_id)
    open_inc = [i for i in incidents if i.get("status") == "open"]

    online_dev = sum(1 for d in devices if (d.get("status") or "").lower() == "online")
    online_olt = sum(1 for o in olts if (o.get("status") or "").lower() == "online")
    total_onu = sum(int(o.get("total_onus") or 0) for o in olts)
    online_onu = sum(int(o.get("online_onus") or 0) for o in olts)

    # Collect weak RX ONUs (-35 < rx < -27) across all OLTs
    weak_onus = []
    for o in olts:
        for onu in db.list_olt_onus(o["id"]):
            rx = onu.get("rx_power")
            if rx is not None and -35.0 < float(rx) < -27.0:
                weak_onus.append({
                    "olt": o["name"],
                    "pon": f"{onu.get('pon_port')}:{onu.get('onu_id')}",
                    "name": onu.get("name") or onu.get("sn") or "ONU",
                    "rx": float(rx),
                })
    weak_onus.sort(key=lambda x: x["rx"])

    lines = [
        f"☀️ <b>LAPORAN SHIFT HARIAN NOC</b> ({datetime.now().strftime('%d-%m-%Y %H:%M')})",
        "",
        f"📡 <b>Router MikroTik:</b> {online_dev}/{len(devices)} Online",
        f"🔌 <b>OLT &amp; ONU:</b> {online_olt}/{len(olts)} OLT Online • {online_onu}/{total_onu} ONU Online",
        f"🚨 <b>Insiden Terbuka:</b> {len(open_inc)} (Total tercatat: {len(incidents)})",
    ]
    if weak_onus:
        lines.append("")
        lines.append("⚠️ <b>Preventive Maintenance (RX &lt; -27 dBm):</b>")
        for w in weak_onus[:10]:
            lines.append(f"• {w['name']} ({w['olt']} {w['pon']}): <b>{w['rx']} dBm</b>")
    else:
        lines.append("")
        lines.append("✅ Tidak ada ONU dengan redaman kritis (&lt; -27 dBm).")

    report_html = "\n".join(lines)
    tg_res = {"ok": False, "skipped": True}
    if send_tg and settings.get("telegram_bot_token") and settings.get("telegram_chat_id"):
        tg_res = await conn.send_telegram_message(settings["telegram_bot_token"], settings["telegram_chat_id"], report_html)

    db.log_audit("report_worker", "daily_shift_report", "Laporan Shift Harian NOC", ["list_devices", "list_olts"], f"Router {online_dev}/{len(devices)}, ONU {online_onu}/{total_onu}, Weak RX: {len(weak_onus)}", workspace_id)
    return {
        "ok": True,
        "report": report_html,
        "telegram": tg_res,
        "weak_onus_count": len(weak_onus),
    }
