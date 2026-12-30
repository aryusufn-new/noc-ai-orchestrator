import socket
import re
from typing import Optional, Dict, Any, List

try:
    import routeros_api
except ImportError:
    routeros_api = None


def test_tcp_port(host: str, port: int, timeout: float = 1.5) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            return s.connect_ex((host, int(port))) == 0
    except Exception:
        return False


def probe_router(host: str, api_port: int = 8728, ssh_port: int = 22, winbox_port: int = 8291) -> Dict[str, Any]:
    api_ok = test_tcp_port(host, api_port)
    ssh_ok = test_tcp_port(host, ssh_port)
    winbox_ok = test_tcp_port(host, winbox_port)
    return {
        "online": api_ok or ssh_ok or winbox_ok,
        "api_port": api_ok,
        "ssh_port": ssh_ok,
        "winbox_port": winbox_ok,
    }


def _format_uptime(raw_uptime: str) -> str:
    if not raw_uptime:
        return "0 mnt"
    weeks = re.search(r"(\d+)w", raw_uptime)
    days = re.search(r"(\d+)d", raw_uptime)
    hours = re.search(r"(\d+)h", raw_uptime)
    mins = re.search(r"(\d+)m", raw_uptime)
    total_days = (int(weeks.group(1)) * 7 if weeks else 0) + (int(days.group(1)) if days else 0)
    parts = []
    if total_days:
        parts.append(f"{total_days} hari")
    if hours:
        parts.append(f"{int(hours.group(1))} jam")
    if mins:
        parts.append(f"{int(mins.group(1))} mnt")
    return " ".join(parts) if parts else raw_uptime


def _connect_pool(host: str, port: int, username: str, password: str):
    if not routeros_api or not host:
        return None, "library routeros_api tidak tersedia atau host kosong"
    last_err = None
    attempts = [
        {"plaintext": True, "use_ssl": False},
        {"plaintext": False, "use_ssl": False},
        {"plaintext": True, "use_ssl": True},
    ]
    for opt in attempts:
        try:
            pool = routeros_api.RouterOsApiPool(
                host,
                username=username or "admin",
                password=password or "",
                port=int(port or 8728),
                plaintext_login=opt["plaintext"],
                use_ssl=opt["use_ssl"],
                ssl_verify=False,
            )
            pool.get_api()
            return pool, None
        except Exception as exc:
            last_err = str(exc)
    return None, last_err


def fetch_mikrotik_resource_detailed(
    host: str,
    port: int = 8728,
    username: str = "admin",
    password: str = "",
) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
    pool, err = _connect_pool(host, port, username, password)
    if not pool:
        return None, err

    try:
        api = pool.get_api()
        res_list = api.get_resource("/system/resource").get()
        if not res_list:
            return None, "Data /system/resource kosong"
        res = res_list[0]

        identity_name = None
        try:
            id_list = api.get_resource("/system/identity").get()
            if id_list:
                identity_name = id_list[0].get("name")
        except Exception:
            pass

        total_mem = int(res.get("total-memory") or 0)
        free_mem = int(res.get("free-memory") or 0)
        ram_pct = round(((total_mem - free_mem) / total_mem) * 100) if total_mem > 0 else 0

        total_hdd = int(res.get("total-hdd-space") or 0)
        free_hdd = int(res.get("free-hdd-space") or 0)
        disk_pct = round(((total_hdd - free_hdd) / total_hdd) * 100) if total_hdd > 0 else 0

        board_name = res.get("board-name") or res.get("platform") or "MikroTik Router"
        return {
            "model": board_name,
            "board_name": board_name,
            "routeros_version": res.get("version", "7.x"),
            "uptime": _format_uptime(res.get("uptime", "")),
            "cpu_load": int(res.get("cpu-load") or 0),
            "ram_usage": max(0, min(100, ram_pct)),
            "disk_usage": max(0, min(100, disk_pct)),
            "identity": identity_name,
        }, None
    except Exception as exc:
        return None, str(exc)
    finally:
        try:
            pool.disconnect()
        except Exception:
            pass


def find_pppoe_active_on_router(
    host: str,
    port: int,
    username: str,
    password: str,
    pppoe_user: str,
) -> Optional[Dict[str, Any]]:
    pool, _ = _connect_pool(host, port, username, password)
    if not pool:
        return None
    try:
        api = pool.get_api()
        active: List[dict] = api.get_resource("/ppp/active").get()
        for item in active:
            if (item.get("name") or "").lower() == pppoe_user.lower():
                return item
        return None
    except Exception:
        return None
    finally:
        try:
            pool.disconnect()
        except Exception:
            pass


def kick_pppoe_on_router(
    host: str,
    port: int,
    username: str,
    password: str,
    pppoe_user: str,
) -> tuple[bool, str]:
    pool, err = _connect_pool(host, port, username, password)
    if not pool:
        return False, err or "Koneksi API gagal"
    try:
        api = pool.get_api()
        res = api.get_resource("/ppp/active")
        active = res.get()
        matched = [item for item in active if (item.get("name") or "").lower() == pppoe_user.lower()]
        if not matched:
            return False, f"User PPPoE '{pppoe_user}' tidak sedang aktif di router ini"
        for item in matched:
            res.remove(id=item["id"])
        return True, f"Berhasil kick {len(matched)} sesi aktif PPPoE '{pppoe_user}'"
    except Exception as exc:
        return False, str(exc)
    finally:
        try:
            pool.disconnect()
        except Exception:
            pass

