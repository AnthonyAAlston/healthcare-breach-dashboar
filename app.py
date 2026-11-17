from pathlib import Path

import pandas as pd
import streamlit as st

DATE = "Breach Submission Date"
TYPE = "Type of Breach"
COUNT = "Individuals Affected"


def summarize(data, years):
    data = data.loc[data[DATE].dt.year.between(*years)]
    return (
        data.groupby(TYPE)[COUNT]
        .agg(Total="sum", Reports="size", Median="median")
        .reset_index()
        .sort_values("Total", ascending=False)
    )


def main():
    st.title("Healthcare data breaches by type")
    st.write("Which breach types affected the most people in HHS reports?")
    upload = st.sidebar.file_uploader("Upload the combined HHS workbook", type=["xlsx"])
    default_file = Path(__file__).with_name("hhs_breaches.xlsx")
    source = upload if upload is not None else default_file
    if upload is None and not default_file.exists():
        st.info("Upload hhs_breaches.xlsx to show the chart and findings.")
        st.stop()

    data = pd.read_excel(source)
    data.columns = data.columns.str.strip()
    missing = {DATE, TYPE, COUNT} - set(data.columns)
    if missing:
        st.error("Missing columns on the first worksheet: " + ", ".join(sorted(missing)))
        st.stop()

    data[DATE] = pd.to_datetime(data[DATE], errors="coerce").dt.normalize()
    data[COUNT] = pd.to_numeric(
        data[COUNT].astype(str).str.replace(",", "", regex=False), errors="coerce"
    )
    data[TYPE] = data[TYPE].astype("string").str.strip().replace("", pd.NA)
    data = data.loc[data[DATE].between("2020-01-01", "2026-11-10")]
    eligible = len(data)
    data = data.dropna(subset=[TYPE, COUNT])
    data = data.loc[data[COUNT] >= 0]
    st.caption(
        f"Submission dates: Jan 1, 2020–Nov 10, 2026. "
        f"{eligible - len(data):,} in-period rows excluded for missing breach types "
        "or invalid affected counts. Dates that could not be parsed are outside the analysis. "
        "Combined breach labels count once per row."
    )

    years = st.sidebar.slider("Submission years", 2020, 2026, (2020, 2026))
    categories = st.sidebar.multiselect(
        "Breach types", sorted(data[TYPE].unique()),
        help="Leave empty to show every category.",
    )
    if categories:
        data = data.loc[data[TYPE].isin(categories)]
    summary = summarize(data, years)
    if summary.empty:
        st.warning("No usable reports for the selected years.")
        st.stop()

    for metric, title in (
        ("Total", "Total reported individuals affected"),
        ("Reports", "Number of reported breaches"),
        ("Median", "Median individuals affected per report"),
    ):
        st.subheader(title)
        st.vega_lite_chart(
            summary,
            {
                "mark": "bar",
                "encoding": {
                    "y": {"field": TYPE, "type": "nominal", "sort": "-x", "title": "Breach type"},
                    "x": {"field": metric, "type": "quantitative", "title": title},
                    "tooltip": [
                        {"field": TYPE, "type": "nominal"},
                        {"field": metric, "type": "quantitative", "title": title, "format": ",.1f"},
                    ],
                },
            },
        )
    st.subheader("Three findings for the selected years")
    largest = summary.iloc[0]
    frequent = summary.loc[summary["Reports"].idxmax()]
    typical = summary.loc[summary["Median"].idxmax()]
    share = largest["Total"] / summary["Total"].sum() if summary["Total"].sum() else 0
    st.markdown(
        f"1. **Largest total:** {largest[TYPE]} recorded {largest['Total']:,.0f} "
        f"affected individuals ({share:.1%} of the total).\n"
        f"2. **Most reports:** {frequent[TYPE]} had {frequent['Reports']:,} "
        "reported breaches.\n"
        f"3. **Largest median:** {typical[TYPE]} had a median of "
        f"{typical['Median']:,.1f} affected individuals per report "
        f"across {typical['Reports']:,} reports."
    )


if __name__ == "__main__":
    main()
