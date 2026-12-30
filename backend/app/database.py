import os
import json
import sqlite3
from datetime import datetime, timedelta

DB_PATH = (
    os.environ.get("DATABASE_PATH")
    or os.environ.get("ORCHESTRATOR_DB_PATH")
    or os.path.join(os.path.dirname(__file__), "..", "noc_orchestrator.db")
)


def get_db():
    db_dir = os.path.dirname(os.path.abspath(DB_PATH))
    if db_dir and not os.path.exists(db_dir):
        os.makedirs(db_dir, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()

    # Users (RBAC: admin, noc, cs)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            workspace_id INTEGER NOT NULL DEFAULT 1,
            username TEXT UNIQUE NOT NULL,
            hashed_password TEXT NOT NULL,
            full_name TEXT NOT NULL DEFAULT 'Administrator',
            role TEXT NOT NULL DEFAULT 'admin',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Settings (Workspace-ready: default workspace_id = 1)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            workspace_id INTEGER PRIMARY KEY,
            nms_url TEXT DEFAULT 'http://host.docker.internal:8082/api',
            dashboard_url TEXT DEFAULT 'http://host.docker.internal:8080/api',
            dashboard_token TEXT DEFAULT '',
            telegram_bot_token TEXT DEFAULT '',
            telegram_chat_id TEXT DEFAULT '',
            ai_provider TEXT DEFAULT 'builtin',
            ai_model TEXT DEFAULT 'gemini-3.8-flash',
            ai_api_key TEXT DEFAULT '',
            ai_base_url TEXT DEFAULT '',
            poll_interval_sec INTEGER DEFAULT 30,
            auto_triage_enabled INTEGER DEFAULT 1,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Automation Rules
    cur.execute("""
        CREATE TABLE IF NOT EXISTS noc_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            workspace_id INTEGER NOT NULL DEFAULT 1,
            name TEXT NOT NULL,
            metric TEXT NOT NULL,
            threshold TEXT NOT NULL,
            action_type TEXT NOT NULL,
            require_approval INTEGER NOT NULL DEFAULT 1,
            cooldown_minutes INTEGER NOT NULL DEFAULT 10,
            is_active INTEGER NOT NULL DEFAULT 1,
            last_triggered_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Correlated Incidents
    cur.execute("""
        CREATE TABLE IF NOT EXISTS noc_incidents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            workspace_id INTEGER NOT NULL DEFAULT 1,
            root_device_id INTEGER,
            device_name TEXT NOT NULL,
            severity TEXT NOT NULL DEFAULT 'warning',
            category TEXT NOT NULL DEFAULT 'router_down',
            summary TEXT NOT NULL,
            ai_diagnosis TEXT DEFAULT '',
            affected_count INTEGER DEFAULT 1,
            status TEXT NOT NULL DEFAULT 'open',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            resolved_at TIMESTAMP
        )
    """)

    # AI Action Approvals (Human-in-the-Loop)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS ai_action_approvals (
            id TEXT PRIMARY KEY,
            workspace_id INTEGER NOT NULL DEFAULT 1,
            incident_id INTEGER,
            tool_name TEXT NOT NULL,
            tool_args_json TEXT NOT NULL,
            requested_reason TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            decided_by TEXT DEFAULT '',
            execution_result TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            executed_at TIMESTAMP
        )
    """)

    # AI & Automation Audit Logs
    cur.execute("""
        CREATE TABLE IF NOT EXISTS ai_audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            workspace_id INTEGER NOT NULL DEFAULT 1,
            actor TEXT NOT NULL,
            event_type TEXT NOT NULL,
            prompt_or_event TEXT NOT NULL,
            tools_called_json TEXT DEFAULT '[]',
            response_summary TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ChatOps Messages
    cur.execute("""
        CREATE TABLE IF NOT EXISTS chat_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            workspace_id INTEGER NOT NULL DEFAULT 1,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            tools_called_json TEXT DEFAULT '[]',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Standalone Devices (MikroTik Routers)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS devices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            workspace_id INTEGER NOT NULL DEFAULT 1,
            name TEXT NOT NULL,
            model TEXT NOT NULL DEFAULT 'MikroTik Router',
            host TEXT NOT NULL,
            api_port INTEGER NOT NULL DEFAULT 8728,
            ssh_port INTEGER NOT NULL DEFAULT 22,
            winbox_port INTEGER NOT NULL DEFAULT 8291,
            username TEXT NOT NULL DEFAULT 'admin',
            password TEXT NOT NULL DEFAULT '',
            group_name TEXT NOT NULL DEFAULT 'Default',
            routeros_version TEXT NOT NULL DEFAULT '7.x',
            status TEXT NOT NULL DEFAULT 'online',
            cpu_load INTEGER DEFAULT 0,
            ram_usage INTEGER DEFAULT 0,
            disk_usage INTEGER DEFAULT 0,
            uptime TEXT DEFAULT '-',
            last_checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # OLTs (ZTE / Huawei / HIOSO / VSOL / C-Data / HSGQ)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS olts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            workspace_id INTEGER NOT NULL DEFAULT 1,
            name TEXT NOT NULL,
            vendor TEXT NOT NULL DEFAULT 'hioso',
            host TEXT NOT NULL,
            snmp_port INTEGER NOT NULL DEFAULT 161,
            snmp_community TEXT NOT NULL DEFAULT 'public',
            status TEXT NOT NULL DEFAULT 'offline',
            sys_descr TEXT DEFAULT '',
            uptime TEXT DEFAULT '-',
            total_onus INTEGER DEFAULT 0,
            online_onus INTEGER DEFAULT 0,
            offline_onus INTEGER DEFAULT 0,
            low_rx_onus INTEGER DEFAULT 0,
            last_checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # OLT ONUs Cache (from SNMP scan)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS olt_onus (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            olt_id INTEGER NOT NULL,
            sn TEXT DEFAULT '',
            name TEXT DEFAULT '',
            pon_port TEXT DEFAULT '',
            onu_id TEXT DEFAULT '',
            status TEXT DEFAULT 'unknown',
            rx_power REAL,
            tx_power REAL,
            distance INTEGER,
            signal_quality TEXT DEFAULT 'unknown',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Config Backups & Drift Detection
    cur.execute("""
        CREATE TABLE IF NOT EXISTS config_backups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            workspace_id INTEGER NOT NULL DEFAULT 1,
            device_id INTEGER NOT NULL,
            device_name TEXT NOT NULL,
            config_text TEXT NOT NULL,
            config_hash TEXT NOT NULL,
            drift_detected INTEGER NOT NULL DEFAULT 0,
            diff_summary TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Universal Ping / TCP Uptime Monitors (AP, Switch, Server, Upstream)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS monitors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            workspace_id INTEGER NOT NULL DEFAULT 1,
            name TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'upstream',
            host TEXT NOT NULL,
            port INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'offline',
            latency_ms REAL,
            packet_loss INTEGER DEFAULT 0,
            last_checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Ping / Latency History per Monitor (for Wallboard sparklines & Detail chart)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS monitor_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            monitor_id INTEGER NOT NULL,
            latency_ms REAL,
            packet_loss INTEGER NOT NULL DEFAULT 0,
            online INTEGER NOT NULL DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Accumulated MTR Hop Stats per Monitor
    cur.execute("""
        CREATE TABLE IF NOT EXISTS monitor_mtr_hops (
            monitor_id INTEGER NOT NULL,
            hop INTEGER NOT NULL,
            address TEXT NOT NULL DEFAULT '*',
            hostname TEXT DEFAULT '',
            count INTEGER NOT NULL DEFAULT 0,
            loss_count INTEGER NOT NULL DEFAULT 0,
            sum_ms REAL NOT NULL DEFAULT 0,
            min_ms REAL,
            cur_ms REAL,
            max_ms REAL,
            jitter_ms REAL DEFAULT 0,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (monitor_id, hop)
        )
    """)
    try:
        cur.execute("ALTER TABLE monitor_mtr_hops ADD COLUMN hostname TEXT DEFAULT ''")
    except Exception:
        pass

    conn.commit()

    # Seed default admin user if empty
    cur.execute("SELECT count(*) as cnt FROM users")
    if cur.fetchone()["cnt"] == 0:
        from passlib.context import CryptContext
        _pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
        cur.execute("""
            INSERT INTO users (workspace_id, username, hashed_password, full_name, role)
            VALUES (1, 'admin', ?, 'Admin NOC', 'admin')
        """, (_pwd.hash("admin123"),))

    # Seed default settings for workspace 1
    cur.execute("SELECT workspace_id FROM settings WHERE workspace_id = 1")
    if not cur.fetchone():
        cur.execute("""
            INSERT INTO settings (
                workspace_id, nms_url, dashboard_url, ai_provider, ai_model, poll_interval_sec, auto_triage_enabled
            ) VALUES (1, 'http://host.docker.internal:8082/api', 'http://host.docker.internal:8080/api', 'builtin', 'gemini-3.8-flash', 30, 1)
        """)

    # Seed default NOC rules
    cur.execute("SELECT count(*) as cnt FROM noc_rules WHERE workspace_id = 1")
    if cur.fetchone()["cnt"] == 0:
        seed_rules = [
            ("Router Down → AI Triage & Telegram", "router_status", "== offline", "ai_triage_notify", 0, 5, 1),
            ("CPU Router Tinggi (> 85%)", "cpu_usage", "> 85", "notify_and_diagnose", 0, 15, 1),
            ("OLT PON Mass LOS (> 3 ONU)", "olt_pon_los", "> 3", "ai_triage_notify", 0, 10, 1),
            ("PPPoE Stuck → Usulkan Kick Session", "pppoe_stuck", "> 0", "kick_pppoe_session", 1, 10, 1),
        ]
        for r in seed_rules:
            cur.execute("""
                INSERT INTO noc_rules (workspace_id, name, metric, threshold, action_type, require_approval, cooldown_minutes, is_active)
                VALUES (1, ?, ?, ?, ?, ?, ?, ?)
            """, r)

    # Seed sample incident & approval so dashboard looks informative on first boot
    cur.execute("SELECT count(*) as cnt FROM noc_incidents WHERE workspace_id = 1")
    if cur.fetchone()["cnt"] == 0:
        now = datetime.now()
        cur.execute("""
            INSERT INTO noc_incidents (workspace_id, root_device_id, device_name, severity, category, summary, ai_diagnosis, affected_count, status, created_at)
            VALUES (1, 4, 'Edge Gateway B4', 'warning', 'high_latency', 'Packet loss terdeteksi 12% ke gateway upstream', '🤖 AI NOC: Core Router (Backbone CCR) normal. Gangguan terisolasi di interface ether1 Edge Gateway B4. Disarankan test koneksi & cek kabel uplink.', 1, 'open', ?)
        """, ((now - timedelta(minutes=18)).strftime("%Y-%m-%d %H:%M:%S"),))
        inc_id = cur.lastrowid

        cur.execute("""
            INSERT INTO ai_action_approvals (id, workspace_id, incident_id, tool_name, tool_args_json, requested_reason, status, created_at)
            VALUES ('apr-demo-001', 1, ?, 'test_device_connection', ?, 'Memverifikasi ulang port API/SSH dan menyegarkan resource Edge Gateway B4 setelah packet loss terdeteksi.', 'pending', ?)
        """, (inc_id, json.dumps({"device_id": 4, "device_name": "Edge Gateway B4"}), (now - timedelta(minutes=17)).strftime("%Y-%m-%d %H:%M:%S")))

        cur.execute("""
            INSERT INTO ai_audit_logs (workspace_id, actor, event_type, prompt_or_event, tools_called_json, response_summary)
            VALUES (1, 'ai_noc', 'auto_triage', 'High latency pada Edge Gateway B4', ?, 'Diagnosis selesai: Core normal, gangguan di link Edge Gateway B4. Mengusulkan test_device_connection (menunggu approval).')
        """, (json.dumps(["get_fleet_health", "get_topology_impact"]),))

    conn.commit()
    conn.close()


def get_settings(workspace_id: int = 1) -> dict:
    conn = get_db()
    row = conn.execute("SELECT * FROM settings WHERE workspace_id = ?", (workspace_id,)).fetchone()
    conn.close()
    return dict(row) if row else {}


def update_settings(data: dict, workspace_id: int = 1) -> dict:
    conn = get_db()
    allowed = [
        "nms_url", "dashboard_url", "dashboard_token", "telegram_bot_token",
        "telegram_chat_id", "ai_provider", "ai_model", "ai_api_key", "ai_base_url",
        "poll_interval_sec", "auto_triage_enabled",
    ]
    updates = {k: v for k, v in data.items() if k in allowed and v is not None}
    if updates:
        set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
        vals = list(updates.values()) + [workspace_id]
        conn.execute(f"UPDATE settings SET {set_clause}, updated_at = CURRENT_TIMESTAMP WHERE workspace_id = ?", vals)
        conn.commit()
    conn.close()
    return get_settings(workspace_id)


def list_rules(workspace_id: int = 1) -> list:
    conn = get_db()
    rows = conn.execute("SELECT * FROM noc_rules WHERE workspace_id = ? ORDER BY id ASC", (workspace_id,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_rule(data: dict, workspace_id: int = 1) -> dict:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO noc_rules (workspace_id, name, metric, threshold, action_type, require_approval, cooldown_minutes, is_active)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        workspace_id,
        data["name"],
        data["metric"],
        data["threshold"],
        data["action_type"],
        1 if data.get("require_approval", True) else 0,
        int(data.get("cooldown_minutes", 10)),
        1 if data.get("is_active", True) else 0,
    ))
    rid = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM noc_rules WHERE id = ?", (rid,)).fetchone()
    conn.close()
    return dict(row)


def toggle_rule(rule_id: int, workspace_id: int = 1) -> dict | None:
    conn = get_db()
    row = conn.execute("SELECT * FROM noc_rules WHERE id = ? AND workspace_id = ?", (rule_id, workspace_id)).fetchone()
    if not row:
        conn.close()
        return None
    new_val = 0 if row["is_active"] else 1
    conn.execute("UPDATE noc_rules SET is_active = ? WHERE id = ?", (new_val, rule_id))
    conn.commit()
    updated = conn.execute("SELECT * FROM noc_rules WHERE id = ?", (rule_id,)).fetchone()
    conn.close()
    return dict(updated)


def delete_rule(rule_id: int, workspace_id: int = 1) -> bool:
    conn = get_db()
    cur = conn.execute("DELETE FROM noc_rules WHERE id = ? AND workspace_id = ?", (rule_id, workspace_id))
    conn.commit()
    conn.close()
    return cur.rowcount > 0


def list_incidents(status: str = None, limit: int = 50, workspace_id: int = 1) -> list:
    conn = get_db()
    q = "SELECT * FROM noc_incidents WHERE workspace_id = ?"
    params = [workspace_id]
    if status and status != "all":
        q += " AND status = ?"
        params.append(status)
    q += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    rows = conn.execute(q, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def create_incident(data: dict, workspace_id: int = 1) -> dict:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO noc_incidents (workspace_id, root_device_id, device_name, severity, category, summary, ai_diagnosis, affected_count, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        workspace_id,
        data.get("root_device_id"),
        data["device_name"],
        data.get("severity", "warning"),
        data.get("category", "router_down"),
        data["summary"],
        data.get("ai_diagnosis", ""),
        int(data.get("affected_count", 1)),
        data.get("status", "open"),
    ))
    iid = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM noc_incidents WHERE id = ?", (iid,)).fetchone()
    conn.close()
    return dict(row)


def update_incident_status(incident_id: int, status: str, workspace_id: int = 1) -> dict | None:
    conn = get_db()
    resolved_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S") if status == "resolved" else None
    conn.execute(
        "UPDATE noc_incidents SET status = ?, resolved_at = COALESCE(?, resolved_at) WHERE id = ? AND workspace_id = ?",
        (status, resolved_at, incident_id, workspace_id),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM noc_incidents WHERE id = ? AND workspace_id = ?", (incident_id, workspace_id)).fetchone()
    conn.close()
    return dict(row) if row else None


def list_approvals(status: str = None, limit: int = 50, workspace_id: int = 1) -> list:
    conn = get_db()
    q = "SELECT * FROM ai_action_approvals WHERE workspace_id = ?"
    params = [workspace_id]
    if status and status != "all":
        q += " AND status = ?"
        params.append(status)
    q += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)
    rows = conn.execute(q, params).fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        try:
            d["tool_args"] = json.loads(d.get("tool_args_json") or "{}")
        except Exception:
            d["tool_args"] = {}
        result.append(d)
    return result


def create_approval(approval_id: str, incident_id: int | None, tool_name: str, tool_args: dict, reason: str, workspace_id: int = 1) -> dict:
    conn = get_db()
    conn.execute("""
        INSERT INTO ai_action_approvals (id, workspace_id, incident_id, tool_name, tool_args_json, requested_reason, status)
        VALUES (?, ?, ?, ?, ?, ?, 'pending')
    """, (approval_id, workspace_id, incident_id, tool_name, json.dumps(tool_args), reason))
    conn.commit()
    row = conn.execute("SELECT * FROM ai_action_approvals WHERE id = ?", (approval_id,)).fetchone()
    conn.close()
    d = dict(row)
    d["tool_args"] = tool_args
    return d


def decide_approval(approval_id: str, status: str, decided_by: str, execution_result: str = "", workspace_id: int = 1) -> dict | None:
    conn = get_db()
    executed_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S") if status == "approved" else None
    conn.execute("""
        UPDATE ai_action_approvals
        SET status = ?, decided_by = ?, execution_result = ?, executed_at = COALESCE(?, executed_at)
        WHERE id = ? AND workspace_id = ?
    """, (status, decided_by, execution_result, executed_at, approval_id, workspace_id))
    conn.commit()
    row = conn.execute("SELECT * FROM ai_action_approvals WHERE id = ?", (approval_id,)).fetchone()
    conn.close()
    if not row:
        return None
    d = dict(row)
    try:
        d["tool_args"] = json.loads(d.get("tool_args_json") or "{}")
    except Exception:
        d["tool_args"] = {}
    return d


def log_audit(actor: str, event_type: str, prompt_or_event: str, tools_called: list, response_summary: str, workspace_id: int = 1):
    conn = get_db()
    conn.execute("""
        INSERT INTO ai_audit_logs (workspace_id, actor, event_type, prompt_or_event, tools_called_json, response_summary)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (workspace_id, actor, event_type, prompt_or_event, json.dumps(tools_called), response_summary))
    conn.commit()
    conn.close()


def list_audit_logs(limit: int = 50, workspace_id: int = 1) -> list:
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM ai_audit_logs WHERE workspace_id = ? ORDER BY id DESC LIMIT ?",
        (workspace_id, limit),
    ).fetchall()
    conn.close()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["tools_called"] = json.loads(d.get("tools_called_json") or "[]")
        except Exception:
            d["tools_called"] = []
        out.append(d)
    return out


def add_chat_message(role: str, content: str, tools_called: list = None, workspace_id: int = 1) -> dict:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO chat_messages (workspace_id, role, content, tools_called_json)
        VALUES (?, ?, ?, ?)
    """, (workspace_id, role, content, json.dumps(tools_called or [])))
    mid = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM chat_messages WHERE id = ?", (mid,)).fetchone()
    conn.close()
    d = dict(row)
    d["tools_called"] = tools_called or []
    return d


def list_chat_messages(limit: int = 40, workspace_id: int = 1) -> list:
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM chat_messages WHERE workspace_id = ? ORDER BY id ASC LIMIT ?",
        (workspace_id, limit),
    ).fetchall()
    conn.close()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["tools_called"] = json.loads(d.get("tools_called_json") or "[]")
        except Exception:
            d["tools_called"] = []
        out.append(d)
    return out


def _format_device(row: dict) -> dict:
    d = dict(row)
    d["ip_address"] = d.get("host", "")
    d["cpu_usage"] = d.get("cpu_load", 0)
    d["memory_usage"] = d.get("ram_usage", 0)
    return d


def list_devices(workspace_id: int = 1) -> list:
    conn = get_db()
    rows = conn.execute("SELECT * FROM devices WHERE workspace_id = ? ORDER BY id ASC", (workspace_id,)).fetchall()
    conn.close()
    return [_format_device(dict(r)) for r in rows]


def get_device(device_id: int, workspace_id: int = 1) -> dict | None:
    conn = get_db()
    row = conn.execute("SELECT * FROM devices WHERE id = ? AND workspace_id = ?", (device_id, workspace_id)).fetchone()
    conn.close()
    return _format_device(dict(row)) if row else None


def add_device(data: dict, workspace_id: int = 1) -> dict:
    conn = get_db()
    cur = conn.cursor()
    host_val = data.get("host") or data.get("ip_address") or ""
    cur.execute("""
        INSERT INTO devices (
            workspace_id, name, model, host, api_port, ssh_port, winbox_port,
            username, password, group_name, routeros_version, status, cpu_load, ram_usage, disk_usage, uptime
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        workspace_id,
        data.get("name") or f"Router-{host_val}",
        data.get("model") or "MikroTik Router",
        host_val,
        int(data.get("api_port") or 8728),
        int(data.get("ssh_port") or 22),
        int(data.get("winbox_port") or 8291),
        data.get("username") or "admin",
        data.get("password") or "",
        data.get("group_name") or "Default",
        data.get("routeros_version") or "7.x",
        data.get("status") or "online",
        int(data.get("cpu_load") or 0),
        int(data.get("ram_usage") or 0),
        int(data.get("disk_usage") or 0),
        data.get("uptime") or "-",
    ))
    did = cur.lastrowid
    conn.commit()
    conn.close()
    return get_device(did, workspace_id)


def update_device(device_id: int, data: dict, workspace_id: int = 1) -> dict | None:
    conn = get_db()
    allowed = [
        "name", "model", "host", "api_port", "ssh_port", "winbox_port",
        "username", "password", "group_name", "routeros_version", "status",
        "cpu_load", "ram_usage", "disk_usage", "uptime",
    ]
    updates = {k: v for k, v in data.items() if k in allowed and v is not None}
    if updates:
        set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
        vals = list(updates.values()) + [device_id, workspace_id]
        conn.execute(
            f"UPDATE devices SET {set_clause}, last_checked_at = CURRENT_TIMESTAMP WHERE id = ? AND workspace_id = ?",
            vals,
        )
        conn.commit()
    conn.close()
    return get_device(device_id, workspace_id)


def delete_device(device_id: int, workspace_id: int = 1) -> bool:
    conn = get_db()
    cur = conn.execute("DELETE FROM devices WHERE id = ? AND workspace_id = ?", (device_id, workspace_id))
    conn.commit()
    conn.close()
    return cur.rowcount > 0


# ── OLT & ONU Helpers ──
def list_olts(workspace_id: int = 1) -> list:
    conn = get_db()
    rows = conn.execute("SELECT * FROM olts WHERE workspace_id = ? ORDER BY id ASC", (workspace_id,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_olt(olt_id: int, workspace_id: int = 1) -> dict | None:
    conn = get_db()
    row = conn.execute("SELECT * FROM olts WHERE id = ? AND workspace_id = ?", (olt_id, workspace_id)).fetchone()
    conn.close()
    return dict(row) if row else None


def add_olt(data: dict, workspace_id: int = 1) -> dict:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO olts (workspace_id, name, vendor, host, snmp_port, snmp_community, status, sys_descr, uptime)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        workspace_id,
        data["name"],
        data.get("vendor", "hioso"),
        data["host"],
        int(data.get("snmp_port") or 161),
        data.get("snmp_community") or "public",
        data.get("status", "offline"),
        data.get("sys_descr", ""),
        data.get("uptime", "-"),
    ))
    oid = cur.lastrowid
    conn.commit()
    conn.close()
    return get_olt(oid, workspace_id)


def update_olt(olt_id: int, data: dict, workspace_id: int = 1) -> dict | None:
    conn = get_db()
    allowed = [
        "name", "vendor", "host", "snmp_port", "snmp_community",
        "status", "sys_descr", "uptime", "total_onus", "online_onus", "offline_onus", "low_rx_onus",
    ]
    updates = {k: v for k, v in data.items() if k in allowed and v is not None}
    if updates:
        set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
        vals = list(updates.values()) + [olt_id, workspace_id]
        conn.execute(
            f"UPDATE olts SET {set_clause}, last_checked_at = CURRENT_TIMESTAMP WHERE id = ? AND workspace_id = ?",
            vals,
        )
        conn.commit()
    conn.close()
    return get_olt(olt_id, workspace_id)


def delete_olt(olt_id: int, workspace_id: int = 1) -> bool:
    conn = get_db()
    conn.execute("DELETE FROM olt_onus WHERE olt_id = ?", (olt_id,))
    cur = conn.execute("DELETE FROM olts WHERE id = ? AND workspace_id = ?", (olt_id, workspace_id))
    conn.commit()
    conn.close()
    return cur.rowcount > 0


def replace_olt_onus(olt_id: int, onus: list):
    conn = get_db()
    conn.execute("DELETE FROM olt_onus WHERE olt_id = ?", (olt_id,))
    for o in onus:
        conn.execute("""
            INSERT INTO olt_onus (olt_id, sn, name, pon_port, onu_id, status, rx_power, tx_power, distance, signal_quality)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            olt_id,
            o.get("onu_sn") or o.get("sn") or "",
            o.get("description") or o.get("name") or "",
            str(o.get("pon_port", "")),
            str(o.get("onu_id", "")),
            o.get("status", "unknown"),
            o.get("rx_power"),
            o.get("tx_power"),
            o.get("distance_km") if o.get("distance_km") is not None else o.get("distance"),
            o.get("status_label") or o.get("signal_quality") or "unknown",
        ))
    conn.commit()
    conn.close()


def list_olt_onus(olt_id: int) -> list:
    conn = get_db()
    rows = conn.execute("SELECT * FROM olt_onus WHERE olt_id = ? ORDER BY pon_port, id", (olt_id,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def search_onus(query: str, limit: int = 15) -> list:
    conn = get_db()
    term = f"%{query}%"
    rows = conn.execute("""
        SELECT o.*, olts.name as olt_name, olts.vendor as olt_vendor
        FROM olt_onus o
        JOIN olts ON o.olt_id = olts.id
        WHERE o.sn LIKE ? OR o.name LIKE ? OR o.pon_port LIKE ?
        LIMIT ?
    """, (term, term, term, limit)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ── User & Auth Helpers ──
def get_user_by_username(username: str) -> dict | None:
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()
    return dict(row) if row else None


def list_users(workspace_id: int = 1) -> list:
    conn = get_db()
    rows = conn.execute(
        "SELECT id, workspace_id, username, full_name, role, is_active, created_at FROM users WHERE workspace_id = ? ORDER BY id ASC",
        (workspace_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def create_user(username: str, hashed_password: str, full_name: str, role: str = "noc", workspace_id: int = 1) -> dict:
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO users (workspace_id, username, hashed_password, full_name, role) VALUES (?, ?, ?, ?, ?)",
        (workspace_id, username, hashed_password, full_name, role),
    )
    uid = cur.lastrowid
    conn.commit()
    row = conn.execute(
        "SELECT id, workspace_id, username, full_name, role, is_active, created_at FROM users WHERE id = ?",
        (uid,),
    ).fetchone()
    conn.close()
    return dict(row)


def update_user_password(user_id: int, hashed_password: str):
    conn = get_db()
    conn.execute("UPDATE users SET hashed_password = ? WHERE id = ?", (hashed_password, user_id))
    conn.commit()
    conn.close()


def delete_user(user_id: int, workspace_id: int = 1) -> bool:
    conn = get_db()
    cur = conn.execute("DELETE FROM users WHERE id = ? AND workspace_id = ? AND username != 'admin'", (user_id, workspace_id))
    conn.commit()
    conn.close()
    return cur.rowcount > 0


# ── Config Backup & Drift Helpers ──
def get_latest_backup_for_device(device_id: int, workspace_id: int = 1) -> dict | None:
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM config_backups WHERE device_id = ? AND workspace_id = ? ORDER BY id DESC LIMIT 1",
        (device_id, workspace_id),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def add_backup(device_id: int, device_name: str, config_text: str, config_hash: str, drift_detected: bool, diff_summary: str, workspace_id: int = 1) -> dict:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO config_backups (workspace_id, device_id, device_name, config_text, config_hash, drift_detected, diff_summary)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (workspace_id, device_id, device_name, config_text, config_hash, 1 if drift_detected else 0, diff_summary))
    bid = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM config_backups WHERE id = ?", (bid,)).fetchone()
    conn.close()
    return dict(row)


def list_backups(limit: int = 50, workspace_id: int = 1) -> list:
    conn = get_db()
    rows = conn.execute(
        "SELECT id, workspace_id, device_id, device_name, config_hash, drift_detected, diff_summary, created_at FROM config_backups WHERE workspace_id = ? ORDER BY id DESC LIMIT ?",
        (workspace_id, limit),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_backup(backup_id: int, workspace_id: int = 1) -> dict | None:
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM config_backups WHERE id = ? AND workspace_id = ?",
        (backup_id, workspace_id),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


# ── Universal Monitors Helpers ──
def add_monitor_sample(monitor_id: int, latency_ms: float | None, packet_loss: int, online: bool):
    conn = get_db()
    conn.execute(
        "INSERT INTO monitor_history (monitor_id, latency_ms, packet_loss, online) VALUES (?, ?, ?, ?)",
        (monitor_id, latency_ms, int(packet_loss), 1 if online else 0),
    )
    # Keep last 150 samples per monitor
    conn.execute(
        "DELETE FROM monitor_history WHERE monitor_id = ? AND id NOT IN (SELECT id FROM monitor_history WHERE monitor_id = ? ORDER BY id DESC LIMIT 150)",
        (monitor_id, monitor_id),
    )
    conn.commit()
    conn.close()


def get_monitor_history(monitor_id: int, limit: int = 60) -> list:
    conn = get_db()
    rows = conn.execute(
        "SELECT latency_ms, packet_loss, online, created_at FROM monitor_history WHERE monitor_id = ? ORDER BY id DESC LIMIT ?",
        (monitor_id, limit),
    ).fetchall()
    conn.close()
    return [dict(r) for r in reversed(rows)]


def list_monitors(workspace_id: int = 1) -> list:
    conn = get_db()
    rows = conn.execute("SELECT * FROM monitors WHERE workspace_id = ? ORDER BY category, id ASC", (workspace_id,)).fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        hist = get_monitor_history(d["id"], limit=40)
        lat_vals = [h["latency_ms"] for h in hist if h.get("latency_ms") is not None]
        d["history"] = hist
        d["avg_ms"] = round(sum(lat_vals) / len(lat_vals), 2) if lat_vals else d.get("latency_ms")
        d["base_ms"] = round(min(lat_vals), 2) if lat_vals else d.get("latency_ms")
        d["avg_loss"] = round(sum(h.get("packet_loss", 0) for h in hist) / len(hist), 1) if hist else (d.get("packet_loss") or 0)
        result.append(d)
    return result


def get_monitor(monitor_id: int, workspace_id: int = 1) -> dict | None:
    conn = get_db()
    row = conn.execute("SELECT * FROM monitors WHERE id = ? AND workspace_id = ?", (monitor_id, workspace_id)).fetchone()
    conn.close()
    if not row:
        return None
    d = dict(row)
    hist = get_monitor_history(d["id"], limit=120)
    lat_vals = [h["latency_ms"] for h in hist if h.get("latency_ms") is not None]
    d["history"] = hist
    d["avg_ms"] = round(sum(lat_vals) / len(lat_vals), 2) if lat_vals else d.get("latency_ms")
    d["base_ms"] = round(min(lat_vals), 2) if lat_vals else d.get("latency_ms")
    d["mtr_hops"] = get_monitor_mtr_hops(d["id"])
    return d


def _to_float_ms(val) -> float | None:
    if val is None or val in ("-", "*"):
        return None
    try:
        return float(str(val).replace("ms", "").strip())
    except Exception:
        return None


def upsert_monitor_mtr_hops(monitor_id: int, hops: list):
    if not hops:
        return
    conn = get_db()
    for h in hops:
        hop_num = int(h["hop"])
        addr = h.get("address") or "*"
        hname = h.get("hostname") or ""
        cur_ms = _to_float_ms(h.get("last"))
        is_loss = addr == "*" or float(h.get("loss") or 0) >= 100.0 or cur_ms is None

        existing = conn.execute(
            "SELECT * FROM monitor_mtr_hops WHERE monitor_id = ? AND hop = ?",
            (monitor_id, hop_num),
        ).fetchone()

        if existing:
            ex = dict(existing)
            new_cnt = ex["count"] + 1
            new_loss = ex["loss_count"] + (1 if is_loss else 0)
            new_sum = ex["sum_ms"] + (cur_ms if cur_ms is not None else 0.0)
            new_min = min(ex["min_ms"], cur_ms) if (ex["min_ms"] is not None and cur_ms is not None) else (cur_ms if cur_ms is not None else ex["min_ms"])
            new_max = max(ex["max_ms"], cur_ms) if (ex["max_ms"] is not None and cur_ms is not None) else (cur_ms if cur_ms is not None else ex["max_ms"])
            prev_cur = ex["cur_ms"]
            jitter = round(abs(cur_ms - prev_cur), 2) if (cur_ms is not None and prev_cur is not None) else (ex["jitter_ms"] or 0.0)
            final_addr = addr if addr != "*" else ex["address"]
            final_hname = hname or ex.get("hostname") or ""
            conn.execute("""
                UPDATE monitor_mtr_hops
                SET address = ?, hostname = ?, count = ?, loss_count = ?, sum_ms = ?, min_ms = ?, cur_ms = ?, max_ms = ?, jitter_ms = ?, updated_at = CURRENT_TIMESTAMP
                WHERE monitor_id = ? AND hop = ?
            """, (final_addr, final_hname, new_cnt, new_loss, new_sum, new_min, cur_ms, new_max, jitter, monitor_id, hop_num))
        else:
            conn.execute("""
                INSERT INTO monitor_mtr_hops (monitor_id, hop, address, hostname, count, loss_count, sum_ms, min_ms, cur_ms, max_ms, jitter_ms)
                VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?, 0)
            """, (monitor_id, hop_num, addr, hname, 1 if is_loss else 0, cur_ms or 0.0, cur_ms, cur_ms, cur_ms))
    conn.commit()
    conn.close()


def get_monitor_mtr_hops(monitor_id: int) -> list:
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM monitor_mtr_hops WHERE monitor_id = ? ORDER BY hop ASC",
        (monitor_id,),
    ).fetchall()
    conn.close()
    out = []
    for r in rows:
        d = dict(r)
        ok_cnt = max(1, d["count"] - d["loss_count"])
        avg_v = round(d["sum_ms"] / ok_cnt, 2) if d["sum_ms"] > 0 else None
        pl_pct = round((d["loss_count"] / max(1, d["count"])) * 100.0, 1)
        out.append({
            "hop": d["hop"],
            "sent": d["count"],
            "address": d["address"],
            "hostname": d.get("hostname") or "",
            "avg": avg_v if avg_v is not None else "-",
            "best": round(d["min_ms"], 2) if d["min_ms"] is not None else "-",
            "last": round(d["cur_ms"], 2) if d["cur_ms"] is not None else "*",
            "worst": round(d["max_ms"], 2) if d["max_ms"] is not None else "-",
            "jitter": round(d["jitter_ms"] or 0.0, 2),
            "loss": pl_pct,
        })
    return out


def reset_monitor_stats(monitor_id: int):
    conn = get_db()
    conn.execute("DELETE FROM monitor_mtr_hops WHERE monitor_id = ?", (monitor_id,))
    conn.execute("DELETE FROM monitor_history WHERE monitor_id = ?", (monitor_id,))
    conn.commit()
    conn.close()


def add_monitor(data: dict, workspace_id: int = 1) -> dict:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO monitors (workspace_id, name, category, host, port, status, latency_ms, packet_loss)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        workspace_id,
        data["name"],
        data.get("category", "upstream"),
        data["host"],
        int(data.get("port") or 0),
        data.get("status", "offline"),
        data.get("latency_ms"),
        int(data.get("packet_loss") or 0),
    ))
    mid = cur.lastrowid
    conn.commit()
    conn.close()
    return get_monitor(mid, workspace_id)


def update_monitor(monitor_id: int, status: str, latency_ms: float | None, packet_loss: int, workspace_id: int = 1) -> dict | None:
    conn = get_db()
    conn.execute("""
        UPDATE monitors
        SET status = ?, latency_ms = ?, packet_loss = ?, last_checked_at = CURRENT_TIMESTAMP
        WHERE id = ? AND workspace_id = ?
    """, (status, latency_ms, packet_loss, monitor_id, workspace_id))
    conn.commit()
    conn.close()
    return get_monitor(monitor_id, workspace_id)


def delete_monitor(monitor_id: int, workspace_id: int = 1) -> bool:
    conn = get_db()
    conn.execute("DELETE FROM monitor_history WHERE monitor_id = ?", (monitor_id,))
    conn.execute("DELETE FROM monitor_mtr_hops WHERE monitor_id = ?", (monitor_id,))
    cur = conn.execute("DELETE FROM monitors WHERE id = ? AND workspace_id = ?", (monitor_id, workspace_id))
    conn.commit()
    conn.close()
    return cur.rowcount > 0
