from contextlib import asynccontextmanager
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from . import database as db
from . import connectors as conn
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
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(
    title="NOC AI Orchestrator API",
    description="NOC Automation, Rule Engine, & Karyawan AI Command Center",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RuleCreate(BaseModel):
    name: str
    metric: str
    threshold: str
    action_type: str
    require_approval: bool = True
    cooldown_minutes: int = 10


class ApprovalDecision(BaseModel):
    decision: str  # approve | reject
    decided_by: str = "Admin NOC"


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


@app.get("/api/overview")
async def get_overview():
    settings = db.get_settings(1)
    fleet = await conn.fetch_nms_devices(settings.get("nms_url", ""))
    devices = fleet.get("devices", [])
    online_count = sum(1 for d in devices if (d.get("status") or "").lower() == "online")
    incidents = db.list_incidents("all", 20, 1)
    open_incidents = [i for i in incidents if i.get("status") == "open"]
    approvals = db.list_approvals("pending", 20, 1)
    audit_logs = db.list_audit_logs(10, 1)

    return {
        "nms_connected": fleet.get("ok", False),
        "nms_error": fleet.get("error"),
        "total_routers": len(devices),
        "online_routers": online_count,
        "offline_routers": len(devices) - online_count,
        "open_incidents_count": len(open_incidents),
        "pending_approvals_count": len(approvals),
        "poller": poller.poller_state,
        "recent_incidents": incidents[:8],
        "pending_approvals": approvals,
        "recent_audit": audit_logs[:6],
    }


@app.post("/api/poller/run-now")
async def trigger_poll_now():
    res = await poller.run_poll_cycle(1)
    return {"poller": poller.poller_state, "result": res}


@app.get("/api/incidents")
def list_incidents_endpoint(status: str = "all", limit: int = 50):
    return {"incidents": db.list_incidents(status, limit, 1)}


@app.post("/api/incidents/{incident_id}/ack")
def ack_incident_endpoint(incident_id: int):
    inc = db.update_incident_status(incident_id, "acknowledged", 1)
    if not inc:
        raise HTTPException(status_code=404, detail="Insiden tidak ditemukan")
    db.log_audit("admin", "incident_ack", f"Acknowledge incident #{incident_id}", [], "Status diubah ke acknowledged", 1)
    return inc


@app.post("/api/incidents/{incident_id}/resolve")
def resolve_incident_endpoint(incident_id: int):
    inc = db.update_incident_status(incident_id, "resolved", 1)
    if not inc:
        raise HTTPException(status_code=404, detail="Insiden tidak ditemukan")
    db.log_audit("admin", "incident_resolve", f"Resolve incident #{incident_id}", [], "Insiden ditandai selesai", 1)
    return inc


@app.get("/api/approvals")
def list_approvals_endpoint(status: str = "all", limit: int = 50):
    return {"approvals": db.list_approvals(status, limit, 1)}


@app.post("/api/approvals/{approval_id}/decide")
async def decide_approval_endpoint(approval_id: str, body: ApprovalDecision):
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

    updated = db.decide_approval(approval_id, new_status, body.decided_by, exec_result, 1)
    db.log_audit(body.decided_by, "approval_decision", f"{new_status} {approval_id}", [target["tool_name"]], exec_result or "Ditolak oleh operator", 1)
    return updated


@app.get("/api/rules")
def list_rules_endpoint():
    return {"rules": db.list_rules(1)}


@app.post("/api/rules")
def create_rule_endpoint(body: RuleCreate):
    rule = db.add_rule(body.dict(), 1)
    db.log_audit("admin", "rule_created", body.name, [], f"Rule {body.metric} {body.threshold} -> {body.action_type}", 1)
    return rule


@app.put("/api/rules/{rule_id}/toggle")
def toggle_rule_endpoint(rule_id: int):
    rule = db.toggle_rule(rule_id, 1)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule tidak ditemukan")
    return rule


@app.delete("/api/rules/{rule_id}")
def delete_rule_endpoint(rule_id: int):
    ok = db.delete_rule(rule_id, 1)
    if not ok:
        raise HTTPException(status_code=404, detail="Rule tidak ditemukan")
    return {"message": "Rule berhasil dihapus"}


@app.get("/api/chat")
def get_chat_history():
    return {"messages": db.list_chat_messages(50, 1)}


@app.post("/api/chat")
async def post_chat_message(body: ChatInput):
    if not body.message.strip():
        raise HTTPException(status_code=400, detail="Pesan tidak boleh kosong")
    return await ai_agent.chat_with_noc_ai(body.message.strip(), 1)


@app.get("/api/audit-logs")
def get_audit_logs_endpoint(limit: int = 50):
    return {"logs": db.list_audit_logs(limit, 1)}


@app.get("/api/settings")
def get_settings_endpoint():
    s = db.get_settings(1)
    # Mask sensitive keys slightly in GET while letting user know it's set
    return s


@app.put("/api/settings")
def update_settings_endpoint(body: SettingsUpdate):
    updated = db.update_settings(body.dict(exclude_unset=True), 1)
    if body.poll_interval_sec:
        try:
            scheduler.reschedule_job("noc_poller", trigger="interval", seconds=max(10, int(body.poll_interval_sec)))
        except Exception:
            pass
    return updated


@app.post("/api/settings/test-telegram")
async def test_telegram_endpoint():
    s = db.get_settings(1)
    res = await conn.send_telegram_message(
        s.get("telegram_bot_token", ""),
        s.get("telegram_chat_id", ""),
        "🤖 <b>NOC AI Orchestrator</b>\nTes koneksi Telegram Bot berhasil! Karyawan AI siap mengirim alert & approval.",
    )
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error", "Gagal kirim pesan Telegram"))
    return res


@app.post("/api/settings/test-connectors")
async def test_connectors_endpoint():
    s = db.get_settings(1)
    nms = await conn.fetch_nms_devices(s.get("nms_url", ""))
    dash = await conn.check_dashboard_health(s.get("dashboard_url", ""), s.get("dashboard_token", ""))
    return {"nms": nms, "dashboard": dash}

