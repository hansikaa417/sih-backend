import os
import json
import psycopg2
import requests
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

DB_CONN = psycopg2.connect(
    host=os.getenv("PGHOST"),
    port=os.getenv("PGPORT"),
    user=os.getenv("PGUSER"),
    password=os.getenv("PGPASSWORD"),
    database=os.getenv("PGDATABASE")
)

BASE_URL = "https://indiawris.gov.in/Dataset/Evapo%20Transpiration"

# ------------------------------------
# STATES AND DISTRICTS
# ------------------------------------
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
        "Jhajjar","Jind","Kaithal","Karnal","Kurukshetra","Mahendragarh","Nuh",
        "Palwal","Panchkula","Panipat","Rewari","Rohtak","Sirsa","Sonipat",
        "Yamunanagar"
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

# -------------------------------
# DATE RANGE (1 year)
# -------------------------------
def get_1year_range():
    end = datetime.now()
    start = end - timedelta(days=365)
    return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")


# -------------------------------
# FETCH ET DATA
# -------------------------------
def fetch_et(state, district, start, end):
    url = (
        f"{BASE_URL}?stateName={state}"
        f"&districtName={district}"
        f"&agencyName=NRSC%20VIC%20MODEL"
        f"&startdate={start}"
        f"&enddate={end}"
        f"&download=false&page=0&size=5000"
    )

    for attempt in range(3):
        try:
            r = requests.post(url, timeout=15, verify=False)
            r.raise_for_status()
            return r.json().get("data", [])
        except Exception as e:
            print(f"   ⚠ Retry {attempt+1}/3: {e}")

    return []


# -------------------------------
# PRELOAD FUNCTION
# -------------------------------
def preload_evapo():
    cur = DB_CONN.cursor()

    start, end = get_1year_range()
    print(f"\n🌿 Loading 1-year Evapotranspiration Data: {start} → {end}\n")

    for state, districts in STATES_AND_DISTRICTS.items():
        for district in districts:

            print(f"📍 ET → {state} → {district}")
            rows = fetch_et(state, district, start, end)
            print(f"   → {len(rows)} rows")

            for row in rows:

                # Correct date handling
                if "dataDate" in row:
                    date_only = row["dataDate"].split("T")[0]
                elif "date" in row:
                    date_only = row["date"].split("T")[0]
                else:
                    print("   ⚠ Skipping row (no date field)")
                    continue

                # INSERT READING
                cur.execute("""
                    INSERT INTO evapotranspiration_readings (
                        state_name, state_code, district_name,
                        data_date, data_value, unit, source_json
                    )
                    VALUES (%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (state_name, district_name, data_date)
                    DO UPDATE SET
                        data_value = EXCLUDED.data_value,
                        unit = EXCLUDED.unit,
                        source_json = EXCLUDED.source_json;
                """, (
                    row.get("stateName"),
                    row.get("stateCode"),
                    row.get("districtName"),
                    date_only,
                    row.get("dataValue"),
                    row.get("unit"),
                    json.dumps(row)
                ))

                # UPDATE LATEST
                cur.execute("""
                    INSERT INTO evapotranspiration_latest (
                        state_name, district_name, data_date, data_value
                    )
                    VALUES (%s,%s,%s,%s)
                    ON CONFLICT (state_name, district_name)
                    DO UPDATE SET
                        data_date = EXCLUDED.data_date,
                        data_value = EXCLUDED.data_value,
                        updated_at = now();
                """, (
                    row.get("stateName"),
                    row.get("districtName"),
                    date_only,
                    row.get("dataValue")
                ))

            DB_CONN.commit()

    print("\n✅ Evapotranspiration preload complete!")
    cur.close()



if __name__ == "__main__":
    preload_evapo()
