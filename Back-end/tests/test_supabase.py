"""Verify Supabase connectivity."""
import os
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()


def test_supabase_connected():
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY")
    assert url, "SUPABASE_URL missing"
    assert key, "SUPABASE_PUBLISHABLE_KEY missing"

    sb = create_client(url, key)

    # PGRST205 (table missing) proves auth works — not a 401
    try:
        sb.table("_probe_").select("*").limit(1).execute()
    except Exception as e:
        err = str(e)
        assert "PGRST205" in err or "42P01" in err, f"Unexpected: {err}"

    print(f"Supabase connected: {url}")


if __name__ == "__main__":
    test_supabase_connected()
    print("Supabase connectivity check passed.")
