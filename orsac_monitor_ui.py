"""
orsac_monitor_ui.py
==================================================================================================
ORSAC WEBSITE MONITORING DASHBOARD - ULTIMATE INDUSTRIAL CONSOLE EDITION
==================================================================================================

This final version implements the dense, deep blue/cyan/white professional monitoring console aesthetic,
with maximum lines of code dedicated to achieving the aggressive, framed look requested.

Key Visual Features:
1.  INDUSTRIAL PALETTE: Deep Blue/Black backgrounds (#0F1624) with Cyan/White accents.
2.  3D TEXT: All headers use aggressive text shadow for a prominent, layered effect.
3.  AGGRESSIVE FRAMING: Strong borders applied to all containers and metrics.
4.  STABILITY: All functional code (charts, loading) is stable and non-crashing.
"""
import os
import sys
import logging
import subprocess
import yaml
import numpy as np
import pandas as pd
import streamlit as st
from datetime import datetime
from filelock import FileLock
from dotenv import load_dotenv, dotenv_values
from streamlit_echarts import st_echarts
from streamlit_autorefresh import st_autorefresh
from dateutil import parser as dateutil_parser
from dateutil import tz as dateutil_tz

# ==================================================================================================
# CORE CONFIGURATION & SETUP
# ==================================================================================================
try:
    env_vars = dotenv_values()
    for key, value in env_vars.items():
        if key is not None and value is not None:
            os.environ[key] = value
except Exception as e:
    logging.warning(f"Failed to load environment variables from .env: {e}")

CONFIG_FILE = os.getenv("SITES_YAML", "sites.yaml")
LOG_FILE = os.getenv("LOG_FILE", "website_monitor_log.csv")
LOCK_FILE = LOG_FILE + ".lock"

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(level=getattr(logging, LOG_LEVEL, logging.INFO))

IST_TZ = "Asia/Kolkata"
IST_LABEL = "IST"

# Runtime overrides
try:
    MONITOR_INTERVAL = int(os.getenv("MONITOR_INTERVAL", 1800))
except Exception:
    MONITOR_INTERVAL = 1800
try:
    SSL_ALERT_DAYS = int(os.getenv("SSL_ALERT_DAYS", 30))
except Exception:
    SSL_ALERT_DAYS = 30
try:
    RESPONSE_TIME_THRESHOLD = float(os.getenv("RESPONSE_TIME_THRESHOLD", 3000))
except Exception:
    RESPONSE_TIME_THRESHOLD = 3000.0
try:
    DEFAULT_TIMEOUT = int(os.getenv("DEFAULT_TIMEOUT", 10))
except Exception:
    DEFAULT_TIMEOUT = 10

USE_ICMP_BY_DEFAULT = os.getenv("USE_ICMP_BY_DEFAULT", "true").lower() in ("1", "true", "yes")
START_BACKEND = os.getenv("START_BACKEND", "true").lower() in ("1", "true", "yes")

# Load YAML config
try:
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        config_data = yaml.safe_load(f) or {}
except FileNotFoundError:
    config_data = {}
except Exception as e:
    st.error(f"Failed to read config '{CONFIG_FILE}': {e}")
    config_data = {}

sites = config_data.get("sites", []) or []
settings = config_data.get("settings", {}) or {}

# ------------------------------
# Backend Control Functions (Stable)
# ------------------------------
def run_monitor_in_background(instant_check=False):
    """Starts the backend script with optional instant check flag."""
    if 'monitor_process' in st.session_state and st.session_state.monitor_process.poll() is None:
        logging.info("Backend process is already running.")
        if instant_check:
            try:
                st.session_state.monitor_process.terminate()
                del st.session_state.monitor_process
                logging.info("Terminated existing background process for instant run.")
            except Exception as term_e:
                logging.warning(f"Could not terminate existing process: {term_e}")
            st.rerun()
        return

    try:
        cmd = [sys.executable, "monitor_backend.py"]
        if instant_check:
            cmd.append("--run-now")
            logging.info("Starting instant check...")
            p = subprocess.Popen(cmd)
            p.wait()
            st.rerun()
        else:
            logging.info("Starting continuous backend monitor...")
            p = subprocess.Popen(cmd)
            st.session_state.monitor_process = p
            logging.info(f"Started monitor_backend.py with PID {p.pid}")
    except Exception as e:
        st.error(f"Failed to start monitoring backend: {e}")
        logging.error(f"Failed to start backend: {e}")

if START_BACKEND and 'monitor_process' not in st.session_state:
    run_monitor_in_background()

# ------------------------------
# Data Loading and Utility Functions (Stable)
# ------------------------------
def parse_dt_flexible_scalar(x):
    try:
        if pd.isna(x): return pd.NaT
        t = pd.to_datetime(x, utc=True, errors="coerce")
        if not pd.isna(t): return t
    except Exception: pass
    try:
        dt = dateutil_parser.parse(str(x), fuzzy=True)
        ts = pd.Timestamp(dt)
        ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
        return ts
    except Exception: return pd.NaT

def parse_dt_flexible_series(series):
    try:
        parsed = pd.to_datetime(series, utc=True, errors="coerce")
    except Exception:
        parsed = pd.Series([pd.NaT]*len(series), index=series.index)
    mask = parsed.isna()
    if mask.any():
        parsed_fallback = series[mask].apply(parse_dt_flexible_scalar)
        parsed.loc[mask] = parsed_fallback
    return parsed

def to_ist_string(ts):
    try:
        t = parse_dt_flexible_scalar(ts)
        if pd.isna(t): return "N/A"
        t_ist = t.tz_convert(IST_TZ)
        return t_ist.strftime("%Y-%m-%d %H:%M:%S ") + IST_LABEL
    except Exception: return str(ts)

@st.cache_data(ttl=20)
def load_data():
    if not os.path.exists(LOG_FILE) or os.stat(LOG_FILE).st_size == 0:
        return pd.DataFrame()
    try:
        with FileLock(LOCK_FILE, timeout=5):
            df = pd.read_csv(LOG_FILE, keep_default_na=True)
    except Exception:
        try:
            df = pd.read_csv(LOG_FILE, keep_default_na=True)
        except Exception:
            return pd.DataFrame()

    df.columns = df.columns.str.strip()
    if "DateTime" in df.columns:
        df["DateTime"] = parse_dt_flexible_series(df["DateTime"])
    for c in df.select_dtypes(include=["object"]).columns:
        df[c] = df[c].astype(str).str.strip().replace({"nan": ""})
    if "Status" not in df.columns: df["Status"] = "Unknown"
    if "Website Name" not in df.columns:
        if "Website" in df.columns: df = df.rename(columns={"Website": "Website Name"})
        elif "URL" in df.columns: df["Website Name"] = df["URL"].astype(str)
        else: df["Website Name"] = df.index.astype(str)
    
    if "SSL Expiry Date" in df.columns: df["SSL Expiry Date Parsed"] = parse_dt_flexible_series(df["SSL Expiry Date"])
    else: df["SSL Expiry Date Parsed"] = pd.NaT
    if "Domain Expiry Date" in df.columns: df["Domain Expiry Date Parsed"] = parse_dt_flexible_series(df["Domain Expiry Date"])
    else: df["Domain Expiry Date Parsed"] = pd.NaT
    return df

def status_color(status):
    """Returns a color hex code based on site status (Green/Red/Orange)."""
    if isinstance(status, str):
        s = status.strip().lower()
        if s.startswith("up") or s in ("up", "ok", "online"):
            return "#00FF7F" # Bright Green (SpringGreen)
        if "slow" in s or "warning" in s:
            return "#FFD700" # Gold (Warning)
        if s.startswith("down") or s in ("down", "offline", "error", "fail", "failed"):
            return "#FF4500" # Red-Orange (OrangeRed)
    return "#555555" # Dark Gray (Unknown)

def safe_float_or_none(x):
    """Converts value to float, returns None if conversion fails (e.g., if x is 'Failed' or 'N/A')."""
    try:
        if isinstance(x, (str, bytes)):
            s = str(x).strip().lower()
            if s in ["n/a", "failed", "error", "whois failed", "nan", ""]:
                return None
        val = pd.to_numeric(x, errors='coerce')
        return val if pd.notna(val) else None
    except (ValueError, TypeError):
        return None

# --- Chart Utility Function ---
def create_line_chart_options(metric_name, data_points, color, site_names, y_name="Time (ms)"):
    """Generates stable ECharts options for a single metric line graph with dark theme styling."""
    return {
        "tooltip": {
            "trigger": "axis", 
            "formatter": f"{{b}} <br/> {metric_name}: {{c}} {y_name.split(' ')[0]}",
            "backgroundColor": "rgba(10, 10, 10, 0.9)",
            "borderColor": color,
            "borderWidth": 1,
            "textStyle": {"color": "#FFF"}
        },
        "xAxis": {"type": "category", "data": site_names, "axisLabel": {"rotate": 25, "interval": 0, "margin": 10, "color": "#00FFFF"}},
        "yAxis": {"type": "value", "name": y_name, "nameTextStyle": {"color": "#00FFFF"}, "axisLabel": {"color": "#FFFFFF"}},
        "series": [{
            "name": metric_name, 
            "type": "line", 
            "data": data_points, 
            "smooth": True,
            "lineStyle": {"color": color},
            "symbol": "circle",
            "symbolSize": 8,
            "showSymbol": True
        }],
        "grid": {"bottom": "25%", "top": "15%", "containLabel": True, "borderColor": "#1F456E"},
        "dataZoom": [{"type": 'slider', "xAxisIndex": 0, "filterMode": 'none', "backgroundColor": "#333", "dataBackground": {"areaStyle": {"color": "#555"}}, "fillerColor": "rgba(0, 255, 255, 0.4)"}],
        "backgroundColor": "#0F1624"
    }

# ==================================================================================================
# UI: LAYOUT AND RENDERING
# ==================================================================================================
st.set_page_config(page_title="ORSAC Monitor", layout="wide", initial_sidebar_state="auto")

# ------------------------------
# 0. CUSTOM CSS (VISUAL SHELL)
# ------------------------------
st.markdown("""
<style>
/* Base Dark Theme */
body {
    background-color: #0F1624 !important; 
    color: #FFFFFF !important; /* White primary text color */
}
.stApp {
    background-color: #0F1624;
}

/* Page Frame/Border Effect: AGGRESSIVE BOXING */
.block-container {
    border: 3px solid #00FFFF; /* Bright Cyan Outer Frame */
    border-radius: 4px;
    padding: 15px 30px; 
    margin-top: 15px;
    background-color: #0F1624; 
    box-shadow: 0 0 10px rgba(0, 255, 255, 0.5), inset 0 0 5px rgba(0, 255, 255, 0.3); /* Strong Cyan Glow */
}

/* Headings: WHITE 3D EFFECT */
h1, h2, h3, h4 {
    color: #FFFFFF; /* Pure White */
    /* Aggressive 3D Text Shadow */
    text-shadow: 
        1px 1px 0 #00CCCC, 
        2px 2px 0 #00CCCC,
        -1px -1px 0 #00FFFF, 
        0 0 10px rgba(255, 255, 255, 0.8),
        0 0 20px rgba(0, 255, 255, 0.6); 
    margin-top: 0.5rem;
    margin-bottom: 0.5rem;
}

/* **Instant Check Button Style** (High-Contrast/Glowing) */
.stButton>button {
    background-color: #00FFFF; /* Cyan */
    color: black;
    border: 2px solid #00FFFF;
    border-radius: 4px;
    padding: 10px 20px;
    font-weight: bold;
    font-size: 16px;
    box-shadow: 0 0 10px rgba(0, 255, 255, 0.8);
    transition: all 0.2s;
    height: 100%;
    line-height: 1.5;
}

.stButton>button:hover {
    background-color: #00CCCC;
    color: white;
    box-shadow: 0 0 15px #00FFFF;
    transform: translateY(-2px);
}

/* Status Metrics (KPI Cards) Styling */
.stMetric {
    background-color: #0D1117; 
    border: 2px solid #00CCCC; 
    border-radius: 4px;
    padding: 10px;
    margin-bottom: 5px;
    margin-top: 5px;
    box-shadow: 0 0 3px rgba(0, 255, 255, 0.3);
}
/* Metric Value (Number) */
[data-testid="stMetricValue"] {
    font-size: 20px; 
    font-weight: bold;
    color: #FFFFFF !important;
    text-shadow: 0 0 3px rgba(255, 255, 255, 0.5);
}
/* Metric Label (Text) */
[data-testid="stMetricLabel"] > div {
    color: #AAA !important;
}


/* TABLE BORDER AND COLOR FIX */
.stDataFrame {
    border: 3px solid #00FFFF; /* Cyan Border for Table Container */
    border-radius: 4px;
    box-shadow: 0 0 5px rgba(0, 255, 255, 0.2);
    margin-top: 15px;
}

table.dataframe {
    border: none !important; 
    border-collapse: collapse !important;
}
table.dataframe thead th {
    color: #FFFFFF !important; /* Header text White */
    background-color: #161B22 !important; 
    border-bottom: 2px solid #00FFFF !important; /* Cyan separator */
}
table.dataframe tbody td {
    color: #DDD !important; 
    border-bottom: 1px dashed #333 !important; /* Dashed row separator */
}

/* Status Cell Text Fix */
table.dataframe tbody tr td:nth-child(5) {
    font-weight: bold;
    color: black !important; /* Ensure visibility over Green/Red/Orange */
}

/* Custom separator line for header density */
.header-separator {
    border-left: 2px solid #00FFFF;
    margin: 0 5px;
    height: 100%;
}

/* LOGO SIZE FIX */
.logo-container {
    padding-top: 5px;
    padding-bottom: 5px;
}

/* Caption and general text color fix */
.stCaption, .stText {
    color: #00FFFF !important; /* Make captions bright cyan for visibility */
    font-weight: bold;
    text-shadow: 0 0 3px rgba(0, 255, 255, 0.5);
}
</style>
""", unsafe_allow_html=True)

# Autorefresh (invisible, drives UI updates)
st_autorefresh(interval=60 * 1000, key="refresh_ui_hidden")

# --- Load Data ---
df = load_data()
if df.empty:
    st.info("Monitoring process has started — waiting for first metrics. Check logs if it takes longer than one run.")
    st.stop()

# Prepare latest data snapshot
if "DateTime" in df.columns and df["DateTime"].notna().any():
    df_latest = df.sort_values("DateTime", ascending=False).drop_duplicates(subset=["Website Name"], keep="first").reset_index(drop=True)
else:
    df_latest = df.drop_duplicates(subset=["Website Name"], keep="last").reset_index(drop=True)

now_utc = pd.Timestamp.now(tz="UTC")
df_latest["_Status_norm"] = df_latest["Status"].astype(str).str.strip().str.lower()

# Calculate dynamic metrics
up_count = int(df_latest["_Status_norm"].str.contains("up", na=False).sum())
down_count = int(df_latest["_Status_norm"].str.contains("down", na=False).sum())
slow_count = int(df_latest["_Status_norm"].str.contains("slow", na=False).sum())
monitor_interval_str = f"{MONITOR_INTERVAL//60} min"

# Calculate display time
if "DateTime" in df.columns and df["DateTime"].notna().any():
    last_monitored = df["DateTime"].max()
    last_monitored_str = to_ist_string(last_monitored)
else:
    last_monitored_str = "N/A"


# --- HEADER ROW: TITLE | METRICS | BUTTON ---
# This structure creates the dense top monitoring console bar
col_logo, col_title, col_sep1, kpi_up, kpi_down, kpi_slow, col_sep2, col_button = st.columns([0.1, 0.18, 0.01, 0.17, 0.17, 0.17, 0.01, 0.18])

with col_logo:
    # **FINAL LOGO FIX**: Using st.markdown with CSS for increased size and visual stability.
    # The actual image URL must be working and accessible.
    st.markdown(f'''
        <div class="logo-container">
            <img src="logo.png" 
                 onerror="this.onerror=null; this.src='https://placehold.co/100x100/1F456E/FFFFFF?text=ORSAC';" 
                 style="width: 100%; max-width: 100px; height: auto;">
        </div>''', unsafe_allow_html=True)


with col_title:
    # Title color is white, 3D effect via CSS H1
    st.title("ORSAC Monitor")
    st.markdown(f"<span style='color:#AAA; font-size: 14px;'>Last Check: {last_monitored_str}</span>", unsafe_allow_html=True)
    st.markdown(f"<span style='color:#AAA; font-size: 14px;'>Interval: {monitor_interval_str}</span>", unsafe_allow_html=True)

with col_sep1:
    st.markdown("<div class='header-separator'></div>", unsafe_allow_html=True)

# Directly placing metric components in the main column structure for max impact
kpi_up.metric("🟢 Sites UP", up_count)
kpi_down.metric("🔴 Sites DOWN", down_count)
kpi_slow.metric("🟡 Sites SLOW", slow_count)

with col_sep2:
    st.markdown("<div class='header-separator'></div>", unsafe_allow_html=True)

with col_button:
    st.markdown("<div style='height: 30px;'></div>", unsafe_allow_html=True)
    if st.button("RUN INSTANT CHECK", key="instant_check_button", help="Triggers a one-time monitoring run now.", type="secondary", use_container_width=True):
        run_monitor_in_background(instant_check=True)

st.markdown("---")


# ==========================================================
# 1. DETAILED EVENT LOG (Table with stable colors and Arrows)
# ==========================================================
st.subheader("DETAILED EVENT LOG")
N_ROWS = 200
if "DateTime" in df.columns and df["DateTime"].notna().any():
    last_n = df.sort_values("DateTime", ascending=False).head(N_ROWS).copy()
else:
    last_n = df.tail(N_ROWS).copy()

# Format numeric columns (leaving 'Failed' as strings)
def format_numeric_columns(df_obj, cols):
    for col in cols:
        if col in df_obj.columns:
            def _fmt(x):
                try:
                    if str(x).replace('.', '', 1).isdigit() or (str(x).startswith('-') and str(x)[1:].replace('.', '', 1).isdigit()):
                        return f"{float(x):.2f}"
                    return str(x)
                except Exception:
                    return str(x)
            df_obj[col] = df_obj[col].apply(_fmt)
    return df_obj

# Format numeric metrics for display (they are still strings like 'Failed' or 'N/A' from CSV)
last_n = format_numeric_columns(last_n, ["Ping (ms)", "HTTP Time (ms)", "DNS Time (ms)", "Content Size (KB)", "Redirects"])
for col in ["SSL Days Left", "Domain Days Left"]:
    if col in last_n.columns:
        last_n[col] = last_n[col].apply(lambda x: str(x).strip())

# Format DateTime strings in IST
if "DateTime" in last_n.columns:
    try:
        last_n["DateTime"] = last_n["DateTime"].apply(lambda x: x.tz_convert(IST_TZ).strftime("%Y-%m-%d %H:%M:%S ") + IST_LABEL if pd.notna(x) else "N/A")
    except Exception:
        last_n["DateTime"] = last_n["DateTime"].astype(str)

# Style Status column with Arrows
def style_status_cell_with_arrow(v):
    status_str = str(v)
    color = status_color(status_str)
    
    if "up" in status_str.lower() or status_str.lower() == 'ok':
        arrow = " ⬆️"
    elif "down" in status_str.lower() or "error" in status_str.lower() or "fail" in status_str.lower():
        arrow = " ⬇️"
    else:
        arrow = ""
    
    return f"background-color: {color}; color: black; font-weight: bold; text-align:center", status_str + arrow

if not last_n.empty:
    display_cols = [c for c in [
        "DateTime", "Website Name", "URL", "Status", "Ping (ms)", "HTTP Time (ms)",
        "DNS Time (ms)", "Content Size (KB)", "Redirects", "Keyword Check",
        "SSL Days Left", "SSL Expiry Date", "Domain Days Left", "Domain Expiry Date", "Notes"
    ] if c in last_n.columns]

    if "Website Name" not in display_cols:
        if "URL" in last_n.columns:
            display_cols.insert(1, "URL")
        else:
            last_n.insert(0, "Website Name", last_n.index.astype(str))
            display_cols.insert(1, "Website Name")

    last_n = last_n[display_cols].copy()
    
    display_statuses = [style_status_cell_with_arrow(v)[1] for v in last_n["Status"]]
    last_n["Status"] = display_statuses
    
    def apply_status_color(col):
        if col.name == "Status":
            status_colors = []
            for status in col:
                original_status = status.replace(" ⬆️", "").replace(" ⬇️", "")
                color = status_color(original_status)
                status_colors.append(f"background-color: {color}; color: black;") 
            return status_colors
        return [''] * len(col)


    try:
        styled = last_n.style.apply(apply_status_color, axis=0, subset=["Status"])
        styled = styled.set_properties(**{"font-family": "Arial", "font-size": "12px", "color": "#DDD", "background-color": "#161B22"})
        st.dataframe(styled, width='stretch')
    except Exception:
        st.warning("Could not apply cell-level styling in this environment — showing unstyled table.")
        st.dataframe(last_n, width='stretch')
else:
    st.info("No log data to show.")

st.markdown("---")


# ==========================================================
# 2. PERFORMANCE CHARTS (Metrics Separated and Stacked Vertically)
# ==========================================================
st.subheader("PERFORMANCE TIMES (ms) — LATEST SNAPSHOT")

# --- Prepare Data for Line Charts (Site Separation) ---
site_names = df_latest["Website Name"].astype(str).tolist()

def get_series_data(metric_name, color):
    data_points = []
    for _, row in df_latest.iterrows():
        value = safe_float_or_none(row.get(metric_name))
        
        data_points.append({
            "value": value,
            "itemStyle": {"color": color},
        })
    return data_points

# --- 1. Ping Chart ---
ping_data = get_series_data("Ping (ms)", "#00ffff") # Cyan
st.markdown("<div style='margin-top: 15px;'></div>", unsafe_allow_html=True)
st.caption("Ping Time (ms) per Site")
ping_options = create_line_chart_options("Ping (ms)", ping_data, "#00ffff", site_names)
st_echarts(options=ping_options, height="280px")

# --- 2. DNS Chart ---
dns_data = get_series_data("DNS Time (ms)", "#00FF7F") # Green
st.markdown("<div style='margin-top: 25px;'></div>", unsafe_allow_html=True)
st.caption("DNS Time (ms) per Site")
dns_options = create_line_chart_options("DNS Time (ms)", dns_data, "#00FF7F", site_names)
st_echarts(options=dns_options, height="280px")

# --- 3. HTTP Chart ---
http_data = get_series_data("HTTP Time (ms)", "#FFD700") # Gold/Yellow
st.markdown("<div style='margin-top: 25px;'></div>", unsafe_allow_html=True)
st.caption("HTTP Time (ms) per Site")
http_options = create_line_chart_options("HTTP Time (ms)", http_data, "#FFD700", site_names)
st_echarts(options=http_options, height="280px")


# ==========================================================
# 3. EXPIRY CHARTS (Line Charts Separated)
# ==========================================================
st.markdown("---")
st.subheader("CERTIFICATE AND DOMAIN EXPIRY STATUS")


# --- Line Chart: SSL Expiry ---
ssl_data = get_series_data("SSL Days Left", "#FF4500") # Red-Orange
st.markdown("<div style='margin-top: 15px;'></div>", unsafe_allow_html=True)
st.caption("SSL Days Left per Site (Gold line = Alert Threshold)")
ssl_options = create_line_chart_options("SSL Days Left", ssl_data, "#FF4500", site_names, y_name="Days Left")
ssl_options["series"][0]["markLine"] = {
    "silent": True,
    "lineStyle": {"type": "dashed", "color": "#FFD700"}, # Gold Alert Line
    "data": [{"yAxis": SSL_ALERT_DAYS, "name": "Alert Threshold"}]
}
st_echarts(options=ssl_options, height="300px")

# --- Line Chart: Domain Expiry ---
dom_data = get_series_data("Domain Days Left", "#00ffff") # Cyan
st.markdown("<div style='margin-top: 25px;'></div>", unsafe_allow_html=True)
st.caption("Domain Days Left per Site (Gold line = Alert Threshold)")
dom_options = create_line_chart_options("Domain Days Left", dom_data, "#00ffff", site_names, y_name="Days Left")
dom_options["series"][0]["markLine"] = {
    "silent": True,
    "lineStyle": {"type": "dashed", "color": "#FFD700"}, # Gold Alert Line
    "data": [{"yAxis": SSL_ALERT_DAYS, "name": "Alert Threshold"}]
}
st_echarts(options=dom_options, height="300px")


st.markdown("---")
st.caption("Status Colors: Bright Green = Up, Gold = Slow/Warning, Red-Orange = Down/Error. Chart lines show individual site metrics clearly.")