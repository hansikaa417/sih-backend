import os
import psycopg2
import requests
from dotenv import load_dotenv
from datetime import datetime, timedelta
from psycopg2.extras import Json

# Load DB credentials
load_dotenv()

DB_CONN = psycopg2.connect(
    host=os.getenv("PGHOST"),
    port=os.getenv("PGPORT"),
    user=os.getenv("PGUSER"),
    password=os.getenv("PGPASSWORD"),
    database=os.getenv("PGDATABASE")
)

BASE_URL = "https://indiawris.gov.in/Dataset/RainFall"

# ---------------------------------------------------------------------
# STATES & DISTRICTS (same as groundwater)
# ---------------------------------------------------------------------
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

# ---------------------------------------------------------------------
# Get past 365-day range
# ---------------------------------------------------------------------
def get_past_year_range():
    end = datetime.now()
    start = end - timedelta(days=365)
    return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")


# ---------------------------------------------------------------------
# Fetch rainfall data (station-wise)
# ---------------------------------------------------------------------
def fetch_rainfall(state, district, start, end):
    url = (
        f"{BASE_URL}?stateName={state}"
        f"&districtName={district}"
        f"&agencyName=CWC"
        f"&startdate={start}"
        f"&enddate={end}"
        f"&download=false&page=0&size=5000"
    )

    try:
        r = requests.post(url, timeout=20)
        r.raise_for_status()
        return r.json().get("data", [])
    except Exception as e:
        print(f"❌ Error fetching Rainfall {state}/{district}: {e}")
        return []


# ---------------------------------------------------------------------
# PRELOAD FUNCTION
# ---------------------------------------------------------------------
def preload_rainfall():
    cur = DB_CONN.cursor()

    start, end = get_past_year_range()
    print(f"\n🌧️ Loading 1-year Rainfall Data: {start} → {end}\n")

    for state, districts in STATES_AND_DISTRICTS.items():
        for district in districts:

            print(f"📍 Rainfall → {state} → {district}")

            rows = fetch_rainfall(state, district, start, end)
            print(f"   → {len(rows)} rows")

            for row in rows:

                # Insert into rainfall_readings
                cur.execute("""
                    INSERT INTO rainfall_readings (
                        station_code, station_name, station_type,
                        latitude, longitude, agency_name,
                        state, district, tehsil,
                        datatype_code, description,
                        data_time, data_value, unit,
                        source_json
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (station_code, data_time) DO UPDATE SET
                        data_value = EXCLUDED.data_value,
                        unit = EXCLUDED.unit,
                        description = EXCLUDED.description,
                        source_json = EXCLUDED.source_json;
                """, (
                    row.get("stationCode"),
                    row.get("stationName"),
                    row.get("stationType"),
                    row.get("latitude"),
                    row.get("longitude"),
                    row.get("agencyName"),
                    row.get("state"),
                    row.get("district"),
                    row.get("tehsil"),
                    row.get("datatypeCode"),
                    row.get("description"),
                    row.get("dataTime"),
                    row.get("dataValue"),
                    row.get("unit"),
                    Json(row)
                ))

            DB_CONN.commit()

    print("\n✅ Rainfall preload complete!")
    cur.close()


if __name__ == "__main__":
    preload_rainfall()
