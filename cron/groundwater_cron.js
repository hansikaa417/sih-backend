// groundwater_cron.js
import "dotenv/config";
import axios from "axios";
import cron from "node-cron";
import fs from "fs";
import pg from "pg";

const { Pool } = pg;

// --------------------------------------
// DB CONNECTION
// --------------------------------------
const pool = new Pool({
  host: process.env.PGHOST,
  port: process.env.PGPORT,
  user: process.env.PGUSER,
  password: process.env.PGPASSWORD,
  database: process.env.PGDATABASE
});

// --------------------------------------
// STATES + DISTRICTS (FINAL LIST)
// --------------------------------------
const STATES_AND_DISTRICTS = {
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
    "Godda","Gumla","Hazaribagh","Jamtara","Khunti","Koderma","Latehar","Lohardaga",
    "Pakur","Palamu","Ramgarh","Ranchi","Sahebganj","Saraikela Kharsawan",
    "Simdega","West Singhbhum","Garhwa"
  ],
  "Himachal Pradesh": [
    "Bilaspur","Chamba","Hamirpur","Kangra","Kinnaur","Kullu","Lahaul and Spiti",
    "Mandi","Shimla","Sirmaur","Solan","Una"
  ]
};

// --------------------------------------
// Helper: 7-day range
// --------------------------------------
function getLast7Days() {
  const end = new Date();
  const start = new Date();
  start.setDate(end.getDate() - 30);

  const format = (d) => d.toISOString().split("T")[0];
  return { start: format(start), end: format(end) };
}

// --------------------------------------
// Fetch groundwater district-wise
// --------------------------------------
async function fetchDistrict(state, district) {
  const { start, end } = getLast7Days();

  const url =
    "https://indiawris.gov.in/Dataset/Ground%20Water%20Level" +
    `?stateName=${state}` +
    `&districtName=${district}` +
    "&agencyName=CGWB" +
    `&startdate=${start}` +
    `&enddate=${end}` +
    "&download=false&page=0&size=5000";

  try {
    const res = await axios.post(url, {}, { headers: { accept: "application/json" } });

    if (res.data.statusCode !== 200) {
      console.log(`❌ Error ${state}/${district}: ${res.data.message}`);
      return [];
    }

    return res.data.data || [];
  } catch (err) {
    console.log(`❌ Fetch failed for ${state}/${district}: ${err.message}`);
    return [];
  }
}

// --------------------------------------
// DB insert/update helpers
// --------------------------------------
async function insertMetadata(client, row) {
  await client.query(
    `
    INSERT INTO station_metadata_gw (
      station_code, station_name, station_type,
      latitude, longitude, agency_name,
      state, district, tehsil,
      datatype_code, well_type, well_depth, aquifer_type
    )
    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13)
    ON CONFLICT (station_code) DO UPDATE SET
      station_name = EXCLUDED.station_name,
      station_type = EXCLUDED.station_type;
  `,
    [
      row.stationCode,
      row.stationName,
      row.stationType,
      row.latitude,
      row.longitude,
      row.agencyName,
      row.state,
      row.district,
      row.tehsil,
      row.datatypeCode,
      row.wellType,
      row.wellDepth,
      row.wellAquiferType
    ]
  );
}

async function insertReading(client, row) {
  await client.query(
    `
    INSERT INTO groundwater_readings (
      station_code, data_time, data_value, unit, source_json
    )
    VALUES ($1,$2,$3,$4,$5)
    ON CONFLICT (station_code, data_time)
    DO UPDATE SET
      data_value = EXCLUDED.data_value,
      unit       = EXCLUDED.unit,
      source_json = EXCLUDED.source_json;
  `,
    [row.stationCode, row.dataTime, row.dataValue, row.unit, row]
  );

  await client.query(
    `
    INSERT INTO groundwater_latest (
      station_code, data_time, data_value, unit
    )
    VALUES ($1,$2,$3,$4)
    ON CONFLICT (station_code)
    DO UPDATE SET
      data_time = EXCLUDED.data_time,
      data_value = EXCLUDED.data_value,
      unit = EXCLUDED.unit,
      updated_at = now();
  `,
    [row.stationCode, row.dataTime, row.dataValue, row.unit]
  );
}

// --------------------------------------
// MAIN CRON FUNCTION
// --------------------------------------
async function runGroundwaterCron() {
  console.log("\n⏳ Running 6-hour Groundwater Cron…");

  const client = await pool.connect();
  await client.query("BEGIN");

  try {
    for (const [state, districts] of Object.entries(STATES_AND_DISTRICTS)) {
      for (const district of districts) {
        console.log(`📍 Fetching ${state} → ${district}`);

        const rows = await fetchDistrict(state, district);
        console.log(`   → ${rows.length} rows`);

        for (const row of rows) {
          await insertMetadata(client, row);
          await insertReading(client, row);
        }
      }
    }

    await client.query("COMMIT");
    console.log("✅ GW Cron Success");
  } catch (err) {
    await client.query("ROLLBACK");
    console.error("❌ Cron DB Error:", err.message);
  } finally {
    client.release();
  }
}

// --------------------------------------
// Schedule cron — every 6 hours
// --------------------------------------
cron.schedule("0 */6 * * *", () => {
  runGroundwaterCron();
});

// Run once on startup
runGroundwaterCron();
