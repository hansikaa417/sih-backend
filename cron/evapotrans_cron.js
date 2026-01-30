// cron/evapotrans_cron.js
import dotenv from "dotenv";
import cron from "node-cron";
import axios from "axios";
import { Pool } from "pg";

dotenv.config();

// -----------------------------
// PostgreSQL Connection
// -----------------------------
const pool = new Pool({
  host: process.env.PGHOST,
  port: process.env.PGPORT,
  user: process.env.PGUSER,
  password: process.env.PGPASSWORD,
  database: process.env.PGDATABASE
});

// -----------------------------
// States & Districts
// -----------------------------
export const STATES_AND_DISTRICTS = {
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
    "Bokaro","Chatra","Deoghar","Dhanbad","Dumka","East Singhbhum","Giridih","Godda",
    "Gumla","Hazaribagh","Jamtara","Khunti","Koderma","Latehar","Lohardaga","Pakur",
    "Palamu","Ramgarh","Ranchi","Sahebganj","Saraikela Kharsawan","Simdega",
    "West Singhbhum","Garhwa"
  ],
  "Himachal Pradesh": [
    "Bilaspur","Chamba","Hamirpur","Kangra","Kinnaur","Kullu","Lahaul and Spiti",
    "Mandi","Shimla","Sirmaur","Solan","Una"
  ]
};

// --------------------------------------
// Helper: Last 3 days date window
// --------------------------------------
function getLast3Days() {
  const end = new Date();
  const start = new Date();
  start.setDate(end.getDate() - 30);

  const f = d => d.toISOString().split("T")[0];
  return { startdate: f(start), enddate: f(end) };
}

// --------------------------------------
// Fetch Evapo data (with retry)
// --------------------------------------
async function fetchEvapo(state, district, start, end) {
  const url =
    "https://indiawris.gov.in/Dataset/Evapo%20Transpiration" +
    `?stateName=${state}` +
    `&districtName=${district}` +
    "&agencyName=NRSC%20VIC%20MODEL" +
    `&startdate=${start}` +
    `&enddate=${end}` +
    "&download=false&page=0&size=5000";

  for (let attempt = 1; attempt <= 3; attempt++) {
    try {
      const res = await axios.post(url, {}, { timeout: 10000, validateStatus: () => true });

      if (res.data?.data) return res.data.data;
      throw new Error(res.data?.message || "No data");
    } catch (err) {
      console.log(`⚠ Retry ${attempt}/3 for ${state}/${district}: ${err.message}`);
    }
  }

  return [];
}

// --------------------------------------
// Main Evapo Cron Fetch Logic
// --------------------------------------
async function runEvapoCron() {
  console.log("\n⏳ Running Daily Evapotranspiration Cron…");

  const client = await pool.connect();
  const { startdate, enddate } = getLast3Days();
  console.log(`📅 Fetch Window = ${startdate} → ${enddate}`);

  try {
    await client.query("BEGIN");

    for (const state of Object.keys(STATES_AND_DISTRICTS)) {
      for (const district of STATES_AND_DISTRICTS[state]) {
        console.log(`📍 ET → ${state} → ${district}`);

        const rows = await fetchEvapo(state, district, startdate, enddate);
        console.log(`   → ${rows.length} rows`);

        for (const r of rows) {
          const dateOnly = r.dataTime.split("T")[0];

          // Insert readings
          await client.query(
            `INSERT INTO evapotranspiration_readings
              (state_name, state_code, district_name, data_date, data_value, unit, source_json)
             VALUES ($1,$2,$3,$4,$5,$6,$7)
             ON CONFLICT (state_name, district_name, data_date)
             DO UPDATE SET
               data_value = EXCLUDED.data_value,
               unit = EXCLUDED.unit,
               source_json = EXCLUDED.source_json`,
            [
              r.state,
              r.stateCode,
              r.district,
              dateOnly,
              r.dataValue,
              r.unit,
              r
            ]
          );

          // Update latest
          await client.query(
            `INSERT INTO evapotranspiration_latest
              (state_name, district_name, data_date, data_value)
             VALUES ($1,$2,$3,$4)
             ON CONFLICT (state_name, district_name)
             DO UPDATE SET
               data_date = EXCLUDED.data_date,
               data_value = EXCLUDED.data_value,
               updated_at = now()`,
            [
              r.state,
              r.district,
              dateOnly,
              r.dataValue
            ]
          );
        }
      }
    }

    await client.query("COMMIT");
    console.log("✅ ET Cron Completed\n");
  } catch (err) {
    await client.query("ROLLBACK");
    console.error("❌ ET Cron Error:", err.message);
  } finally {
    client.release();
  }
}

// --------------------------------------
// Schedule: Once every 24 hours
// --------------------------------------
cron.schedule("0 0 * * *", () => {
  runEvapoCron();
});

runEvapoCron();
