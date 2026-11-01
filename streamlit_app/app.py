
# import streamlit as st
# import pandas as pd
# import plotly.express as px
# from st_supabase_connection import execute_query, SupabaseConnection


# st.header("MachinaSense AI - 📊 Intelligent Machine Health & Predictive Maintenance")



# connection = st.connection(
#     "supabase_connection",
#     type=SupabaseConnection,
# )
# response = execute_query(
#     connection.table("Machine").select('machine_name, Machine_reading(recorded_at,process_temperature)').limit(20),
#     ttl="5m",
# )
# # st.dataframe(response.data)


# rows = []

# for machine in response.data:
#     for reading in machine["Machine_reading"]:
#         rows.append({
#             "Machine": machine["machine_name"],
#             "Time": reading["recorded_at"],
#             "Process Temperature": reading["process_temperature"]
#         })

# df = pd.DataFrame(rows)

# st.dataframe(df, use_container_width=True)

# # st.line_chart(df, x="Machine",y="Process Temperature")

# fig = px.line(
#     df,
#     x="Time",
#     y="Process Temperature",
#     color="Machine",
#     markers=True,
#     title="Live Process Temperature Monitoring"
   
# )

# fig.update_yaxes(
#     range=[300, 320],
#     dtick=2
# )

# st.plotly_chart(fig, use_container_width=True)





import streamlit as st
import pandas as pd
import plotly.express as px
import math
from openai import OpenAI
from streamlit_autorefresh import st_autorefresh

from st_supabase_connection import SupabaseConnection
from st_supabase_connection import execute_query


# -----------------------------------
# SUPABASE CONNECTION
# -----------------------------------

# connection = st.connection(
#     "supabase_connection",
#     type=SupabaseConnection,
# )

# response = execute_query(
#     connection.table("Machine")
#     .select(
#         "machine_name, Machine_reading(recorded_at,process_temperature)"
#     )
#     .limit(20),
#     ttl="3s",
# )


# # -----------------------------------
# # FLATTEN SUPABASE DATA
# # -----------------------------------

# rows = []

# for machine in response.data:
#     for reading in machine.get("Machine_reading", []):
#         rows.append({
#             "Machine": machine["machine_name"],
#             "Time": reading["recorded_at"],
#             "Process Temperature": reading["process_temperature"]
#         })

# df = pd.DataFrame(rows)











# ============================================================
# PAGE CONFIG
# ============================================================

st.set_page_config(
    page_title="MachWatch AI | Fleet Monitoring",
    page_icon="⚙️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Automatically rerun the dashboard every 3 seconds.
# This is background polling; no manual browser refresh is required.
_refresh_count = st_autorefresh(interval=3000, limit=None, key="machwatch_live_refresh")


# ============================================================
# SUPABASE DATA
# Loads the latest sensor reading for each machine in the Machine table.
# Configure credentials in .streamlit/secrets.toml (see setup notes).
# ============================================================

@st.cache_data(ttl=1)
def load_machine_data():
    connection = st.connection(
        "supabase_connection",
        type=SupabaseConnection,
    )

    response = execute_query(
        connection.table("Machine").select(
            "machine_name, Machine_reading("
            "recorded_at,air_temperature,process_temperature,rpm,torque,tool_wear"
            ")"
        )
        .order("recorded_at", desc=True, foreign_table="Machine_reading")
        .limit(1, foreign_table="Machine_reading")
        .limit(20),
        ttl="0s",
    )

    flattened_rows = []
    for machine_row in response.data or []:
        machine_name = machine_row.get("machine_name")
        readings = machine_row.get("Machine_reading") or []

        # Supabase normally returns a list for a one-to-many relationship.
        # This also accepts a single dictionary if the relationship is one-to-one.
        if isinstance(readings, dict):
            readings = [readings]

        for reading in readings:
            flattened_rows.append({
                "Machine": machine_name,
                "Time": reading.get("recorded_at"),
                "Air temperature": reading.get("air_temperature"),
                "Process temperature": reading.get("process_temperature"),
                "RPM": reading.get("rpm"),
                "Torque": reading.get("torque"),
                "Tool wear": reading.get("tool_wear"),
            })

    readings_df = pd.DataFrame(flattened_rows)
    if readings_df.empty:
        raise ValueError(
            "Supabase returned no machine readings. Check the Machine relationship "
            "and confirm that Machine_reading contains records."
        )

    required_columns = [
        "Machine", "Time", "Air temperature", "Process temperature",
        "RPM", "Torque", "Tool wear",
    ]
    missing = [column for column in required_columns if column not in readings_df.columns]
    if missing:
        raise ValueError(f"Missing columns in Supabase response: {', '.join(missing)}")

    readings_df["Time"] = pd.to_datetime(readings_df["Time"], errors="coerce", utc=True)
    readings_df = readings_df.dropna(subset=["Machine", "Time"])
    if readings_df.empty:
        raise ValueError("No valid timestamped machine readings were returned by Supabase.")

    # Use the most recent sensor record for each machine in the main dashboard.
    latest_rows = readings_df.sort_values("Time").groupby("Machine", as_index=False).tail(1)
    machines = {}
    latest_timestamps = {}

    for _, row in latest_rows.iterrows():
        values = {
            "air": row["Air temperature"],
            "process": row["Process temperature"],
            "rpm": row["RPM"],
            "torque": row["Torque"],
            "wear": row["Tool wear"],
        }
        if any(pd.isna(value) for value in values.values()):
            continue

        machines[str(row["Machine"])] = {
            "air": float(values["air"]),
            "process": float(values["process"]),
            "rpm": float(values["rpm"]),
            "torque": float(values["torque"]),
            "wear": float(values["wear"]),
        }
        latest_timestamps[str(row["Machine"])] = row["Time"]

    if not machines:
        raise ValueError("No complete sensor readings were found for any machine.")

    return machines, latest_timestamps


try:
    MACHINES, LATEST_RECORDED_AT = load_machine_data()
except Exception as error:
    st.error(f"Unable to load machine data from Supabase: {error}")
    st.info(
        "Check your Supabase credentials in .streamlit/secrets.toml, install "
        "st-supabase-connection, and verify the Machine → Machine_reading relationship."
    )
    st.stop()

STATUS_ORDER = {"Normal": 0, "Watch": 1, "Critical": 2}
STATUS_COLORS = {
    "Normal": "#16865D",
    "Watch": "#B7791F",
    "Critical": "#C24145",
}


# ============================================================
# INDICATOR RULES
# ============================================================

def calculate_indicators(machine):
    temperature_difference = machine["process"] - machine["air"]
    power = (
        machine["torque"]
        * 2
        * math.pi
        * machine["rpm"]
        / 60
    )

    # Heat Dissipation Failure (HDF)
    if temperature_difference < 8.6 and machine["rpm"] < 1380:
        hdf = "Critical"
    elif temperature_difference < 9.6 and machine["rpm"] < 1480:
        hdf = "Watch"
    else:
        hdf = "Normal"

    # Power Failure (PWF)
    if power < 3500 or power > 9000:
        pwf = "Critical"
    elif power < 4000 or power > 8500:
        pwf = "Watch"
    else:
        pwf = "Normal"

    # Tool Wear Failure (TWF)
    if machine["wear"] >= 200:
        twf = "Critical"
    elif machine["wear"] >= 180:
        twf = "Watch"
    else:
        twf = "Normal"

    indicator_statuses = {
        "PW": pwf,
        "TW": twf,
        "HD": hdf,
    }
    overall_status = max(
        indicator_statuses.values(),
        key=lambda value: STATUS_ORDER[value],
    )

    return {
        **indicator_statuses,
        "temperature_difference": temperature_difference,
        "power": power,
        "overall_status": overall_status,
    }


# ============================================================
# CLEAN, PROFESSIONAL STYLING
# ============================================================

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&display=swap');

    :root {
        --ink: #172B4D;
        --muted: #718096;
        --line: #E7ECF2;
        --surface: #FFFFFF;
        --canvas: #F5F7FA;
        --blue: #2563EB;
    }

    html, body, [class*="css"] {
        font-family: 'DM Sans', sans-serif;
    }

    .stApp {
        background: var(--canvas);
        color: var(--ink);
    }

    .block-container {
        max-width: 1440px;
        padding: 1.7rem 2.2rem 2.5rem;
    }

    [data-testid="stHeader"] {
        background: transparent;
    }

    [data-testid="stToolbar"] {
        right: 1rem;
    }

    h1, h2, h3, h4, p {
        color: var(--ink);
    }

    h1 {
        font-size: 2rem !important;
        font-weight: 800 !important;
        letter-spacing: -0.8px;
        margin-bottom: 0.15rem !important;
    }

    h2 {
        font-size: 1.15rem !important;
        font-weight: 700 !important;
        letter-spacing: -0.25px;
    }

    h3 {
        font-size: 1rem !important;
        font-weight: 700 !important;
    }

    [data-testid="stCaptionContainer"] p,
    .muted {
        color: var(--muted) !important;
    }

    .topbar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 0.15rem 0 1.25rem;
        margin-bottom: 1.7rem;
        border-bottom: 1px solid var(--line);
    }

    .brand {
        display: flex;
        align-items: center;
        gap: 0.8rem;
    }

    .brand-mark {
        width: 42px;
        height: 42px;
        display: grid;
        place-items: center;
        border-radius: 12px;
        background: #EAF1FF;
        color: #2457C5;
        font-size: 1.25rem;
        font-weight: 800;
    }

    .brand-name {
        color: #172B4D;
        font-size: 1.18rem;
        line-height: 1.2;
        font-weight: 800;
        letter-spacing: -0.45px;
    }

    .brand-name span {
        color: #2563EB;
    }

    .brand-caption {
        color: #8492A6;
        font-size: 0.72rem;
        margin-top: 0.15rem;
    }

    .live-pill {
        display: inline-flex;
        align-items: center;
        gap: 0.45rem;
        border: 1px solid #CBE9DA;
        background: #F0FAF5;
        color: #16865D;
        border-radius: 99px;
        padding: 0.42rem 0.75rem;
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.25px;
    }

    .live-dot {
        width: 7px;
        height: 7px;
        border-radius: 50%;
        background: #20A36B;
    }

    .eyebrow {
        color: #8190A5;
        font-size: 0.68rem;
        font-weight: 800;
        letter-spacing: 1.35px;
        margin-bottom: 0.35rem;
    }

    .page-subtitle {
        color: #718096;
        font-size: 0.9rem;
        margin-bottom: 1.45rem;
    }

    .summary-card {
        background: var(--surface);
        border: 1px solid var(--line);
        border-radius: 13px;
        padding: 1rem 1.1rem;
        min-height: 105px;
        box-shadow: 0 2px 8px rgba(25, 42, 70, 0.025);
    }

    .summary-label {
        color: #7B8798;
        font-size: 0.68rem;
        font-weight: 700;
        letter-spacing: 0.65px;
    }

    .summary-value {
        color: #172B4D;
        font-size: 1.85rem;
        font-weight: 800;
        letter-spacing: -0.8px;
        margin-top: 0.25rem;
    }

    .summary-note {
        color: #8A96A8;
        font-size: 0.7rem;
        margin-top: 0.1rem;
    }

    .machine-card {
        background: #FFFFFF;
        border: 1px solid #E7ECF2;
        border-radius: 13px;
        padding: 0.95rem 1rem 0.85rem;
        min-height: 116px;
        margin-bottom: 0.45rem;
    }

    .machine-card.selected {
        border: 1.5px solid #7EA5F8;
        box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.07);
    }

    .machine-id {
        color: #172B4D;
        font-weight: 800;
        font-size: 1rem;
    }

    .machine-reading-label {
        color: #8A96A8;
        font-size: 0.65rem;
        font-weight: 700;
        letter-spacing: 0.55px;
        margin-top: 0.85rem;
    }

    .machine-reading {
        color: #344563;
        font-size: 1.05rem;
        font-weight: 700;
        margin-top: 0.1rem;
    }

    .status-chip {
        display: inline-block;
        padding: 0.24rem 0.55rem;
        border-radius: 99px;
        font-size: 0.65rem;
        font-weight: 800;
        letter-spacing: 0.3px;
    }

    .status-normal {
        color: #16865D;
        background: #EAF7F0;
    }

    .status-watch {
        color: #A66A12;
        background: #FFF5DF;
    }

    .status-critical {
        color: #B9383D;
        background: #FCEBEC;
    }

    .section-rule {
        height: 1px;
        background: #E7ECF2;
        margin: 1.45rem 0;
    }

    .panel {
        background: #FFFFFF;
        border: 1px solid #E7ECF2;
        border-radius: 14px;
        padding: 1.15rem 1.2rem;
        box-shadow: 0 2px 8px rgba(25, 42, 70, 0.025);
    }

    .panel-heading {
        color: #172B4D;
        font-size: 1rem;
        font-weight: 800;
        margin-bottom: 0.15rem;
    }

    .panel-caption {
        color: #8492A6;
        font-size: 0.75rem;
        margin-bottom: 0.9rem;
    }

    .reading-label {
        color: #8390A3;
        font-size: 0.64rem;
        font-weight: 800;
        letter-spacing: 0.55px;
    }

    .reading-value {
        color: #243B5A;
        font-size: 1.25rem;
        font-weight: 800;
        margin-top: 0.2rem;
    }

    .reading-unit {
        color: #8793A5;
        font-size: 0.72rem;
        font-weight: 500;
    }

    .reading-cell {
        border-bottom: 1px solid #EEF1F5;
        padding: 0.75rem 0 0.7rem;
        min-height: 70px;
    }

    .indicator {
        background: #FFFFFF;
        border: 1px solid #E7ECF2;
        border-radius: 12px;
        padding: 1rem;
        min-height: 130px;
    }

    .indicator-code {
        color: #172B4D;
        font-size: 1.05rem;
        font-weight: 800;
    }

    .indicator-name {
        color: #8492A6;
        font-size: 0.72rem;
        margin-top: 0.15rem;
    }

    .indicator-status {
        font-size: 0.78rem;
        font-weight: 800;
        margin-top: 1.05rem;
    }

    .footnote {
        color: #8793A5;
        font-size: 0.7rem;
        line-height: 1.5;
    }

    div.stButton > button {
        border-radius: 9px;
        border: 1px solid #E2E8F0;
        background: #FFFFFF;
        color: #344563;
        font-weight: 700;
        min-height: 2.35rem;
        transition: all 0.15s ease;
    }

    div.stButton > button:hover {
        border-color: #8BAEF5;
        color: #2457C5;
        background: #F7FAFF;
    }

    div.stButton > button:focus {
        box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.15);
        border-color: #7EA5F8;
    }

    [data-testid="stPlotlyChart"] {
        border: 1px solid #E7ECF2;
        border-radius: 12px;
        background: #FFFFFF;
        padding: 0.25rem;
    }

    footer {
        visibility: hidden;
    }

    @media (max-width: 800px) {
        .block-container {
            padding: 1rem 1rem 2rem;
        }
        .brand-caption {
            display: none;
        }
    }

    /* DARK THEME OVERRIDES */
    :root {
        --ink: #E8EEF7;
        --muted: #91A0B5;
        --line: #26364B;
        --surface: #111E30;
        --canvas: #0A1422;
        --blue: #60A5FA;
    }

    .stApp {
        background:
            radial-gradient(ellipse at 12% 0%, rgba(37, 99, 235, 0.10), transparent 34%),
            #0A1422;
        color: #E8EEF7;
    }

    [data-testid="stHeader"] { background: transparent; }
    h1, h2, h3, h4, p { color: #E8EEF7; }
    h1 { color: #F4F7FC !important; }
    h2, h3 { color: #E8EEF7 !important; }
    [data-testid="stCaptionContainer"] p,
    .muted { color: #91A0B5 !important; }

    .topbar { border-bottom-color: #26364B; }
    .brand-mark {
        background: rgba(59, 130, 246, 0.14);
        color: #80B5FF;
        border: 1px solid rgba(96, 165, 250, 0.22);
    }
    .brand-name { color: #F4F7FC; }
    .brand-name span { color: #75AEFF; }
    .brand-caption { color: #91A0B5; }

    .live-pill {
        background: rgba(22, 134, 93, 0.13);
        border-color: rgba(52, 211, 153, 0.25);
        color: #55D6A2;
    }
    .live-dot { background: #34D399; }

    .eyebrow { color: #8294AD; }
    .page-subtitle { color: #91A0B5; }

    .summary-card,
    .machine-card,
    .panel,
    .indicator {
        background: #111E30;
        border-color: #26364B;
        box-shadow: 0 5px 18px rgba(0, 0, 0, 0.12);
    }
    .summary-label,
    .machine-reading-label,
    .reading-label { color: #91A0B5; }
    .summary-value,
    .machine-id,
    .panel-heading,
    .indicator-code,
    .reading-value { color: #EDF3FB; }
    .summary-note,
    .machine-reading-unit,
    .machine-reading,
    .panel-caption,
    .indicator-name,
    .reading-unit { color: #91A0B5; }

    .machine-card.selected {
        background: #132642;
        border-color: #4C83D8;
        box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.10);
    }
    .section-rule { background: #26364B; }

    .reading-cell { border-bottom-color: #26364B; }
    .status-normal { color: #55D6A2; background: rgba(22, 134, 93, 0.17); }
    .status-watch { color: #F4C66A; background: rgba(183, 121, 31, 0.18); }
    .status-critical { color: #FF8589; background: rgba(194, 65, 69, 0.18); }

    div.stButton > button {
        background: #14243A;
        color: #DCE6F4;
        border-color: #30445F;
    }
    div.stButton > button:hover {
        background: #1A3150;
        color: #FFFFFF;
        border-color: #6198EC;
    }
    div.stButton > button:focus {
        box-shadow: 0 0 0 2px rgba(96, 165, 250, 0.18);
        border-color: #6198EC;
    }
    div.stButton > button[kind="primary"] {
        background: #245DBB;
        color: #FFFFFF;
        border-color: #3676D8;
    }
    div.stButton > button[kind="primary"]:hover {
        background: #2F70D4;
        color: #FFFFFF;
    }

    [data-testid="stPlotlyChart"] {
        background: #111E30;
        border-color: #26364B;
    }
    .footnote { color: #8192A9; }

    /* Keep Streamlit's form controls consistent with the dark surface */
    [data-baseweb="select"] > div,
    [data-baseweb="input"] > div,
    [data-baseweb="textarea"] {
        background: #111E30;
        border-color: #30445F;
        color: #E8EEF7;
    }

    </style>
    """,
    unsafe_allow_html=True,
)


# ============================================================
# PREPARE FLEET STATUS
# Overall machine status is the most severe of PW, TW and HD.
# ============================================================

machine_results = {
    machine_id: calculate_indicators(machine)
    for machine_id, machine in MACHINES.items()
}

normal_count = sum(
    result["overall_status"] == "Normal"
    for result in machine_results.values()
)
watch_count = sum(
    result["overall_status"] == "Watch"
    for result in machine_results.values()
)
critical_count = sum(
    result["overall_status"] == "Critical"
    for result in machine_results.values()
)


# ============================================================
# HEADER
# ============================================================




# ============================================================
# PAGE INTRO
# ============================================================


refresh_col, live_col = st.columns([1, 5])
with refresh_col:
    if st.button("↻ Refresh now", use_container_width=True):
        load_machine_data.clear()
        st.rerun()
with live_col:
    st.markdown(
        """
        <div style="display:flex;justify-content:flex-end;align-items:center;
                    gap:0.5rem;padding-top:0.55rem;color:#55D6A2;font-size:0.78rem;
                    font-weight:700;">
            <span style="display:inline-block;width:8px;height:8px;border-radius:50%;
                         background:#34D399;box-shadow:0 0 0 4px rgba(52,211,153,.12);">
            </span>
            LIVE · AUTO-UPDATES EVERY 3 SECONDS
        </div>
        """,
        unsafe_allow_html=True,
    )

st.title("Machine monitoring")
st.markdown(
    '<div class="page-subtitle">'
    'A clear view of equipment condition, operating readings and risk indicators.'
    '</div>',
    unsafe_allow_html=True,
)


# ============================================================
# FLEET SUMMARY
# ============================================================

summary = [
    ("TOTAL MACHINES", len(MACHINES), "Equipment in this fleet"),
    ("NORMAL", normal_count, "Operating within rule limits"),
    ("WATCH", watch_count, "Requires attention"),
    ("CRITICAL", critical_count, "Immediate inspection advised"),
]

summary_cols = st.columns(4, gap="medium")
for col, (label, value, note) in zip(summary_cols, summary):
    with col:
        st.markdown(
            f"""
            <div class="summary-card">
                <div class="summary-label">{label}</div>
                <div class="summary-value">{value:02d}</div>
                <div class="summary-note">{note}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


# ============================================================
# MACHINE SELECTOR
# ============================================================

st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)
st.markdown('<div class="eyebrow">EQUIPMENT</div>', unsafe_allow_html=True)
st.subheader("Machine status")
st.caption("Choose a machine to view its operating details and PW, TW and HD indicators.")

if (
    "selected_machine" not in st.session_state
    or st.session_state.selected_machine not in MACHINES
):
    st.session_state.selected_machine = next(iter(MACHINES))

machine_cols = st.columns(min(4, len(MACHINES)), gap="medium")

for col, (machine_id, machine) in zip(machine_cols, MACHINES.items()):
    result = machine_results[machine_id]
    status = result["overall_status"]
    status_class = f"status-{status.lower()}"
    selected = st.session_state.selected_machine == machine_id

    with col:
        st.markdown(
            f"""
            <div class="machine-card {'selected' if selected else ''}">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                    <span class="machine-id">{machine_id}</span>
                    <span class="status-chip {status_class}">{status.upper()}</span>
                </div>
                <div class="machine-reading-label">PROCESS TEMPERATURE</div>
                <div class="machine-reading">{machine['process']:.1f} <span class="reading-unit">K</span></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button(
            "Selected machine" if selected else "View machine",
            key=f"select_{machine_id}",
            use_container_width=True,
            type="primary" if selected else "secondary",
        ):
            st.session_state.selected_machine = machine_id
            st.rerun()


# ============================================================
# FLEET ANALYTICS
# ============================================================

st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)
st.markdown('<div class="eyebrow">FLEET ANALYTICS</div>', unsafe_allow_html=True)
st.subheader("Operating trends")

chart_data = []
for machine_id, machine in MACHINES.items():
    chart_data.append(
        {
            "Machine": machine_id,
            "Tool wear (min)": machine["wear"],
            "Air temperature (K)": machine["air"],
            "Process temperature (K)": machine["process"],
            "Status": machine_results[machine_id]["overall_status"],
        }
    )

df = pd.DataFrame(chart_data)

left_chart, right_chart = st.columns(2, gap="large")

with left_chart:
    st.markdown(
        '<div class="panel-heading">Tool wear</div>'
        '<div class="panel-caption">Accumulated tool wear by machine</div>',
        unsafe_allow_html=True,
    )
    wear_fig = px.bar(
        df,
        x="Machine",
        y="Tool wear (min)",
        color="Status",
        color_discrete_map=STATUS_COLORS,
        text="Tool wear (min)",
        category_orders={"Machine": list(MACHINES.keys())},
    )
    wear_fig.update_traces(
        textposition="outside",
        marker_line_width=0,
        textfont=dict(size=11, color="#A7B5C9"),
    )
    wear_fig.update_layout(
        height=285,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="DM Sans, sans-serif", color="#A7B5C9", size=11),
        margin=dict(l=8, r=8, t=18, b=8),
        showlegend=False,
        xaxis=dict(title=None, showgrid=False, linecolor="#30445F"),
        yaxis=dict(
            title="Minutes",
            gridcolor="#26364B",
            zeroline=False,
            title_font=dict(size=10),
        ),
    )
    st.plotly_chart(wear_fig, use_container_width=True, config={"displayModeBar": False})

with right_chart:
    st.markdown(
        '<div class="panel-heading">Temperature profile</div>'
        '<div class="panel-caption">Air and process temperature by machine</div>',
        unsafe_allow_html=True,
    )
    temp_df = df.melt(
        id_vars=["Machine"],
        value_vars=["Air temperature (K)", "Process temperature (K)"],
        var_name="Reading",
        value_name="Temperature (K)",
    )
    temp_fig = px.line(
        temp_df,
        x="Machine",
        y="Temperature (K)",
        color="Reading",
        markers=True,
        color_discrete_map={
            "Air temperature (K)": "#7B91B5",
            "Process temperature (K)": "#2563EB",
        },
        category_orders={"Machine": list(MACHINES.keys())},
    )
    temp_fig.update_traces(line=dict(width=2.5), marker=dict(size=7))
    temp_fig.update_layout(
        height=285,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="DM Sans, sans-serif", color="#A7B5C9", size=11),
        margin=dict(l=8, r=8, t=18, b=8),
        legend=dict(
            orientation="h",
            y=1.15,
            x=0,
            font=dict(size=9),
            title_text="",
        ),
        xaxis=dict(title=None, showgrid=False, linecolor="#30445F"),
        yaxis=dict(
            title="Kelvin",
            gridcolor="#26364B",
            zeroline=False,
            title_font=dict(size=10),
        ),
    )
    st.plotly_chart(temp_fig, use_container_width=True, config={"displayModeBar": False})


# ============================================================
# SELECTED MACHINE DETAILS
# ============================================================

selected_id = st.session_state.selected_machine
machine = MACHINES[selected_id]
indicators = machine_results[selected_id]
status = indicators["overall_status"]
status_color = STATUS_COLORS[status]
status_class = f"status-{status.lower()}"

st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)
st.markdown('<div class="eyebrow">MACHINE INSPECTION</div>', unsafe_allow_html=True)
st.subheader(f"{selected_id} · Machine details")
recorded_at = LATEST_RECORDED_AT[selected_id]
st.caption(
    "Latest sensor reading: "
    + recorded_at.strftime("%Y-%m-%d %H:%M:%S UTC")
    + " · PW, TW and HD condition indicators"
)

detail_left, detail_right = st.columns([1, 1.25], gap="large")

with detail_left:
    st.markdown(
        """
        <div class="panel-heading">Operating readings</div>
        <div class="panel-caption">Latest available sensor values</div>
        """,
        unsafe_allow_html=True,
    )

    readings = [
        ("PROCESS TEMPERATURE", f"{machine['process']:.1f}", "K"),
        ("AIR TEMPERATURE", f"{machine['air']:.1f}", "K"),
        ("ROTATIONAL SPEED", f"{machine['rpm']:,}", "RPM"),
        ("TORQUE", f"{machine['torque']:.1f}", "Nm"),
        ("TOOL WEAR", f"{machine['wear']}", "min"),
        ("MECHANICAL POWER", f"{indicators['power']:.0f}", "W"),
    ]

    reading_cols = st.columns(2, gap="medium")
    for index, (label, value, unit) in enumerate(readings):
        with reading_cols[index % 2]:
            st.markdown(
                f"""
                <div class="reading-cell">
                    <div class="reading-label">{label}</div>
                    <div class="reading-value">{value} <span class="reading-unit">{unit}</span></div>
                </div>
                """,
                unsafe_allow_html=True,
            )

with detail_right:
    st.markdown(
        """
        <div class="panel-heading">Condition indicators</div>
        <div class="panel-caption">Rule-based assessment of potential failure conditions</div>
        """,
        unsafe_allow_html=True,
    )

    indicator_details = [
        ("PW", "Power failure", indicators["PW"]),
        ("TW", "Tool wear failure", indicators["TW"]),
        ("HD", "Heat dissipation failure", indicators["HD"]),
    ]

    indicator_cols = st.columns(3, gap="small")
    for col, (code, description, value) in zip(indicator_cols, indicator_details):
        color = STATUS_COLORS[value]
        chip_class = f"status-{value.lower()}"
        with col:
            st.markdown(
                f"""
                <div class="indicator">
                    <div class="indicator-code">{code}</div>
                    <div class="indicator-name">{description}</div>
                    <div class="indicator-status" style="color:{color};">
                        ● {value.upper()}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown(
        f"""
        <div style="margin-top:1rem;padding:0.9rem 1rem;background:#17263A;
                    border:1px solid #30445F;border-radius:10px;">
            <div class="reading-label">OVERALL MACHINE CONDITION</div>
            <div style="display:flex;align-items:center;gap:0.65rem;margin-top:0.35rem;">
                <span class="status-chip {status_class}">{status.upper()}</span>
                <span style="color:#718096;font-size:0.72rem;">
                    Based on the highest-severity indicator
                </span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.markdown(
    """
    <div class="footnote" style="margin-top:1.1rem;">
        PW = Power Failure · TW = Tool Wear Failure · HD = Heat Dissipation Failure.
        Sensor readings are polled from Supabase every 3 seconds. These PW, TW and HD indicators
        are calculated from the configured threshold rules; they are not ML predictions.
    </div>
    """,
    unsafe_allow_html=True,
)

# ============================================================
# FOOTER
# ============================================================

st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)
st.markdown(
    """
    <div style="display:flex;justify-content:space-between;gap:1rem;flex-wrap:wrap;">
        <span class="footnote">MACHWATCH AI · INDUSTRIAL INTELLIGENCE</span>
        <span class="footnote">FLEET MONITORING DASHBOARD</span>
    </div>
    """,
    unsafe_allow_html=True,
)

