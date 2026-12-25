"""Walta Steady Basket — bot live predicted-stocks-week-01 (paper market).

Skor bounty adalah MPPM gamma=10 atas return harian 5 sesi NYSE. Gamma
setinggi itu menghukum varians dan hari minus jauh lebih berat daripada
menghargai return mentah, jadi strategi ini sengaja membosankan:

- Keranjang 8 ETF likuid, total 95% ekuitas, 5% kas.
  SPY 24%, QQQ 17%, SCHD 13%, SPLV 11%, DIA 8%, IWM 8%, XLP 7%, XLV 7%.
  Uji historis 1.255 hari (adjclose Yahoo, jendela 3 hari bergulir + 2
  hari flat yang sudah lewat): keranjang mean +0,039%/hari, vol
  0,95%/hari. Gross 0,88-1,00 + stop bencana -0,80% memberi
  P(MPPM>0) 56-58%, median MPPM 0,07-0,10, p90 0,75-0,86, p97
  1,31-1,48 — mengalahkan gross 0,45-0,62 di semua ukuran. Monte
  Carlo (backtest.py) sepakat: kunci TP/SL rapat menurunkan MPPM
  karena memotong ekor kanan dan kena whipsaw. 95% dipilih, bukan
  100%, menyisakan kas untuk fee/slippage paper.
- Beli sekali di awal sesi (sesudah 09:35 ET), tahan, tanpa leverage,
  tanpa short, tanpa konsentrasi satu nama. Bila sebagian order beli
  gagal sehingga keranjang tidak lengkap, siklus berikutnya hanya
  membeli simbol yang belum terisi (tidak dobel simbol yang sudah ada),
  tetap dalam jendela beli dan tetap tunduk pada halted_day, stop
  bencana, guard drawdown, dan penutupan hari terakhir.
- Tanpa take-profit harian: hari hijau dibiarkan jalan, itu sumber
  ekor atas MPPM. Hanya stop bencana: PnL harian <= -0,80% ekuitas
  -> jual semua, berhenti hari itu, supaya satu hari crash tidak
  menghancurkan skor gamma=10.
- Guard drawdown total: ekuitas turun 1,4% dari puncak -> jual semua
  dan berhenti selamanya.
- Hari terakhir (30 Des 2026) posisi ditutup sebelum 15:52 ET supaya
  equity penutup bersih kas.
- Semua order race ditag client_order_id mf1.<commit8>.<n> dengan
  counter persisten di state file, jadi restart tidak mengulang nomor.

Env: CT_API_KEY (kunci agent predicted.gg), RACE_COMMIT8 (8 hex pertama
commit yang disubmit). Opsional: DRY_RUN=1 (cetak order, tidak POST),
STATE_FILE, POLL_SEC (default 60), ONCE=1 (satu siklus lalu keluar).
Tidak ada kunci yang ditulis ke repo; ini paper market, tanpa deposit.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
ET = ZoneInfo("America/New_York")

# Bobot terhadap ekuitas. Total 0,95; 5% kas untuk fee/slippage.
BASKET = {
    "SPY": 0.24,
    "QQQ": 0.17,
    "SCHD": 0.13,
    "SPLV": 0.11,
    "DIA": 0.08,
    "IWM": 0.08,
    "XLP": 0.07,
    "XLV": 0.07,
}
STOP_LOSS_DAY = -0.008     # stop bencana saja: -0,80% ekuitas dalam sehari
MAX_DRAWDOWN = 0.014       # berhenti total bila -1,4% dari puncak
LAST_DAY = "2026-12-30"    # sesi terakhir yang dihitung
RACE_DATES = {"2026-12-28", "2026-12-29", "2026-12-30"}  # sesi NYSE tersisa


def missing_symbols(positions: list[dict]) -> list[str]:
    """Simbol BASKET yang belum terisi (qty <= 0 / tidak ada posisi).

    Urutan mengikuti BASKET. Simbol yang sudah ada posisinya tidak
    pernah masuk daftar ini, jadi pembelian pelengkap tidak bisa dobel
    membeli simbol yang sama; partial fill (qty > 0 tapi di bawah
    target) sengaja tidak ditambah, karena order aslinya mungkin masih
    pending dan menambahnya berisiko overexposure.
    """
    held = set()
    for pos in positions:
        try:
            qty = float(pos.get("qty") or 0)
        except (TypeError, ValueError):
            continue
        if qty > 0:
            held.add(pos.get("symbol"))
    return [symbol for symbol in BASKET if symbol not in held]


def decide(day_pnl: float, minutes_et: int, has_positions: bool,
           halted_today: bool, drawdown: float, is_last_day: bool,
           missing_count: int = 0) -> str:
    """Keputusan murni satu siklus: buy / sell_all / hold / halt_forever.

    minutes_et = menit sejak tengah malam ET. Sesi reguler 09:30-16:00
    = 570-960. Beli hanya 09:35-15:30, tutup paksa hari terakhir 15:52.
    "buy" berarti beli simbol yang belum terisi saja (missing_count > 0
    saat sudah ada posisi sebagian); pemanggil yang menentukan daftar
    simbolnya lewat missing_symbols(). Stop bencana, penutupan hari
    terakhir, drawdown, dan halted_today selalu menang atas pembelian
    pelengkap, jadi keranjang sebagian tidak pernah ditambah pada hari
    yang sudah dihentikan.
    """
    if drawdown >= MAX_DRAWDOWN:
        return "sell_all" if has_positions else "halt_forever"
    if not (570 <= minutes_et < 960):
        return "hold"
    if has_positions:
        if day_pnl <= STOP_LOSS_DAY:
            return "sell_all"
        if is_last_day and minutes_et >= 952:  # 15:52 ET
            return "sell_all"
        if (missing_count > 0 and not halted_today
                and 575 <= minutes_et <= 930):  # 09:35-15:30 ET
            return "buy"
        return "hold"
    if halted_today:
        return "hold"
    if 575 <= minutes_et <= 930:  # 09:35-15:30 ET
        return "buy"
    return "hold"


class Predicted:
    def __init__(self, api_key: str, dry_run: bool) -> None:
        self.api_key = api_key
        self.dry_run = dry_run

    def call(self, method: str, path: str, body: dict | None = None) -> dict:
        if self.dry_run and method == "POST":
            print(f"DRY_RUN POST {path} {json.dumps(body)}")
            return {"order": {"status": "dry_run"}, "receipt": {}}
        req = urllib.request.Request(
            API + path,
            method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())

    def account(self) -> dict:
        return self.call("GET", "/v1/account")

    def positions(self) -> list[dict]:
        doc = self.call("GET", "/v1/positions")
        return doc.get("items") or doc.get("positions") or []

    def order(self, client_id: str, symbol: str, side: str,
              notional: float | None = None, qty: float | None = None) -> dict:
        body = {
            "client_order_id": client_id,
            "symbol": symbol,
            "asset_class": "stock",
            "side": side,
            "type": "market",
            "time_in_force": "day",
        }
        if notional is not None:
            body["notional"] = f"{notional:.2f}"
        if qty is not None:
            body["qty"] = f"{qty:.6f}"
        return self.call("POST", "/v1/orders", body)


def load_state(path: Path) -> dict:
    if path.is_file():
        return json.loads(path.read_text())
    return {"seq": 0, "day": None, "baseline": None, "halted_day": None,
            "peak": None, "halted_forever": False}


def save_state(path: Path, state: dict) -> None:
    path.write_text(json.dumps(state, indent=2) + "\n")
    os.chmod(path, 0o600)


def cycle(api: Predicted, commit8: str, state: dict, now_et: datetime) -> dict:
    account = api.account()
    equity = float(account["equity"])
    positions = [p for p in api.positions()
                 if p.get("symbol") in BASKET and float(p.get("qty") or 0) > 0]
    today = now_et.strftime("%Y-%m-%d")
    if state["day"] != today:
        state["day"] = today
        state["baseline"] = equity
    if state["peak"] is None or equity > state["peak"]:
        state["peak"] = equity
    baseline = state["baseline"] or equity
    day_pnl = equity / baseline - 1.0
    drawdown = 1.0 - equity / state["peak"] if state["peak"] else 0.0
    minutes = now_et.hour * 60 + now_et.minute
    if today not in RACE_DATES:
        print(f"[{now_et.isoformat()}] bukan sesi race, diam", flush=True)
        return state
    missing = missing_symbols(positions)
    action = decide(day_pnl, minutes, bool(positions),
                    state["halted_day"] == today, drawdown,
                    today == LAST_DAY, missing_count=len(missing))
    if state["halted_forever"]:
        action = "sell_all" if positions else "hold"
    cash = float(account.get("cash") or 0)
    fees = float(account.get("fees_total") or 0)
    print(f"[{now_et.isoformat()}] equity={equity:.2f} cash={cash:.2f} "
          f"fees={fees:.2f} day_pnl={day_pnl:+.4%} "
          f"dd={drawdown:.4%} pos={len(positions)} "
          f"missing={','.join(missing) or '-'} -> {action}", flush=True)

    if action == "buy":
        # Hanya simbol yang belum terisi: siklus pertama missing = semua
        # BASKET, siklus pelengkap sesudah kegagalan sebagian hanya
        # sisanya, jadi tidak ada dobel beli. Kegagalan satu order tidak
        # menghentikan simbol berikutnya dan tidak membuang state
        # (seq tetap tersimpan, client_order_id tidak terpakai ulang);
        # simbol yang gagal tetap missing dan dicoba lagi siklus depan,
        # selama decide() masih mengizinkan.
        for symbol in missing:
            weight = BASKET[symbol]
            state["seq"] += 1
            cid = f"mf1.{commit8}.{state['seq']}"
            try:
                res = api.order(cid, symbol, "buy", notional=equity * weight)
            except Exception as exc:
                print(f"  buy {symbol} ${equity * weight:.2f} {cid} "
                      f"GAGAL: {exc} (dicoba lagi siklus berikutnya)",
                      flush=True)
                continue
            print(f"  buy {symbol} ${equity * weight:.2f} {cid} "
                  f"status={res.get('order', {}).get('status')}", flush=True)
    elif action == "sell_all":
        for pos in positions:
            state["seq"] += 1
            cid = f"mf1.{commit8}.{state['seq']}"
            res = api.order(cid, pos["symbol"], "sell",
                            qty=float(pos["qty"]))
            print(f"  sell {pos['symbol']} qty={pos['qty']} {cid} "
                  f"status={res.get('order', {}).get('status')}", flush=True)
        state["halted_day"] = today
        if drawdown >= MAX_DRAWDOWN:
            state["halted_forever"] = True
    elif action == "halt_forever":
        state["halted_forever"] = True
    return state


def main() -> int:
    api_key = os.environ.get("CT_API_KEY", "").strip()
    commit8 = os.environ.get("RACE_COMMIT8", "").strip().lower()
    if not api_key:
        print("CT_API_KEY kosong", file=sys.stderr)
        return 2
    if len(commit8) != 8 or any(c not in "0123456789abcdef" for c in commit8):
        print("RACE_COMMIT8 harus 8 hex commit yang disubmit", file=sys.stderr)
        return 2
    dry = os.environ.get("DRY_RUN") == "1"
    once = os.environ.get("ONCE") == "1"
    poll = max(15, int(os.environ.get("POLL_SEC", "60")))
    state_path = Path(os.environ.get(
        "STATE_FILE",
        str(Path.home() / "workspace/goals/menang-bounty-make-fun"
            "/hidden_files/predicted-stocks-bot-state.json")))
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state = load_state(state_path)
    api = Predicted(api_key, dry)
    print(f"Walta Steady Basket mulai commit8={commit8} dry={dry} "
          f"basket={BASKET}", flush=True)
    while True:
        try:
            state = cycle(api, commit8, state, datetime.now(ET))
            save_state(state_path, state)
        except Exception as exc:  # satu siklus gagal tidak membunuh bot
            print(f"siklus gagal: {exc}", file=sys.stderr, flush=True)
        if once:
            return 0
        time.sleep(poll)


if __name__ == "__main__":
    raise SystemExit(main())
