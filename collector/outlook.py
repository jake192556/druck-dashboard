"""
경기·물가·금리 전망 (참고 카드)
------------------------------
종합 점수(engine.py)·스트레스 게이지(stress.py)와 완전히 분리된 설명용 지표.
우호/비우호 신호를 매기지 않고, 어떤 점수에도 들어가지 않는다. 예측력을 검증한 적도 없다.
이 모듈은 네트워크를 쓰지 않는다. collect.py가 데이터를 받아 넘겨준다.
"""
from __future__ import annotations

import pandas as pd

OUTLOOK_START = "2021-01-01"
OUTLOOK_FRED = ["DGS2", "DFF", "ICSA", "T5YIFR", "WRESBAL", "SOFR", "IORB"]


def _get(fred: dict, sid: str) -> pd.Series | None:
    s = fred.get(sid)
    if s is None:
        return None
    s = s.dropna().sort_index()
    return s if len(s) else None


def _ago(s: pd.Series, days: int) -> float | None:
    prior = s[s.index <= s.index[-1] - pd.Timedelta(days=days)]
    return float(prior.iloc[-1]) if len(prior) else None


def _item(id_, name, s, value, unit, change_label, note) -> dict:
    return {"id": id_, "name": name, "value": round(float(value), 3), "unit": unit,
            "change_label": change_label, "note": note, "date": s.index[-1].strftime("%Y-%m-%d")}


def _bp(x: float) -> str:
    return f"{round(x * 100):+d}bp"


def rate_path(fred):
    y2, ff = _get(fred, "DGS2"), _get(fred, "DFF")
    if y2 is None or ff is None:
        return None
    # 같은 날짜의 값끼리 뺀다 (한쪽만 먼저 나온 날은 제외)
    s = (y2 - ff).dropna()
    if s.empty:
        return None
    cur, old = float(s.iloc[-1]), _ago(s, 91)
    note = ("2년물이 기준금리보다 높음 — 시장이 금리 인상 쪽을 반영" if cur >= 0.25 else
            "2년물이 기준금리보다 낮음 — 시장이 금리 인하 쪽을 반영" if cur <= -0.25 else
            "2년물과 기준금리가 비슷 — 큰 방향 변화를 반영하지 않음")
    return _item("rate_path", "2년물 금리 − 기준금리", s, cur, "%p",
                 f"3개월 {_bp(cur - old)}" if old is not None else "3개월 비교 불가", note)


def claims(fred):
    s = _get(fred, "ICSA")
    if s is None or len(s) < 4:
        return None
    avg = s.rolling(4).mean().dropna() / 10_000  # 명 → 만 명
    cur, old = float(avg.iloc[-1]), _ago(avg, 91)
    chg = (cur / old - 1) * 100 if old else None
    note = ("3개월 비교 불가" if chg is None else
            "해고가 늘어나는 흐름 — 경기 둔화 여부 확인 필요" if chg >= 10 else
            "해고가 줄어드는 흐름" if chg <= -10 else "고용에 큰 변화 없음")
    return _item("claims", "신규 실업수당 청구 (4주 평균)", avg, cur, "만 명",
                 f"13주 {chg:+.1f}%" if chg is not None else "13주 비교 불가", note)


def inflation(fred):
    s = _get(fred, "T5YIFR")
    if s is None:
        return None
    cur, old = float(s.iloc[-1]), _ago(s, 91)
    note = ("장기 물가 기대가 높은 편 — 연준이 완화하기 어려움" if cur >= 2.5 else
            "장기 물가 기대가 낮은 편 — 연준이 완화할 여유" if cur < 2.0 else "장기 물가 기대가 안정된 범위")
    return _item("inflation", "기대인플레이션 (5년 후 5년)", s, cur, "%",
                 f"3개월 {_bp(cur - old)}" if old is not None else "3개월 비교 불가", note)


def reserves(fred):
    s = _get(fred, "WRESBAL")
    if s is None:
        return None
    # FRED 표기 단위가 십억$/백만$ 어느 쪽이든 조$로 맞춘다 (준비금은 0.1조~10조$ 범위)
    s = s / (1_000_000 if s.iloc[-1] >= 100_000 else 1_000)
    cur, old = float(s.iloc[-1]), _ago(s, 91)
    chg = (cur / old - 1) * 100 if old else None
    note = ("13주 비교 불가" if chg is None else
            "은행권 현금이 줄어드는 중" if chg <= -3 else
            "은행권 현금이 늘어나는 중" if chg >= 3 else "은행권 현금에 큰 변화 없음")
    return _item("reserves", "은행 지급준비금", s, cur, "조$",
                 f"13주 {chg:+.1f}%" if chg is not None else "13주 비교 불가", note)


def funding(fred):
    sofr, iorb = _get(fred, "SOFR"), _get(fred, "IORB")
    if sofr is None or iorb is None:
        return None
    raw = ((sofr - iorb) * 100).dropna()
    # 월말·분기말 하루짜리 급등에 흔들리지 않게 20영업일 평균
    s = raw.rolling(20).mean().dropna()
    if s.empty:
        return None
    cur, old = float(s.iloc[-1]), _ago(s, 91)
    note = ("단기 자금시장이 빡빡함" if cur >= 10 else
            "단기 자금이 조금 빡빡해진 상태" if cur > 0 else "단기 자금시장에 여유 있음")
    return _item("funding", "SOFR − 준비금 이자율 (20일 평균)", s, cur, "bp",
                 f"3개월 {cur - old:+.0f}bp · 최근일 {raw.iloc[-1]:+.0f}bp" if old is not None
                 else f"최근일 {raw.iloc[-1]:+.0f}bp", note)


def current(fred: dict) -> dict | None:
    items, missing = [], []
    for name, fn in (("금리 전망", rate_path), ("실업수당 청구", claims), ("기대인플레이션", inflation),
                     ("지급준비금", reserves), ("단기 자금시장", funding)):
        try:
            it = fn(fred)
        except Exception as e:  # noqa: BLE001
            print(f"  참고지표 {name} 계산 실패: {e}", flush=True)
            it = None
        if it:
            items.append(it)
        else:
            missing.append(name)
    return {"items": items, "missing": missing} if items else None
