// cron-start.js
// Runs all cron jobs together

console.log("🚀 Starting all cron jobs...");

// Load GW, Rainfall, ET cron scripts
import "./cron/groundwater_cron.js";
import "./cron/rainfall_cron.js";
import "./cron/evapotranspiration_cron.js";

console.log("⏱ All cron jobs initialized successfully!");
console.log("Cron schedules:");
console.log("   🌊 Groundwater → every 6 hours");
console.log("   🌧 Rainfall → every 3 hours");
console.log("   🌿 Evapotranspiration → once per day");
