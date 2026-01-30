import dotenv from "dotenv";
dotenv.config();

import axios from "axios";
import cron from "node-cron";
import { Pool } from "pg";

// ------------------------------
// PostgreSQL Connection
// ------------------------------
const pool = new Pool({
  host: process.env.PGHOST,
  port: process.env.PGPORT,
  user: process.env.PGUSER,
  password: process.env.PGPASSWORD,
  database: process.env.PGDATABASE,
});

// ------------------------------
// STATE + DISTRICT LIST
// ------------------------------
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
    "Ambala","Bhiwani","Charkhi Dadri","Faridabad","Fatehabad","Gurugram",
    "Hisar","Jhajjar","Jind","Kaithal","Karnal","Kurukshetra","Mahendragarh",
    "Nuh","Palwal","Panchkula","Panipat","Rewari","Rohtak","Sirsa","Sonipat",
    "Yamunanagar"
  ],
  "Jharkhand": [
    "Bokaro","Chatra","Deoghar","Dhanbad","Dumka","East Singhbhum",
    "Giridih","Godda","Gumla","Hazaribagh","Jamtara","Khunti","Koderma",
    "Latehar","Lohardaga","Pakur","Palamu","Ramgarh","Ranchi","Sahebganj",
    "Saraikela Kharsawan","Simdega","West Singhbhum","Garhwa"
  ],
  "Himachal Pradesh": [
    "Bilaspur","Chamba","Hamirpur","Kangra","Kinnaur","Kullu","Lahaul and Spiti",
    "Mandi","Shimla","Sirmaur","Solan","Una"
  ]
};

// ------------------------------
// Utilities
// ------------------------------
function format(d) {
  return d.toISOString().split("T")[0];
}

function get1DayRange() {
  const end = new Date();
  const start = new Date();
  start.setDate(end.getDate() - 30);
  return { startdate: format(start), enddate: format(end) };
}

// Multi-agency fallback
const AGENCIES = ["CWC", "IMD", "TRMM"];

// ------------------------------
// Fetch Rainfall (district-wise)
// ------------------------------
async function fetchRainfall(state, district, startdate, enddate) {
  for (const agency of AGENCIES) {
    const url =
      "https://indiawris.gov.in/Dataset/RainFall" +
      `?stateName=${state}` +
      `&districtName=${district}` +
      `&agencyName=${agency}` +
      `&startdate=${startdate}` +
      `&enddate=${enddate}` +
      "&download=false&page=0&size=5000";

    try {
      const res = await axios.post(url, {}, { timeout: 10000 });
      if (res.data.statusCode === 200 && res.data.data?.length > 0) {
        console.log(`   ✔ Using agency ${agency}, rows = ${res.data.data.length}`);
        return res.data.data;
      }
    } catch (err) {
      // ignore and try next agency
    }
  }

  console.log("   ✖ No data from any agency.");
  return [];
}

// ------------------------------
// Insert Rainfall Data
// ------------------------------
async function insertRainfallRows(client, rows) {
  for (const row of rows) {
    await client.query(
      `
      INSERT INTO rainfall_readings (
        station_code, station_name, station_type,
        latitude, longitude, agency_name,
        state, district, tehsil, datatype_code,
        description, data_time, data_value, unit, source_json
      )
      VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15)
      ON CONFLICT (station_code, data_time)
      DO UPDATE SET
        data_value = EXCLUDED.data_value,
        unit = EXCLUDED.unit,
        source_json = EXCLUDED.source_json;
      `,
      [
        row.stationCode || null,
        row.stationName || null,
        row.stationType || null,
        row.latitude || null,
        row.longitude || null,
        row.agencyName || null,
        row.state || null,
        row.district || null,
        row.tehsil || null,
        row.datatypeCode || null,
        row.description || null,
        row.dataTime || null,
        row.dataValue || null,
        row.unit || null,
        row
      ]
    );

    // update latest
    await client.query(
      `
      INSERT INTO rainfall_latest (
        station_code, state, district, data_time, data_value, unit
      )
      VALUES ($1,$2,$3,$4,$5,$6)
      ON CONFLICT (station_code)
      DO UPDATE SET
        data_time = EXCLUDED.data_time,
        data_value = EXCLUDED.data_value,
        unit = EXCLUDED.unit,
        updated_at = now();
      `,
      [
        row.stationCode || null,
        row.state || null,
        row.district || null,
        row.dataTime || null,
        row.dataValue || null,
        row.unit || null
      ]
    );
  }
}

// ------------------------------
// MAIN CRON FUNCTION
// ------------------------------
async function runRainfallCron() {
  console.log("\n⏳ Running 3-hour Rainfall Cron…");

  const { startdate, enddate } = get1DayRange();
  console.log(`📅 Fetching ${startdate} → ${enddate}`);

  const client = await pool.connect();

  try {
    for (const state in STATES_AND_DISTRICTS) {
      for (const district of STATES_AND_DISTRICTS[state]) {
        console.log(`📍 Fetching ${state} → ${district}`);

        const rows = await fetchRainfall(state, district, startdate, enddate);
        console.log(`   → ${rows.length} rows`);

        if (rows.length > 0) {
          await insertRainfallRows(client, rows);
        }
      }
    }

    console.log("\n✅ Rainfall Cron Completed");
  } catch (err) {
    console.error("❌ Rainfall Cron Error:", err);
  } finally {
    client.release();
  }
}

// ------------------------------
// Run Immediately + Schedule
// ------------------------------
runRainfallCron();

cron.schedule("0 */3 * * *", () => {
  console.log("\n🕒 Cron Triggered (every 3 hours)");
  runRainfallCron();
});
