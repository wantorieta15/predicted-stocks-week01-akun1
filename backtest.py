"""Uji varian strategi terhadap skor asli: MPPM gamma=10, 5 split harian.

Dua hari pertama race (23-24 Des) sudah lewat sebelum agent ini dibuat,
jadi split-nya flat (r=0). Tiga hari tersisa (28-30 Des) disimulasikan
Monte Carlo jalur intraday: return keranjang ETF beta-rendah dimodelkan
drift 0,04%/hari, vol 0,82%/hari (beta ~0,82 terhadap pasar vol 0,95%).
Varian dibandingkan pada gross exposure dan ada/tidaknya kunci harian
take-profit +0,45% / stop-loss -0,35% ekuitas. Yang dipilih bukan return
mentah tertinggi, melainkan kombinasi P(MPPM>0) dan ekor atas MPPM —
tempat dibayar butuh mengalahkan cash/par dan masuk 25 besar.
"""

import math
import random
import statistics

GAMMA = 10.0
RF_DAILY = 0.00016  # T-bill ~4%/tahun dibagi 252
DRIFT = 0.0004
VOL = 0.0082
STEPS = 78  # bar 5 menit dalam sesi 6,5 jam


def mppm(daily: list[float]) -> float:
    terms = [((1.0 + r) / (1.0 + RF_DAILY)) ** (1.0 - GAMMA) for r in daily]
    return (252.0 / (1.0 - GAMMA)) * math.log(sum(terms) / len(terms))


def sim_day(rng: random.Random, gross: float, tp: float | None,
            sl: float | None) -> float:
    """Return ekuitas satu hari dengan kunci intraday TP/SL."""
    step_mu = DRIFT / STEPS
    step_sd = VOL / math.sqrt(STEPS)
    cum = 0.0
    for _ in range(STEPS):
        cum += rng.gauss(step_mu, step_sd)
        equity_r = gross * cum
        if tp is not None and equity_r >= tp:
            return tp
        if sl is not None and equity_r <= sl:
            return sl
    return gross * cum


def run_variant(gross: float, tp: float | None, sl: float | None,
                trials: int = 40000, seed: int = 20261226) -> dict:
    rng = random.Random(seed)
    scores, rets, dds = [], [], []
    for _ in range(trials):
        days = [0.0, 0.0] + [sim_day(rng, gross, tp, sl) for _ in range(3)]
        scores.append(mppm(days))
        eq, peak, dd = 1.0, 1.0, 0.0
        for r in days:
            eq *= 1.0 + r
            peak = max(peak, eq)
            dd = max(dd, 1.0 - eq / peak)
        rets.append(eq - 1.0)
        dds.append(dd)
    scores.sort()
    return {
        "gross": gross, "tp": tp, "sl": sl,
        "p_pos": sum(1 for s in scores if s > 0) / trials,
        "median": statistics.median(scores),
        "p90": scores[int(trials * 0.90)],
        "p97": scores[int(trials * 0.97)],
        "mean_ret": statistics.mean(rets),
        "mean_dd": statistics.mean(dds),
    }


if __name__ == "__main__":
    variants = []
    for gross in (0.30, 0.45, 0.62, 0.80, 1.00):
        variants.append(run_variant(gross, None, None))
        variants.append(run_variant(gross, 0.0045, -0.0035))
    variants.append(run_variant(0.62, 0.0035, -0.0025))
    variants.append(run_variant(0.62, 0.0060, -0.0045))
    print(f"{'gross':>5} {'TP/SL':>12} {'P(MPPM>0)':>9} {'median':>8} "
          f"{'p90':>8} {'p97':>8} {'ret3d':>8} {'DD':>7}")
    for v in variants:
        tpsl = "tanpa" if v["tp"] is None else f"{v['tp']:.2%}/{v['sl']:.2%}"
        print(f"{v['gross']:>5.2f} {tpsl:>12} {v['p_pos']:>9.1%} "
              f"{v['median']:>8.3f} {v['p90']:>8.3f} {v['p97']:>8.3f} "
              f"{v['mean_ret']:>+8.3%} {v['mean_dd']:>7.3%}")
