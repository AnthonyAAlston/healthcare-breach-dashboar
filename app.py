from html import escape
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

START = pd.Timestamp("2020-01-01")
END = pd.Timestamp("2026-11-10")
DATE = "Breach Submission Date"
TYPE = "Type of Breach"
AFFECTED = "Individuals Affected"
ROOT = Path(__file__).resolve().parent
PALETTE = ["#1d63da", "#11837f", "#a55711", "#8056b3", "#ba4c69"]
SOURCE = "https://ocrportal.hhs.gov/ocr/breach/breach_report_hip.jsf"


@st.cache_data
def load_reports(source, suffix):
    if suffix == ".xlsx":
        raw = pd.read_excel(source)
    else:
        try:
            raw = pd.read_csv(source, encoding="utf-8-sig")
        except UnicodeDecodeError:
            if hasattr(source, "seek"):
                source.seek(0)
            raw = pd.read_csv(source, encoding="cp1252")

    raw.columns = raw.columns.str.strip()
    entity = "Name of Covered Entity"
    reports = raw[[DATE, TYPE, AFFECTED]].copy()
    reports[entity] = raw.get(entity, pd.Series("Unlisted entity", index=raw.index)).fillna("Unlisted entity")
    reports[DATE] = pd.to_datetime(reports[DATE], format="mixed", errors="coerce")
    reports[TYPE] = reports[TYPE].astype("string").str.strip()
    reports[AFFECTED] = pd.to_numeric(
        reports[AFFECTED].astype("string").str.replace(",", "", regex=False),
        errors="coerce",
    )
    in_period = reports[DATE].between(START, END)
    valid = reports[TYPE].fillna("").ne("") & reports[AFFECTED].between(0, float("inf"), inclusive="left")
    return reports.loc[in_period & valid], int((in_period & ~valid).sum()), int(reports[DATE].isna().sum())


def concise(value):
    for scale, suffix in [(1e9, "B"), (1e6, "M"), (1e3, "K")]:
        if abs(value) >= scale:
            return f"{value / scale:.2f}".rstrip("0").rstrip(".") + suffix
    return f"{value:,.1f}".removesuffix(".0")


def reset_filters():
    st.session_state["years"] = (START.year, END.year)
    st.session_state["types"] = []


def dashboard():
    st.set_page_config(page_title="Healthcare Breach Explorer", layout="wide")
    value_color = "#f0f2f6" if st.context.theme.type == "dark" else "#263244" if st.context.theme.type == "light" else "#767676"
    st.title("Healthcare Breach Explorer")
    st.markdown("Which types of healthcare data breaches were associated with the largest numbers of reported individuals affected?")
    st.caption("HHS Office for Civil Rights · Breach submissions from Jan 1, 2020 through Nov 10, 2026")

    with st.sidebar:
        st.header("Data source")
        upload = st.file_uploader("Use a different HHS dataset", type=["xlsx", "csv"], on_change=reset_filters)
        st.markdown(f"[HHS Breach Portal]({SOURCE})")

    workbook = ROOT / "hhs_breaches.xlsx"
    source = upload if upload is not None else workbook if workbook.exists() else ROOT / "hhs_breaches.csv"
    if upload is None and not source.exists():
        st.info("Upload the combined HHS workbook or CSV to open the dashboard.")
        return
    try:
        reports, excluded, invalid_dates = load_reports(source, Path(source.name).suffix.lower())
    except (KeyError, ValueError, OSError) as error:
        st.error(f"Could not read the HHS data. Check that the submission date, breach type and individuals affected columns are present. ({error})")
        return

    types = reports.groupby(TYPE)[AFFECTED].sum().sort_values(ascending=False).index.tolist()
    with st.container(border=True):
        years_column, types_column, reset_column = st.columns([3, 4, 1.4], vertical_alignment="bottom")
        with years_column:
            years = st.slider("Submission years", START.year, END.year, (START.year, END.year), key="years")
        with types_column:
            selected_types = st.multiselect("Breach types", types, placeholder="All breach types", key="types")
        with reset_column:
            st.button("Reset filters", on_click=reset_filters)

    visible = reports.loc[reports[DATE].dt.year.between(*years)]
    if selected_types:
        visible = visible.loc[visible[TYPE].isin(selected_types)]
    if visible.empty:
        st.info("No reports match these filters. Try a wider year range or clear the breach type selection.")
        return

    summary = (
        visible.groupby(TYPE, as_index=False)[AFFECTED]
        .agg(Total="sum", Reports="size", Median="median")
        .sort_values("Total", ascending=False)
    )
    total = summary["Total"].sum()
    summary["Impact share"] = summary["Total"] / total if total else 0
    summary["Report share"] = summary["Reports"] / len(visible)
    leader = summary.iloc[0]
    frequency = summary.loc[summary["Reports"].idxmax()]
    typical = summary.loc[summary["Median"].idxmax()]

    impact_card, count_card, median_card = st.columns(3)
    impact_card.metric("Reported individuals affected", concise(total), border=True)
    count_card.metric("Breach reports", f"{len(visible):,}", border=True)
    median_card.metric("Median affected per report", f"{visible[AFFECTED].median():,.1f}".removesuffix(".0"), border=True)

    type_colors = {name: PALETTE[index % len(PALETTE)] for index, name in enumerate(types)}
    color_scale = alt.Scale(domain=list(type_colors), range=list(type_colors.values()))
    colors = alt.Color(f"{TYPE}:N", scale=color_scale, legend=None)
    category = alt.Y(f"{TYPE}:N", title=None, sort=alt.SortField("Total", order="descending"),
                     axis=alt.Axis(labelLimit=225))
    base = alt.Chart(summary)
    summary["Impact label"] = summary["Total"].map(concise)
    with st.container(border=True):
        st.subheader("Total reported impact by breach type")
        st.markdown(
            f"**{leader[TYPE]}** accounted for **{leader['Impact share']:.1%} of reported individuals affected** "
            f"and **{leader['Report share']:.1%} of breach reports** in this view."
        )
        impact = base.mark_bar(cornerRadiusEnd=5, size=21).encode(
            x=alt.X("Total:Q", title="Reported individuals affected", axis=alt.Axis(format="~s"),
                    scale=alt.Scale(domain=[0, max(1, float(leader["Total"]) * 1.18)])),
            y=category, color=colors,
            tooltip=[TYPE, alt.Tooltip("Total:Q", format=",.0f"), alt.Tooltip("Impact share:Q", format=".1%")],
        )
        labels = base.mark_text(align="left", dx=6, fontWeight="bold", fontSize=14, color=value_color).encode(
            x=alt.X("Total:Q"), y=category, text="Impact label:N",
        )
        st.altair_chart((impact + labels).properties(height=max(180, len(summary) * 37)), width="stretch")

    with st.container(border=True):
        st.subheader("Share of breach reports")
        st.caption(f"{frequency[TYPE]} had {frequency['Reports']:,} reports ({frequency['Report share']:.1%}).")
        donut = base.mark_arc(innerRadius=68, outerRadius=110, strokeWidth=1).encode(
            theta=alt.Theta("Reports:Q"),
            color=colors,
            order=alt.Order("Reports:Q", sort="descending"),
            tooltip=[TYPE, alt.Tooltip("Reports:Q", format=",d"), alt.Tooltip("Report share:Q", format=".1%")],
        )
        center = alt.Chart(pd.DataFrame({"label": [f"{len(visible):,} reports"]})).mark_text(
            fontSize=22, fontWeight="bold", color=value_color,
        ).encode(text="label:N")
        st.altair_chart((donut + center).properties(height=245), width="stretch")
        key_items = []
        for _, row in summary.sort_values("Reports", ascending=False).iterrows():
            name = row[TYPE]
            swatch = type_colors[name]
            key_items.append(
                '<span style="display:inline-flex;align-items:center;gap:.45rem">'
                f'<span aria-hidden="true" style="width:.8rem;height:.8rem;border-radius:50%;background:{swatch}"></span>'
                f'<span>{escape(name)} <strong>{row["Report share"]:.1%}</strong></span></span>'
            )
        st.html(
            '<div role="group" aria-label="Breach type color key" '
            'style="display:flex;flex-wrap:wrap;justify-content:center;gap:.5rem 1.25rem;padding:.5rem">'
            + "".join(key_items) + "</div>"
        )

    with st.container(border=True):
        st.subheader("Typical breach size")
        st.caption("Median individuals affected per report")
        median_base = alt.Chart(summary.assign(MedianLabel=summary["Median"].map(
            lambda value: f"{value:,.1f}".removesuffix(".0")
        ))).encode(
            y=alt.Y(f"{TYPE}:N", title=None, sort=alt.SortField("Median", order="descending"),
                    axis=alt.Axis(labelLimit=290)),
            x=alt.X("Median:Q", title=None, axis=alt.Axis(format="~s"),
                    scale=alt.Scale(domain=[0, max(1, float(typical["Median"]) * 1.2)])),
        )
        stems = median_base.mark_rule(opacity=0.35, strokeWidth=2).encode(x2=alt.datum(0), color=colors)
        dots = median_base.mark_circle(size=115, opacity=1).encode(
            color=colors,
            tooltip=[TYPE, alt.Tooltip("Median:Q", format=",.1f"), alt.Tooltip("Reports:Q", format=",d")],
        )
        values = median_base.mark_text(align="left", dx=10, fontWeight="bold", fontSize=14, color=value_color).encode(text="MedianLabel:N")
        st.altair_chart((stems + dots + values).properties(height=max(155, len(summary) * 32)), width="stretch")

    with st.container(border=True):
        st.subheader("Reported impact by submission year")
        st.caption("Totals reflect when breaches were reported. The 2026 data ends on November 10.")
        annual = visible.assign(Year=visible[DATE].dt.year).groupby("Year")[AFFECTED].sum()
        annual = annual.reindex(range(years[0], years[1] + 1), fill_value=0).rename("Affected").reset_index()
        trend = alt.Chart(annual).mark_line(point=True, strokeWidth=3, color="#3d85f7").encode(
            x=alt.X("Year:O", title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("Affected:Q", title="Reported individuals affected", axis=alt.Axis(format="~s")),
            tooltip=["Year:O", alt.Tooltip("Affected:Q", title="Individuals affected", format=",.0f")],
        )
        st.altair_chart(trend.properties(height=245), width="stretch")

    with st.container(border=True):
        st.subheader("Largest individual breach reports")
        st.caption("Up to five reports ranked by reported individuals affected in the selected view.")
        entity = "Name of Covered Entity"
        largest = visible.nlargest(5, AFFECTED).copy()
        largest["Rank"] = range(1, len(largest) + 1)
        largest["Report"] = largest["Rank"].astype(str) + ". " + largest[entity]
        largest["Impact label"] = largest[AFFECTED].map(concise)
        ranked = alt.Chart(largest).encode(
            y=alt.Y("Report:N", title=None, sort=alt.SortField("Rank", order="ascending"),
                    axis=alt.Axis(labelLimit=320, labelOverlap=False)),
            x=alt.X(f"{AFFECTED}:Q", title="Reported individuals affected", axis=alt.Axis(format="~s"),
                    scale=alt.Scale(domain=[0, max(1, float(largest[AFFECTED].max()) * 1.2)])),
        )
        bars = ranked.mark_bar(cornerRadiusEnd=5, size=19).encode(
            color=colors,
            tooltip=[entity, TYPE, alt.Tooltip(f"{DATE}:T", title="Submitted", format="%b %d, %Y"),
                     alt.Tooltip(f"{AFFECTED}:Q", format=",.0f")],
        )
        labels = ranked.mark_text(align="left", dx=6, fontWeight="bold", fontSize=14, color=value_color).encode(text="Impact label:N")
        st.altair_chart((bars + labels).properties(height=max(140, len(largest) * 55)), width="stretch")

    with st.expander("Exact figures by breach type"):
        st.dataframe(
            summary[[TYPE, "Reports", "Total", "Median"]].rename(columns={
                "Reports": "Breach reports", "Total": "Total reported affected", "Median": "Median affected per report",
            }),
            hide_index=True,
            width="stretch",
        )
    with st.expander("Data coverage and limitations"):
        st.markdown(
            f"- The analysis uses breach submission date. The 2026 data ends on November 10.\n"
            f"- {excluded:,} in-period rows were excluded for missing breach types or invalid affected counts. "
            f"{invalid_dates:,} rows had unparseable submission dates.\n"
            "- Each row counts once under its reported breach type, including any combined label.\n"
            "- Reported counts may include the same individual in multiple incidents. "
            "These data cannot establish which control would have prevented a breach."
        )


if __name__ == "__main__":
    dashboard()
