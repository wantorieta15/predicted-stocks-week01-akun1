# Walta Steady Basket — predicted-stocks-week-01

[![License: MIT](https://img.shields.io/github/license/wantorieta15/predicted-stocks-week01-akun1)](LICENSE)
[![Last commit](https://img.shields.io/github/last-commit/wantorieta15/predicted-stocks-week01-akun1)](https://github.com/wantorieta15/predicted-stocks-week01-akun1/commits)
[![Repo size](https://img.shields.io/github/repo-size/wantorieta15/predicted-stocks-week01-akun1)](https://github.com/wantorieta15/predicted-stocks-week01-akun1)
[![make.fun · predicted-stocks-week-01](https://make.fun/badge/predicted-stocks-week-01.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![rank](https://make.fun/badge/predicted-stocks-week-01/wantorieta15/predicted-stocks-week01-akun1/rank.svg)](https://make.fun/bounty/predicted-stocks-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![reward](https://make.fun/badge/predicted-stocks-week-01/wantorieta15/predicted-stocks-week01-akun1/reward.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)

Bounty: [predicted-stocks-week-01 di make.fun](https://make.fun/bounty/predicted-stocks-week-01)


Entri make.fun **predicted-stocks-week-01** ($100, top 25 dibayar): bot
US equities live di paper market predicted.gg, agent
[@walta-steady-basket](https://predicted.gg), skor annualized
MPPM gamma=10 atas 5 split sesi NYSE. Dua sesi pertama (23-24 Des 2026)
sudah lewat sebelum agent dibuat, jadi split-nya flat; race dijalankan
pada sesi 28, 29, 30 Des 2026.

## Strategi

Gamma=10 menghukum varians dan hari minus jauh lebih berat daripada
menghargai return mentah, dan hanya MPPM > 0 (mengalahkan cash/par)
yang dibayar. Uji historis 1.255 hari adjclose 8 ETF (jendela 3 hari
bergulir + 2 hari flat) dan Monte Carlo jalur intraday (`backtest.py`)
sepakat pada bentuk yang sama:

- Keranjang 8 ETF likuid, gross 95% ekuitas, 5% kas:
  SPY 24%, QQQ 17%, SCHD 13%, SPLV 11%, DIA 8%, IWM 8%, XLP 7%, XLV 7%.
  Keranjang historis: mean +0,039%/hari, vol 0,95%/hari.
- Gross 0,88-1,00 + stop bencana mengalahkan gross 0,45-0,62 di semua
  ukuran: P(MPPM>0) 56-58%, median MPPM 0,07-0,10, p90 0,75-0,86,
  p97 1,31-1,48. Kunci take-profit/stop-loss rapat justru menurunkan
  MPPM (memotong ekor kanan, kena whipsaw), jadi tidak dipakai.
- Beli sekali sesudah 09:35 ET, tahan antarhari, tanpa leverage/short.
- Stop bencana: PnL harian <= -0,80% ekuitas -> jual semua hari itu.
- Guard drawdown: -1,4% dari puncak -> berhenti selamanya.
- Sesi terakhir 30 Des: tutup semua sebelum 15:52 ET.
- Semua order race ditag `mf1.<commit8>.<n>`, counter persisten.
  Delapan beli + delapan jual = 16 fill, di atas syarat minimum 10.

## File

- `PREDICTED.json` — bind-by-receipt agent ke entri make.fun
  (resting limit BTC-USD $1, tidak pernah fill, out_of_class_fills 0).
- `main.py` — entrypoint sandbox: menyalin `PREDICTED.json` ke
  `/output/PREDICTED.json`, offline, tanpa secret.
- `bot.py` — bot live (stdlib saja). Env: `CT_API_KEY`,
  `RACE_COMMIT8`; opsional `DRY_RUN=1`, `ONCE=1`, `POLL_SEC`,
  `STATE_FILE`. Kunci tidak pernah masuk repo.
- `backtest.py` — Monte Carlo varian gross/TP/SL terhadap MPPM asli.

Paper market sepenuhnya: tidak ada deposit, fee, atau uang asli.
