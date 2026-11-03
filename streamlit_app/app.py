# import streamlit as st
# import pandas as pd
# import plotly.express as px
# from streamlit_autorefresh import st_autorefresh
# from st_supabase_connection import SupabaseConnection, execute_query

# # ============================================================
# # PAGE CONFIG
# # ============================================================

# st.set_page_config(
#     page_title="MachWatch AI | Fleet Monitoring",
#     page_icon="⚙️",
#     layout="wide",
#     initial_sidebar_state="collapsed",
# )

# st_autorefresh(interval=3000, limit=None, key="machwatch_live_refresh")

# STATUS_COLORS = {
#     "Normal": "#16865D",
#     "Warning": "#B7791F",
#     "Watch": "#B7791F",
#     "Critical": "#C24145",
# }


# # ============================================================
# # SUPABASE DATA
# # All displayed machine readings, indicators, predictions and
# # machine statuses are retrieved from Supabase (ML-only).
# # No local indicator rules or ML prediction are run here.
# # ============================================================

# @st.cache_data(ttl=1, show_spinner=False)
# def load_machine_data():
#     connection = st.connection(
#         "supabase_connection",
#         type=SupabaseConnection,
#     )

#     response = execute_query(
#         connection.table("Machine").select(
#             "machine_name, Machine_reading("
#             "machine_id,recorded_at,air_temperature,process_temperature,rpm,torque,tool_wear,"
#             "failure_probability,hdf_status,pwf_status,tool_wear_status,"
#             "temperature_difference,power_watts,machine_status,predicted_failure"
#             ")"
#         )
#         .order("recorded_at", desc=True, foreign_table="Machine_reading")
#         .limit(1, foreign_table="Machine_reading")
#         .limit(20),
#         ttl="0s",
#     )

#     rows = []

#     for machine_row in response.data or []:
#         machine_name = machine_row.get("machine_name")
#         readings = machine_row.get("Machine_reading") or []

#         if isinstance(readings, dict):
#             readings = [readings]

#         for reading in readings:
#             machine_id = reading.get("machine_id")
#             machine_label = str(machine_name or machine_id or "Unknown")

#             rows.append({
#                 "Machine": machine_label,
#                 "Machine ID": machine_id,
#                 "Time": reading.get("recorded_at"),
#                 "RPM": reading.get("rpm"),
#                 "Torque": reading.get("torque"),
#                 "Tool wear": reading.get("tool_wear"),
#                 "Failure probability": reading.get("failure_probability"),
#                 "HD": reading.get("hdf_status"),
#                 "PW": reading.get("pwf_status"),
#                 "TW": reading.get("tool_wear_status"),
#                 "Temperature difference": reading.get("temperature_difference"),
#                 "Power": reading.get("power_watts"),
#                 "Machine status": reading.get("machine_status"),
#                 "Predicted failure": reading.get("predicted_failure"),
#                 "Air temperature": reading.get("air_temperature"),
#                 "Process temperature": reading.get("process_temperature"),
#             })

#     df = pd.DataFrame(rows)

#     if df.empty:
#         raise ValueError(
#             "Supabase returned no machine readings. Check the Machine → "
#             "Machine_reading relationship and confirm that readings exist."
#         )

#     df["Time"] = pd.to_datetime(df["Time"], errors="coerce", utc=True)
#     df = df.dropna(subset=["Machine", "Time"])

#     if df.empty:
#         raise ValueError("Supabase returned no valid timestamped machine readings.")

#     # The query orders nested readings newest-first and limits each machine
#     # to one reading. Keep this additional safeguard in case the API returns more.
#     latest = (
#         df.sort_values("Time")
#         .groupby("Machine", as_index=False)
#         .tail(1)
#         .sort_values("Machine")
#     )

#     required = [
#         "Machine", "Time", "RPM", "Torque", "Tool wear",
#         "Failure probability", "HD", "PW", "TW",
#         "Temperature difference", "Power",
#         "Machine status", "Predicted failure",
#     ]
#     missing = [column for column in required if column not in latest.columns]
#     if missing:
#         raise ValueError(f"Missing fields in Supabase response: {', '.join(missing)}")

#     return latest.reset_index(drop=True)


# @st.cache_data(ttl=3, show_spinner=False)
# def load_probability_history():
#     """Read recorded probabilities, without recomputing or fabricating values."""
#     connection = st.connection(
#         "supabase_connection", type=SupabaseConnection,
#     )
#     response = execute_query(
#         connection.table("Machine_reading")
#         .select("machine_id,recorded_at,failure_probability")
#         .order("recorded_at", desc=True)
#         .limit(1000),
#         ttl="0s",
#     )
#     history = pd.DataFrame(response.data or [])
#     if history.empty:
#         return pd.DataFrame(columns=["Machine ID", "Time", "Failure probability (%)"])
#     history = history.rename(columns={
#         "machine_id": "Machine ID",
#         "recorded_at": "Time",
#         "failure_probability": "Failure probability",
#     })
#     history["Time"] = pd.to_datetime(history["Time"], errors="coerce", utc=True)
#     history["Failure probability"] = pd.to_numeric(
#         history["Failure probability"], errors="coerce",
#     )
#     history = history.dropna(subset=["Machine ID", "Time", "Failure probability"])
#     history = history[history["Failure probability"].between(0, 1)]
#     history["Failure probability (%)"] = history["Failure probability"] * 100
#     return history.sort_values("Time")


# try:
#     machine_df = load_machine_data()
# except Exception as error:
#     st.error(f"Unable to load machine data from Supabase: {error}")
#     st.info(
#         "Verify your .streamlit/secrets.toml credentials, the table relationship, "
#         "and the column names in public.Machine_reading."
#     )
#     st.stop()


# # ============================================================
# # DATA PREPARATION
# # Use database statuses as stored. No status recalculation.
# # ============================================================

# def display_status(value):
#     if value is None or pd.isna(value):
#         return "Unknown"
#     value = str(value).strip()
#     return value.title() if value else "Unknown"


# for column in ["HD", "PW", "TW", "Machine status"]:
#     machine_df[column] = machine_df[column].apply(display_status)

# # Convert numeric columns only for display and charts.
# numeric_columns = [
#     "RPM", "Torque", "Tool wear", "Failure probability",
#     "Temperature difference", "Power",
# ]
# for column in numeric_columns:
#     if column in machine_df.columns:
#         machine_df[column] = pd.to_numeric(machine_df[column], errors="coerce")

# # Normalize the boolean prediction field without deriving it from probability.
# machine_df["Predicted failure"] = (
#     machine_df["Predicted failure"]
#     .astype(str)
#     .str.strip()
#     .str.lower()
#     .map({"true": True, "false": False, "1": True, "0": False})
# )

# normal_count = (machine_df["Machine status"] == "Normal").sum()
# watch_count = machine_df["Machine status"].isin(["Warning", "Watch"]).sum()
# critical_count = (machine_df["Machine status"] == "Critical").sum()


# # ============================================================
# # CLEAN, PROFESSIONAL DARK NAVY STYLING
# # Original design retained.
# # ============================================================

# st.markdown(
#     """
#     <style>
#     @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&display=swap');

#     html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
#     .stApp {
#         background: radial-gradient(ellipse at 12% 0%, rgba(37,99,235,.10), transparent 34%), #0A1422;
#         color: #E8EEF7;
#     }
#     .block-container { max-width:1440px; padding:1.7rem 2.2rem 2.5rem; }
#     [data-testid="stHeader"] { background:transparent; }
#     h1,h2,h3,h4,p { color:#E8EEF7; }
#     h1 { font-size:2rem !important; font-weight:800 !important; letter-spacing:-.8px; color:#F4F7FC !important; }
#     h2 { font-size:1.15rem !important; font-weight:700 !important; }
#     h3 { font-size:1rem !important; font-weight:700 !important; }
#     [data-testid="stCaptionContainer"] p { color:#91A0B5 !important; }

#     .page-subtitle { color:#91A0B5; font-size:.9rem; margin-bottom:1.45rem; }
#     .eyebrow { color:#8294AD; font-size:.68rem; font-weight:800; letter-spacing:1.35px; margin-bottom:.35rem; }
#     .section-rule { height:1px; background:#26364B; margin:1.45rem 0; }

#     .summary-card,.machine-card,.panel,.indicator,.model-card {
#         background:#111E30; border:1px solid #26364B; border-radius:13px;
#         box-shadow:0 5px 18px rgba(0,0,0,.12);
#     }
#     .summary-card { padding:1rem 1.1rem; min-height:105px; }
#     .summary-label,.reading-label { color:#91A0B5; font-size:.68rem; font-weight:700; letter-spacing:.65px; }
#     .summary-value { color:#EDF3FB; font-size:1.85rem; font-weight:800; letter-spacing:-.8px; margin-top:.25rem; }
#     .summary-note,.panel-caption,.indicator-name { color:#91A0B5; font-size:.72rem; margin-top:.1rem; }

#     .machine-card { padding:.95rem 1rem .85rem; min-height:145px; margin-bottom:.45rem; }
#     .machine-card.selected { background:#132642; border:1.5px solid #4C83D8; box-shadow:0 0 0 3px rgba(59,130,246,.10); }
#     .machine-id { color:#EDF3FB; font-weight:800; font-size:1rem; }
#     .machine-reading-label { color:#91A0B5; font-size:.65rem; font-weight:700; letter-spacing:.55px; margin-top:.75rem; }
#     .machine-reading { color:#DCE6F4; font-size:1.05rem; font-weight:700; margin-top:.1rem; }
#     .reading-unit { color:#91A0B5; font-size:.72rem; font-weight:500; }

#     .status-chip { display:inline-block; padding:.24rem .55rem; border-radius:99px; font-size:.65rem; font-weight:800; letter-spacing:.3px; }
#     .status-normal { color:#55D6A2; background:rgba(22,134,93,.17); }
#     .status-warning, .status-watch { color:#F4C66A; background:rgba(183,121,31,.18); }
#     .status-critical { color:#FF8589; background:rgba(194,65,69,.18); }
#     .status-unknown { color:#AAB7C8; background:rgba(145,160,181,.14); }

#     .panel { padding:1.15rem 1.2rem; }
#     .panel-heading { color:#EDF3FB; font-size:1rem; font-weight:800; margin-bottom:.15rem; }
#     .panel-caption { margin-bottom:.9rem; }
#     .reading-value { color:#EDF3FB; font-size:1.25rem; font-weight:800; margin-top:.2rem; }
#     .reading-cell { border-bottom:1px solid #26364B; padding:.75rem 0 .7rem; min-height:70px; }
#     .indicator { padding:1rem; min-height:130px; }
#     .indicator-code { color:#EDF3FB; font-size:1.05rem; font-weight:800; }
#     .indicator-status { font-size:.78rem; font-weight:800; margin-top:1.05rem; }
#     .model-card { padding:1rem; min-height:130px; margin-top:1rem; }
#     .model-probability { font-size:1.8rem; font-weight:800; letter-spacing:-.7px; margin-top:.35rem; }
#     .footnote { color:#8192A9; font-size:.7rem; line-height:1.5; }

#     div.stButton > button {
#         border-radius:9px; border:1px solid #30445F; background:#14243A;
#         color:#DCE6F4; font-weight:700; min-height:2.35rem;
#     }
#     div.stButton > button:hover { border-color:#6198EC; color:#FFF; background:#1A3150; }
#     div.stButton > button[kind="primary"] { background:#245DBB; color:#FFF; border-color:#3676D8; }
#     [data-testid="stPlotlyChart"] { border:1px solid #26364B; border-radius:12px; background:#111E30; padding:.25rem; }
#     footer { visibility:hidden; }
#     @media(max-width:800px) { .block-container { padding:1rem 1rem 2rem; } }
#     </style>
#     """,
#     unsafe_allow_html=True,
# )


# # ============================================================
# # HEADER AND REFRESH
# # ============================================================

# refresh_col, live_col = st.columns([1, 5])
# with refresh_col:
#     if st.button("↻ Refresh now", use_container_width=True):
#         load_machine_data.clear()
#         st.rerun()

# with live_col:
#     st.markdown(
#         """
#         <div style="display:flex;justify-content:flex-end;align-items:center;gap:.5rem;
#                     padding-top:.55rem;color:#55D6A2;font-size:.78rem;font-weight:700;">
#             <span style="width:8px;height:8px;border-radius:50%;background:#34D399;
#                          box-shadow:0 0 0 4px rgba(52,211,153,.12);"></span>
#             LIVE · AUTO-UPDATES EVERY 3 SECONDS
#         </div>
#         """,
#         unsafe_allow_html=True,
#     )

# st.title("Machine monitoring")
# st.markdown(
#     '<div class="page-subtitle">A clear view of equipment condition, operating readings and risk indicators.</div>',
#     unsafe_allow_html=True,
# )
# st.caption(
#     "Data source: Supabase · Showing the latest saved reading for each machine. "
#     "If the backend is running in demo mode, these readings are simulated."
# )

# latest_age_seconds = (pd.Timestamp.now(tz="UTC") - machine_df["Time"].max()).total_seconds()
# if latest_age_seconds > 30:
#     st.warning(
#         f"Latest database reading is {latest_age_seconds:.0f} seconds old. "
#         "Check that the simulator/backend is running and saving readings."
#     )
# else:
#     st.caption(f"Latest database update: {latest_age_seconds:.0f} seconds ago.")


# # ============================================================
# # FLEET SUMMARY — COUNTS FROM SUPABASE machine_status
# # ============================================================

# summary = [
#     ("TOTAL MACHINES", len(machine_df), "Machines with a latest reading"),
#     ("NORMAL", int(normal_count), "Operating within limits"),
#     ("WATCH", int(watch_count), "Requires attention"),
#     ("CRITICAL", int(critical_count), "Immediate inspection advised"),
# ]

# summary_cols = st.columns(4, gap="medium")
# for col, (label, value, note) in zip(summary_cols, summary):
#     with col:
#         st.markdown(
#             f'<div class="summary-card"><div class="summary-label">{label}</div>'
#             f'<div class="summary-value">{value:02d}</div>'
#             f'<div class="summary-note">{note}</div></div>',
#             unsafe_allow_html=True,
#         )


# # ============================================================
# # MACHINE SELECTOR
# # ============================================================

# st.markdown('<div class="section-rule"></div><div class="eyebrow">EQUIPMENT</div>', unsafe_allow_html=True)
# st.subheader("Machine status")
# st.caption("Choose a machine to view its Supabase sensor readings, stored indicators and ML prediction.")

# machine_names = machine_df["Machine"].tolist()

# if "selected_machine" not in st.session_state or st.session_state.selected_machine not in machine_names:
#     st.session_state.selected_machine = machine_names[0]

# machine_cols = st.columns(min(4, len(machine_df)), gap="medium")

# for col, (_, row) in zip(machine_cols, machine_df.iterrows()):
#     machine_name = row["Machine"]
#     status = row["Machine status"]
#     selected = st.session_state.selected_machine == machine_name
#     probability = row["Failure probability"]

#     probability_text = (
#         f"{probability:.1%}" if pd.notna(probability)
#         else "Not available"
#     )

#     with col:
#         st.markdown(
#             f"""
#             <div class="machine-card {'selected' if selected else ''}">
#                 <div style="display:flex;justify-content:space-between;align-items:center;">
#                     <span class="machine-id">{machine_name}</span>
#                     <span class="status-chip status-{status.lower()}">{status.upper()}</span>
#                 </div>
#                 <div class="machine-reading-label">TOOL WEAR</div>
#                 <div class="machine-reading">
#                     {row['Tool wear']:.3f} <span class="reading-unit">min</span>
#                 </div>
#                 <div class="machine-reading-label">ML FAILURE PROBABILITY</div>
#                 <div class="machine-reading">{probability_text}</div>
#             </div>
#             """,
#             unsafe_allow_html=True,
#         )
#         if st.button(
#             "Selected machine" if selected else "View machine",
#             key=f"select_{machine_name}",
#             use_container_width=True,
#             type="primary" if selected else "secondary",
#         ):
#             st.session_state.selected_machine = machine_name
#             st.rerun()


# # ============================================================
# # FLEET ANALYTICS
# # ============================================================

# st.markdown('<div class="section-rule"></div><div class="eyebrow">FLEET ANALYTICS</div>', unsafe_allow_html=True)
# st.subheader("Operating trends")

# left_chart, right_chart = st.columns(2, gap="large")

# with left_chart:
#     st.markdown(
#         '<div class="panel-heading">Tool wear</div>'
#         '<div class="panel-caption">Accumulated tool wear by machine · Supabase readings</div>',
#         unsafe_allow_html=True,
#     )

#     wear_fig = px.bar(
#         machine_df,
#         x="Machine",
#         y="Tool wear",
#         color="Machine status",
#         color_discrete_map=STATUS_COLORS,
#         text="Tool wear",
#         category_orders={"Machine": machine_names},
#     )
#     wear_fig.update_traces(
#         textposition="outside",
#         marker_line_width=0,
#         textfont=dict(size=11, color="#A7B5C9"),
#     )
#     wear_fig.update_layout(
#         height=285,
#         paper_bgcolor="rgba(0,0,0,0)",
#         plot_bgcolor="rgba(0,0,0,0)",
#         font=dict(family="DM Sans, sans-serif", color="#A7B5C9", size=11),
#         margin=dict(l=8, r=8, t=18, b=8),
#         showlegend=False,
#         xaxis=dict(title=None, showgrid=False, linecolor="#30445F"),
#         yaxis=dict(title="Minutes", gridcolor="#26364B", zeroline=False, title_font=dict(size=10)),
#     )
#     st.plotly_chart(wear_fig, use_container_width=True, config={"displayModeBar": False})

# with right_chart:
#     st.markdown(
#         '<div class="panel-heading">Failure probability</div>'
#         '<div class="panel-caption">Recorded Random Forest probabilities over time · latest 1,000 readings</div>',
#         unsafe_allow_html=True,
#     )

#     try:
#         probability_history = load_probability_history()
#     except Exception as error:
#         probability_history = pd.DataFrame()
#         st.warning(f"Unable to load probability history: {error}")

#     if not probability_history.empty:
#         machine_labels = machine_df.set_index("Machine ID")["Machine"].to_dict()
#         probability_history["Machine"] = (
#             probability_history["Machine ID"].map(machine_labels)
#             .fillna(probability_history["Machine ID"])
#         )
#         probability_fig = px.line(
#             probability_history,
#             x="Time",
#             y="Failure probability (%)",
#             color="Machine",
#             markers=True,
#             category_orders={"Machine": machine_names},
#         )
#         probability_fig.update_layout(
#             height=285,
#             paper_bgcolor="rgba(0,0,0,0)",
#             plot_bgcolor="rgba(0,0,0,0)",
#             font=dict(family="DM Sans, sans-serif", color="#A7B5C9", size=11),
#             margin=dict(l=8, r=8, t=18, b=8),
#             xaxis=dict(title=None, gridcolor="#26364B"),
#             yaxis=dict(title="Failure probability (%)", range=[0, 100],
#                        gridcolor="#26364B", zeroline=False),
#             legend=dict(orientation="h", yanchor="bottom", y=1.02,
#                         xanchor="right", x=1),
#         )
#         probability_fig.update_traces(
#             hovertemplate="%{x}<br>Failure probability: %{y:.2f}%<extra>%{fullData.name}</extra>"
#         )
#         st.plotly_chart(probability_fig, use_container_width=True,
#                         config={"displayModeBar": False})
#     else:
#         st.info("No historical failure probabilities are available in Supabase.")


# # ============================================================
# # SELECTED MACHINE DETAILS
# # ============================================================

# selected_row = machine_df.loc[machine_df["Machine"] == st.session_state.selected_machine].iloc[0]
# selected_id = selected_row["Machine"]
# status = selected_row["Machine status"]
# recorded_at = selected_row["Time"]

# st.markdown('<div class="section-rule"></div><div class="eyebrow">MACHINE INSPECTION</div>', unsafe_allow_html=True)
# st.subheader(f"{selected_id} · Machine details")

# st.caption(
#     "Latest Supabase reading: "
#     + recorded_at.strftime("%Y-%m-%d %H:%M:%S UTC")
#     + " · Stored PW, TW, HD and ML results"
# )

# detail_left, detail_right = st.columns([1, 1.25], gap="large")

# with detail_left:
#     st.markdown(
#         '<div class="panel-heading">Operating readings</div>'
#         '<div class="panel-caption">Latest values stored in Supabase</div>',
#         unsafe_allow_html=True,
#     )

#     def format_value(value, decimals=1):
#         if value is None or pd.isna(value):
#             return "N/A"
#         return f"{value:,.{decimals}f}"

#     readings = [
#         ("AIR TEMPERATURE", format_value(selected_row.get("Air temperature"), 2), "K"),
#         ("PROCESS TEMPERATURE", format_value(selected_row.get("Process temperature"), 2), "K"),
#         ("ROTATIONAL SPEED", format_value(selected_row["RPM"], 0), "RPM"),
#         ("TORQUE", format_value(selected_row["Torque"], 1), "Nm"),
#         ("TOOL WEAR", format_value(selected_row["Tool wear"], 3), "min"),
#         ("TEMPERATURE DIFFERENCE", format_value(selected_row["Temperature difference"], 2), "K"),
#         ("MECHANICAL POWER", format_value(selected_row["Power"], 0), "W"),
#         ("MACHINE ID", str(selected_row["Machine ID"] or "N/A"), ""),
#     ]

#     reading_cols = st.columns(2, gap="medium")
#     for index, (label, value, unit) in enumerate(readings):
#         with reading_cols[index % 2]:
#             st.markdown(
#                 f'<div class="reading-cell"><div class="reading-label">{label}</div>'
#                 f'<div class="reading-value">{value} <span class="reading-unit">{unit}</span></div></div>',
#                 unsafe_allow_html=True,
#             )

# with detail_right:
#     st.markdown(
#         '<div class="panel-heading">Condition indicators</div>'
#         '<div class="panel-caption">Indicator results retrieved directly from Supabase</div>',
#         unsafe_allow_html=True,
#     )

#     indicators = [
#         ("PW", "Power failure", selected_row["PW"]),
#         ("TW", "Tool wear failure", selected_row["TW"]),
#         ("HD", "Heat dissipation failure", selected_row["HD"]),
#     ]

#     indicator_cols = st.columns(3, gap="small")
#     for col, (code, description, value) in zip(indicator_cols, indicators):
#         value_class = value.lower() if value in STATUS_COLORS else "unknown"
#         color = STATUS_COLORS.get(value, "#AAB7C8")
#         with col:
#             st.markdown(
#                 f'<div class="indicator"><div class="indicator-code">{code}</div>'
#                 f'<div class="indicator-name">{description}</div>'
#                 f'<div class="indicator-status" style="color:{color};">● {value.upper()}</div></div>',
#                 unsafe_allow_html=True,
#             )

#     probability = selected_row["Failure probability"]
#     probability_text = f"{probability:.1%}" if pd.notna(probability) else "N/A"
#     predicted_failure = selected_row["Predicted failure"]

#     if pd.isna(predicted_failure):
#         prediction_text = "Not available"
#     else:
#         prediction_text = "Failure predicted" if predicted_failure else "No failure predicted"

#     probability_color = "#80B5FF" if pd.notna(probability) else "#AAB7C8"

#     st.markdown(
#         f"""
#         <div class="model-card">
#             <div class="reading-label">RANDOM FOREST · FAILURE PROBABILITY</div>
#             <div class="model-probability" style="color:{probability_color};">{probability_text}</div>
#             <div style="display:flex;justify-content:space-between;align-items:center;gap:.5rem;flex-wrap:wrap;margin-top:.55rem;">
#                 <span style="color:#DCE6F4;font-size:.76rem;font-weight:700;">{prediction_text}</span>
#                 <span class="status-chip status-unknown">FROM SUPABASE</span>
#             </div>
#             <div class="footnote" style="margin-top:.65rem;">
#                 Prediction and probability are displayed as saved in Supabase.
#             </div>
#         </div>
#         """,
#         unsafe_allow_html=True,
#     )

#     status_class = status.lower() if status in STATUS_COLORS else "unknown"
#     st.markdown(
#         f"""
#         <div style="margin-top:1rem;padding:.9rem 1rem;background:#17263A;
#                     border:1px solid #30445F;border-radius:10px;">
#             <div class="reading-label">OVERALL MACHINE CONDITION</div>
#             <div style="display:flex;align-items:center;gap:.65rem;margin-top:.35rem;">
#                 <span class="status-chip status-{status_class}">{status.upper()}</span>
#                 <span style="color:#91A0B5;font-size:.72rem;">
#                     Overall status from Random Forest ML, retrieved from Supabase
#                 </span>
#             </div>
#         </div>
#         """,
#         unsafe_allow_html=True,
#     )


# # ============================================================
# # FUTURE LLM INSIGHTS — UI PLACEHOLDER ONLY
# # No LLM integration, API calls, or generated recommendations.
# # ============================================================

# st.markdown(
#     '<div class="section-rule"></div><div class="eyebrow">FUTURE CAPABILITY</div>',
#     unsafe_allow_html=True,
# )
# st.subheader("LLM Insights")
# st.markdown(
#     """
#     <div class="panel" style="padding:1.3rem 1.4rem;">
#         <div style="display:flex;justify-content:space-between;align-items:center;gap:1rem;flex-wrap:wrap;">
#             <div class="panel-heading">AI-assisted machine insights</div>
#             <span class="status-chip status-unknown">COMING SOON</span>
#         </div>
#         <div class="panel-caption" style="margin-top:.6rem;margin-bottom:0;">
#             Reserved for future explanations of machine conditions, diagnostic
#             indicators, and maintenance recommendations.
#             LLM functionality is not enabled.
#         </div>
#     </div>
#     """,
#     unsafe_allow_html=True,
# )


# # ============================================================
# # FOOTNOTE AND FOOTER
# # ============================================================

# st.markdown(
#     """
#     <div class="footnote" style="margin-top:1.1rem;">
#         PW = Power Failure · TW = Tool Wear Failure · HD = Heat Dissipation Failure.
#         Sensor readings, PW/TW/HD statuses, Random Forest failure probability,
#         predicted failure and overall machine status are retrieved from Supabase.
#         The dashboard displays the latest saved reading for each machine and refreshes every 3 seconds.
#     </div>
#     """,
#     unsafe_allow_html=True,
# )

# st.markdown('<div class="section-rule"></div>', unsafe_allow_html=True)
# st.markdown(
#     """
#     <div style="display:flex;justify-content:space-between;gap:1rem;flex-wrap:wrap;">
#         <span class="footnote">MACHWATCH AI · INDUSTRIAL INTELLIGENCE</span>
#         <span class="footnote">FLEET MONITORING DASHBOARD</span>
#     </div>
#     """,
#     unsafe_allow_html=True,
# )











import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from streamlit_autorefresh import st_autorefresh
from st_supabase_connection import SupabaseConnection, execute_query

st.set_page_config(
    page_title="MachWatch AI | Fleet Monitoring",
    page_icon="⚙️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st_autorefresh(interval=3000, limit=None, key="machwatch_live_refresh")

STATUS_COLORS = {
    "Normal": "#16865D",
    "Warning": "#B7791F",
    "Watch": "#B7791F",
    "Critical": "#C24145",
}


# ============================================================
# SUPABASE DATA
# All displayed machine readings, indicators, predictions and
# machine statuses are retrieved from Supabase (ML-only).
# No local indicator rules or ML prediction are run here.
# ============================================================

@st.cache_data(ttl=1, show_spinner=False)
def load_machine_data():
    connection = st.connection(
        "supabase_connection",
        type=SupabaseConnection,
    )

    response = execute_query(
        connection.table("Machine").select(
            "machine_name, Machine_reading("
            "machine_id,recorded_at,air_temperature,process_temperature,rpm,torque,tool_wear,"
            "failure_probability,hdf_status,pwf_status,tool_wear_status,"
            "temperature_difference,power_watts,machine_status,predicted_failure"
            ")"
        )
        .order("recorded_at", desc=True, foreign_table="Machine_reading")
        .limit(1, foreign_table="Machine_reading")
        .limit(20),
        ttl="0s",
    )

    rows = []

    for machine_row in response.data or []:
        machine_name = machine_row.get("machine_name")
        readings = machine_row.get("Machine_reading") or []

        if isinstance(readings, dict):
            readings = [readings]

        for reading in readings:
            machine_id = reading.get("machine_id")
            machine_label = str(machine_name or machine_id or "Unknown")

            rows.append({
                "Machine": machine_label,
                "Machine ID": machine_id,
                "Time": reading.get("recorded_at"),
                "RPM": reading.get("rpm"),
                "Torque": reading.get("torque"),
                "Tool wear": reading.get("tool_wear"),
                "Failure probability": reading.get("failure_probability"),
                "HD": reading.get("hdf_status"),
                "PW": reading.get("pwf_status"),
                "TW": reading.get("tool_wear_status"),
                "Temperature difference": reading.get("temperature_difference"),
                "Power": reading.get("power_watts"),
                "Machine status": reading.get("machine_status"),
                "Predicted failure": reading.get("predicted_failure"),
                "Air temperature": reading.get("air_temperature"),
                "Process temperature": reading.get("process_temperature"),
            })

    df = pd.DataFrame(rows)

    if df.empty:
        raise ValueError(
            "Supabase returned no machine readings. Check the Machine → "
            "Machine_reading relationship and confirm that readings exist."
        )

    df["Time"] = pd.to_datetime(df["Time"], errors="coerce", utc=True)
    df = df.dropna(subset=["Machine", "Time"])

    if df.empty:
        raise ValueError("Supabase returned no valid timestamped machine readings.")

    # The query orders nested readings newest-first and limits each machine
    # to one reading. Keep this additional safeguard in case the API returns more.
    latest = (
        df.sort_values("Time")
        .groupby("Machine", as_index=False)
        .tail(1)
        .sort_values("Machine")
    )

    required = [
        "Machine", "Time", "RPM", "Torque", "Tool wear",
        "Failure probability", "HD", "PW", "TW",
        "Temperature difference", "Power",
        "Machine status", "Predicted failure",
    ]
    missing = [column for column in required if column not in latest.columns]
    if missing:
        raise ValueError(f"Missing fields in Supabase response: {', '.join(missing)}")

    return latest.reset_index(drop=True)


@st.cache_data(ttl=3, show_spinner=False)
def load_probability_history(machine_id):
    """Read recorded probabilities, without recomputing or fabricating values."""
    connection = st.connection(
        "supabase_connection", type=SupabaseConnection,
    )
    response = execute_query(
        connection.table("Machine_reading")
        .select("machine_id,recorded_at,failure_probability")
        .eq("machine_id", machine_id)
        .order("recorded_at", desc=True)
        .limit(1000),
        ttl="0s",
    )
    history = pd.DataFrame(response.data or [])
    if history.empty:
        return pd.DataFrame(columns=["Machine ID", "Time", "Failure probability (%)"])
    history = history.rename(columns={
        "machine_id": "Machine ID",
        "recorded_at": "Time",
        "failure_probability": "Failure probability",
    })
    history["Time"] = pd.to_datetime(history["Time"], errors="coerce", utc=True)
    history["Failure probability"] = pd.to_numeric(
        history["Failure probability"], errors="coerce",
    )
    history = history.dropna(subset=["Machine ID", "Time", "Failure probability"])
    history = history[history["Failure probability"].between(0, 1)]
    history["Failure probability (%)"] = history["Failure probability"] * 100
    return history.sort_values("Time")


try:
    machine_df = load_machine_data()
except Exception as error:
    st.error(f"Unable to load machine data from Supabase: {error}")
    st.info(
        "Verify your .streamlit/secrets.toml credentials, the table relationship, "
        "and the column names in public.Machine_reading."
    )
    st.stop()


# ============================================================
# DATA PREPARATION
# Use database statuses as stored. No status recalculation.
# ============================================================

def display_status(value):
    if value is None or pd.isna(value):
        return "Unknown"
    value = str(value).strip()
    return value.title() if value else "Unknown"


for column in ["HD", "PW", "TW", "Machine status"]:
    machine_df[column] = machine_df[column].apply(display_status)

# Convert numeric columns only for display and charts.
numeric_columns = [
    "RPM", "Torque", "Tool wear", "Failure probability",
    "Temperature difference", "Power",
]
for column in numeric_columns:
    if column in machine_df.columns:
        machine_df[column] = pd.to_numeric(machine_df[column], errors="coerce")

# Normalize the boolean prediction field without deriving it from probability.
machine_df["Predicted failure"] = (
    machine_df["Predicted failure"]
    .astype(str)
    .str.strip()
    .str.lower()
    .map({"true": True, "false": False, "1": True, "0": False})
)

normal_count = (machine_df["Machine status"] == "Normal").sum()
watch_count = machine_df["Machine status"].isin(["Warning", "Watch"]).sum()
critical_count = (machine_df["Machine status"] == "Critical").sum()


# ============================================================
# CLEAN, PROFESSIONAL DARK NAVY STYLING
# Original design retained.
# ============================================================

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&display=swap');

    html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
    .stApp {
        background: radial-gradient(ellipse at 12% 0%, rgba(37,99,235,.10), transparent 34%), #0A1422;
        color: #E8EEF7;
    }
    .block-container { max-width:1440px; padding:1.7rem 2.2rem 2.5rem; }
    [data-testid="stHeader"] { background:transparent; }
    h1,h2,h3,h4,p { color:#E8EEF7; }
    h1 { font-size:2rem !important; font-weight:800 !important; letter-spacing:-.8px; color:#F4F7FC !important; }
    h2 { font-size:1.15rem !important; font-weight:700 !important; }
    h3 { font-size:1rem !important; font-weight:700 !important; }
    [data-testid="stCaptionContainer"] p { color:#91A0B5 !important; }

    .page-subtitle { color:#91A0B5; font-size:.9rem; margin-bottom:1.45rem; }
    .eyebrow { color:#8294AD; font-size:.68rem; font-weight:800; letter-spacing:1.35px; margin-bottom:.35rem; }
    .section-rule { height:1px; background:#26364B; margin:1.45rem 0; }

    .summary-card,.machine-card,.panel,.indicator,.model-card {
        background:#111E30; border:1px solid #26364B; border-radius:13px;
        box-shadow:0 5px 18px rgba(0,0,0,.12);
    }
    .summary-card { padding:1rem 1.1rem; min-height:105px; }
    .summary-label,.reading-label { color:#91A0B5; font-size:.68rem; font-weight:700; letter-spacing:.65px; }
    .summary-value { color:#EDF3FB; font-size:1.85rem; font-weight:800; letter-spacing:-.8px; margin-top:.25rem; }
    .summary-note,.panel-caption,.indicator-name { color:#91A0B5; font-size:.72rem; margin-top:.1rem; }

    .machine-card { padding:.95rem 1rem .85rem; min-height:145px; margin-bottom:.45rem; }
    .machine-card.selected { background:#132642; border:1.5px solid #4C83D8; box-shadow:0 0 0 3px rgba(59,130,246,.10); }
    .machine-id { color:#EDF3FB; font-weight:800; font-size:1rem; }
    .machine-reading-label { color:#91A0B5; font-size:.65rem; font-weight:700; letter-spacing:.55px; margin-top:.75rem; }
    .machine-reading { color:#DCE6F4; font-size:1.05rem; font-weight:700; margin-top:.1rem; }
    .reading-unit { color:#91A0B5; font-size:.72rem; font-weight:500; }

    .status-chip { display:inline-block; padding:.24rem .55rem; border-radius:99px; font-size:.65rem; font-weight:800; letter-spacing:.3px; }
    .status-normal { color:#55D6A2; background:rgba(22,134,93,.17); }
    .status-warning, .status-watch { color:#F4C66A; background:rgba(183,121,31,.18); }
    .status-critical { color:#FF8589; background:rgba(194,65,69,.18); }
    .status-unknown { color:#AAB7C8; background:rgba(145,160,181,.14); }

    .panel { padding:1.15rem 1.2rem; }
    .panel-heading { color:#EDF3FB; font-size:1rem; font-weight:800; margin-bottom:.15rem; }
    .panel-caption { margin-bottom:.9rem; }
    .reading-value { color:#EDF3FB; font-size:1.25rem; font-weight:800; margin-top:.2rem; }
    .reading-cell { border-bottom:1px solid #26364B; padding:.75rem 0 .7rem; min-height:70px; }
    .indicator { padding:1rem; min-height:130px; }
    .indicator-code { color:#EDF3FB; font-size:1.05rem; font-weight:800; }
    .indicator-status { font-size:.78rem; font-weight:800; margin-top:1.05rem; }
    .model-card { padding:1rem; min-height:130px; margin-top:1rem; }
    .model-probability { font-size:1.8rem; font-weight:800; letter-spacing:-.7px; margin-top:.35rem; }
    .footnote { color:#8192A9; font-size:.7rem; line-height:1.5; }

    div.stButton > button {
        border-radius:9px; border:1px solid #30445F; background:#14243A;
        color:#DCE6F4; font-weight:700; min-height:2.35rem;
    }
    div.stButton > button:hover { border-color:#6198EC; color:#FFF; background:#1A3150; }
    div.stButton > button[kind="primary"] { background:#245DBB; color:#FFF; border-color:#3676D8; }
    [data-testid="stPlotlyChart"] { border:1px solid #26364B; border-radius:12px; background:#111E30; padding:.25rem; }
    footer { visibility:hidden; }
    @media(max-width:800px) { .block-container { padding:1rem 1rem 2rem; } }
    </style>
    """,
    unsafe_allow_html=True,
)


# ============================================================
# HEADER AND REFRESH
# ============================================================

refresh_col, live_col = st.columns([1, 5])
with refresh_col:
    if st.button("↻ Refresh now", use_container_width=True):
        load_machine_data.clear()
        st.rerun()

with live_col:
    st.markdown(
        """
        <div style="display:flex;justify-content:flex-end;align-items:center;gap:.5rem;
                    padding-top:.55rem;color:#55D6A2;font-size:.78rem;font-weight:700;">
            <span style="width:8px;height:8px;border-radius:50%;background:#34D399;
                         box-shadow:0 0 0 4px rgba(52,211,153,.12);"></span>
            LIVE · AUTO-UPDATES EVERY 3 SECONDS
        </div>
        """,
        unsafe_allow_html=True,
    )

st.title("Machine monitoring")
st.markdown(
    '<div class="page-subtitle">A clear view of equipment condition, operating readings and risk indicators.</div>',
    unsafe_allow_html=True,
)
st.caption(
    "Data source: Supabase · Showing the latest saved reading for each machine. "
    "If the backend is running in demo mode, these readings are simulated."
)

latest_age_seconds = (pd.Timestamp.now(tz="UTC") - machine_df["Time"].max()).total_seconds()
if latest_age_seconds > 30:
    st.warning(
        f"Latest database reading is {latest_age_seconds:.0f} seconds old. "
        "Check that the simulator/backend is running and saving readings."
    )
else:
    st.caption(f"Latest database update: {latest_age_seconds:.0f} seconds ago.")


# ============================================================
# FLEET SUMMARY — COUNTS FROM SUPABASE machine_status
# ============================================================

summary = [
    ("TOTAL MACHINES", len(machine_df), "Machines with a latest reading"),
    ("NORMAL", int(normal_count), "Operating within limits"),
    ("WATCH", int(watch_count), "Requires attention"),
    ("CRITICAL", int(critical_count), "Immediate inspection advised"),
]

summary_cols = st.columns(4, gap="medium")
for col, (label, value, note) in zip(summary_cols, summary):
    with col:
        st.markdown(
            f'<div class="summary-card"><div class="summary-label">{label}</div>'
            f'<div class="summary-value">{value:02d}</div>'
            f'<div class="summary-note">{note}</div></div>',
            unsafe_allow_html=True,
        )


# ============================================================
# MACHINE SELECTOR
# ============================================================

st.markdown('<div class="section-rule"></div><div class="eyebrow">EQUIPMENT</div>', unsafe_allow_html=True)
st.subheader("Machine status")
st.caption("Choose a machine to view its Supabase sensor readings, stored indicators and ML prediction.")

machine_names = machine_df["Machine"].tolist()

if "selected_machine" not in st.session_state or st.session_state.selected_machine not in machine_names:
    st.session_state.selected_machine = machine_names[0]

machine_cols = st.columns(min(4, len(machine_df)), gap="medium")

for index, (_, row) in enumerate(machine_df.iterrows()):
    col = machine_cols[index % len(machine_cols)]
    machine_name = row["Machine"]
    status = row["Machine status"]
    selected = st.session_state.selected_machine == machine_name
    probability = row["Failure probability"]

    probability_text = (
        f"{probability:.1%}" if pd.notna(probability)
        else "Not available"
    )

    with col:
        st.markdown(
            f"""
            <div class="machine-card {'selected' if selected else ''}">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                    <span class="machine-id">{machine_name}</span>
                    <span class="status-chip status-{status.lower()}">{status.upper()}</span>
                </div>
                <div class="machine-reading-label">TOOL WEAR</div>
                <div class="machine-reading">
                    {row['Tool wear']:.3f} <span class="reading-unit">min</span>
                </div>
                <div class="machine-reading-label">ML FAILURE PROBABILITY</div>
                <div class="machine-reading">{probability_text}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button(
            "Selected machine" if selected else "View machine",
            key=f"select_{machine_name}",
            use_container_width=True,
            type="primary" if selected else "secondary",
        ):
            st.session_state.selected_machine = machine_name
            st.rerun()


# ============================================================
# FLEET ANALYTICS
# ============================================================

st.markdown('<div class="section-rule"></div><div class="eyebrow">FLEET ANALYTICS</div>', unsafe_allow_html=True)
st.subheader("Operating trends")

left_chart, right_chart = st.columns(2, gap="large")

# The machine cards above control both historical views.
selected_machine_name = st.session_state.selected_machine
selected_machine_id = machine_df.loc[
    machine_df["Machine"] == selected_machine_name, "Machine ID"
].iloc[0]

try:
    probability_history = load_probability_history(selected_machine_id)
except Exception as error:
    probability_history = pd.DataFrame()
    st.warning(f"Unable to load probability history: {error}")

with left_chart:
    st.markdown(
        f'<div class="panel-heading">{selected_machine_name} · Failure probability heatmap</div>'
        '<div class="panel-caption">Historical ML failure probability · chronological readings from Supabase</div>',
        unsafe_allow_html=True,
    )
    if not probability_history.empty:
        history = probability_history.sort_values("Time").reset_index(drop=True)
        # Plotly heatmaps require z to be a 2D array: one row, N timestamps.
        # Keep actual recorded values; cap the display to 80 observations.
        if len(history) > 80:
            indices = sorted(set(round(i * (len(history) - 1) / 79) for i in range(80)))
            history = history.iloc[indices].reset_index(drop=True)

        timestamps = history["Time"].dt.strftime("%Y-%m-%d %H:%M:%S UTC").tolist()
        values = history["Failure probability (%)"].tolist()
        heat_fig = go.Figure(go.Heatmap(
            x=list(range(len(history))),
            y=[selected_machine_name],
            z=[values],
            customdata=[timestamps],
            zmin=0, zmax=100,
            colorscale=[[0, "#16865D"], [0.5, "#E3AD38"], [1, "#C24145"]],
            colorbar=dict(title="Failure %", ticksuffix="%"),
            hovertemplate="Time: %{customdata}<br>Failure probability: %{z:.2f}%<extra></extra>",
            xgap=1,
        ))
        ticks = sorted(set([0, len(history)//4, len(history)//2,
                            3*len(history)//4, len(history)-1]))
        heat_fig.update_layout(
            height=285, paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family="DM Sans, sans-serif", color="#A7B5C9", size=11),
            margin=dict(l=8, r=8, t=18, b=8),
            xaxis=dict(title="Recorded time (oldest to newest)",
                       tickmode="array", tickvals=ticks,
                       ticktext=[history.iloc[i]["Time"].strftime("%m-%d %H:%M") for i in ticks]),
            yaxis=dict(title=None, showgrid=False),
        )
        st.plotly_chart(heat_fig, use_container_width=True,
                        config={"displayModeBar": False})
        st.caption("Green = lower probability · Yellow = medium · Red = higher probability")
    else:
        st.info("No recorded failure probability history for this machine.")

with right_chart:
    st.markdown(
        f'<div class="panel-heading">{selected_machine_name} · Failure probability trend</div>'
        '<div class="panel-caption">Recorded Random Forest probabilities over time · up to 1,000 readings</div>',
        unsafe_allow_html=True,
    )
    if not probability_history.empty:
        probability_fig = px.line(
            probability_history,
            x="Time", y="Failure probability (%)", markers=True,
        )
        probability_fig.update_layout(
            height=285, paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family="DM Sans, sans-serif", color="#A7B5C9", size=11),
            margin=dict(l=8, r=8, t=18, b=8),
            xaxis=dict(title=None, gridcolor="#26364B"),
            yaxis=dict(title="Failure probability (%)", range=[0, 100],
                       gridcolor="#26364B", zeroline=False),
        )
        probability_fig.update_traces(
            hovertemplate="%{x}<br>Failure probability: %{y:.2f}%<extra></extra>"
        )
        st.plotly_chart(probability_fig, use_container_width=True,
                        config={"displayModeBar": False})
    else:
        st.info("No historical failure probabilities are available for this machine.")


# ============================================================
# SELECTED MACHINE DETAILS
# ============================================================

selected_row = machine_df.loc[machine_df["Machine"] == st.session_state.selected_machine].iloc[0]
selected_id = selected_row["Machine"]
status = selected_row["Machine status"]
recorded_at = selected_row["Time"]

st.markdown('<div class="section-rule"></div><div class="eyebrow">MACHINE INSPECTION</div>', unsafe_allow_html=True)
st.subheader(f"{selected_id} · Machine details")

st.caption(
    "Latest Supabase reading: "
    + recorded_at.strftime("%Y-%m-%d %H:%M:%S UTC")
    + " · Stored PW, TW, HD and ML results"
)

detail_left, detail_right = st.columns([1, 1.25], gap="large")

with detail_left:
    st.markdown(
        '<div class="panel-heading">Operating readings</div>'
        '<div class="panel-caption">Latest values stored in Supabase</div>',
        unsafe_allow_html=True,
    )

    def format_value(value, decimals=1):
        if value is None or pd.isna(value):
            return "N/A"
        return f"{value:,.{decimals}f}"

    readings = [
        ("AIR TEMPERATURE", format_value(selected_row.get("Air temperature"), 2), "K"),
        ("PROCESS TEMPERATURE", format_value(selected_row.get("Process temperature"), 2), "K"),
        ("ROTATIONAL SPEED", format_value(selected_row["RPM"], 0), "RPM"),
        ("TORQUE", format_value(selected_row["Torque"], 1), "Nm"),
        ("TOOL WEAR", format_value(selected_row["Tool wear"], 3), "min"),
        ("TEMPERATURE DIFFERENCE", format_value(selected_row["Temperature difference"], 2), "K"),
        ("MECHANICAL POWER", format_value(selected_row["Power"], 0), "W"),
        ("MACHINE ID", str(selected_row["Machine ID"] or "N/A"), ""),
    ]

    reading_cols = st.columns(2, gap="medium")
    for index, (label, value, unit) in enumerate(readings):
        with reading_cols[index % 2]:
            st.markdown(
                f'<div class="reading-cell"><div class="reading-label">{label}</div>'
                f'<div class="reading-value">{value} <span class="reading-unit">{unit}</span></div></div>',
                unsafe_allow_html=True,
            )

with detail_right:
    st.markdown(
        '<div class="panel-heading">Condition indicators</div>'
        '<div class="panel-caption">Indicator results retrieved directly from Supabase</div>',
        unsafe_allow_html=True,
    )

    indicators = [
        ("PW", "Power failure", selected_row["PW"]),
        ("TW", "Tool wear failure", selected_row["TW"]),
        ("HD", "Heat dissipation failure", selected_row["HD"]),
    ]

    indicator_cols = st.columns(3, gap="small")
    for col, (code, description, value) in zip(indicator_cols, indicators):
        value_class = value.lower() if value in STATUS_COLORS else "unknown"
        color = STATUS_COLORS.get(value, "#AAB7C8")
        with col:
            st.markdown(
                f'<div class="indicator"><div class="indicator-code">{code}</div>'
                f'<div class="indicator-name">{description}</div>'
                f'<div class="indicator-status" style="color:{color};">● {value.upper()}</div></div>',
                unsafe_allow_html=True,
            )

    probability = selected_row["Failure probability"]
    probability_text = f"{probability:.1%}" if pd.notna(probability) else "N/A"
    predicted_failure = selected_row["Predicted failure"]

    if pd.isna(predicted_failure):
        prediction_text = "Not available"
    else:
        prediction_text = "Failure predicted" if predicted_failure else "No failure predicted"

    probability_color = "#80B5FF" if pd.notna(probability) else "#AAB7C8"

    st.markdown(
        f"""
        <div class="model-card">
            <div class="reading-label">RANDOM FOREST · FAILURE PROBABILITY</div>
            <div class="model-probability" style="color:{probability_color};">{probability_text}</div>
            <div style="display:flex;justify-content:space-between;align-items:center;gap:.5rem;flex-wrap:wrap;margin-top:.55rem;">
                <span style="color:#DCE6F4;font-size:.76rem;font-weight:700;">{prediction_text}</span>
                <span class="status-chip status-unknown">FROM SUPABASE</span>
            </div>
            <div class="footnote" style="margin-top:.65rem;">
                Prediction and probability are displayed as saved in Supabase.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    status_class = status.lower() if status in STATUS_COLORS else "unknown"
    st.markdown(
        f"""
        <div style="margin-top:1rem;padding:.9rem 1rem;background:#17263A;
                    border:1px solid #30445F;border-radius:10px;">
            <div class="reading-label">OVERALL MACHINE CONDITION</div>
            <div style="display:flex;align-items:center;gap:.65rem;margin-top:.35rem;">
                <span class="status-chip status-{status_class}">{status.upper()}</span>
                <span style="color:#91A0B5;font-size:.72rem;">
                    Overall status from Random Forest ML, retrieved from Supabase
                </span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ============================================================
# FUTURE LLM INSIGHTS — UI PLACEHOLDER ONLY
# No LLM integration, API calls, or generated recommendations.
# ============================================================

st.markdown(
    '<div class="section-rule"></div><div class="eyebrow">FUTURE CAPABILITY</div>',
    unsafe_allow_html=True,
)
st.subheader("LLM Insights")
st.markdown(
    """
    <div class="panel" style="padding:1.3rem 1.4rem;">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:1rem;flex-wrap:wrap;">
            <div class="panel-heading">AI-assisted machine insights</div>
            <span class="status-chip status-unknown">COMING SOON</span>
        </div>
        <div class="panel-caption" style="margin-top:.6rem;margin-bottom:0;">
            Reserved for future explanations of machine conditions, diagnostic
            indicators, and maintenance recommendations.
            LLM functionality is not enabled.
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)


# ============================================================
# FOOTNOTE AND FOOTER
# ============================================================

st.markdown(
    """
    <div class="footnote" style="margin-top:1.1rem;">
        PW = Power Failure · TW = Tool Wear Failure · HD = Heat Dissipation Failure.
        Sensor readings, PW/TW/HD statuses, Random Forest failure probability,
        predicted failure and overall machine status are retrieved from Supabase.
        The dashboard displays the latest saved reading for each machine and refreshes every 3 seconds.
    </div>
    """,
    unsafe_allow_html=True,
)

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

