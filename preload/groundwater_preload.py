import os
import psycopg2
import requests
from dotenv import load_dotenv
from datetime import datetime, timedelta
from psycopg2.extras import Json   # <-- REQUIRED FIX

# Load .env for DB connection
load_dotenv()

DB_CONN = psycopg2.connect(
    host=os.getenv("PGHOST"),
    port=os.getenv("PGPORT"),
    user=os.getenv("PGUSER"),
    password=os.getenv("PGPASSWORD"),
    database=os.getenv("PGDATABASE")
)

BASE_URL = "https://indiawris.gov.in/Dataset/Ground%20Water%20Level"

# -----------------------------
# STATES AND DISTRICTS
# -----------------------------
STATES_AND_DISTRICTS = {
    "Tamil Nadu": [
        "Ariyalur","Chengalpattu","Chennai","Coimbatore","Cuddalore","Dharmapuri",
        "Dindigul","Erode","Kallakurichi","Kanchipuram","Kanyakumari","Karur",
        "Krishnagiri","Mayiladuthurai","Madurai","Nagapattinam","Namakkal","Nilgiris",
        "Perambalur","Pudukkottai","Ramanathapuram","Ranipet","Salem","Sivagangai",
        "Tenkasi","Thanjavur","Theni","Thoothukudi","Tiruchirappalli","Tirunelveli",
        "Tiruppur","Tiruvallur","Tiruvannamalai","Tiruvarur","Vellore","Viluppuram",
        "Virudhunagar"
    ],
    "Kerala": [
        "Alappuzha","Ernakulam","Idukki","Kannur","Kasaragod","Kollam","Kottayam",
        "Kozhikode","Malappuram","Palakkad","Pathanamthitta","Thiruvananthapuram",
        "Thrissur","Wayanad"
    ],
    "Haryana": [
        "Ambala","Bhiwani","Charkhi Dadri","Faridabad","Fatehabad","Gurugram","Hisar",
        "Jhajjar","Jind","Kaithal","Karnal","Kurukshetra","Mahendragarh","Nuh","Palwal",
        "Panchkula","Panipat","Rewari","Rohtak","Sirsa","Sonipat","Yamunanagar"
    ],
    "Jharkhand": [
        "Bokaro","Chatra","Deoghar","Dhanbad","Dumka","East Singhbhum","Giridih",
        "Godda","Gumla","Hazaribagh","Jamtara","Khunti","Koderma","Latehar",
        "Lohardaga","Pakur","Palamu","Ramgarh","Ranchi","Sahebganj",
        "Saraikela Kharsawan","Simdega","West Singhbhum","Garhwa"
    ],
    "Himachal Pradesh": [
        "Bilaspur","Chamba","Hamirpur","Kangra","Kinnaur","Kullu","Lahaul and Spiti",
        "Mandi","Shimla","Sirmaur","Solan","Una"
    ]
}

# -----------------------------
# Date Range: Last 365 days
# -----------------------------
def get_past_year_range():
    end = datetime.now()
    start = end - timedelta(days=365)
    return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")

# -----------------------------
# Fetch District-wise GW Data
# -----------------------------
def fetch_gw_data(state, district, start, end):
    url = (
        f"{BASE_URL}?stateName={state}"
        f"&districtName={district}"
        f"&agencyName=CGWB"
        f"&startdate={start}"
        f"&enddate={end}"
        f"&download=false&page=0&size=5000"
    )

    try:
        response = requests.post(url, timeout=25)
        response.raise_for_status()
        return response.json().get("data", [])
    except Exception as e:
        print(f"❌ Error fetching {state}/{district}: {e}")
        return []

# -----------------------------
# Preload Function
# -----------------------------
def preload_groundwater():
    cur = DB_CONN.cursor()

    start, end = get_past_year_range()
    print(f"\n🌊 Loading 1-year Groundwater Data: {start} → {end}\n")

    for state, districts in STATES_AND_DISTRICTS.items():
        for district in districts:

            print(f"📍 {state} → {district}")

            rows = fetch_gw_data(state, district, start, end)
            print(f"   → {len(rows)} rows")

            for row in rows:

                # Insert / update station metadata
                cur.execute("""
                    INSERT INTO station_metadata_gw (
                        station_code, station_name, station_type,
                        latitude, longitude, agency_name,
                        state, district, tehsil,
                        datatype_code, well_type, well_depth, aquifer_type
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (station_code) DO UPDATE SET
                        station_name = EXCLUDED.station_name,
                        station_type = EXCLUDED.station_type;
                """, (
                    row.get("stationCode"), row.get("stationName"), row.get("stationType"),
                    row.get("latitude"), row.get("longitude"), row.get("agencyName"),
                    row.get("state"), row.get("district"), row.get("tehsil"),
                    row.get("datatypeCode"), row.get("wellType"), row.get("wellDepth"),
                    row.get("wellAquiferType")
                ))

                # Insert / update readings (FIXED JSON)
                cur.execute("""
                    INSERT INTO groundwater_readings (
                        station_code, data_time, data_value, unit, source_json
                    ) VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (station_code, data_time) DO UPDATE SET
                        data_value = EXCLUDED.data_value,
                        unit = EXCLUDED.unit,
                        source_json = EXCLUDED.source_json;
                """, (
                    row.get("stationCode"),
                    row.get("dataTime"),
                    row.get("dataValue"),
                    row.get("unit"),
                    Json(row)      # <-- FIXED HERE
                ))

            DB_CONN.commit()

    print("\n✅ Groundwater preload complete!")
    cur.close()

if __name__ == "__main__":
    preload_groundwater()
