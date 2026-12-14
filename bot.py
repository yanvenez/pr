#!/usr/bin/env python3
"""Panel Telegram pr.social + auto-follow Instagram (instagrapi) - Termux Edition"""
import json, os, time, threading, random, urllib.request, urllib.parse, urllib.error
from pathlib import Path

# ==========================================
# TOKEN & KONFIG (BACA DARI CONFIG.JSON)
# ==========================================
BASE = Path(__file__).parent
STATE = BASE / "state.json"
SESSIONS = BASE / "sessions"; SESSIONS.mkdir(exist_ok=True)
CONFIG = BASE / "config.json"

def read_config():
    try: return json.loads(CONFIG.read_text())
    except Exception: return {}

_cfg = read_config()

# Ambil token dari config.json ATAU dari environment variable
TOKEN = os.environ.get("TG_BOT_TOKEN") or _cfg.get("tg_bot_token")
if not TOKEN:
    raise SystemExit("FATAL: Isi 'tg_bot_token' di config.json!")

PRSA = os.environ.get("PRSA_TOKEN") or _cfg.get("prsa_token") or _cfg.get("api_token", "")
if not PRSA:
    print("WARNING: 'prsa_token' kosong di config.json. API PR.Social tidak akan jalan.")

API    = f"https://api.telegram.org/bot{TOKEN}"
PR_API = "https://api.pr.social/api/v1"
UA     = "Mozilla/5.0 (Linux; Android 13; SM-S908B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"

# ==========================================
# STATE
# ==========================================
def load_state():
    try: return json.loads(STATE.read_text())
    except Exception: return {}

def save_state(s):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, ensure_ascii=False, indent=2))
    tmp.replace(STATE)

def set_current(**kw):
    s = load_state(); s.setdefault("current", {}).update(kw); save_state(s)

def log_event(kind, msg):
    s = load_state()
    key = "success" if kind == "OK" else "skipped"
    s.setdefault(key, []).append(f"{time.strftime('%H:%M:%S')} {msg}")
    s[key] = s[key][-80:]
    save_state(s)
    print(f"[{kind}] {msg}", flush=True)

# ==========================================
# PR.SOCIAL API
# ==========================================
def _req(url, data=None):
    headers = {"User-Agent": UA}
    if data is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(data).encode()
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"error": f"http_{e.code}", "detail": e.read().decode(errors="replace")}
    except Exception as e:
        return {"error": type(e).__name__, "detail": str(e)}

def pr_get(path, **params):
    params["api_token"] = PRSA
    return _req(f"{PR_API}{path}?" + urllib.parse.urlencode(params))

def pr_post(path, body):
    url = f"{PR_API}{path}?" + urllib.parse.urlencode({"api_token": PRSA})
    return _req(url, body)

def order_id(o):    return o.get("order_id") or o.get("id")
def order_target(o):
    url = o.get("url") or ""
    if "instagram.com" in url:
        return url.rstrip("/").split("/")[-1].split("?")[0]
    return o.get("target") or o.get("username") or ""

# ==========================================
# INSTAGRAM (instagrapi)
# ==========================================
from instagrapi import Client
from instagrapi.exceptions import ChallengeRequired, RateLimitError, UserNotFound

_ig_cache = {}

class IGAccount:
    def __init__(self, username):
        self.username = username
        self.path = SESSIONS / f"{username}.json"
        self.client = Client()
        # Jeda 5-15 detik antar aksi biar aman (karena pakai IP HP)
        self.client.delay_range = [5, 15] 
        if self.path.exists():
            try: self.client.load_settings(self.path)
            except Exception: pass

    def set_proxy(self, proxy_url):
        if proxy_url:
            self.client.set_proxy(proxy_url)

    def login_password(self, password):
        self.client.login(self.username, password)
        self.client.dump_settings(self.path)

    def login_sessionid(self, sessionid):
        self.client.login_by_sessionid(sessionid)
        self.client.dump_settings(self.path)

    def follow(self, target):
        uid = self.client.user_id_from_username(target)
        return self.client.user_follow(uid)

def get_ig(username):
    if username not in _ig_cache:
        _ig_cache[username] = IGAccount(username)
    return _ig_cache[username]

# ==========================================
# TELEGRAM HELPER
# ==========================================
def call(method, **params):
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(f"{API}/{method}", data=data)
    try:
        with urllib.request.urlopen(req, timeout=35) as r:
            return json.load(r)
    except Exception as e:
        print("TG error:", method, e, flush=True)
        return {"ok": False}

MENU = json.dumps({
    "keyboard": [["Status", "Riwayat"], ["Akun IG", "Auto Grind"]],
    "resize_keyboard": True
})

# ==========================================
# AUTO-GRIND THREAD
# ==========================================
_grind_thread = None
_grind_stop = threading.Event()

def grind_loop(chat_id):
    log_event("OK", "Auto-grind dimulai")
    while not _grind_stop.is_set():
        s = load_state()
        accounts = [a for a in s.get("accounts", []) if a.get("state") == "confirmed"]
        if not accounts:
            time.sleep(15); continue

        for acct in accounts:
            if _grind_stop.is_set(): break
            ig_user = acct["ig"]
            proxy   = acct.get("proxy") or s.get("default_proxy")

            try:
                ig = get_ig(ig_user)
                ig.set_proxy(proxy)
            except Exception as e:
                log_event("SKIP", f"{ig_user} init error: {type(e).__name__}")
                continue

            resp = pr_post("/getOrders", {"service_id": 1, "account_identity": ig_user, "count": 1})
            orders = resp.get("orders") or []
            if not orders:
                err = resp.get("error", "empty")
                log_event("SKIP", f"{ig_user} ambil order: {err}")
                time.sleep(int(resp.get("retry_after", 10)) if err == "flood" else 10)
                continue

            order  = orders[0]
            oid    = order_id(order)
            target = order_target(order)
            reward = order.get("reward", "?")
            set_current(target=f"@{target}", status=f"follow via {ig_user}", tahap="Eksekusi")

            try:
                ig.follow(target)
            except ChallengeRequired:
                log_event("SKIP", f"{ig_user} CHALLENGE — login ulang manual")
                acct["state"] = "challenge"; save_state(s); continue
            except RateLimitError:
                log_event("SKIP", f"{ig_user} IG rate limit, tidur 5 menit")
                time.sleep(300); continue
            except UserNotFound:
                log_event("SKIP", f"@{target} tidak ada di IG"); continue
            except Exception as e:
                log_event("SKIP", f"{ig_user} follow @{target}: {type(e).__name__}"); continue

            chk = pr_get("/check", order_id=oid, account_identity=ig_user)
            if chk.get("ok"):
                log_event("OK", f"@{target} via {ig_user} +${chk.get('reward', reward)}")
            else:
                log_event("SKIP", f"report {oid}: {chk.get('error','?')}")

            set_current(target="-", status="jeda antar task", tahap="Jeda")
            time.sleep(random.randint(15, 30)) # Jeda agak lama biar aman
        time.sleep(5)

    set_current(target="-", status="grind berhenti", tahap="-")
    call("sendMessage", chat_id=chat_id, text="🛑 Auto-grind berhenti.")

def start_grind(chat_id):
    global _grind_thread
    if _grind_thread and _grind_thread.is_alive():
        return False
    _grind_stop.clear()
    _grind_thread = threading.Thread(target=grind_loop, args=(chat_id,), daemon=True)
    _grind_thread.start()
    return True

def stop_grind():
    _grind_stop.set()

# ==========================================
# TEXT BUILDERS & HANDLERS
# ==========================================
def status_text():
    s = load_state(); cur = s.get("current", {})
    ok = s.get("success", []); skip = s.get("skipped", [])
    return "\n".join([
        "PR.SOCIAL TOOLS - Termux Edition",
        f"IG Linked : {s.get('ig_linked','-')}",
        f"Grind     : {'ON 🟢' if s.get('grind_on') else 'OFF 🔴'}",
        "",
        "--- proses ---",
        f"Target : {cur.get('target','-')}",
        f"Status : {cur.get('status','-')}",
        "",
        f"--- sukses (total {len(ok)}) ---",
        *[f"OK {x}" for x in ok[-3:]] or ["(belum ada)"],
        f"--- gagal (total {len(skip)}) ---",
        *[f"SKIP {x}" for x in skip[-3:]] or ["(belum ada)"],
    ])

def ig_text():
    s = load_state()
    rows = ["Daftar akun IG:"]
    for a in s.get("accounts", []):
        rows.append(f"- @{a['ig']} [{a.get('state','?')}]")
    if len(rows) == 1: rows.append("(kosong)")
    rows += ["", "Tambah: /addig", "Hapus: /delig <username>"]
    return "\n".join(rows)

def handle(msg):
    chat_id = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()
    s = load_state()

    if s.get("owner_chat_id") is None and text.startswith("/start"):
        s["owner_chat_id"] = chat_id; save_state(s)
    if s.get("owner_chat_id") != chat_id:
        return

    pending = s.get("pending")
    if pending and not text.startswith("/"):
        if pending.get("action") == "addig":
            s["pending"] = None; save_state(s)
            try:
                if raw_count := text.count(":"):
                    if "sessionid:" in text.lower():
                        uname, sid = text.split(":", 1)
                        sid = sid.replace("sessionid:", "", 1).strip()
                        ig = IGAccount(uname.strip().lstrip("@"))
                        ig.login_sessionid(sid)
                    else:
                        uname, pwd = text.split(":", 1)
                        ig = IGAccount(uname.strip().lstrip("@"))
                        ig.login_password(pwd.strip())
                ig.client.get_timeline_feed() # Validasi
            except Exception as e:
                call("sendMessage", chat_id=chat_id, text=f"❌ Login gagal: {type(e).__name__}: {e}")
                return

            s = load_state()
            accts = [a for a in s.get("accounts", []) if a["ig"] != ig.username]
            accts.append({"ig": ig.username, "state": "confirmed"})
            s["accounts"] = accts
            s["ig_linked"] = ", ".join(a["ig"] for a in accts)
            save_state(s)
            _ig_cache[ig.username] = ig
            call("sendMessage", chat_id=chat_id, text=f"✅ @{ig.username} login sukses!", reply_markup=MENU)
            return

    cmd = text.lower().lstrip("/").split()[0] if text else ""

    if cmd in ("start", "menu"):
        call("sendMessage", chat_id=chat_id, text="Panel pr.social siap. Pilih menu.", reply_markup=MENU)
    elif cmd == "status":
        call("sendMessage", chat_id=chat_id, text=status_text(), reply_markup=MENU)
    elif cmd == "riwayat":
        st = load_state()
        lines = [f"Sukses ({len(st.get('success',[]))}):"] + (st.get("success", [])[-10:] or ["-"])
        lines += [f"\nGagal ({len(st.get('skipped',[]))}):"] + (st.get("skipped", [])[-10:] or ["-"])
        call("sendMessage", chat_id=chat_id, text="\n".join(lines), reply_markup=MENU)
    elif cmd in ("ig", "akun"):
        call("sendMessage", chat_id=chat_id, text=ig_text(), reply_markup=MENU)
    elif cmd == "addig":
        s["pending"] = {"action": "addig"}; save_state(s)
        call("sendMessage", chat_id=chat_id, text="Kirim format:\n1) `username:password`\n2) `username:sessionid:XXXX`", parse_mode="Markdown")
    elif cmd == "delig":
        parts = text.split(maxsplit=1)
        if len(parts) < 2: return
        uname = parts[1].strip().lstrip("@")
        s["accounts"] = [a for a in s.get("accounts", []) if a["ig"] != uname]
        save_state(s)
        try: (SESSIONS / f"{uname}.json").unlink()
        except Exception: pass
        call("sendMessage", chat_id=chat_id, text=f"🗑️ @{uname} dihapus.", reply_markup=MENU)
    elif cmd == "grind":
        arg = text.split(maxsplit=1)[1].lower() if len(text.split()) > 1 else ""
        if arg == "on":
            if start_grind(chat_id):
                s["grind_on"] = True; save_state(s)
                call("sendMessage", chat_id=chat_id, text="▶️ Auto-grind ON.", reply_markup=MENU)
            else:
                call("sendMessage", chat_id=chat_id, text="Grind sudah jalan.")
        elif arg == "off":
            stop_grind(); s["grind_on"] = False; save_state(s)
            call("sendMessage", chat_id=chat_id, text="⏹️ Auto-grind OFF.", reply_markup=MENU)
        else:
            call("sendMessage", chat_id=chat_id, text="Pakai: /grind on  atau  /grind off")
    elif cmd == "cancel":
        s["pending"] = None; save_state(s)
        call("sendMessage", chat_id=chat_id, text="Dibatalkan.", reply_markup=MENU)

# ==========================================
# MAIN LOOP
# ==========================================
def main():
    try:
        call("setMyCommands", commands=json.dumps([
            {"command": "start",  "description": "Buka panel"},
            {"command": "status", "description": "Status grind"},
            {"command": "addig",  "description": "Tambah akun IG"},
            {"command": "ig",     "description": "List akun IG"},
            {"command": "grind",  "description": "/grind on|off"},
        ]))
    except Exception: pass

    offset = 0
    print("Bot berjalan...")
    while True:
        try:
            resp = call("getUpdates", offset=offset, timeout=30)
            for upd in resp.get("result", []):
                offset = upd["update_id"] + 1
                if "message" in upd: handle(upd["message"])
        except Exception as e:
            print("loop error:", e, flush=True)
            time.sleep(5)

if __name__ == "__main__":
    main()
