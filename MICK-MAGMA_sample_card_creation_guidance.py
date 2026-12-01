import streamlit as st
import pandas as pd
import re
import unicodedata
import difflib
from pathlib import Path
from html import escape

st.set_page_config(page_title="Clinic Code Checker", layout="wide")

# ----------------------------
# Helpers
# ----------------------------
SCI_NOTATION_RE = re.compile(r"^\s*[\d.]+\s*[eE][+\-]?\d+\s*$")

# Map common look-alike (homoglyph) letters to ASCII
CONFUSABLES = {
    "\u0415": "E",  # Cyrillic capital IE (looks like Latin E)
    "\u0435": "E",  # Cyrillic small ie -> E
    "\u0395": "E",  # Greek capital epsilon
    "\u03B5": "E",  # Greek small epsilon -> E
    "\u03F5": "E",  # Greek lunate epsilon symbol
    "\uFF25": "E",  # Fullwidth E (NFKC usually fixes, but belt & suspenders)
}
TRANS = str.maketrans(CONFUSABLES)

INVISIBLE_CODEPOINTS = {
    "\u200b",  # zero-width space
    "\u200c",  # zero-width non-joiner
    "\u200d",  # zero-width joiner
    "\u2060",  # word joiner
    "\ufeff",  # BOM
    "\u200e",  # LRM
    "\u200f",  # RLM
    "\u202a", "\u202b", "\u202c", "\u202d", "\u202e",  # bidi controls
}

def strip_combining(s: str) -> str:
    # remove diacritics/combining marks
    return "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch))

def remove_format_chars(s: str) -> str:
    # drop invisibles + any other Unicode format chars (category Cf)
    s = "".join("" if (ch in INVISIBLE_CODEPOINTS or unicodedata.category(ch) == "Cf") else ch for ch in s)
    return s

def clean_clinic_code(x):
    """Normalize clinic code robustly: unify unicode, remove invisibles/apostrophes, map confusables, uppercase."""
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    s = str(x)
    s = unicodedata.normalize("NFKC", s)
    s = remove_format_chars(s)
    s = s.replace("\u00a0", " ")  # NBSP -> space
    # remove apostrophes / quotes used to force text
    s = s.replace("'", "").replace("’", "").replace("‘", "")
    # map look-alike E variants to ASCII E
    s = s.translate(TRANS)
    # remove diacritics, then trim and collapse spaces (codes should have no spaces)
    s = strip_combining(s).strip().replace(" ", "")
    s = s.upper()
    return s or None

def approved_to_bool(val) -> bool:
    s = str(val).strip().lower()
    return s in {"yes", "approved", "true", "1", "y", "ok"}

# ----------------------------
# Local, read-only clinic master list
@st.cache_data
def load_clinics():
    return pd.read_csv(Path(__file__).parent / "data" / "clinics.csv", dtype=str, keep_default_na=False)

df = load_clinics()

# ----------------------------
# UI styling
# ----------------------------
st.markdown("""
    <style>
    html, body, [class*="css"] { font-size: 22px !important; }
    .block-container { padding-top: 2rem; padding-bottom: 2rem; }
    .stTextInput > div > div > input {
        font-size: 24px !important; height: 50px !important; line-height: 50px !important; padding: 6px 14px !important;
    }
    label { font-size: 22px !important; }
    </style>
""", unsafe_allow_html=True)

st.markdown("<h1 style='text-align: center; font-size: 48px;'>🧬 PARR-TB Clinic Code Checker</h1>", unsafe_allow_html=True)
st.markdown("<p style='text-align: center; font-size: 20px;'>Checks clinic eligibility from the masterlist and tells you whether to create a sample card.</p>", unsafe_allow_html=True)

required_cols = {'clinic code', 'approved', 'clinic name', 'district'}
if not required_cols.issubset(df.columns):
    st.error("❌ Clinic master list must contain columns: 'Clinic Code', 'Approved', 'Clinic Name', and 'District'")
    st.stop()

# Keep raw display values for diagnostics
df['clinic code_raw'] = df['clinic code']

# Build sanitized lookup + detect confusables
df['clinic code_norm'] = df['clinic code_raw'].map(clean_clinic_code)
confusable_rows = df[df['clinic code_raw'].str.contains("[\u0395\u03B5\u03F5\u0415\u0435\uFF25]", regex=True, na=False)]
if not confusable_rows.empty:
    samples = ", ".join(confusable_rows['clinic code_raw'].head(5).tolist())
    st.info("ℹ️ Found codes containing look-alike E’s (Greek/Cyrillic). They’re normalized automatically. "
            f"Examples: {samples}" + (" …" if len(confusable_rows) > 5 else ""))

# ----------------------------
# App logic
# ----------------------------
st.caption("Clinic codes only. Do not enter patient identifiers. This app does not save lookup entries or send emails.")
clinic_input_raw = st.text_input("🏥 Enter Clinic Code (e.g., 91E006):", max_chars=32)
clinic_input_norm = clean_clinic_code(clinic_input_raw) if clinic_input_raw else None

if clinic_input_raw:
    # Small hint showing what we matched on
    st.caption(f"Normalized input → **{clinic_input_norm or '∅'}**")

    if not clinic_input_norm:
        st.markdown(
            "<div style='color: red; font-size: 24px; text-align: center;'>"
            "🚫 That input doesn't contain a valid clinic code after sanitizing."
            "</div>",
            unsafe_allow_html=True
        )
    else:
        match = df[df['clinic code_norm'] == clinic_input_norm]
        st.markdown("<div style='margin-top: 20px'></div>", unsafe_allow_html=True)

        if match.empty:
            # Suggest near-matches to help diagnose E/homoglyph issues or stray chars
            candidates = df[['clinic code_raw', 'clinic code_norm']].dropna().drop_duplicates()
            candidates['score'] = candidates['clinic code_norm'].apply(
                lambda s: difflib.SequenceMatcher(None, s, clinic_input_norm).ratio()
            )
            suggestions = candidates.sort_values('score', ascending=False).head(5)

            html_suggest = ""
            for _, r in suggestions.iterrows():
                html_suggest += f"<li>{escape(r['clinic code_raw'])} &nbsp;→&nbsp; {escape(r['clinic code_norm'])}</li>"

            st.markdown(
                f"""
                <div style='color: red; font-size: 28px; text-align: center;'>
                  🚫 <b>{escape(clinic_input_raw)}</b> was not found in the PARR-TB master list.<br>
                  Clinic: Unknown<br>
                  District: Unknown<br>
                  <b>DO NOT create a sample card.</b>
                </div>
                <div style='font-size: 18px; margin-top: 8px;'>
                  <b>Did you mean:</b>
                  <ul style='text-align: left; display: inline-block; margin-top: 6px;'>
                    {html_suggest}
                  </ul>
                </div>
                """,
                unsafe_allow_html=True
            )


        else:
            row0 = match.iloc[0]
            clinic_name = row0.get('clinic name', 'Unknown')
            district    = row0.get('district', 'Unknown')
            is_approved = approved_to_bool(row0.get('approved', ''))

            if is_approved:
                st.markdown(
                    f"""
                    <div style='color: green; font-size: 32px; text-align: center;'>
                      ✅ <b>{escape(clinic_input_raw)}</b> is approved!<br>
                      Clinic: {escape(clinic_name)}<br>
                      District: {escape(district)}<br>
                      <b>CREATE PATIENT CARD</b>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
            else:
                st.markdown(
                    f"""
                    <div style='color: orange; font-size: 28px; text-align: center;'>
                      ⚠️ <b>{escape(clinic_input_raw)}</b> is in the list but has not approved.<br>
                      Clinic: {escape(clinic_name)}<br>
                      District: {escape(district)}<br>
                      <b>Create a sample card.</b>
                    </div>
                    """,
                    unsafe_allow_html=True
                )

