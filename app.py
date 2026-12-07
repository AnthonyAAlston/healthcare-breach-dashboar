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
    reports = raw[[DATE, TYPE, AFFECTED]].copy()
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

    color_scale = alt.Scale(domain=types, range=[PALETTE[index % len(PALETTE)] for index in range(len(types))])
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
        labels = base.mark_text(align="left", dx=6, fontWeight="bold").encode(
            x=alt.X("Total:Q"), y=category, text="Impact label:N",
        )
        st.altair_chart((impact + labels).properties(height=max(180, len(summary) * 37)), width="stretch")

    with st.container(border=True):
        st.subheader("Share of breach reports")
        st.caption(f"{frequency[TYPE]} had {frequency['Reports']:,} reports ({frequency['Report share']:.1%}).")
        composition = base.mark_bar(size=35).encode(
            x=alt.X("Report share:Q", stack="zero", title="Share of reports",
                    scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format=".0%")),
            color=colors,
            order=alt.Order("Reports:Q", sort="descending"),
            tooltip=[TYPE, alt.Tooltip("Reports:Q", format=",d"), alt.Tooltip("Report share:Q", format=".1%")],
        )
        st.altair_chart(composition.properties(height=55), width="stretch")
        breakdown = " · ".join(
            f"**{row[TYPE]}** {row['Report share']:.1%}"
            for _, row in summary.sort_values("Reports", ascending=False).iterrows()
        )
        st.markdown(breakdown)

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
        values = median_base.mark_text(align="left", dx=10, fontWeight="bold").encode(text="MedianLabel:N")
        st.altair_chart((stems + dots + values).properties(height=max(155, len(summary) * 32)), width="stretch")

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
