
import os
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

supabase = create_client(
    os.environ["NEXT_PUBLIC_SUPABASE_URL"],
    os.environ["NEXT_SECRET_SUPABASE_PUBLISHABLE_KEY"]
)

def save_readings(readings):
    response = (
        supabase.table("Machine_reading")
        .insert(readings)
        .execute()
    )
    return response
