import socket
import subprocess
import time
import re
from typing import Optional, Dict, Any, List

try:
    import routeros_api
except ImportError:
    routeros_api = None

try:
    import paramiko
except ImportError:
    paramiko = None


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


def search_pppoe_on_router(
    host: str,
    port: int,
    username: str,
    password: str,
    query: str,
    limit: int = 10,
) -> List[Dict[str, Any]]:
    """Search PPPoE active sessions & secrets matching query (name, address, caller-id, comment)."""
    q = (query or "").strip().lower()
    if not q:
        return []
    pool, _ = _connect_pool(host, port, username, password)
    if not pool:
        return []
    try:
        api = pool.get_api()
        active_list: List[dict] = api.get_resource("/ppp/active").get()
        secret_list: List[dict] = api.get_resource("/ppp/secret").get()

        active_map = {(a.get("name") or "").lower(): a for a in active_list}
        results = []
        seen = set()

        for s in secret_list:
            name = s.get("name") or ""
            comment = s.get("comment") or ""
            caller = s.get("caller-id") or ""
            act = active_map.get(name.lower())
            addr = (act or {}).get("address") or s.get("remote-address") or ""
            act_caller = (act or {}).get("caller-id") or caller

            if q in name.lower() or q in comment.lower() or q in act_caller.lower() or q in addr.lower():
                seen.add(name.lower())
                results.append({
                    "username": name,
                    "online": bool(act),
                    "ip_address": addr or "-",
                    "uptime": (act or {}).get("uptime") or "-",
                    "caller_id": act_caller or "-",
                    "profile": s.get("profile") or "-",
                    "disabled": s.get("disabled") == "true",
                    "comment": comment,
                    "last_logged_out": s.get("last-logged-out") or "-",
                })
                if len(results) >= limit:
                    break

        if len(results) < limit:
            for a in active_list:
                name = a.get("name") or ""
                if name.lower() in seen:
                    continue
                addr = a.get("address") or ""
                caller = a.get("caller-id") or ""
                if q in name.lower() or q in addr.lower() or q in caller.lower():
                    results.append({
                        "username": name,
                        "online": True,
                        "ip_address": addr or "-",
                        "uptime": a.get("uptime") or "-",
                        "caller_id": caller or "-",
                        "profile": "-",
                        "disabled": False,
                        "comment": "",
                        "last_logged_out": "-",
                    })
                    if len(results) >= limit:
                        break
        return results
    except Exception:
        return []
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


def export_router_config(
    host: str,
    ssh_port: int = 22,
    username: str = "admin",
    password: str = "",
    timeout: float = 15.0,
) -> tuple[Optional[str], Optional[str]]:
    """Export RouterOS configuration via SSH /export."""
    if not paramiko:
        return None, "paramiko tidak tersedia"
    client = None
    try:
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        client.connect(
            hostname=host,
            port=int(ssh_port or 22),
            username=username or "admin",
            password=password or "",
            timeout=timeout,
            look_for_keys=False,
            allow_agent=False,
        )
        _, stdout, stderr = client.exec_command("/export terse", timeout=timeout)
        out = stdout.read().decode("utf-8", errors="ignore").strip()
        err = stderr.read().decode("utf-8", errors="ignore").strip()
        if not out and err:
            return None, err
        return out, None
    except Exception as exc:
        return None, str(exc).strip() or type(exc).__name__
    finally:
        if client:
            try:
                client.close()
            except Exception:
                pass


def probe_universal_target(host: str, port: int = 0) -> Dict[str, Any]:
    """Probe any host via TCP port (if port > 0) or ICMP Ping (if port == 0)."""
    target = (host or "").strip()
    if not target:
        return {"online": False, "latency_ms": None, "packet_loss": 100}

    if int(port or 0) > 0:
        start = time.perf_counter()
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(2.5)
                ok = s.connect_ex((target, int(port))) == 0
            lat = round((time.perf_counter() - start) * 1000, 1) if ok else None
            return {"online": ok, "latency_ms": lat, "packet_loss": 0 if ok else 100}
        except Exception:
            return {"online": False, "latency_ms": None, "packet_loss": 100}

    # ICMP Ping
    try:
        proc = subprocess.run(
            ["ping", "-c", "3", "-W", "2", target],
            capture_output=True,
            text=True,
            timeout=8,
        )
        out = proc.stdout or ""
        loss_m = re.search(r"(\d+(?:\.\d+)?)%\s*packet loss", out)
        loss = int(float(loss_m.group(1))) if loss_m else (0 if proc.returncode == 0 else 100)
        lat_m = re.search(r"(?:rtt|round-trip)[^=]*=\s*[\d.]+/([\d.]+)/", out)
        lat = round(float(lat_m.group(1)), 1) if lat_m else None
        return {"online": proc.returncode == 0 or loss < 100, "latency_ms": lat, "packet_loss": loss}
    except Exception:
        return {"online": False, "latency_ms": None, "packet_loss": 100}


_rdns_cache: Dict[str, str] = {}


def resolve_rdns(ip: str) -> str:
    """Fast cached reverse DNS lookup for an IP address."""
    addr = (ip or "").strip()
    if not addr or addr == "*" or not re.match(r"^\d+\.\d+\.\d+\.\d+$", addr):
        return ""
    if addr in _rdns_cache:
        return _rdns_cache[addr]
    old_to = socket.getdefaulttimeout()
    try:
        socket.setdefaulttimeout(0.8)
        host, _, _ = socket.gethostbyaddr(addr)
        _rdns_cache[addr] = host
        return host
    except Exception:
        _rdns_cache[addr] = ""
        return ""
    finally:
        socket.setdefaulttimeout(old_to)


def run_mtr_probe(
    target: str,
    count: int = 3,
    router: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run MTR / Traceroute either from a MikroTik router (/tool/traceroute) or local NOC server."""
    tgt = (target or "").strip()
    if not tgt:
        return {"ok": False, "error": "Target IP/Domain wajib diisi", "hops": []}

    # 1. Run directly from MikroTik Router via RouterOS API
    if router:
        pool, err = _connect_pool(
            router["host"], router.get("api_port", 8728), router.get("username", "admin"), router.get("password", "")
        )
        if not pool:
            return {"ok": False, "error": err or "Gagal konek ke RouterOS API", "hops": []}
        try:
            api = pool.get_api()
            raw_hops = api.get_resource("/tool").call(
                "traceroute",
                {"address": tgt, "count": str(max(1, min(5, int(count)))), "use-dns": "no"},
            )
            # MikroTik streams incremental snapshots per probe count; keep only the latest snapshot
            hop_map: Dict[str, dict] = {}
            hop_order: List[str] = []
            cur_idx = 0
            last_sent_seen = 0
            for h in raw_hops:
                hid = h.get("id") or h.get(".id")
                sent_val = int(h.get("sent") or 1)
                if hid:
                    key = str(hid)
                else:
                    if sent_val > last_sent_seen and cur_idx > 0:
                        cur_idx = 0
                    cur_idx += 1
                    last_sent_seen = sent_val
                    key = str(cur_idx)
                if key not in hop_map:
                    hop_order.append(key)
                hop_map[key] = h

            hops = []
            for idx, key in enumerate(hop_order, start=1):
                h = hop_map[key]
                best_raw = h.get("best")
                worst_raw = h.get("worst")
                try:
                    jitter_v = round(max(0.0, (float(worst_raw) - float(best_raw)) / 2.0), 2) if (best_raw and worst_raw) else None
                except Exception:
                    jitter_v = None
                addr_s = h.get("address") or "*"
                hops.append({
                    "hop": idx,
                    "address": addr_s,
                    "hostname": resolve_rdns(addr_s),
                    "loss": float(str(h.get("loss") or "0").replace("%", "")) if h.get("loss") is not None else 0.0,
                    "sent": int(h.get("sent") or count),
                    "last": h.get("last") or "-",
                    "avg": h.get("avg") or "-",
                    "best": best_raw or "-",
                    "worst": worst_raw or "-",
                    "jitter": jitter_v,
                })
            return {"ok": True, "source": f"Router: {router['name']}", "target": tgt, "hops": hops}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "hops": []}
        finally:
            try:
                pool.disconnect()
            except Exception:
                pass

    # 2. Run from local NOC server using mtr -r -n
    try:
        c = str(max(1, min(10, int(count))))
        proc = subprocess.run(
            ["mtr", "-r", "-n", "-c", c, tgt],
            capture_output=True,
            text=True,
            timeout=20,
        )
        hops = []
        for line in (proc.stdout or "").splitlines():
            m = re.match(r"^\s*(\d+)\.\|\-\-\s+(\S+)\s+([\d.]+)%\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", line)
            if m:
                avg_v = float(m.group(6))
                best_v = float(m.group(7))
                worst_v = float(m.group(8))
                jitter_v = round(max(0.0, (worst_v - best_v) / 2.0), 2)
                addr_s = m.group(2)
                hops.append({
                    "hop": int(m.group(1)),
                    "address": addr_s,
                    "hostname": resolve_rdns(addr_s),
                    "loss": float(m.group(3)),
                    "sent": int(m.group(4)),
                    "last": float(m.group(5)),
                    "avg": avg_v,
                    "best": best_v,
                    "worst": worst_v,
                    "jitter": jitter_v,
                })
        if hops:
            return {"ok": True, "source": "Server NOC (MTR)", "target": tgt, "hops": hops}
        return {"ok": False, "error": (proc.stderr or "MTR tidak menghasilkan hop").strip(), "hops": []}
    except FileNotFoundError:
        return {"ok": False, "error": "Binary mtr belum terinstall di server", "hops": []}
    except Exception as exc:
        return {"ok": False, "error": str(exc).strip() or type(exc).__name__, "hops": []}

