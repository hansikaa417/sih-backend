import express from "express";
import axios from "axios";

const router = express.Router();

router.post("/predict/groundwater", async (req, res) => {
  try {
    const { days } = req.body;

    const response = await axios.post("http://localhost:5001/gwl", {
      days: days || 30,
    });

    res.json(response.data);

  } catch (err) {
    console.error("ML Service Error:", err.message);
    res.status(500).json({
      status: "error",
      message: "ML Python service unavailable",
      error: err.message
    });
  }
});

export default router;
