
import streamlit as st

from st_supabase_connection import execute_query, SupabaseConnection


st.header("MachinaSense AI - 📊 Intelligent Machine Health & Predictive Maintenance")



connection = st.connection(
    "supabase_connection",
    type=SupabaseConnection,
)
response = execute_query(
    connection.table("Machine").select("machine_id").limit(20),
    ttl="5m",
)
st.dataframe(response.data)
