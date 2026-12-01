"""Visual theme: a soft lavender canvas, deep-indigo text, violet primary, pill navigation and card-based dashboards."""
from __future__ import annotations

import streamlit as st

VIOLET = "#6b4eea"
VIOLET_DARK = "#4b2fd0"
INK = "#1d0f4a"
MUTED = "#6f6a8f"
CANVAS = "#fbfaff"
LINE = "#ece8ff"
MINT = "#1fb98a"
AMBER = "#f5a524"
CORAL = "#ef5b5b"
SKY = "#4f8cff"
PINK = "#ff7aa8"
YELLOW = "#ffc933"

DECISION = {  # key -> (colour, soft background, label)
    "advance": (MINT, "#e3f8f0", "Moves forward"),
    "review": (AMBER, "#fff3dc", "Needs review"),
    "decline": (CORAL, "#fde8e8", "Does not move forward"),
}
AVATARS = [VIOLET, SKY, MINT, PINK, AMBER, "#8a5cf6", "#14b8c4", "#ef7b45"]

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Lato:wght@400;700;900&display=swap');

:root {{ --violet:{VIOLET}; --ink:{INK}; --muted:{MUTED}; --line:{LINE}; --mint:{MINT}; --amber:{AMBER}; --coral:{CORAL}; }}
html, body, .stApp, .stMarkdown, .stButton button, .stDownloadButton button, input, textarea, label, p, li, td, th, h1, h2, h3, h4,
[data-baseweb="tab"], [data-baseweb="select"] {{ font-family: 'Lato', 'Segoe UI', system-ui, sans-serif; }}
[data-testid="stIconMaterial"], span[class*="material-symbols"] {{ font-family: 'Material Symbols Rounded' !important; }}
.stApp {{ background:{CANVAS}; color:{INK}; }}
.block-container {{ max-width:1320px; padding-top:1.1rem; padding-bottom:4rem; }}

/* chrome */
#MainMenu, footer, [data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stStatusWidget"] {{ display:none !important; }}
header[data-testid="stHeader"] {{ background:transparent; height:0; min-height:0; }}
section[data-testid="stSidebar"], [data-testid="collapsedControl"], [data-testid="stSidebarCollapsedControl"] {{ display:none !important; }}
h1,h2,h3,h4 {{ color:{INK}; font-weight:900; letter-spacing:-.01em; }}
a {{ color:{VIOLET}; }}

/* top bar */
.gs-brand {{ display:flex; align-items:center; gap:.65rem; padding:.25rem 0; }}
.gs-logo {{ width:42px; height:42px; border-radius:12px; background:linear-gradient(135deg,{VIOLET},#9a7bff); display:flex; align-items:center;
  justify-content:center; box-shadow:0 6px 16px rgba(107,78,234,.35); }}
.gs-brand b {{ font-size:1.25rem; font-weight:900; color:{INK}; letter-spacing:-.02em; line-height:1; }}
.gs-brand small {{ display:block; font-size:.62rem; letter-spacing:.12em; text-transform:uppercase; color:{MUTED}; font-weight:700; margin-top:3px; }}

/* nav pills: a horizontal radio */
div.st-key-nav div[role="radiogroup"] {{ gap:.4rem; flex-wrap:nowrap; justify-content:center; }}
div.st-key-nav label[data-testid="stRadioOption"] {{ background:#fff; border:1px solid {LINE}; border-radius:999px; padding:.4rem .95rem; cursor:pointer;
  margin:0; transition:all .15s; box-shadow:0 1px 2px rgba(80,50,200,.04); white-space:nowrap; }}
div.st-key-nav label[data-testid="stRadioOption"]:hover {{ border-color:{VIOLET}; }}
div.st-key-nav label[data-testid="stRadioOption"] > div > div > div:first-child {{ display:none; }}
div.st-key-nav label[data-testid="stRadioOption"] p {{ font-weight:900; font-size:.88rem; color:{INK}; margin:0; }}
div.st-key-nav label[data-testid="stRadioOption"][data-selected="true"] {{ background:{VIOLET}; border-color:{VIOLET}; box-shadow:0 6px 14px rgba(107,78,234,.32); }}
div.st-key-nav label[data-testid="stRadioOption"][data-selected="true"] p {{ color:#fff; }}

/* cards */
.gs-card {{ background:#fff; border:1px solid {LINE}; border-radius:18px; box-shadow:0 6px 24px rgba(80,50,200,.06); padding:1.05rem 1.25rem; }}
.gs-card h4 {{ margin:0 0 .6rem; font-size:1.02rem; }}
.gs-sub {{ color:{MUTED}; font-size:.85rem; }}
.gs-title {{ font-size:2rem; font-weight:900; letter-spacing:-.02em; margin:.2rem 0 0; color:{INK}; }}
.gs-eyebrow {{ font-size:.72rem; font-weight:900; letter-spacing:.14em; text-transform:uppercase; color:{VIOLET}; }}

/* hero with playful shapes */
.gs-hero {{ position:relative; overflow:hidden; border-radius:24px; padding:2.2rem 2.4rem; background:linear-gradient(120deg,#f1ecff 0%,#e6defe 55%,#dcd2ff 100%);
  border:1px solid #e1d9ff; margin-bottom:1.1rem; }}
.gs-hero h1 {{ font-size:2.9rem; line-height:1.02; margin:.2rem 0 .6rem; font-weight:900; }}
.gs-hero p {{ color:#4a4172; font-size:1.05rem; max-width:620px; margin:0; }}
.gs-hero .s1 {{ position:absolute; right:60px; top:22px; width:92px; height:92px; border-radius:26px; background:#b79bff; transform:rotate(14deg); opacity:.85; }}
.gs-hero .s2 {{ position:absolute; right:150px; top:98px; width:0; height:0; border-left:34px solid transparent; border-right:34px solid transparent;
  border-bottom:58px solid {YELLOW}; transform:rotate(18deg); }}
.gs-hero .s3 {{ position:absolute; right:-30px; bottom:-34px; width:150px; height:150px; border-radius:50%; background:{MINT}; opacity:.9; }}
.gs-hero .s4 {{ position:absolute; right:190px; bottom:18px; width:58px; height:58px; border-radius:50%; background:{SKY}; opacity:.9; }}
.gs-hero .s5 {{ position:absolute; right:30px; bottom:96px; width:30px; height:30px; border-radius:10px; background:{PINK}; transform:rotate(-12deg); }}

/* KPI tiles */
.gs-kpi {{ background:#fff; border:1px solid {LINE}; border-radius:18px; padding:1rem 1.1rem; display:flex; gap:.9rem; align-items:center;
  box-shadow:0 6px 24px rgba(80,50,200,.06); }}
.gs-kpi .ic {{ width:46px; height:46px; border-radius:14px; display:flex; align-items:center; justify-content:center; flex:none; font-size:1.3rem; }}
.gs-kpi .v {{ font-size:1.9rem; font-weight:900; line-height:1; color:{INK}; }}
.gs-kpi .l {{ font-size:.74rem; font-weight:700; letter-spacing:.05em; text-transform:uppercase; color:{MUTED}; margin-top:3px; }}

/* pills and tags */
.pill {{ display:inline-block; padding:.18rem .7rem; border-radius:999px; font-size:.74rem; font-weight:900; letter-spacing:.01em; }}
.pill-advance {{ background:#e3f8f0; color:#0e8a64; }} .pill-review {{ background:#fff3dc; color:#a76a00; }} .pill-decline {{ background:#fde8e8; color:#c23b3b; }}
.tag {{ display:inline-block; padding:.12rem .55rem; border-radius:8px; font-size:.72rem; font-weight:700; background:#f1edff; color:{VIOLET_DARK}; margin:2px 3px 2px 0; }}
.tag-good {{ background:#e3f8f0; color:#0e8a64; }} .tag-weak {{ background:#fff3dc; color:#a76a00; }} .tag-bad {{ background:#fde8e8; color:#c23b3b; }}

/* kanban */
.gs-colhead {{ display:flex; align-items:center; gap:.55rem; background:#fff; border:1px solid {LINE}; border-radius:14px; padding:.65rem .9rem;
  margin-bottom:.7rem; box-shadow:0 3px 12px rgba(80,50,200,.05); }}
.gs-colhead .dot {{ width:12px; height:12px; border-radius:50%; }}
.gs-colhead b {{ font-weight:900; font-size:.98rem; }}
.gs-colhead .n {{ margin-left:auto; background:#f1edff; color:{VIOLET_DARK}; border-radius:999px; padding:.05rem .65rem; font-weight:900; font-size:.8rem; }}
.gs-app {{ background:#fff; border:1px solid {LINE}; border-radius:16px; padding:.8rem .9rem; margin-bottom:.15rem; display:flex; gap:.75rem; align-items:center;
  box-shadow:0 4px 14px rgba(80,50,200,.06); transition:transform .12s, box-shadow .12s; }}
.gs-app:hover {{ transform:translateY(-2px); box-shadow:0 10px 24px rgba(80,50,200,.14); }}
.gs-app .nm {{ font-weight:900; font-size:.98rem; line-height:1.15; color:{INK}; }}
.gs-app .mt {{ font-size:.76rem; color:{MUTED}; margin-top:2px; }}
.gs-avatar {{ width:40px; height:40px; border-radius:12px; color:#fff; display:flex; align-items:center; justify-content:center; font-weight:900; flex:none; }}

/* detail */
.gs-detail-hero {{ background:#fff; border:1px solid {LINE}; border-radius:22px; padding:1.3rem 1.5rem; box-shadow:0 6px 24px rgba(80,50,200,.07); }}
.gs-dimrow {{ display:flex; align-items:center; gap:.7rem; margin:.5rem 0; }}
.gs-dimrow .n {{ flex:0 0 40%; font-weight:700; font-size:.86rem; }}
.gs-dimrow .b {{ flex:1; height:10px; background:#f1edff; border-radius:999px; overflow:hidden; }}
.gs-dimrow .b i {{ display:block; height:100%; border-radius:999px; }}
.gs-dimrow .v {{ flex:0 0 3.2rem; text-align:right; font-weight:900; font-size:.86rem; }}
.gs-dimrow .w {{ flex:0 0 2.6rem; text-align:right; color:{MUTED}; font-size:.74rem; font-weight:700; }}
.gs-quote {{ border-left:4px solid #cdbfff; background:#faf8ff; border-radius:0 12px 12px 0; padding:.55rem .85rem; margin:.4rem 0; font-size:.9rem; }}
.gs-quote small {{ color:{MUTED}; display:block; margin-top:2px; }}
.gs-step {{ display:flex; gap:.75rem; margin:.5rem 0; align-items:flex-start; }}
.gs-step .no {{ flex:none; width:26px; height:26px; border-radius:50%; background:#f1edff; color:{VIOLET_DARK}; font-weight:900; display:flex; align-items:center; justify-content:center; font-size:.8rem; }}

/* streamlit widgets */
.stButton > button, .stDownloadButton > button, div[data-testid="stFormSubmitButton"] > button {{ border-radius:999px; font-weight:900; border:1px solid {LINE}; padding:.45rem 1.2rem;
  background:#fff; color:{INK}; transition:all .15s; }}
.stButton > button:hover, .stDownloadButton > button:hover {{ border-color:{VIOLET}; color:{VIOLET}; }}
.stButton > button[kind="primary"], div[data-testid="stFormSubmitButton"] > button[kind="primary"], .stDownloadButton > button[kind="primary"] {{
  background:{VIOLET}; color:#fff; border-color:{VIOLET}; box-shadow:0 6px 16px rgba(107,78,234,.35); }}
.stButton > button[kind="primary"]:hover {{ background:{VIOLET_DARK}; color:#fff; }}
div[data-testid="stFileUploaderDropzone"] {{ border:2px dashed #c9bbff; background:#faf8ff; border-radius:16px; }}
div[data-baseweb="input"], div[data-baseweb="textarea"], div[data-baseweb="select"] > div {{ border-radius:12px !important; }}
button[data-baseweb="tab"] {{ font-weight:900; }}
div[data-baseweb="tab-list"] {{ gap:.3rem; }}
button[data-baseweb="tab"][aria-selected="true"] {{ color:{VIOLET}; }}
div[data-baseweb="tab-highlight"] {{ background-color:{VIOLET} !important; height:3px; border-radius:3px; }}
div[data-testid="stExpander"] {{ border:1px solid {LINE}; border-radius:14px; background:#fff; }}
div[data-testid="stDataFrame"] {{ border:1px solid {LINE}; border-radius:14px; overflow:hidden; }}
div[data-testid="stAlert"] {{ border-radius:14px; }}
div[data-testid="stMetric"] {{ background:#fff; border:1px solid {LINE}; border-radius:16px; padding:.8rem 1rem; }}
@media (max-width: 900px) {{ .gs-hero h1 {{ font-size:2rem; }} .gs-hero .s1,.gs-hero .s2,.gs-hero .s4 {{ display:none; }} }}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
