# Healthcare Breach Dashboard

**Question 2:** Which types of healthcare data breaches are associated with the largest numbers of affected individuals?

The Streamlit dashboard compares total reported individuals affected, report count, and median individuals affected per report by breach type. The submission-year and breach-type filters update all three charts.

## Deploy on Streamlit Community Cloud

1. Add `app.py`, `requirements.txt`, `hhs_breaches.xlsx`, and this README to the root of your GitHub repository.
2. Open [Streamlit Community Cloud](https://share.streamlit.io), choose **Create app**, select your repo and branch, and set the main file path to `app.py`.
3. Open the deployed app. It loads the included workbook automatically. You can upload a replacement workbook in the sidebar.

## Run locally

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

## Data

The workbook combines current and archived HHS OCR reports. The assignment's submission-date window is January 1, 2020 through November 10, 2026. The latest report in the supplied extract was submitted October 15, 2026. Totals sum reported counts across incidents, so the same individual may appear in multiple reports.
