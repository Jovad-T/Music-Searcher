import streamlit as st

CAMELOT_COLORS = {
    "1A": "#56F1D0", "1B": "#22E6B8",
    "2A": "#6FF59B", "2B": "#36E877",
    "3A": "#A3F764", "3B": "#7CEB34",
    "4A": "#E5F252", "4B": "#D6E81C",
    "5A": "#FFD15C", "5B": "#FFB82E",
    "6A": "#FFA066", "6B": "#FF7A33",
    "7A": "#FF758F", "7B": "#FF4D6D",
    "8A": "#F071C8", "8B": "#E044B2",
    "9A": "#C77DFF", "9B": "#A855F7",
    "10A": "#8E9BFF", "10B": "#6375FF",
    "11A": "#5EC8FF", "11B": "#2CB5FF",
    "12A": "#4AE3F5", "12B": "#01D4E6",
}


def get_theme_palette(theme_name="Dark"):
    if theme_name == "Dark":
        return {
            "BG_MAIN": "#0B0C0E",
            "BG_GRAD": "#131820",
            "BG_CARD": "#14171D",
            "BG_HOVER": "#1C212A",
            "BG_SEC": "#0F1116",
            "BG_ELEVATED": "#191D25",
            "TEXT_MAIN": "#F8FAFC",
            "TEXT_SUB": "#CBD5E1",
            "TEXT_MUTED": "#8E96A4",
            "TEXT_DARK": "#646E7E",
            "BORDER": "#232834",
            "BORDER_BRIGHT": "#323A4A",
            "ACCENT": "#01FF95",       # Beatport Signature Neon Green
            "ACCENT_HOVER": "#34FFA9",
            "ACCENT_TEXT": "#06110B",
            "CYAN": "#00D4FF",
            "SUCCESS": "#01FF95",
            "WARN": "#FFB82E",
            "DANGER": "#FF4D6D",
            "PURPLE": "#B77BFF",
        }
    return {
        "BG_MAIN": "#F3F5F8",
        "BG_GRAD": "#E8EDF4",
        "BG_CARD": "#FFFFFF",
        "BG_HOVER": "#F1F5F9",
        "BG_SEC": "#F8FAFC",
        "BG_ELEVATED": "#FFFFFF",
        "TEXT_MAIN": "#0B0F17",
        "TEXT_SUB": "#1E293B",
        "TEXT_MUTED": "#475569",
        "TEXT_DARK": "#64748B",
        "BORDER": "#CBD5E1",
        "BORDER_BRIGHT": "#94A3B8",
        "ACCENT": "#00A862",
        "ACCENT_HOVER": "#008A50",
        "ACCENT_TEXT": "#FFFFFF",
        "CYAN": "#0284C7",
        "SUCCESS": "#009957",
        "WARN": "#D97706",
        "DANGER": "#DC2626",
        "PURPLE": "#7C3AED",
    }


def camelot_badge_html(camelot, rb_key=None):
    color = CAMELOT_COLORS.get(str(camelot or "").upper(), "#01FF95")
    label = f"{rb_key} · {camelot}" if rb_key else str(camelot or "-")
    return (
        f"<span style='display:inline-block; font-family:\"JetBrains Mono\",monospace; "
        f"font-size:12px; font-weight:800; color:{color}; background:{color}1A; "
        f"border:1px solid {color}66; border-radius:4px; padding:2px 7px; "
        f"letter-spacing:0.03em; white-space:nowrap;'>{label}</span>"
    )


def inject_beatport_theme(p):
    st.markdown(
        f"""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&family=JetBrains+Mono:wght@500;700;800&display=swap');

    [data-testid="stHeader"],
    [data-testid="stToolbar"],
    footer,
    [class*="viewerBadge"],
    [data-testid="stStatusWidget"],
    [data-testid="stDecoration"] {{
        display: none !important;
        visibility: hidden !important;
        opacity: 0 !important;
        pointer-events: none !important;
    }}

    html, body, [class*="css"] {{
        font-family: 'Inter', 'Malgun Gothic', -apple-system, BlinkMacSystemFont, sans-serif !important;
    }}

    [data-testid="stAppViewContainer"] {{
        background-color: {p['BG_MAIN']} !important;
        background-image:
            radial-gradient(ellipse 80% 35% at 50% -10%, {p['ACCENT']}14 0%, transparent 65%),
            linear-gradient(180deg, {p['BG_GRAD']} 0%, {p['BG_MAIN']} 260px) !important;
        color: {p['TEXT_MAIN']} !important;
    }}

    .stApp {{
        background-color: transparent !important;
        color: {p['TEXT_MAIN']} !important;
    }}

    .block-container {{
        padding-top: 0.75rem !important;
        padding-bottom: 1.5rem !important;
        padding-left: 1.25rem !important;
        padding-right: 1.25rem !important;
        max-width: 100% !important;
    }}

    /* Ensure embedded digging browser fills 100% of split pane without horizontal clipping */
    iframe[data-testid="stIFrame"],
    [data-testid="stIFrame"],
    .stIFrame,
    .element-container:has(iframe) {{
        width: 100% !important;
        max-width: 100% !important;
    }}
    iframe[data-testid="stIFrame"] {{
        border: 1px solid {p['BORDER']} !important;
        border-radius: 8px !important;
        background: #ffffff !important;
    }}

    /* Beatport Brand Header Strip */
    .bp-brand-bar {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 10px 16px;
        margin-bottom: 12px;
        background: {p['BG_CARD']};
        border: 1px solid {p['BORDER']};
        border-radius: 8px;
    }}
    .bp-brand-left {{
        display: flex;
        align-items: center;
        gap: 12px;
    }}
    .bp-logo-mark {{
        width: 34px;
        height: 34px;
        border-radius: 6px;
        background: linear-gradient(135deg, {p['ACCENT']} 0%, {p['CYAN']} 100%);
        color: #06110B;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        font-weight: 900;
        font-size: 16px;
        letter-spacing: -0.04em;
        box-shadow: 0 0 18px {p['ACCENT']}45;
    }}
    .bp-brand-title {{
        font-size: 17px;
        font-weight: 900;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        color: {p['TEXT_MAIN']};
        line-height: 1.1;
    }}
    .bp-brand-sub {{
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 0.14em;
        text-transform: uppercase;
        color: {p['ACCENT']};
        margin-top: 2px;
    }}
    .bp-live-pill {{
        font-family: 'JetBrains Mono', monospace;
        font-size: 11px;
        font-weight: 700;
        color: {p['ACCENT']};
        background: {p['ACCENT']}18;
        border: 1px solid {p['ACCENT']}55;
        border-radius: 4px;
        padding: 4px 10px;
        letter-spacing: 0.06em;
        text-transform: uppercase;
    }}

    /* Hero / Section Banner */
    .ai-box, .bp-hero {{
        background: linear-gradient(135deg, {p['BG_CARD']} 0%, {p['BG_ELEVATED']} 100%);
        border: 1px solid {p['BORDER']};
        border-left: 3px solid {p['ACCENT']};
        border-radius: 8px;
        padding: 18px 22px;
        margin-bottom: 14px;
    }}
    .bp-hero-kicker {{
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 0.14em;
        text-transform: uppercase;
        color: {p['ACCENT']};
        margin-bottom: 4px;
    }}
    .bp-hero-title {{
        font-size: 21px;
        font-weight: 900;
        color: {p['TEXT_MAIN']};
        margin: 0 0 4px 0;
        letter-spacing: -0.01em;
    }}
    .bp-hero-desc {{
        font-size: 13.5px;
        color: {p['TEXT_MUTED']};
        margin: 0;
    }}

    /* KPI Stat Cards */
    .bp-kpi {{
        background: {p['BG_CARD']};
        border: 1px solid {p['BORDER']};
        border-radius: 8px;
        padding: 14px 16px;
        transition: border-color 0.15s ease;
    }}
    .bp-kpi:hover {{
        border-color: {p['ACCENT']}88;
    }}
    .bp-kpi-label {{
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 0.1em;
        text-transform: uppercase;
        color: {p['TEXT_MUTED']};
        margin-bottom: 6px;
    }}
    .bp-kpi-val {{
        font-family: 'JetBrains Mono', monospace;
        font-size: 24px;
        font-weight: 800;
        color: {p['TEXT_MAIN']};
        line-height: 1.1;
    }}
    .bp-kpi-sub {{
        font-size: 12px;
        color: {p['ACCENT']};
        font-weight: 600;
        margin-top: 4px;
    }}

    /* Beatport Section Heading */
    .bp-sec-head {{
        font-size: 12px;
        font-weight: 800;
        letter-spacing: 0.12em;
        text-transform: uppercase;
        color: {p['TEXT_MUTED']};
        border-bottom: 1px solid {p['BORDER']};
        padding-bottom: 7px;
        margin: 14px 0 12px 0;
    }}
    .bp-sec-head span {{
        color: {p['ACCENT']};
    }}

    /* Tabs (Beatport Crisp Underline) */
    button[data-baseweb="tab"] {{
        color: {p['TEXT_MUTED']} !important;
        font-size: 13.5px !important;
        font-weight: 800 !important;
        letter-spacing: 0.04em !important;
        text-transform: uppercase !important;
        background-color: transparent !important;
        padding: 9px 16px !important;
        transition: all 0.15s ease !important;
    }}
    button[data-baseweb="tab"]:hover {{
        color: {p['TEXT_MAIN']} !important;
    }}
    button[data-baseweb="tab"][aria-selected="true"] {{
        color: {p['ACCENT']} !important;
    }}
    div[data-baseweb="tab-highlight"] {{
        background-color: {p['ACCENT']} !important;
        height: 2px !important;
    }}
    div[data-baseweb="tab-border"] {{
        background-color: {p['BORDER']} !important;
    }}

    /* Beatport Search Bar Form */
    div[data-testid="stForm"] {{
        background-color: {p['BG_CARD']} !important;
        border: 1px solid {p['BORDER_BRIGHT']} !important;
        border-radius: 6px !important;
        padding: 4px 6px 4px 12px !important;
        transition: border-color 0.18s ease, box-shadow 0.18s ease !important;
    }}
    div[data-testid="stForm"]:focus-within {{
        border-color: {p['ACCENT']} !important;
        box-shadow: 0 0 0 2px {p['ACCENT']}2A !important;
    }}
    div[data-testid="stForm"] > div[data-testid="stVerticalBlock"] {{
        width: 100% !important;
        display: flex !important;
        flex-direction: row !important;
        align-items: center !important;
        gap: 10px !important;
        margin: 0 !important;
        padding: 0 !important;
    }}
    .stTextInput {{
        flex-grow: 1 !important;
    }}
    .stTextInput div[data-baseweb="base-input"],
    .stTextInput div[data-baseweb="input"],
    .stNumberInput div[data-baseweb="base-input"] {{
        background-color: {p['BG_CARD']} !important;
        border: 1px solid {p['BORDER']} !important;
        border-radius: 6px !important;
        color: {p['TEXT_MAIN']} !important;
    }}
    div[data-testid="stForm"] .stTextInput div[data-baseweb="base-input"],
    div[data-testid="stForm"] .stTextInput div[data-baseweb="input"] {{
        border: none !important;
        box-shadow: none !important;
    }}
    .stTextInput input, .stNumberInput input {{
        background-color: transparent !important;
        color: {p['TEXT_MAIN']} !important;
        font-size: 14px !important;
    }}
    div[data-testid="stForm"] .stTextInput input {{
        height: 40px !important;
        padding-left: 32px !important;
        background-image: url('data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="%23{p["ACCENT"][1:]}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line></svg>') !important;
        background-repeat: no-repeat !important;
        background-position: 6px center !important;
    }}
    .stTextInput input::placeholder, .stTextArea textarea::placeholder {{
        color: {p['TEXT_DARK']} !important;
        opacity: 1 !important;
    }}

    /* Form Submit & Primary/Secondary Buttons (Beatport Sharp Pill Style) */
    .stFormSubmitButton {{
        margin: 0 !important;
        width: auto !important;
        flex-shrink: 0 !important;
    }}
    .stFormSubmitButton button,
    .stButton button[kind="primary"] {{
        background-color: {p['ACCENT']} !important;
        color: {p['ACCENT_TEXT']} !important;
        border: 1px solid {p['ACCENT']} !important;
        border-radius: 6px !important;
        font-weight: 800 !important;
        font-size: 13px !important;
        letter-spacing: 0.04em !important;
        text-transform: uppercase !important;
        transition: all 0.15s ease !important;
        white-space: nowrap !important;
    }}
    .stFormSubmitButton button:hover,
    .stButton button[kind="primary"]:hover {{
        background-color: {p['ACCENT_HOVER']} !important;
        border-color: {p['ACCENT_HOVER']} !important;
        box-shadow: 0 0 14px {p['ACCENT']}45 !important;
        color: {p['ACCENT_TEXT']} !important;
    }}
    .st-key-btn_clipboard_search button {{
        min-height: 50px !important;
        height: 50px !important;
        padding-top: 0 !important;
        padding-bottom: 0 !important;
    }}

    .stButton button[kind="secondary"],
    .stDownloadButton button,
    [data-testid="stPopover"] button {{
        background-color: {p['BG_CARD']} !important;
        color: {p['TEXT_SUB']} !important;
        border: 1px solid {p['BORDER']} !important;
        border-radius: 6px !important;
        font-weight: 700 !important;
        font-size: 13px !important;
        letter-spacing: 0.02em !important;
        transition: all 0.15s ease !important;
        white-space: nowrap !important;
    }}
    .stButton button[kind="secondary"]:hover,
    .stDownloadButton button:hover,
    [data-testid="stPopover"] button:hover {{
        border-color: {p['ACCENT']} !important;
        color: {p['ACCENT']} !important;
        background-color: {p['BG_HOVER']} !important;
    }}

    /* Track Table Metadata Pills */
    .format-badge {{
        font-family: 'JetBrains Mono', monospace;
        background-color: {p['ACCENT']}1A;
        color: {p['ACCENT']};
        font-size: 11px;
        font-weight: 800;
        padding: 2px 6px;
        border-radius: 4px;
        margin-left: 6px;
        border: 1px solid {p['ACCENT']}55;
        letter-spacing: 0.05em;
    }}
    .meta-pill {{
        font-family: 'JetBrains Mono', monospace;
        background-color: {p['BG_SEC']};
        color: {p['TEXT_SUB']};
        font-size: 12.5px;
        padding: 6px 4px;
        border-radius: 4px;
        font-weight: 700;
        text-align: center;
        border: 1px solid {p['BORDER']};
        display: block;
        width: 100%;
    }}

    /* Containers & Expanders */
    [data-testid="stVerticalBlockBorderWrapper"] {{
        background-color: {p['BG_CARD']} !important;
        border: 1px solid {p['BORDER']} !important;
        border-radius: 8px !important;
    }}
    [data-testid="stExpander"] {{
        background-color: {p['BG_CARD']} !important;
        border: 1px solid {p['BORDER']} !important;
        border-radius: 8px !important;
    }}

    /* Widget Labels & Inputs */
    div[data-testid="stWidgetLabel"] p,
    div[data-testid="stWidgetLabel"] label {{
        color: {p['TEXT_SUB']} !important;
        font-size: 13px !important;
        font-weight: 700 !important;
        letter-spacing: 0.02em !important;
    }}
    div[data-testid="stTextArea"] div[data-baseweb="textarea"],
    div[data-testid="stTextArea"] div[data-baseweb="base-input"] {{
        height: auto !important;
        overflow: visible !important;
    }}
    .stTextArea textarea {{
        background-color: {p['BG_CARD']} !important;
        color: {p['TEXT_MAIN']} !important;
        border: 1px solid {p['BORDER']} !important;
        border-radius: 6px !important;
        font-size: 14px !important;
        line-height: 1.5 !important;
        field-sizing: content !important;
        height: auto !important;
        min-height: 85px !important;
        overflow-y: hidden !important;
        resize: none !important;
    }}
    .stTextArea textarea:focus {{
        border-color: {p['ACCENT']} !important;
        box-shadow: 0 0 0 2px {p['ACCENT']}25 !important;
    }}
    div[data-baseweb="select"] > div {{
        border: 1px solid {p['BORDER']} !important;
        border-radius: 6px !important;
        background-color: {p['BG_CARD']} !important;
        color: {p['TEXT_MAIN']} !important;
    }}
    div[data-baseweb="tag"] {{
        background-color: {p['ACCENT']}1F !important;
        border: 1px solid {p['ACCENT']}66 !important;
        border-radius: 4px !important;
    }}
    div[data-baseweb="tag"] * {{
        background-color: transparent !important;
        color: {p['ACCENT']} !important;
        font-weight: 700 !important;
    }}
</style>
""",
        unsafe_allow_html=True,
    )
