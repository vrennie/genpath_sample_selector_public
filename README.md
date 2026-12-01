# PARR-TB Clinic Code Checker

Standalone Streamlit application using a local clinic master list. No Google Sheets, email, application-level entry logging or credentials are required.

## Run locally

```sh
pip install -r requirements.txt
streamlit run MICK-MAGMA_sample_card_creation_guidance.py
```

## Deploy

Select this repository, main branch, and `MICK-MAGMA_sample_card_creation_guidance.py` in Streamlit Community Cloud. Leave secrets empty.

## Data maintenance

Update `data/clinics.csv` with approved public clinic information. Source: supplied PARR-TB clinic master list. Test and placeholder codes and one exact duplicate were omitted. Code 91M001 has two names in the source; original first-match behavior is preserved. Approval reflects the supplied snapshot, not live status. Do not add patient identifiers or credentials. Hosting infrastructure may retain its own technical logs.
