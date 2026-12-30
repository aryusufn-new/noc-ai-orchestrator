import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, APIRouter, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from . import database as db
from . import auth
from . import connectors as conn
from . import mikrotik_client as mk
from . import olt_client as olt_cli
from . import ai_agent
from . import poller

scheduler = AsyncIOScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    settings = db.get_settings(1)
    interval = max(10, int(settings.get("poll_interval_sec") or 30))
    scheduler.add_job(poller.run_poll_cycle, "interval", seconds=interval, id="noc_poller", replace_existing=True)
    scheduler.add_job(poller.poll_telegram_callbacks, "interval", seconds=5, id="tg_poller", replace_existing=True)
    scheduler.add_job(poller.run_backup_cycle, "cron", hour=2, minute=0, id="nightly_backup", replace_existing=True)
    scheduler.add_job(poller.generate_and_send_daily_report, "cron", hour=8, minute=0, id="daily_shift_report", replace_existing=True)
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(
    title="NOC AI Orchestrator API",
    description="Standalone NOC Automation, Device Fleet, OLT/ONU, Rule Engine, & Karyawan AI Command Center",
    version="1.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Pydantic Models ──
class LoginRequest(BaseModel):
    username: str
    password: str


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


class UserCreateRequest(BaseModel):
    username: str
    password: str
    full_name: str
    role: str = "noc"  # admin | noc | cs


class DeviceCreate(BaseModel):
    name: Optional[str] = None
    model: Optional[str] = None
    host: Optional[str] = None
    ip_address: Optional[str] = None
    api_port: Optional[int] = 8728
    ssh_port: Optional[int] = 22
    winbox_port: Optional[int] = 8291
    username: Optional[str] = "admin"
    password: Optional[str] = ""
    group_name: Optional[str] = "Default"


class DeviceUpdate(BaseModel):
    name: Optional[str] = None
    model: Optional[str] = None
    host: Optional[str] = None
    ip_address: Optional[str] = None
    api_port: Optional[int] = None
    ssh_port: Optional[int] = None
    winbox_port: Optional[int] = None
    username: Optional[str] = None
    password: Optional[str] = None
    group_name: Optional[str] = None


class DeviceProbeRequest(BaseModel):
    device_id: Optional[int] = None
    host: Optional[str] = None
    ip_address: Optional[str] = None
    api_port: Optional[int] = 8728
    ssh_port: Optional[int] = 22
    winbox_port: Optional[int] = 8291
    username: Optional[str] = "admin"
    password: Optional[str] = ""


class RuleCreate(BaseModel):
    name: str
    metric: str
    threshold: str
    action_type: str
    require_approval: bool = True
    cooldown_minutes: int = 10


class ApprovalDecision(BaseModel):
    decision: str
    decided_by: Optional[str] = None


class ChatInput(BaseModel):
    message: str


class SettingsUpdate(BaseModel):
    nms_url: Optional[str] = None
    dashboard_url: Optional[str] = None
    dashboard_token: Optional[str] = None
    telegram_bot_token: Optional[str] = None
    telegram_chat_id: Optional[str] = None
    ai_provider: Optional[str] = None
    ai_model: Optional[str] = None
    ai_api_key: Optional[str] = None
    ai_base_url: Optional[str] = None
    poll_interval_sec: Optional[int] = None
    auto_triage_enabled: Optional[int] = None


class OltCreate(BaseModel):
    name: str
    vendor: str = "hioso"
    host: str
    snmp_port: int = 161
    snmp_community: str = "public"


class OltUpdate(BaseModel):
    name: Optional[str] = None
    vendor: Optional[str] = None
    host: Optional[str] = None
    snmp_port: Optional[int] = None
    snmp_community: Optional[str] = None


class OltTestRequest(BaseModel):
    host: str
    snmp_port: int = 161
    snmp_community: str = "public"


class MonitorCreate(BaseModel):
    name: str
    category: str = "upstream"  # ap | switch | server | upstream
    host: str
    port: int = 0  # 0 = ICMP Ping, >0 = TCP Port


class MtrRequest(BaseModel):
    target: str
    monitor_id: Optional[int] = None
    device_id: Optional[int] = None
    count: int = 1


# ── Public Endpoints ──
@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "noc-ai-orchestrator"}


@app.post("/api/auth/login")
def login_endpoint(body: LoginRequest):
    user = db.get_user_by_username(body.username.strip())
    if not user or not auth.verify_password(body.password, user["hashed_password"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Username atau password salah")
    if not user.get("is_active"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Akun dinonaktifkan")

    token = auth.create_access_token({"sub": user["username"], "role": user["role"], "uid": user["id"]})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user["id"],
            "username": user["username"],
            "full_name": user["full_name"],
            "role": user["role"],
        },
    }


# ── Protected Router (All endpoints below require valid JWT) ──
protected = APIRouter(prefix="/api", dependencies=[Depends(auth.get_current_user)])


@protected.get("/auth/me")
def auth_me_endpoint(user: dict = Depends(auth.get_current_user)):
    return user


@protected.put("/auth/change-password")
def change_password_endpoint(body: ChangePasswordRequest, user: dict = Depends(auth.get_current_user)):
    full_user = db.get_user_by_username(user["username"])
    if not full_user or not auth.verify_password(body.old_password, full_user["hashed_password"]):
        raise HTTPException(status_code=400, detail="Password lama salah")
    if len(body.new_password) < 6:
        raise HTTPException(status_code=400, detail="Password baru minimal 6 karakter")
    db.update_user_password(user["id"], auth.hash_password(body.new_password))
    db.log_audit(user["username"], "password_changed", "Ubah password akun", [], "Password berhasil diperbarui", 1)
    return {"message": "Password berhasil diperbarui"}


@protected.get("/users")
def list_users_endpoint(_: dict = Depends(auth.require_admin)):
    return {"users": db.list_users(1)}


@protected.post("/users")
def create_user_endpoint(body: UserCreateRequest, admin: dict = Depends(auth.require_admin)):
    if body.role not in ("admin", "noc", "cs"):
        raise HTTPException(status_code=400, detail="Role harus admin, noc, atau cs")
    if len(body.password) < 6:
        raise HTTPException(status_code=400, detail="Password minimal 6 karakter")
    if db.get_user_by_username(body.username.strip()):
        raise HTTPException(status_code=400, detail="Username sudah digunakan")
    created = db.create_user(body.username.strip(), auth.hash_password(body.password), body.full_name.strip(), body.role, 1)
    db.log_audit(admin["username"], "user_created", f"Tambah user {created['username']}", [], f"Role: {created['role']}", 1)
    return created


@protected.delete("/users/{user_id}")
def delete_user_endpoint(user_id: int, admin: dict = Depends(auth.require_admin)):
    if not db.delete_user(user_id, 1):
        raise HTTPException(status_code=400, detail="User tidak ditemukan atau admin utama tidak bisa dihapus")
    db.log_audit(admin["username"], "user_deleted", f"Hapus user #{user_id}", [], "User dihapus", 1)
    return {"message": "User berhasil dihapus"}


@protected.get("/overview")
async def get_overview():
    devices = db.list_devices(1)
    online_count = sum(1 for d in devices if (d.get("status") or "").lower() == "online")
    olts = db.list_olts(1)
    online_olts = sum(1 for o in olts if (o.get("status") or "").lower() == "online")
    total_onus = sum(int(o.get("total_onus") or 0) for o in olts)
    online_onus = sum(int(o.get("online_onus") or 0) for o in olts)
    incidents = db.list_incidents("all", 100, 1)
    open_incidents = [i for i in incidents if i.get("status") == "open"]
    resolved_durations = []
    for i in incidents:
        if i.get("status") == "resolved" and i.get("created_at") and i.get("resolved_at"):
            try:
                t1 = datetime.strptime(i["created_at"], "%Y-%m-%d %H:%M:%S")
                t2 = datetime.strptime(i["resolved_at"], "%Y-%m-%d %H:%M:%S")
                diff_min = max(0.0, (t2 - t1).total_seconds() / 60.0)
                resolved_durations.append(diff_min)
            except Exception:
                pass
    mttr_minutes = round(sum(resolved_durations) / len(resolved_durations), 1) if resolved_durations else None

    approvals = db.list_approvals("pending", 20, 1)
    audit_logs = db.list_audit_logs(10, 1)

    return {
        "standalone_mode": True,
        "total_routers": len(devices),
        "online_routers": online_count,
        "offline_routers": len(devices) - online_count,
        "total_olts": len(olts),
        "online_olts": online_olts,
        "total_onus": total_onus,
        "online_onus": online_onus,
        "open_incidents_count": len(open_incidents),
        "resolved_incidents_count": len(resolved_durations),
        "mttr_minutes": mttr_minutes,
        "pending_approvals_count": len(approvals),
        "poller": poller.poller_state,
        "recent_incidents": incidents[:8],
        "pending_approvals": approvals,
        "recent_audit": audit_logs[:6],
    }


@protected.get("/devices")
def list_devices_endpoint():
    devs = db.list_devices(1)
    return {"devices": devs, "total": len(devs)}


@protected.post("/devices/probe-resource")
async def probe_device_resource_endpoint(body: DeviceProbeRequest):
    target_host = (body.host or body.ip_address or "").strip()
    if not target_host:
        raise HTTPException(status_code=400, detail="IP Manajemen / Host wajib diisi")

    password = body.password or ""
    if not password and body.device_id:
        existing = db.get_device(body.device_id, 1)
        if existing:
            password = existing.get("password") or ""

    probe = await asyncio.to_thread(
        mk.probe_router, target_host, body.api_port or 8728, body.ssh_port or 22, body.winbox_port or 8291
    )
    resource = None
    api_error = None
    if probe["api_port"]:
        resource, api_error = await asyncio.to_thread(
            mk.fetch_mikrotik_resource_detailed,
            target_host,
            body.api_port or 8728,
            body.username or "admin",
            password,
        )

    return {
        "online": probe["online"],
        "ports": probe,
        "resource": resource,
        "error": api_error,
    }


@protected.post("/devices")
async def create_device_endpoint(body: DeviceCreate):
    target_host = (body.host or body.ip_address or "").strip()
    if not target_host:
        raise HTTPException(status_code=400, detail="IP Manajemen / Host wajib diisi")

    probe = await asyncio.to_thread(
        mk.probe_router, target_host, body.api_port or 8728, body.ssh_port or 22, body.winbox_port or 8291
    )
    resource = None
    if probe["api_port"]:
        resource, _ = await asyncio.to_thread(
            mk.fetch_mikrotik_resource_detailed,
            target_host,
            body.api_port or 8728,
            body.username or "admin",
            body.password or "",
        )

    data = body.dict()
    data["host"] = target_host
    data["status"] = "online" if probe["online"] else "offline"
    if resource:
        data["model"] = (body.model or "").strip() or resource["model"]
        data["name"] = (body.name or "").strip() or resource.get("identity") or f"MikroTik-{target_host}"
        data["routeros_version"] = resource["routeros_version"]
        data["uptime"] = resource["uptime"]
        data["cpu_load"] = resource["cpu_load"]
        data["ram_usage"] = resource["ram_usage"]
        data["disk_usage"] = resource["disk_usage"]
    else:
        data["model"] = (body.model or "").strip() or "MikroTik Router"
        data["name"] = (body.name or "").strip() or f"Router-{target_host}"

    return db.add_device(data, 1)


@protected.put("/devices/{device_id}")
def update_device_endpoint(device_id: int, body: DeviceUpdate):
    existing = db.get_device(device_id, 1)
    if not existing:
        raise HTTPException(status_code=404, detail="Device tidak ditemukan")

    updates = body.dict(exclude_unset=True)
    if "ip_address" in updates and not updates.get("host"):
        updates["host"] = updates.pop("ip_address")
    else:
        updates.pop("ip_address", None)

    return db.update_device(device_id, updates, 1)


@protected.delete("/devices/{device_id}")
def delete_device_endpoint(device_id: int):
    if not db.delete_device(device_id, 1):
        raise HTTPException(status_code=404, detail="Device tidak ditemukan")
    return {"message": "Device berhasil dihapus"}


@protected.post("/devices/{device_id}/test")
async def test_device_endpoint(device_id: int):
    dev = db.get_device(device_id, 1)
    if not dev:
        raise HTTPException(status_code=404, detail="Device tidak ditemukan")

    probe = await asyncio.to_thread(
        mk.probe_router, dev["host"], dev["api_port"], dev["ssh_port"], dev["winbox_port"]
    )
    new_status = "online" if probe["online"] else "offline"
    updates = {"status": new_status}
    resource = None
    if probe["api_port"]:
        resource, _ = await asyncio.to_thread(
            mk.fetch_mikrotik_resource_detailed, dev["host"], dev["api_port"], dev["username"], dev["password"]
        )
        if resource:
            updates.update({
                "model": resource["model"],
                "routeros_version": resource["routeros_version"],
                "uptime": resource["uptime"],
                "cpu_load": resource["cpu_load"],
                "ram_usage": resource["ram_usage"],
                "disk_usage": resource["disk_usage"],
            })

    updated = db.update_device(device_id, updates, 1)
    return {"device": updated, "ports": probe, "resource": resource}


@protected.get("/olts")
def list_olts_endpoint():
    olts = db.list_olts(1)
    return {"olts": olts, "total": len(olts)}


@protected.post("/olts/test-connection")
async def test_olt_endpoint(body: OltTestRequest):
    return await asyncio.to_thread(
        olt_cli.test_olt_connection, body.host.strip(), body.snmp_port, body.snmp_community
    )


@protected.post("/olts")
async def create_olt_endpoint(body: OltCreate):
    probe = await asyncio.to_thread(
        olt_cli.test_olt_connection, body.host.strip(), body.snmp_port, body.snmp_community
    )
    olt = db.add_olt({
        "name": body.name.strip(),
        "vendor": body.vendor.lower(),
        "host": body.host.strip(),
        "snmp_port": body.snmp_port,
        "snmp_community": body.snmp_community,
        "status": "online" if probe.get("reachable") else "offline",
        "sys_descr": probe.get("sys_descr", ""),
    }, 1)
    if probe.get("reachable"):
        olt = await asyncio.to_thread(poller._probe_and_scan_single_olt, olt, 1)
    return olt


@protected.put("/olts/{olt_id}")
async def update_olt_endpoint(olt_id: int, body: OltUpdate):
    existing = db.get_olt(olt_id, 1)
    if not existing:
        raise HTTPException(status_code=404, detail="OLT tidak ditemukan")

    updates = body.dict(exclude_unset=True)
    if "vendor" in updates and updates["vendor"]:
        updates["vendor"] = updates["vendor"].lower()
    if "host" in updates and updates["host"]:
        updates["host"] = updates["host"].strip()
    if "name" in updates and updates["name"]:
        updates["name"] = updates["name"].strip()

    updated = db.update_olt(olt_id, updates, 1)
    probe = await asyncio.to_thread(
        olt_cli.test_olt_connection, updated["host"], updated["snmp_port"], updated["snmp_community"]
    )
    if probe.get("reachable"):
        updated = await asyncio.to_thread(poller._probe_and_scan_single_olt, updated, 1)
    else:
        updated = db.update_olt(olt_id, {"status": "offline"}, 1)
    return updated


@protected.post("/olts/{olt_id}/scan")
async def scan_olt_endpoint(olt_id: int):
    olt = db.get_olt(olt_id, 1)
    if not olt:
        raise HTTPException(status_code=404, detail="OLT tidak ditemukan")
    updated = await asyncio.to_thread(poller._probe_and_scan_single_olt, olt, 1)
    onus = db.list_olt_onus(olt_id)
    return {"olt": updated, "onus": onus}


@protected.get("/olts/{olt_id}/onus")
def list_olt_onus_endpoint(olt_id: int):
    olt = db.get_olt(olt_id, 1)
    if not olt:
        raise HTTPException(status_code=404, detail="OLT tidak ditemukan")
    return {"olt": olt, "onus": db.list_olt_onus(olt_id)}


@protected.get("/pppoe/diagnose")
async def diagnose_pppoe_olt_endpoint(q: str):
    term = q.strip()
    if len(term) < 2:
        raise HTTPException(status_code=400, detail="Kata kunci minimal 2 karakter")
    pppoe = await ai_agent.search_pppoe_across_routers(term)
    onus = db.search_onus(term, limit=15)
    return {"query": term, "pppoe": pppoe, "onus": onus}


@protected.post("/pppoe/propose-kick")
def propose_kick_pppoe_endpoint(device_id: int, username: str, user: dict = Depends(auth.get_current_user)):
    dev = db.get_device(device_id, 1)
    if not dev:
        raise HTTPException(status_code=404, detail="Router tidak ditemukan")
    import uuid
    apr_id = f"apr-{uuid.uuid4().hex[:8]}"
    apr = db.create_approval(
        apr_id,
        None,
        "kick_pppoe_session",
        {"device_id": device_id, "device_name": dev["name"], "username": username},
        f"Permintaan kick sesi PPPoE '{username}' di {dev['name']} oleh {user['username']}.",
        1,
    )
    return apr


@protected.delete("/olts/{olt_id}")
def delete_olt_endpoint(olt_id: int):
    if not db.delete_olt(olt_id, 1):
        raise HTTPException(status_code=404, detail="OLT tidak ditemukan")
    return {"message": "OLT berhasil dihapus"}


@protected.post("/poller/run-now")
async def trigger_poll_now():
    res = await poller.run_poll_cycle(1)
    return {"poller": poller.poller_state, "result": res}


@protected.get("/incidents")
def list_incidents_endpoint(status: str = "all", limit: int = 50):
    return {"incidents": db.list_incidents(status, limit, 1)}


@protected.post("/incidents/{incident_id}/ack")
def ack_incident_endpoint(incident_id: int, user: dict = Depends(auth.get_current_user)):
    inc = db.update_incident_status(incident_id, "acknowledged", 1)
    if not inc:
        raise HTTPException(status_code=404, detail="Insiden tidak ditemukan")
    db.log_audit(user["username"], "incident_ack", f"Acknowledge incident #{incident_id}", [], "Status diubah ke acknowledged", 1)
    return inc


@protected.post("/incidents/{incident_id}/resolve")
def resolve_incident_endpoint(incident_id: int, user: dict = Depends(auth.get_current_user)):
    inc = db.update_incident_status(incident_id, "resolved", 1)
    if not inc:
        raise HTTPException(status_code=404, detail="Insiden tidak ditemukan")
    db.log_audit(user["username"], "incident_resolve", f"Resolve incident #{incident_id}", [], "Insiden ditandai selesai", 1)
    return inc


@protected.get("/approvals")
def list_approvals_endpoint(status: str = "all", limit: int = 50):
    return {"approvals": db.list_approvals(status, limit, 1)}


@protected.post("/approvals/{approval_id}/decide")
async def decide_approval_endpoint(approval_id: str, body: ApprovalDecision, user: dict = Depends(auth.get_current_user)):
    if user.get("role") not in ("admin", "noc"):
        raise HTTPException(status_code=403, detail="Role CS tidak diizinkan approve aksi")
    if body.decision not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="decision harus 'approve' atau 'reject'")

    approvals = db.list_approvals("all", 100, 1)
    target = next((a for a in approvals if a["id"] == approval_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="Approval tidak ditemukan")
    if target["status"] != "pending":
        raise HTTPException(status_code=400, detail="Approval ini sudah diputuskan sebelumnya")

    settings = db.get_settings(1)
    exec_result = ""
    new_status = "approved" if body.decision == "approve" else "rejected"
    if new_status == "approved":
        exec_result = await ai_agent.execute_approved_tool(target["tool_name"], target["tool_args"], settings)

    actor = body.decided_by or user["username"]
    updated = db.decide_approval(approval_id, new_status, actor, exec_result, 1)
    db.log_audit(actor, "approval_decision", f"{new_status} {approval_id}", [target["tool_name"]], exec_result or "Ditolak oleh operator", 1)
    return updated


@protected.get("/rules")
def list_rules_endpoint():
    return {"rules": db.list_rules(1)}


@protected.post("/rules")
def create_rule_endpoint(body: RuleCreate, user: dict = Depends(auth.get_current_user)):
    rule = db.add_rule(body.dict(), 1)
    db.log_audit(user["username"], "rule_created", body.name, [], f"Rule {body.metric} {body.threshold} -> {body.action_type}", 1)
    return rule


@protected.put("/rules/{rule_id}/toggle")
def toggle_rule_endpoint(rule_id: int):
    rule = db.toggle_rule(rule_id, 1)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule tidak ditemukan")
    return rule


@protected.delete("/rules/{rule_id}")
def delete_rule_endpoint(rule_id: int):
    if not db.delete_rule(rule_id, 1):
        raise HTTPException(status_code=404, detail="Rule tidak ditemukan")
    return {"message": "Rule berhasil dihapus"}


@protected.get("/chat")
def get_chat_history():
    return {"messages": db.list_chat_messages(50, 1)}


@protected.post("/chat")
async def post_chat_message(body: ChatInput):
    if not body.message.strip():
        raise HTTPException(status_code=400, detail="Pesan tidak boleh kosong")
    return await ai_agent.chat_with_noc_ai(body.message.strip(), 1)


@protected.get("/audit-logs")
def get_audit_logs_endpoint(limit: int = 50):
    return {"logs": db.list_audit_logs(limit, 1)}


# ── Config Backup & Drift Detection ──
@protected.get("/backups")
def list_backups_endpoint(limit: int = 50):
    return {"backups": db.list_backups(limit, 1)}


@protected.get("/backups/{backup_id}")
def get_backup_detail_endpoint(backup_id: int):
    b = db.get_backup(backup_id, 1)
    if not b:
        raise HTTPException(status_code=404, detail="Backup tidak ditemukan")
    return b


@protected.post("/backups/run-now")
async def run_backup_now_endpoint():
    return await poller.run_backup_cycle(1)


@protected.post("/backups/device/{device_id}")
async def backup_device_endpoint(device_id: int):
    dev = db.get_device(device_id, 1)
    if not dev:
        raise HTTPException(status_code=404, detail="Router tidak ditemukan")
    return await poller.backup_single_device(dev, 1)


@protected.post("/reports/daily/send")
async def send_daily_report_endpoint():
    return await poller.generate_and_send_daily_report(1, send_tg=True)


# ── Universal Ping / TCP Uptime Monitors ──
@protected.get("/monitors")
def list_monitors_endpoint():
    mons = db.list_monitors(1)
    return {"monitors": mons, "total": len(mons)}


@protected.post("/monitors")
async def create_monitor_endpoint(body: MonitorCreate):
    res = await asyncio.to_thread(mk.probe_universal_target, body.host.strip(), body.port)
    mon = db.add_monitor({
        "name": body.name.strip(),
        "category": body.category.lower(),
        "host": body.host.strip(),
        "port": body.port,
        "status": "online" if res["online"] else "offline",
        "latency_ms": res["latency_ms"],
        "packet_loss": res["packet_loss"],
    }, 1)
    db.add_monitor_sample(mon["id"], res["latency_ms"], res["packet_loss"], res["online"])
    return db.get_monitor(mon["id"], 1)


@protected.get("/monitors/{monitor_id}")
def get_monitor_detail_endpoint(monitor_id: int):
    mon = db.get_monitor(monitor_id, 1)
    if not mon:
        raise HTTPException(status_code=404, detail="Monitor tidak ditemukan")
    return mon


@protected.post("/monitors/{monitor_id}/test")
async def test_monitor_endpoint(monitor_id: int):
    mon = db.get_monitor(monitor_id, 1)
    if not mon:
        raise HTTPException(status_code=404, detail="Monitor tidak ditemukan")
    res = await asyncio.to_thread(mk.probe_universal_target, mon["host"], mon["port"])
    db.add_monitor_sample(monitor_id, res["latency_ms"], res["packet_loss"], res["online"])
    updated = db.update_monitor(
        monitor_id,
        "online" if res["online"] else "offline",
        res["latency_ms"],
        res["packet_loss"],
        1,
    )
    return updated


@protected.delete("/monitors/{monitor_id}")
def delete_monitor_endpoint(monitor_id: int):
    if not db.delete_monitor(monitor_id, 1):
        raise HTTPException(status_code=404, detail="Monitor tidak ditemukan")
    return {"message": "Monitor berhasil dihapus"}


@protected.post("/monitors/{monitor_id}/reset-stats")
def reset_monitor_stats_endpoint(monitor_id: int):
    mon = db.get_monitor(monitor_id, 1)
    if not mon:
        raise HTTPException(status_code=404, detail="Monitor tidak ditemukan")
    db.reset_monitor_stats(monitor_id)
    return db.get_monitor(monitor_id, 1)


@protected.post("/tools/mtr")
async def run_mtr_endpoint(body: MtrRequest):
    router = None
    if body.device_id:
        router = db.get_device(body.device_id, 1)
        if not router:
            raise HTTPException(status_code=404, detail="Router sumber tidak ditemukan")
    res = await asyncio.to_thread(mk.run_mtr_probe, body.target, body.count, router)
    if body.monitor_id and res.get("ok") and res.get("hops"):
        db.upsert_monitor_mtr_hops(body.monitor_id, res["hops"])
        last_hop = res["hops"][-1]
        try:
            cur_ms = float(str(last_hop.get("last")).replace("ms", "").strip())
            is_up = last_hop.get("address") != "*" and float(last_hop.get("loss") or 0) < 100
        except Exception:
            cur_ms = None
            is_up = False
        db.add_monitor_sample(body.monitor_id, cur_ms, int(last_hop.get("loss") or 0), is_up)
        res["hops"] = db.get_monitor_mtr_hops(body.monitor_id)
    return res


@protected.get("/settings")
def get_settings_endpoint(_: dict = Depends(auth.require_admin)):
    return db.get_settings(1)


@protected.put("/settings")
def update_settings_endpoint(body: SettingsUpdate, _: dict = Depends(auth.require_admin)):
    updated = db.update_settings(body.dict(exclude_unset=True), 1)
    if body.poll_interval_sec:
        try:
            scheduler.reschedule_job("noc_poller", trigger="interval", seconds=max(10, int(body.poll_interval_sec)))
        except Exception:
            pass
    return updated


@protected.post("/settings/test-telegram")
async def test_telegram_endpoint(_: dict = Depends(auth.require_admin)):
    s = db.get_settings(1)
    res = await conn.send_telegram_message(
        s.get("telegram_bot_token", ""),
        s.get("telegram_chat_id", ""),
        "🤖 <b>NOC AI Orchestrator</b>\nTes koneksi Telegram Bot berhasil! Karyawan AI siap mengirim alert & approval.",
    )
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error", "Gagal kirim pesan Telegram"))
    return res


app.include_router(protected)
