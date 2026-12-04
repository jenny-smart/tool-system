"""Tools App 畫面：【月排程】大掃除津貼設定（外場排程系統）。

上方編輯設定（存主控表），下方「▶ 執行」把設定套用到期別的「YYYYMM調薪資料」O、AA:AF。
桃園／新竹只開放 jenny@lemon。
"""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from tools.field_management import cleanup_allowance as ca


def _season_label_default() -> str:
    today = date.today()
    return str(today.year if today.month >= 7 else today.year - 1)


def _phase_editor(area: str, phase: ca.Phase | None, number: int, key: str) -> ca.Phase:
    st.markdown(f"**第{'一二'[number - 1]}階段（PART{number}：{'／'.join(ca.PART_COLUMNS[number])}）**")
    c1, c2 = st.columns(2)
    default_start = phase.start if phase else date(date.today().year, 12, 15)
    default_end = phase.end if phase else default_start
    start = c1.date_input("起日", value=default_start, key=f"{key}_start")
    end = c2.date_input("迄日", value=default_end, key=f"{key}_end")

    t_cols = st.columns(ca.MAX_TIERS)
    thresholds = []
    for k in range(ca.MAX_TIERS):
        current = phase.thresholds[k] if phase and k < len(phase.thresholds) else 0
        value = t_cols[k].number_input(f"時數門檻{k + 1}（0＝不用）", min_value=0, value=int(current),
                                       step=1, key=f"{key}_t{k}")
        if value > 0:
            thresholds.append(float(value))
    thresholds = sorted(thresholds)

    weekend = area in ca.WEEKEND_AREAS
    records = []
    for s in ca.STARS:
        rec = {"星等": f"{s}星", "年節加成平日": (phase.weekday.get(s, 0) if phase else 0)}
        if weekend:
            rec["年節加成假日"] = phase.holiday.get(s, 0) if phase else 0
        adds = phase.tier_add.get(s, []) if phase else []
        for k, t in enumerate(thresholds):
            rec[f"達標{int(t)}"] = adds[k] if k < len(adds) else 0
        records.append(rec)
    df = st.data_editor(pd.DataFrame(records), hide_index=True, disabled=["星等"],
                        width="stretch", key=f"{key}_grid_{'-'.join(map(str, thresholds))}")

    result = ca.Phase(number, start, end, thresholds)
    for s, row in zip(ca.STARS, df.to_dict("records")):
        result.weekday[s] = ca._num(row.get("年節加成平日"))
        result.holiday[s] = ca._num(row.get("年節加成假日")) if weekend else 0
        result.tier_add[s] = [ca._num(row.get(f"達標{int(t)}")) for t in thresholds]
    return result


def render(username: str) -> None:
    areas = ca.areas_for_user(username)
    st.caption(
        "時數門檻看當月 N 欄（排班時數）。台北／台中：平日＝週末＝晚間＝本月時薪＋年節加成＋達標加成；"
        "桃園／新竹：平日＝本月時薪＋年節加成平日＋達標加成，週末＝本月時薪＋年節加成假日，沒有晚間。"
        "O 欄時數津貼依月份級距，只給 3～5 星；沒設定級距的月份不動 O 欄。"
    )
    try:
        seasons, tiers = ca.load_all()
    except Exception as exc:
        st.error(f"讀不到主控表設定：{exc}")
        return

    c1, c2, c3 = st.columns(3)
    area = c1.selectbox("設定地區", areas, key="cleanup_setting_area")
    existing = sorted({s.label for s in seasons if s.area == area}, reverse=True)
    new_option = "＋新增季別"
    picked = c2.selectbox("季別", existing + [new_option], key=f"cleanup_setting_pick_{area}")
    if picked == new_option:
        label = c3.text_input("新季別名稱（例：2027）", value=_season_label_default(),
                              key=f"cleanup_setting_label_{area}").strip()
    else:
        label = picked

    season = next((s for s in seasons if s.area == area and s.label == label), None)
    if season is None:
        st.info(f"{area} {label} 季還沒有設定，填好後按「儲存大掃除設定」。")

    with st.expander("🧹 大掃除星等／達標加成（AA:AF）", expanded=True):
        key = f"cleanup_{area}_{label}"
        phases = {n: _phase_editor(area, season.phases.get(n) if season else None, n, f"{key}_p{n}")
                  for n in (1, 2)}
        if st.button("💾 儲存大掃除設定", key=f"{key}_save"):
            if not label:
                st.error("請輸入季別")
            else:
                ca.save_season(ca.Season(label, area, phases))
                st.success(f"已儲存 {area} {label} 季")

    with st.expander("⏱️ 每月時數津貼級距（O 欄）", expanded=False):
        rows = [{"月份": ym, "門檻": int(h), "金額": int(a)}
                for (a_area, ym), items in sorted(tiers.items()) if a_area == area for h, a in items]
        df = st.data_editor(pd.DataFrame(rows or [{"月份": "", "門檻": 0, "金額": 0}]),
                            num_rows="dynamic", hide_index=True, width="stretch",
                            key=f"cleanup_tiers_{area}")
        st.caption("上限（當月可勾班天數×8）只是參考，不影響計算。刪掉某月份全部列＝該月不動 O 欄。")
        if st.button("💾 儲存時數津貼級距", key=f"cleanup_tiers_save_{area}"):
            grouped: dict[str, list[tuple[float, float]]] = {}
            for row in df.to_dict("records"):
                ym = "".join(ch for ch in str(row.get("月份") or "") if ch.isdigit())
                hours = ca._num(row.get("門檻"))
                if len(ym) == 6 and hours > 0:
                    grouped.setdefault(ym, []).append((hours, ca._num(row.get("金額"))))
            ca.save_tiers(area, grouped)
            st.success(f"已儲存 {area} 時數津貼級距（{len(grouped)} 個月份）")

    st.markdown("**▶ 套用到調薪資料**：上方選地區、輸入期別後按執行，寫入「YYYYMM調薪資料」O、AA:AF。"
                "新增台北／台中專員調薪時也會自動套用。")
