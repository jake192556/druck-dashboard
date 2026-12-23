"""
한눈에 보기 (요약)
------------------
engine.py·stress.py가 계산한 결과를 쉬운 말로 다시 정리만 한다. 새 점수나 매매 신호를 만들지 않는다.
이 모듈은 네트워크를 쓰지 않는다.
"""
from __future__ import annotations

TH = 15  # 화면 색 기준과 동일: 15 이상 순풍, -15 이하 역풍

AXES = [("liquidity", "시중 돈"), ("credit", "금리·신용·달러"), ("internals", "업종 흐름"), ("trend", "주가 추세")]

# 지표 신호 → 짧은 말 (+1, -1)
PHRASES = {
    "net_liq": ("시장에 풀린 돈 증가", "시장에 풀린 돈 감소"),
    "fed_bs": ("연준 자산 확대", "연준 자산 축소"),
    "policy_rate": ("기준금리 하락", "기준금리 상승"),
    "m2": ("통화량 증가", "통화량 감소"),
    "hy_spread": ("회사채 위험 완화", "회사채 위험 확대"),
    "real_rate": ("실질금리 하락", "실질금리 상승"),
    "dollar": ("달러 약세", "달러 강세"),
    "hyg_ief": ("위험채권 강세", "위험채권 약세"),
    "rs_KRE": ("지역은행 강세", "지역은행 약세"),
    "rs_IYT": ("운송 강세", "운송 약세"),
    "rs_XHB": ("주택건설 강세", "주택건설 약세"),
    "rs_XRT": ("소매 강세", "소매 약세"),
    "rs_SMH": ("반도체 강세", "반도체 약세"),
    "rs_IWM": ("소형주 강세", "소형주 약세"),
    "cyc_def": ("경기소비재 강세", "필수소비재로 이동"),
    "cu_au": ("구리가 금보다 강세", "금이 구리보다 강세"),
    "trend_SPY": ("S&P500 상승 추세", "S&P500 하락 추세"),
    "golden": ("50일선이 200일선 위", "50일선이 200일선 아래"),
    "breadth": ("상승이 넓게 퍼짐", "대형주만 상승"),
    "trend_^KS11": ("코스피 상승 추세", "코스피 하락 추세"),
    "trend_^KQ11": ("코스닥 상승 추세", "코스닥 하락 추세"),
    "usdkrw": ("원화 강세", "원화 약세"),
    "ewy_eem": ("신흥국 대비 한국 강세", "신흥국 대비 한국 약세"),
}


def _state(score):
    return "na" if score is None else "good" if score >= TH else "bad" if score <= -TH else "neutral"


def _why(inds, state) -> str:
    use = [i for i in inds if not i["info"] and i["signal"] is not None and i["id"] in PHRASES]
    good = [PHRASES[i["id"]][0] for i in use if i["signal"] == 1]
    bad = [PHRASES[i["id"]][1] for i in use if i["signal"] == -1]
    if state == "na":
        return "데이터 없음"
    if state == "good":
        return ", ".join(good[:3])
    if state == "bad":
        return ", ".join(bad[:3])
    if good and bad:
        return f"{', '.join(good[:2])} ↔ {', '.join(bad[:2])}"
    return ", ".join((good or bad)[:2]) or "뚜렷한 변화 없음"


def _axis(id_, name, score, prev, inds):
    st = _state(score)
    return {"id": id_, "name": name, "state": st, "pos": score, "prev": prev, "why": _why(inds, st)}


def _stress_axis(st):
    if not st:
        return {"id": "stress", "name": "시장 불안", "state": "na", "pos": None, "prev": None, "why": "데이터 없음"}
    v, ch = st["score"], st.get("change_4w")
    state = "bad" if v >= 60 else "good" if v < 40 else "neutral"
    # 막대는 다른 축과 방향을 맞춘다: 왼쪽 = 불안, 오른쪽 = 안정
    return {"id": "stress", "name": "시장 불안", "state": state, "pos": 100 - 2 * v,
            "prev": None if ch is None else 100 - 2 * (v - ch), "why": f"불안 지수 {v}/100 ({st['zone']['label']})"}


def _headline(axes):
    main = [a for a in axes if a["id"] in dict(AXES)]
    if any(a["state"] == "na" for a in main):
        return "일부 자료가 없어 판단 보류", "빠진 자료가 들어온 뒤 다시 확인하세요."
    names = {k: [a["name"] for a in main if a["state"] == k] for k in ("good", "bad", "neutral")}
    g, b = len(names["good"]), len(names["bad"])
    if g and b:
        head = "신호가 엇갈리는 시장"
    elif g >= 3:
        head = "대체로 순풍인 시장"
    elif b >= 3:
        head = "대체로 역풍인 시장"
    elif g:
        head = "약한 순풍이 부는 시장"
    elif b:
        head = "약한 역풍이 부는 시장"
    else:
        head = "뚜렷한 방향이 없는 시장"
    parts = [f"{lab}: {', '.join(names[k])}" for k, lab in (("good", "순풍"), ("bad", "역풍"), ("neutral", "중립")) if names[k]]
    return head, " · ".join(parts)


def _questions(axes, internals) -> list[str]:
    st = {a["id"]: a["state"] for a in axes}
    q = []
    if st["credit"] == "bad":
        q.append("빚이 많거나 아직 적자인 회사인가? 금리와 신용이 나빠질 때 부담이 더 큰 편입니다.")
    if st["trend"] == "bad":
        q.append("하락 추세에서 사는 것이라면, 틀렸을 때 나갈 가격을 정했는가?")
    if st["stress"] == "bad":
        q.append("변동이 큰 시기입니다. 평소 금액으로 사도 손실을 감당할 수 있는가?")
    if st["liquidity"] == "bad":
        q.append("시중 돈이 줄어드는 중입니다. 기대감이 아니라 실적이 받쳐 주는 종목인가?")
    weak = sorted((i for i in internals if i["id"].startswith("rs_") and i["signal"] == -1), key=lambda i: i["change"])
    if weak:
        names = ", ".join(i["name"].split(" (")[0] for i in weak[:2])
        q.append(f"약한 업종({names})인가? 그렇다면 시장보다 약한데도 살 이유가 있는가?")
    if not q:
        q.append("시장이 막는 요인은 적습니다. 종목 자체의 살 이유와 손절 가격을 정했는가?")
    return q[:3]


def _flips(by_id, stress) -> list[dict]:
    out = []
    t = by_id.get("trend_SPY")
    if t and t["signal"] is not None:
        now = f"200일선 대비 {t['change']:+.1f}%"
        cond = {1: "200일선 아래로 내려가면 상승 추세 신호가 꺼집니다.",
                -1: "200일선 위로 올라서면 하락 추세 신호가 꺼집니다.",
                0: "200일선 근처의 갈림길입니다. 위아래 어느 쪽으로 벗어나는지 보세요."}[t["signal"]]
        out.append({"name": "S&P500", "now": now, "cond": cond})
    h = by_id.get("hy_spread")
    if h and h["signal"] is not None:
        bp = round(h["change"] * 100)
        cond = ("3개월 확대폭이 50bp 아래로 줄면 신용 경고가 꺼집니다." if h["signal"] == -1
                else "3개월에 50bp 이상 벌어지면 신용 경고가 켜집니다.")
        out.append({"name": "회사채 위험", "now": f"3개월 {bp:+d}bp", "cond": cond})
    if stress:
        v = stress["score"]
        cond = "60 아래로 내려오면 '높음'에서 벗어납니다." if v >= 60 else "60을 넘으면 불안이 '높음'으로 바뀝니다."
        out.append({"name": "시장 불안", "now": f"{v}/100", "cond": cond})
    return out


def build(result: dict, prev: dict | None) -> dict:
    """prev: 4주 전 시점으로 engine.evaluate를 다시 돌린 결과 (변화 표시용)."""
    ps = {p["id"]: p for p in result["pillars"]}
    pp = {p["id"]: p["score"] for p in prev["pillars"]} if prev else {}
    axes = [_axis(k, n, ps[k]["score"], pp.get(k), ps[k]["indicators"]) for k, n in AXES]
    axes.append(_stress_axis(result.get("stress")))
    k = result["korea"]
    axes.append(_axis("korea", "한국 시장", k["score"], prev["korea"]["score"] if prev else None, k["indicators"]))
    head, sub = _headline(axes)
    by_id = {i["id"]: i for p in result["pillars"] for i in p["indicators"]}
    return {"headline": head, "sub": sub, "axes": axes, "prev_asof": prev["asof"] if prev else None,
            "questions": _questions(axes, ps["internals"]["indicators"]), "flips": _flips(by_id, result.get("stress"))}
