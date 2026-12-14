#!/usr/bin/env python3
"""Panel Telegram pr.social: status grind, antrean, riwayat, saldo.
Token hanya dari env TG_BOT_TOKEN, tidak pernah ditulis ke file.
"""
import json, os, time, urllib.request, urllib.parse
from pathlib import Path

TOKEN = os.environ["TG_BOT_TOKEN"]
PRSA = os.environ.get("PRSA_TOKEN", "")
API = f"https://api.telegram.org/bot{TOKEN}"
PR_API = "https://api.pr.social/api/v1"

def pr_get(path, **params):
    params["api_token"] = PRSA
    url = f"{PR_API}{path}?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def pr_post(path, body):
    url = f"{PR_API}{path}?" + urllib.parse.urlencode({"api_token": PRSA})
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def follow_buttons():
    s = load_state()
    accts = [a for a in s.get("accounts", []) if a.get("state") == "confirmed"]
    rows = [[{"text": "Ambil Task Semua Akun Sekaligus",
              "callback_data": "takeall"}]] if accts else []
    rows += [[{"text": f"Ambil Task Follow: {a['ig']}",
               "callback_data": f"take:{a['ig']}"}] for a in accts]
    return json.dumps({"inline_keyboard": rows}) if rows else MENU
BASE = Path(__file__).parent
STATE = BASE / "state.json"
PROGRESS = Path.home() / "workspace/vsphone/pr-social-progress.md"
WALLET_STATE = Path.home() / "workspace/wallet-watch/state.json"

def call(method, **params):
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(f"{API}/{method}", data=data)
    with urllib.request.urlopen(req, timeout=35) as r:
        return json.load(r)

def load_state():
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {}

def save_state(s):
    STATE.write_text(json.dumps(s, ensure_ascii=False, indent=2))

MENU = json.dumps({"keyboard": [["Status", "Antrean"], ["Riwayat", "Saldo"]],
                   "resize_keyboard": True})

def tail(path, n=12, chars=3000):
    try:
        lines = path.read_text(errors="replace").strip().splitlines()
        return "\n".join(lines[-n:])[-chars:]
    except Exception:
        return "(belum ada data)"

def status_text():
    s = load_state()
    q = s.get("queue", {})
    cur = s.get("current", {})
    ok = s.get("success", [])
    skip = s.get("skipped", [])
    lines = [
        "PR.SOCIAL TOOLS - Unlimited Following.",
        f"Akun PR   : {s.get('pr_account', '-')}",
        f"IG Terhubung: {s.get('ig_linked', '-')}",
        f"Balance   : {s.get('balance', '-')}",
        f"Pending   : {s.get('pending_balance', '-')}",
        "",
        "--- proses pengerjaan ---",
        f"Target : {cur.get('target', '-')}",
        f"Status : {cur.get('status', s.get('grind', 'pause, nunggu device pengganti'))}",
        "Tahap  : Start -> Eksekusi -> Jeda -> Verifikasi",
        "",
        "--- ringkasan antrean ---",
        "Network    Tersedia  Pending  Approved",
        f"Instagram  {q.get('available',0):<9} {q.get('pending',0):<8} {q.get('approved',0)}",
        "",
        f"--- riwayat sukses (total: {len(ok)}) ---",
    ]
    lines += [f"OK {x}" for x in ok[-5:]] or ["(belum ada)"]
    lines.append(f"\n--- riwayat gagal / skip (total: {len(skip)}) ---")
    lines += [f"SKIP {x}" for x in skip[-5:]] or ["(belum ada)"]
    return "\n".join(lines)

def antrean_text():
    s = load_state()
    lines = ["--- ringkasan antrean ---",
             "Network    Tersedia  Pending  Approved",
             f"Instagram  {s.get('queue_available',0):<9} "
             f"{s.get('queue_pending',0):<8} {s.get('queue_approved',0)}", ""]
    for svc in s.get("services", []):
        lines.append(f"{svc['name']}: {svc['available']} order, "
                     f"{svc['slots']} slot, ${svc['reward']}/task")
    if s.get("services_at"):
        lines.append(f"\nStok per {s['services_at']} WIB")
    return "\n".join(lines)

def saldo_text():
    try:
        data = json.loads(WALLET_STATE.read_text())
        balances = data.get("balances", data)
        out = ["Saldo wallet terpantau:"]
        for wallet, coins in balances.items():
            if not isinstance(coins, dict):
                continue
            for coin, v in coins.items():
                disp = v.get("display", "0") if isinstance(v, dict) else str(v)
                if disp not in ("0", "0.0", ""):
                    out.append(f"- {wallet[:6]}…{wallet[-4:]} {coin}: {disp}")
        return "\n".join(out) if len(out) > 1 else "Semua wallet terpantau saldonya 0."
    except Exception:
        return "Data saldo belum tersedia."

def handle(msg):
    chat_id = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()
    s = load_state()
    owner = s.get("owner_chat_id")
    if owner is None and text.startswith("/start"):
        s["owner_chat_id"] = chat_id
        save_state(s)
        owner = chat_id
    if owner != chat_id:
        return
    cmd = text.lower().lstrip("/")
    if cmd.startswith("start") or cmd == "menu":
        call("sendMessage", chat_id=chat_id,
             text="Halo sayangku, panel pr.social siap. Pilih menu di bawah ya.",
             reply_markup=MENU)
    elif cmd == "status":
        call("sendMessage", chat_id=chat_id, text=status_text(), reply_markup=MENU)
    elif cmd == "antrean":
        call("sendMessage", chat_id=chat_id, text=antrean_text(),
             reply_markup=follow_buttons())
    elif cmd == "riwayat":
        st = load_state()
        ok = st.get("success", [])
        skip = st.get("skipped", [])
        lines = [f"--- riwayat sukses (total: {len(ok)}) ---"]
        lines += [f"OK {x}" for x in ok[-10:]] or ["(belum ada)"]
        lines.append(f"\n--- riwayat gagal / skip (total: {len(skip)}) ---")
        lines += [f"SKIP {x}" for x in skip[-10:]] or ["(belum ada)"]
        call("sendMessage", chat_id=chat_id, text="\n".join(lines),
             reply_markup=follow_buttons())
    elif cmd == "saldo":
        call("sendMessage", chat_id=chat_id, text=saldo_text(), reply_markup=MENU)
    else:
        call("sendMessage", chat_id=chat_id,
             text="Pilih menu di bawah ya: Status, Antrean, Riwayat, Saldo.",
             reply_markup=MENU)

def handle_callback(cb):
    chat_id = cb["message"]["chat"]["id"]
    s = load_state()
    if s.get("owner_chat_id") != chat_id:
        return
    data = cb.get("data", "")
    call("answerCallbackQuery", callback_query_id=cb["id"])
    if data == "takeall":
        accts = [a for a in s.get("accounts", []) if a.get("state") == "confirmed"]
        try:
            resp = pr_post("/getOrders", {"service_id": 1, "count": len(accts)})
        except Exception as e:
            resp = {"error": type(e).__name__}
        orders = resp.get("orders", [])
        if not orders:
            call("sendMessage", chat_id=chat_id,
                 text=f"Belum dapat task: {resp.get('error','stok kosong')}"
                      + (f", tunggu {resp['retry_after']} detik" if resp.get("retry_after") else ""),
                 reply_markup=follow_buttons())
            return
        for order in orders:
            kb = json.dumps({"inline_keyboard": [
                [{"text": "Buka Target di Instagram", "url": order["url"]}],
                [{"text": "Sudah Follow",
                  "callback_data": f"check:{order['order_id']}:{order['account']}"},
                 {"text": "Skip",
                  "callback_data": f"ignore:{order['order_id']}:{order['account']}"}],
            ]})
            call("sendMessage", chat_id=chat_id,
                 text=(f"Task buat {order['account']} (+${order.get('reward','?')})\n"
                       f"Target: {order['url']}\n"
                       "Follow pakai akun itu, lalu tekan Sudah Follow. Waktu 10 menit."),
                 reply_markup=kb)
    elif data.startswith("take:"):
        account = data.split(":", 1)[1]
        try:
            resp = pr_get("/getOrder", service_id=1, account_identity=account)
        except Exception as e:
            resp = {"error": type(e).__name__}
        order = resp.get("response")
        if not order:
            call("sendMessage", chat_id=chat_id,
                 text=f"Belum dapat task buat {account}: {resp.get('error','?')}"
                      + (f", tunggu {resp['retry_after']} detik" if resp.get("retry_after") else ""),
                 reply_markup=follow_buttons())
            return
        s["current"] = {"target": f"FOLLOW {order['url']}",
                        "status": f"menunggu eksekusi {account}"}
        save_state(s)
        kb = json.dumps({"inline_keyboard": [
            [{"text": "Buka Target di Instagram", "url": order["url"]}],
            [{"text": "Sudah Follow", "callback_data": f"check:{order['id']}:{account}"},
             {"text": "Skip", "callback_data": f"ignore:{order['id']}:{account}"}],
        ]})
        call("sendMessage", chat_id=chat_id,
             text=(f"Task buat {account} (+${order['reward']})\n"
                   f"Target: {order['url']}\n"
                   "Login pakai akun itu, follow targetnya, lalu tekan Sudah Follow. "
                   "Waktu 10 menit ya."),
             reply_markup=kb)
    elif data.startswith(("check:", "ignore:")):
        action, order_id, account = data.split(":", 2)
        try:
            resp = pr_get(f"/{action}", order_id=order_id, account_identity=account)
        except Exception as e:
            resp = {"error": type(e).__name__}
        if action == "check" and resp.get("ok"):
            s.setdefault("success", []).append(
                f"order {order_id} via {account}, {resp.get('status','ok')} +${resp.get('reward','?')}")
            s["current"] = {"target": "-", "status": "task selesai, ambil lagi"}
            save_state(s)
            text = (f"Berhasil, +${resp.get('reward')} "
                    f"({resp.get('status','ok')}). Ambil task berikutnya?")
        elif action == "ignore" and resp.get("ok"):
            text = "Task di-skip, slotnya balik ke antrean. Ambil task lain?"
        else:
            text = f"Gagal: {resp.get('error','?')}. Coba ambil task lagi."
        call("sendMessage", chat_id=chat_id, text=text, reply_markup=follow_buttons())

def main():
    try:
        call("setMyCommands", commands=json.dumps([
        {"command": "start", "description": "Buka panel"},
        {"command": "status", "description": "Status grind + akun"},
        {"command": "antrean", "description": "Ringkasan antrean task"},
        {"command": "riwayat", "description": "Riwayat grind terakhir"},
        {"command": "saldo", "description": "Saldo wallet terpantau"},
        ]))
    except Exception as e:
        print("setMyCommands gagal, lanjut:", type(e).__name__, flush=True)
    offset = 0
    while True:
        try:
            resp = call("getUpdates", offset=offset, timeout=30)
            for upd in resp.get("result", []):
                offset = upd["update_id"] + 1
                if "message" in upd:
                    handle(upd["message"])
                elif "callback_query" in upd:
                    handle_callback(upd["callback_query"])
        except Exception as e:
            print("loop error:", type(e).__name__, flush=True)
            time.sleep(5)

if __name__ == "__main__":
    main()
