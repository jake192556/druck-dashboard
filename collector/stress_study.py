"""
스트레스 게이지 검증 (학습 1999~2018 / 검증 2019~)
==================================================
아래 규칙은 결과를 보기 전에 고정했다. 결과를 보고 바꾸지 않는다.

가설
  H1 역발상: 스트레스가 높을수록 이후 6개월 SPY 수익률이 높다 (순위상관 > 0).
  H2 위험:   스트레스 상위 20% 주는 하위 20% 주보다 이후 3개월 안에 −10% 이상 하락을 더 자주 겪는다.
  H3 공포 후 반전: '최근 8주 안에 스트레스 X 이상'이면서 '반전 조건'이 나온 주는
               아무 때나 산 것보다 이후 6개월 수익률이 좋다.
     후보 (총 9개, 학습 기간에서만 하나 고름)
       X ∈ {70, 80, 90}
       반전 조건 ∈ {없음(공포만), 스트레스 4주 −10점 이상 하락, 순유동성 13주 증가}
     선택 기준: 학습 기간 신호 주 ≥ 20개 중 '이후 6개월 평균 − 전체 평균'이 가장 큰 것.

통과 기준 (검증 기간 2019~에서 한 번만 평가)
  게이지(위험 수준 표시):  H2가 검증 기간에도 성립.
  반전 신호(앱에 신호로 표시): 선택된 H3 규칙이 검증 기간에서
     ① 이후 6개월 평균 > 검증 기간 전체 평균, ② 상승 확률 ≥ 전체 상승 확률, ③ 서로 다른 구간 ≥ 2회.
  하나라도 실패하면 신호로 표시하지 않는다.

실행: python collector/stress_study.py            (Actions, 실제 데이터)
      python collector/stress_study.py --sample   (형식 점검)
"""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect  # noqa: E402
import engine  # noqa: E402
import stress  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "backtest"
TRAIN = ("1999-01-01", "2018-12-31")
TEST_START = "2019-01-01"
GRID_X = [70, 80, 90]
GRID_TURN = ["none", "receding", "liquidity"]
TURN_LABEL = {"none": "공포만", "receding": "스트레스 4주 −10점 이상 하락", "liquidity": "순유동성 13주 증가"}


# ---------------------------------------------------------------- data
def load(sample: bool):
    if sample:
        fred, px, _ = collect.load_sample()
        rng = np.random.default_rng(3)
        idx = px.index
        vix = pd.Series(18 * np.exp(np.cumsum(rng.normal(0, 0.05, len(idx))) * 0.3), index=idx).clip(9, 80)
        px = px.copy()
        px["^VIX"] = vix
        px["^VIX3M"] = vix * rng.uniform(0.9, 1.15, len(idx))
        fred = dict(fred)
        fred["BAA10Y"] = pd.Series(2 + np.cumsum(rng.normal(0, 0.02, len(idx))), index=idx).clip(1, 6)
        wk = pd.date_range(idx[0], idx[-1], freq="W-FRI")
        fred["STLFSI4"] = pd.Series(np.cumsum(rng.normal(0, 0.1, len(wk))), index=wk)
        fred["NFCI"] = pd.Series(np.cumsum(rng.normal(0, 0.05, len(wk))) - 0.4, index=wk)
        # 샘플은 기간이 짧아 최소 이력 조건을 낮춘다
        stress.MIN_HISTORY_WEEKS = 52
        return fred, px
    fred = {}
    for sid in list(stress.STRESS_FRED_LAGS) + ["WALCL", "WTREGEN", "RRPONTSYD"]:
        try:
            fred[sid] = collect.fetch_fred(sid, start="1986-01-01")
            print(f"  FRED {sid}: {fred[sid].index[0].date()} ~ {fred[sid].index[-1].date()}", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"  FRED {sid} 실패: {e}", flush=True)
    px = collect.fetch_prices(stress.STRESS_PX, budget_end=time.time() + 300, period="max")
    for t in stress.STRESS_PX:
        s = px[t].dropna() if t in px else pd.Series(dtype=float)
        print(f"  {t}: {s.index[0].date() if len(s) else '-'} ~ {s.index[-1].date() if len(s) else '-'}", flush=True)
    return fred, px


def add_forward(df: pd.DataFrame, spy: pd.Series) -> pd.DataFrame:
    pos = spy.index.searchsorted(df.index, side="right")  # 금요일 다음 거래일 = 진입
    for name, h in (("3m", 63), ("6m", 126)):
        f, w, end = [], [], []
        for i0 in pos:
            i1 = i0 + h
            if i1 < len(spy):
                f.append(spy.iloc[i1] / spy.iloc[i0] - 1)
                w.append(spy.iloc[i0:i1 + 1].min() / spy.iloc[i0] - 1)
                end.append(spy.index[i1])
            else:
                f.append(np.nan); w.append(np.nan); end.append(pd.NaT)
        df[f"fwd_{name}"] = f
        df[f"worst_{name}"] = w
        df[f"end_{name}"] = end
    return df


def liquidity_turn(fred: dict, index: pd.DatetimeIndex) -> pd.Series:
    lagged = {k: pd.Series(v.values, index=v.index + pd.Timedelta(days=2)) for k, v in fred.items()
              if k in ("WALCL", "WTREGEN", "RRPONTSYD")}
    nl = engine.net_liquidity(lagged)
    if nl is None:
        return pd.Series(False, index=index)
    chg = nl - nl.shift(13)
    return (chg.reindex(chg.index.union(index)).ffill().reindex(index) > 0).fillna(False)


# ---------------------------------------------------------------- stats
def spearman(a, b):
    m = pd.concat([a, b], axis=1).dropna()
    n = len(m)
    if n < 8:
        return {"rho": None, "n": n, "t": None}
    rho = float(m.iloc[:, 0].rank().corr(m.iloc[:, 1].rank()))
    t = rho * math.sqrt((n - 2) / max(1e-12, 1 - rho ** 2))
    return {"rho": round(rho, 3), "n": n, "t": round(t, 2)}


def episodes(mask: pd.Series, gap: int = 4) -> int:
    idx = np.flatnonzero(mask.values)
    if len(idx) == 0:
        return 0
    return int(1 + np.sum(np.diff(idx) > gap))


def summarize(g: pd.DataFrame) -> dict:
    f6, f3, w3 = g["fwd_6m"].dropna(), g["fwd_3m"].dropna(), g["worst_3m"].dropna()
    return {
        "weeks": int(len(g)),
        "mean_3m": None if f3.empty else round(f3.mean() * 100, 2),
        "mean_6m": None if f6.empty else round(f6.mean() * 100, 2),
        "hit_6m": None if f6.empty else round((f6 > 0).mean() * 100, 1),
        "worst3m_mean": None if w3.empty else round(w3.mean() * 100, 2),
        "dd10_rate": None if w3.empty else round((w3 <= -0.10).mean() * 100, 1),
    }


def signal(df: pd.DataFrame, x: int, turn: str) -> pd.Series:
    fear = df["peak8"] >= x
    if turn == "none":
        return fear & (df["score"] >= x)
    if turn == "receding":
        return fear & (df["chg4"] <= -10)
    return fear & df["liq_turn"]


def quintile_table(d: pd.DataFrame) -> list:
    q = pd.qcut(d["score"].rank(method="first"), 5, labels=["Q1 낮음", "Q2", "Q3", "Q4", "Q5 높음"])
    rows = []
    for lab in ["Q1 낮음", "Q2", "Q3", "Q4", "Q5 높음"]:
        g = d[q == lab]
        r = summarize(g)
        r["bucket"] = f"{lab} [{int(g['score'].min())}~{int(g['score'].max())}]"
        rows.append(r)
    return rows


def zone_table(d: pd.DataFrame) -> list:
    rows = []
    for lo, hi, lab in ((0, 40, "낮음 0~40"), (40, 60, "보통 40~60"), (60, 80, "높음 60~80"), (80, 101, "극단 80~100")):
        g = d[(d["score"] >= lo) & (d["score"] < hi)]
        r = summarize(g)
        r["bucket"] = lab
        rows.append(r)
    return rows


# ---------------------------------------------------------------- main
def main():
    sample = "--sample" in sys.argv
    OUT.mkdir(exist_ok=True)
    fred, px = load(sample)
    spy = px["SPY"].dropna()
    df = stress.stress_frame(fred, px).dropna(subset=["score"])
    df["liq_turn"] = liquidity_turn(fred, df.index)
    df = add_forward(df, spy)
    df.drop(columns=[c for c in df.columns if c.startswith("end_")]).to_csv(OUT / "stress_weekly.csv", float_format="%.4f")

    train_start, train_end = TRAIN
    test_start = TEST_START
    if sample:
        cut = df.index[int(len(df) * 0.6)]
        train_start, train_end, test_start = str(df.index[0].date()), str(cut.date()), str((cut + pd.Timedelta(days=1)).date())
    # 학습: 이후 수익률 창이 학습 기간 안에서 끝나는 주만 (검증 기간 정보 누설 방지)
    train = df[(df.index >= train_start) & (df["end_6m"] <= pd.Timestamp(train_end))]
    test = df[(df.index >= test_start)].dropna(subset=["fwd_3m"])
    print(f"  학습 {len(train)}주 · 검증 {len(test)}주 · 첫 점수 {df.index[0].date()}", flush=True)

    res = {"meta": {"sample": sample, "train": [train_start, train_end], "test_start": test_start,
                    "first_score": str(df.index[0].date()), "last": str(df.index[-1].date()),
                    "components_avg": round(float(df["n"].mean()), 2)}}

    # H1 (6개월, 26주 간격 비겹침) / H2
    for name, d in (("train", train), ("test", test)):
        res[f"h1_{name}"] = spearman(d["score"].iloc[::26], d["fwd_6m"].iloc[::26])
        res[f"h1_{name}_overlap"] = spearman(d["score"], d["fwd_6m"])
        res[f"quint_{name}"] = quintile_table(d)
        res[f"zones_{name}"] = zone_table(d)
        res[f"all_{name}"] = summarize(d)

    def h2(d):
        q = res[f"quint_{d}"]
        return q[-1]["dd10_rate"] is not None and q[0]["dd10_rate"] is not None and q[-1]["dd10_rate"] > q[0]["dd10_rate"]
    res["h2_train_holds"] = bool(h2("train"))
    res["h2_test_holds"] = bool(h2("test"))

    # H3: 학습 기간에서만 고름
    base_train = train["fwd_6m"].mean()
    grid = []
    for x in GRID_X:
        for turn in GRID_TURN:
            m = signal(train, x, turn)
            g = train[m]
            row = {"x": x, "turn": turn, "label": f"스트레스 ≥{x} + {TURN_LABEL[turn]}", **summarize(g),
                   "episodes": episodes(m)}
            row["excess_6m"] = None if g["fwd_6m"].dropna().empty else round((g["fwd_6m"].mean() - base_train) * 100, 2)
            grid.append(row)
    eligible = [g for g in grid if g["weeks"] >= 20 and g["excess_6m"] is not None]
    chosen = max(eligible, key=lambda g: g["excess_6m"]) if eligible else None
    res["h3_grid_train"] = grid
    res["h3_chosen"] = chosen

    if chosen:
        m = signal(test, chosen["x"], chosen["turn"])
        g = test[m].dropna(subset=["fwd_6m"])
        all6 = test.dropna(subset=["fwd_6m"])
        t = {**summarize(g), "episodes": episodes(m.reindex(test.index, fill_value=False)),
             "dates": [d.strftime("%Y-%m-%d") for d in test.index[m]][:60]}
        base = summarize(all6)
        t["pass_mean"] = bool(t["mean_6m"] is not None and base["mean_6m"] is not None and t["mean_6m"] > base["mean_6m"])
        t["pass_hit"] = bool(t["hit_6m"] is not None and base["hit_6m"] is not None and t["hit_6m"] >= base["hit_6m"])
        t["pass_episodes"] = t["episodes"] >= 2
        t["passed"] = t["pass_mean"] and t["pass_hit"] and t["pass_episodes"]
        res["h3_test"] = t
        res["h3_test_baseline"] = base
        # 참고: 같은 X에서 '공포만' 규칙의 검증 결과 (선택과 무관, 비교용)
        mf = signal(test, chosen["x"], "none")
        res["h3_test_fear_only"] = {**summarize(test[mf].dropna(subset=["fwd_6m"])), "episodes": episodes(mf)}
    res["gauge_passed"] = res["h2_test_holds"]
    res["signal_passed"] = bool(res.get("h3_test", {}).get("passed"))

    (OUT / "stress_study.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), "utf-8")
    (OUT / "STRESS_STUDY.md").write_text(report(res), "utf-8")
    write_context(res)
    print((OUT / "STRESS_STUDY.md").read_text("utf-8"))


def write_context(res: dict) -> None:
    """앱 화면용: 구간별 과거 결과(학습/검증)와 판정."""
    if res["meta"]["sample"]:
        return
    pick = lambda rows: {r["bucket"].split()[0]: {k: r[k] for k in ("weeks", "mean_6m", "hit_6m", "dd10_rate")} for r in rows}
    t = res.get("h3_test", {})
    ctx = {
        "train": res["meta"]["train"], "test_start": res["meta"]["test_start"], "last": res["meta"]["last"],
        "zones_train": pick(res["zones_train"]), "zones_test": pick(res["zones_test"]),
        "all_train": res["all_train"], "all_test": res["all_test"],
        "h1_train": res["h1_train"], "h1_test": res["h1_test"],
        "gauge_passed": res["gauge_passed"],
        # 사전 기준은 통과했어도, 학습 기간 초과수익이 음수면 신호로 쓰지 않는다 (아래 이유 표시)
        "signal_shown": bool(res["signal_passed"] and (res.get("h3_chosen") or {}).get("excess_6m", -1) > 0),
        "signal_note": None if not res.get("h3_chosen") else
            f"'{res['h3_chosen']['label']}' 규칙은 학습 기간 {res['h3_chosen']['excess_6m']:+}%p, "
            f"검증 기간 {(t.get('mean_6m') or 0) - (res.get('h3_test_baseline', {}).get('mean_6m') or 0):+.2f}%p로 "
            "신호로 쓸 근거가 부족합니다.",
        "report_url": "https://github.com/jake192556/druck-dashboard/blob/main/backtest/STRESS_STUDY.md",
    }
    (ROOT / "docs" / "data" / "stress_context.json").write_text(json.dumps(ctx, ensure_ascii=False, indent=1), "utf-8")


def _f(v, s=""):
    return "–" if v is None else f"{v}{s}"


def _table(rows):
    L = ["| 구간 | 주수 | 3개월 평균 | 6개월 평균 | 6개월 상승확률 | 3개월 내 최악 평균 | −10% 이상 하락 빈도 |",
         "|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['bucket']} | {r['weeks']} | {_f(r['mean_3m'], '%')} | {_f(r['mean_6m'], '%')} | "
                 f"{_f(r['hit_6m'], '%')} | {_f(r['worst3m_mean'], '%')} | {_f(r['dd10_rate'], '%')} |")
    return "\n".join(L)


def report(r) -> str:
    m = r["meta"]
    L = ["# 스트레스 게이지 검증", ""]
    if m["sample"]:
        L += ["> ⚠️ 샘플(가짜) 데이터 형식 점검. 숫자 의미 없음.", ""]
    L += [f"- 학습 {m['train'][0]} ~ {m['train'][1]} · 검증 {m['test_start']} ~ {m['last']}",
          f"- 평균 지표 수 {m['components_avg']} / 6 · 백분위는 과거 값만 사용 (최소 5년)",
          "- 규칙·후보·통과 기준은 결과를 보기 전에 고정 (stress_study.py 상단)", "",
          "## 결론", "",
          f"- 게이지(위험 수준 표시): **{'통과' if r['gauge_passed'] else '불통과'}** — H2 학습 {'성립' if r['h2_train_holds'] else '불성립'}, 검증 {'성립' if r['h2_test_holds'] else '불성립'}",
          f"- 반전 신호: **{'통과' if r['signal_passed'] else '불통과'}**", "",
          "## H1 역발상 (스트레스 vs 이후 6개월 SPY, 순위상관)", "",
          "| 기간 | ρ (26주 간격) | t | 표본 | ρ (겹침, 참고) |", "|---|---|---|---|---|"]
    for k in ("train", "test"):
        a, b = r[f"h1_{k}"], r[f"h1_{k}_overlap"]
        L.append(f"| {'학습' if k == 'train' else '검증'} | {_f(a['rho'])} | {_f(a['t'])} | {a['n']} | {_f(b['rho'])} |")
    for k, name in (("train", "학습"), ("test", "검증")):
        L += ["", f"## 스트레스 구간별 ({name})", "", _table(r[f"zones_{k}"]), "",
              f"### 5분위 ({name})", "", _table(r[f"quint_{k}"]),
              "", f"전체 평균: 6개월 {_f(r[f'all_{k}']['mean_6m'], '%')}, 상승확률 {_f(r[f'all_{k}']['hit_6m'], '%')}, −10% 하락 빈도 {_f(r[f'all_{k}']['dd10_rate'], '%')}"]
    L += ["", "## H3 공포 후 반전 — 학습 기간 후보 9개", "",
          "| 규칙 | 신호 주 | 구간 수 | 6개월 평균 | 전체 대비 | 6개월 상승확률 | −10% 하락 빈도 |", "|---|---|---|---|---|---|---|"]
    for g in r["h3_grid_train"]:
        L.append(f"| {g['label']} | {g['weeks']} | {g['episodes']} | {_f(g['mean_6m'], '%')} | {_f(g['excess_6m'], '%p')} | {_f(g['hit_6m'], '%')} | {_f(g['dd10_rate'], '%')} |")
    c = r.get("h3_chosen")
    if c:
        t, b, fo = r["h3_test"], r["h3_test_baseline"], r["h3_test_fear_only"]
        L += ["", f"**학습에서 선택된 규칙: {c['label']}**", "", "### 검증 기간 결과 (한 번만 평가)", "",
              "| | 신호 주 | 구간 수 | 6개월 평균 | 6개월 상승확률 | −10% 하락 빈도 |", "|---|---|---|---|---|---|",
              f"| 선택 규칙 | {t['weeks']} | {t['episodes']} | {_f(t['mean_6m'], '%')} | {_f(t['hit_6m'], '%')} | {_f(t['dd10_rate'], '%')} |",
              f"| 같은 X, 공포만 (참고) | {fo['weeks']} | {fo['episodes']} | {_f(fo['mean_6m'], '%')} | {_f(fo['hit_6m'], '%')} | {_f(fo['dd10_rate'], '%')} |",
              f"| 검증 기간 전체 | {b['weeks']} | – | {_f(b['mean_6m'], '%')} | {_f(b['hit_6m'], '%')} | {_f(b['dd10_rate'], '%')} |", "",
              f"통과 조건: 평균 {'✅' if t['pass_mean'] else '❌'} · 상승확률 {'✅' if t['pass_hit'] else '❌'} · 구간 2회 이상 {'✅' if t['pass_episodes'] else '❌'}",
              "", "신호 주: " + (", ".join(t["dates"]) if t["dates"] else "없음")]
    L += ["", "## 한계", "",
          "- FRED는 현재 수정치. VIX3M은 2007년 이후만 있어 그 전에는 지표 5개로 계산.",
          "- 검증 기간(2019~)의 큰 공포 구간은 2020년 3월, 2022년, 2025년 4월 정도로 표본이 적다.",
          "- 과거 성과가 미래를 보장하지 않는다."]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
