import express from "express";
import pool from "../config/db.js";

const router = express.Router();

router.get("/groundwater/all", async (req, res) => {
  try {
    const result = await pool.query(`
      SELECT DISTINCT ON (m.station_code)
        m.station_code,
        m.station_name,
        m.latitude,
        m.longitude,
        m.state,
        m.district,
        g.data_value,
        g.data_time,
        g.unit
      FROM station_metadata_gw m
      LEFT JOIN groundwater_latest g
      ON m.station_code = g.station_code
      ORDER BY m.station_code, g.data_time DESC
    `);

    res.json({
      success: true,
      count: result.rows.length,
      data: result.rows
    });

  } catch (error) {
    console.error("Error fetching groundwater map data:", error);
    res.status(500).json({ success: false, error: "Internal server error" });
  }
});

export default router;
