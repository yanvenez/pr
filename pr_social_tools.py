import requests
import time
import json
import os
from datetime import datetime
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.live import Live
from rich.layout import Layout
from rich.text import Text

# ==========================================
# KONFIGURASI
# ==========================================
BASE_URL = "https://api.pr.social/api/v1"
CONFIG_FILE = "config.json"

# Baca token dari config
if not os.path.exists(CONFIG_FILE):
    print(f"Buat file {CONFIG_FILE} dulu bos, isinya:")
    print('{"api_token": "prsa_API_KEY_KAMU"}')
    exit()

with open(CONFIG_FILE, "r") as f:
    config = json.load(f)
    API_TOKEN = config.get("api_token")

if not API_TOKEN:
    print("API token tidak ditemukan di config.json")
    exit()

HEADERS = {"Content-Type": "application/json"}
PARAMS = {"api_token": API_TOKEN}

console = Console()

# State global untuk UI
state = {
    "balance": 0.0,
    "pending": 0,
    "approved": 0,
    "sukses_log": [],
    "gagal_log": [],
    "total_sukses": 0,
    "total_gagal": 0,
    "status": "Idle",
    "target": "-",
    "tahap": "-"
}

# ==========================================
# FUNGSI API
# ==========================================
def api_call(method, endpoint, data=None):
    url = f"{BASE_URL}{endpoint}"
    try:
        if method.upper() == "GET":
            r = requests.get(url, params=PARAMS, headers=HEADERS, timeout=30)
        else:
            r = requests.post(url, params=PARAMS, json=data, headers=HEADERS, timeout=30)
        
        if r.status_code != 200:
            return {"error": f"HTTP {r.status_code}", "detail": r.text}
        
        res = r.json()
        if res.get("error"):
            return res # Return error dari API
        return res
    except Exception as e:
        return {"error": "network_error", "detail": str(e)}

# ==========================================
# LOGIKA UTAMA
# ==========================================
def get_services():
    """Mengambil daftar layanan (Instagram Follow, dll)"""
    res = api_call("GET", "/services")
    if res.get("error"):
        return []
    return res.get("services", [])

def add_accounts(platform, usernames):
    """Mendaftarkan akun ke API key"""
    res = api_call("POST", "/accounts/add", {
        "platform": platform,
        "usernames": usernames
    })
    return res

def get_orders(service_id, usernames):
    """Mengambil order (tugas) secara batch"""
    res = api_call("POST", "/getOrders", {
        "service_id": service_id,
        "account_identity": usernames # Atau usernames, sesuaikan dengan dokumentasi
    })
    return res

def report_completion(service_id, order_id, account_identity):
    """Melaporkan tugas selesai"""
    res = api_call("POST", "/report", {
        "service_id": service_id,
        "reports": [
            {
                "order_id": order_id,
                "account_identity": account_identity,
                "status": "completed" # Atau sukses
            }
        ]
    })
    return res

# ==========================================
# TAMPILAN UI (MIRIP SCREENSHOT)
# ==========================================
def build_layout():
    layout = Layout()
    
    header = Panel(
        Text(f"SERENA SALL - PR.Social Tools, Unlimited Following.\n"
             f"Akun PR: {API_TOKEN[:10]}... | Balance: ${state['balance']:.4f}",
             style="bold cyan"),
        title="[bold cyan]SERENA SALL[/bold cyan]",
        border_style="cyan"
    )
    
    proses = Panel(
        Text(f"Target: {state['target']}\n"
             f"Status: {state['status']}\n"
             f"Tahap: {state['tahap']}"),
        title="[bold yellow]Proses Pengerjaan[/bold yellow]",
        border_style="yellow"
    )
    
    antrean_table = Table(show_header=True, header_style="bold magenta")
    antrean_table.add_column("Network", style="cyan")
    antrean_table.add_column("Tersedia", justify="right")
    antrean_table.add_column("Pending", justify="right")
    antrean_table.add_column("Approved", justify="right")
    antrean_table.add_row("Instagram", str(state.get("pending", 0)), str(state.get("approved", 0)), str(state.get("approved", 0)))
    
    antrean = Panel(antrean_table, title="[bold magenta]Ringkasan Antrean[/bold magenta]", border_style="magenta")
    
    sukses_text = "\n".join([f"[green]{log}[/green]" for log in state["sukses_log"][-5:]]) or "[dim]Belum ada[/dim]"
    sukses = Panel(sukses_text, title=f"[bold green]Riwayat Sukses (Total: {state['total_sukses']})[/bold green]", border_style="green")
    
    gagal_text = "\n".join([f"[red]{log}[/red]" for log in state["gagal_log"][-5:]]) or "[dim]Belum ada[/dim]"
    gagal = Panel(gagal_text, title=f"[bold red]Riwayat Gagal (Total: {state['total_gagal']})[/bold red]", border_style="red")
    
    layout.split_column(
        Layout(header, size=3),
        Layout(proses, size=5),
        Layout(antrean, size=5),
        Layout(sukses, size=7),
        Layout(gagal, size=7)
    )
    return layout

def add_log(status, message):
    timestamp = datetime.now().strftime("%H:%M:%S")
    log = f"[{timestamp}] {status} {message}"
    if status == "OK":
        state["sukses_log"].append(log)
        state["total_sukses"] += 1
    else:
        state["gagal_log"].append(log)
        state["total_gagal"] += 1
    # Batasi log agar tidak menumpuk
    if len(state["sukses_log"]) > 20: state["sukses_log"].pop(0)
    if len(state["gagal_log"]) > 20: state["gagal_log"].pop(0)

# ==========================================
# MAIN LOOP
# ==========================================
def main():
    console.print("[bold cyan]Memulai SERENA SALL PR.Social Tools...[/bold cyan]")
    
    # 1. Ambil Layanan
    state["status"] = "Mengambil daftar layanan..."
    services = get_services()
    if not services:
        console.print("[red]Gagal mengambil layanan. Cek API Key atau koneksi.[/red]")
        return
    
    # Cari layanan Instagram Follow
    ig_follow_service = next((s for s in services if s.get("platform") == "instagram" and "follow" in s.get("name", "").lower()), None)
    if not ig_follow_service:
        console.print("[red]Layanan Instagram Follow tidak ditemukan.[/red]")
        return
    
    service_id = ig_follow_service["service_id"]
    state["target"] = ig_follow_service["name"]
    console.print(f"[green]Layanan ditemukan: {ig_follow_service['name']} (ID: {service_id})[/green]")
    
    # 2. Daftarkan Akun (Contoh: masukkan username Instagram kamu di sini)
    my_ig_accounts = ["my_account_1", "my_account_2"] # Ganti dengan akun IG kamu
    state["status"] = "Mendaftarkan akun..."
    add_res = add_accounts("instagram", my_ig_accounts)
    console.print(f"[cyan]Status akun: {add_res}[/cyan]")
    
    # 3. Loop Ambil Order & Kerjakan
    with Live(build_layout(), refresh_per_second=1) as live:
        while True:
            state["status"] = "Mengambil order..."
            state["tahap"] = "GetOrders"
            live.update(build_layout())
            
            # Ambil order secara batch
            orders_res = get_orders(service_id, my_ig_accounts)
            
            if orders_res.get("error"):
                error_msg = orders_res.get("error")
                if error_msg == "empty":
                    add_log("SKIP", "Semua slot terisi (empty)")
                    time.sleep(10)
                    continue
                elif error_msg == "flood":
                    wait = orders_res.get("retry_after", 60)
                    add_log("SKIP", f"Flood, tunggu {wait}s")
                    time.sleep(wait)
                    continue
                else:
                    add_log("SKIP", f"Error: {error_msg}")
                    time.sleep(5)
                    continue
            
            orders = orders_res.get("orders", [])
            if not orders:
                add_log("SKIP", "Tidak ada order baru")
                time.sleep(5)
                continue
            
            # Proses setiap order
            for order in orders:
                target_user = order.get("target_username") or order.get("target")
                order_id = order.get("order_id")
                account = order.get("account_identity")
                
                state["target"] = f"@{target_user}"
                state["status"] = "Mengerjakan..."
                state["tahap"] = "Eksekusi"
                live.update(build_layout())
                
                # --- DI SINI TEMPAT EKSEKUSI FOLLOW ---
                # Kamu harus mengimplementasikan fungsi follow Instagram di sini
                # Misalnya pakai browser automation (Playwright) atau private API IG
                # Untuk demo, kita anggap sukses
                success = True # Ganti dengan logika eksekusi kamu
                
                if success:
                    # Laporkan sukses
                    report_res = report_completion(service_id, order_id, account)
                    if report_res.get("ok"):
                        add_log("OK", f"@{target_user} Terverifikasi queued +$0.0020")
                    else:
                        add_log("SKIP", f"@{target_user} Gagal report: {report_res.get('error')}")
                else:
                    add_log("SKIP", f"@{target_user} Gagal eksekusi")
                
                live.update(build_layout())
                time.sleep(5) # Jeda antar aksi
            
            time.sleep(5) # Jeda antar batch

if __name__ == "__main__":
    main()
