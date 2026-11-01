

import os
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

supabase = create_client(
os.environ["NEXT_PUBLIC_SUPABASE_URL"],
    os.environ["NEXT_SECRET_SUPABASE_PUBLISHABLE_KEY"]
)


def save_readings(readings):
    return (
        supabase.table("Machine_reading")
        .insert(readings)
        .execute()
    )


def get_latest_reading(machine_id):
    response = (
        supabase.table("Machine_reading")
        .select("*")
        .eq("machine_id", machine_id)
        .order("recorded_at", desc=True)
        .order("id", desc=True)
        .limit(1)
        .execute()
    )

    return response.data[0] if response.data else None
