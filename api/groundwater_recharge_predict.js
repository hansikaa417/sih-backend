import express from "express";
import axios from "axios";

const router = express.Router();

router.post("/predict/recharge", async (req, res) => {
  try {
    const response = await axios.post("http://localhost:5001/recharge", req.body);
    res.json(response.data);

  } catch (err) {
    console.error("Recharge ML Error:", err.message);
    res.status(500).json({
      status: "error",
      message: "Recharge ML Python service unavailable"
    });
  }
});

export default router;
