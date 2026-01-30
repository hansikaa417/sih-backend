import express from "express";
import cors from "cors";
import groundwaterRechargePredict from "./api/groundwater_recharge_predict.js";


// Create app
const app = express();

// Middlewares
app.use(express.json());
app.use(cors());

// Import routes (ESM way)
import groundwaterPredict from "./api/groundwater_predict.js";
import groundwaterMap from "./api/groundwater_map.js"; 
// Register routes
app.use("/api", groundwaterPredict);
app.use("/api", groundwaterRechargePredict);
app.use("/api", groundwaterMap);

// Start server
const PORT = process.env.PORT || 3000;

app.listen(PORT, () => {
  console.log(`Backend running on port ${PORT}`);
});

 