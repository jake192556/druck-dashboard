"""
시장 스트레스 게이지 (0~100)
------------------------------
공포·스트레스를 직접 재는 지표 6개를 각각 '과거 전체 대비 현재 위치(백분위)'로 바꿔 평균한다.
백분위는 그 시점까지의 과거 값만으로 계산한다 (확장 창, 최소 5년). 미래 데이터 혼입 없음.

지표 (높을수록 스트레스)
  VIX               ^VIX 종가
  VIX/VIX3M         단기 공포가 3개월 공포보다 높으면 급성 스트레스
  BAA10Y            Moody's Baa 회사채 − 10년 국채 (신용 스프레드, 1986~)
  STLFSI4           세인트루이스 연은 금융스트레스지수 (주간)
  NFCI              시카고 연은 금융여건지수 (주간, 높을수록 긴축)
  SPY 낙폭          52주 고점 대비 하락률 (깊을수록 높음)

구간 (사전 고정): 0~40 낮음 · 40~60 보통 · 60~80 높음 · 80~100 극단
"""
from __future__ import annotations

import numpy as np
import pandas as pd

STRESS_FRED_LAGS = {"BAA10Y": 1, "STLFSI4": 7, "NFCI": 7}  # 관측일 → 발표 후 사용 가능일 (달력일)
STRESS_PX = ["^VIX", "^VIX3M", "SPY"]
MIN_HISTORY_WEEKS = 260
MIN_COMPONENTS = 3
ZONES = [(80, "extreme", "극단"), (60, "high", "높음"), (40, "normal", "보통"), (0, "low", "낮음")]
COMPONENT_NAMES = {
    "vix": "VIX (공포지수)",
    "vix_term": "VIX / VIX3M (단기 공포 쏠림)",
    "baa10y": "Baa 회사채 스프레드",
    "stlfsi": "세인트루이스 연은 금융스트레스",
    "nfci": "시카고 연은 금융여건",
    "spy_dd": "S&P500 52주 고점 대비 낙폭",
}


def zone(score: float | None):
    if score is None or not np.isfinite(score):
        return {"key": "unknown", "label": "판단 불가"}
    for th, key, label in ZONES:
        if score >= th:
            return {"key": key, "label": label}
    return {"key": "low", "label": "낮음"}


def _weekly(s: pd.Series, fridays: pd.DatetimeIndex, lag_days: int = 0) -> pd.Series:
    s = s.dropna()
    if s.empty:
        return pd.Series(np.nan, index=fridays)
    s = pd.Series(s.values, index=s.index + pd.Timedelta(days=lag_days)).sort_index()
    s = s[~s.index.duplicated(keep="last")]
    return s.reindex(s.index.union(fridays)).ffill().reindex(fridays)


def weekly_components(fred: dict, px: pd.DataFrame, end=None) -> pd.DataFrame:
    """금요일마다 그 시점에 알 수 있던 원값 (FRED는 발표 시차 적용)."""
    spy = px["SPY"].dropna()
    end = pd.Timestamp(end) if end is not None else spy.index[-1]
    fridays = pd.date_range(spy.index[0], end, freq="W-FRI")
    if len(fridays) == 0 or fridays[-1] < end:
        fridays = fridays.append(pd.DatetimeIndex([end]))  # 마지막(오늘) 지점 포함
    out = pd.DataFrame(index=fridays)
    if "^VIX" in px:
        out["vix"] = _weekly(px["^VIX"], fridays)
        if "^VIX3M" in px:
            ratio = (px["^VIX"] / px["^VIX3M"]).replace([np.inf, -np.inf], np.nan)
            out["vix_term"] = _weekly(ratio, fridays)
    for sid, col in (("BAA10Y", "baa10y"), ("STLFSI4", "stlfsi"), ("NFCI", "nfci")):
        if sid in fred:
            out[col] = _weekly(fred[sid], fridays, STRESS_FRED_LAGS[sid])
    dd = -(spy / spy.rolling(252, min_periods=126).max() - 1)  # 양수 = 낙폭
    out["spy_dd"] = _weekly(dd, fridays)
    return out


def expanding_percentile(x: pd.Series, min_hist: int = MIN_HISTORY_WEEKS) -> pd.Series:
    """각 시점 값이 그 이전 모든 값 중 몇 %보다 높은지 (0~100). 이전 값이 min_hist개 미만이면 NaN."""
    v = x.values.astype(float)
    out = np.full(len(v), np.nan)
    hist: list[float] = []
    for i, cur in enumerate(v):
        if np.isfinite(cur) and len(hist) >= min_hist:
            arr = np.asarray(hist)
            out[i] = (np.sum(arr < cur) + 0.5 * np.sum(arr == cur)) / len(arr) * 100
        if np.isfinite(cur):
            hist.append(cur)
    return pd.Series(out, index=x.index)


def stress_frame(fred: dict, px: pd.DataFrame, end=None) -> pd.DataFrame:
    comp = weekly_components(fred, px, end)
    pct = pd.DataFrame({c: expanding_percentile(comp[c]) for c in comp.columns}, index=comp.index)
    n = pct.notna().sum(axis=1)
    score = pct.mean(axis=1).where(n >= MIN_COMPONENTS)
    df = comp.add_prefix("raw_").join(pct.add_prefix("pct_"))
    df["n"] = n
    df["score"] = score
    df["chg4"] = df["score"] - df["score"].shift(4)
    df["peak8"] = df["score"].rolling(8, min_periods=1).max()
    return df


def current(fred: dict, px: pd.DataFrame) -> dict | None:
    """앱 화면용 현재 상태."""
    df = stress_frame(fred, px)
    df = df.dropna(subset=["score"])
    if df.empty:
        return None
    last = df.iloc[-1]
    comps = []
    for c, name in COMPONENT_NAMES.items():
        raw, pc = last.get(f"raw_{c}"), last.get(f"pct_{c}")
        if raw is None or pc is None or not np.isfinite(pc):
            continue
        comps.append({"id": c, "name": name, "value": round(float(raw), 3), "percentile": round(float(pc))})
    hist = df["score"].iloc[-104:]
    return {
        "asof": df.index[-1].strftime("%Y-%m-%d"),
        "score": round(float(last["score"])),
        "zone": zone(float(last["score"])),
        "change_4w": None if not np.isfinite(last["chg4"]) else round(float(last["chg4"])),
        "peak_8w": round(float(last["peak8"])),
        "components": sorted(comps, key=lambda x: -x["percentile"]),
        "history": [[d.strftime("%Y-%m-%d"), round(float(v))] for d, v in hist.items()],
    }
