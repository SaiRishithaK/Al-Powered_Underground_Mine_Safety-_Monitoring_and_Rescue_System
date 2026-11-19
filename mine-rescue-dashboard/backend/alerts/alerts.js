
const express = require("express");
const router = express.Router();

const fs = require("fs");
const path = require("path");

const alertsFile = path.join(__dirname, "../data/alerts.json");

// Load previously saved alerts
let alerts = JSON.parse(fs.readFileSync(alertsFile, "utf8"));

// Reusable alert creation function
function createAlert({
    riskLevel,
    riskScore,
    message,
    recommendedAction,
    source,
    model,
    predictionConfidence,
    positionNed,
    sensorReadings,
    sampleTimestamp
}) {
    const newAlert = {
        id: Date.now(),
        riskLevel,
        riskScore,
        message,
        recommendedAction,
        timestamp: new Date().toISOString()
    };
    if (source !== undefined) newAlert.source = source;
    if (model !== undefined) newAlert.model = model;
    if (predictionConfidence !== undefined) {
        newAlert.predictionConfidence = predictionConfidence;
    }
    if (positionNed !== undefined) newAlert.positionNed = positionNed;
    if (sensorReadings !== undefined) newAlert.sensorReadings = sensorReadings;
    if (sampleTimestamp !== undefined) newAlert.sampleTimestamp = sampleTimestamp;

    alerts.unshift(newAlert);

fs.writeFileSync(
    alertsFile,
    JSON.stringify(alerts, null, 2)
);
    return newAlert;
}

// GET all alerts
router.get("/", (req, res) => {
    res.json({
        success: true,
        totalAlerts: alerts.length,
        alerts
    });
});

// POST a new alert
router.post("/", (req, res) => {
    const { riskLevel, riskScore, message, recommendedAction } = req.body;

    if (!riskLevel || !message) {
        return res.status(400).json({
            success: false,
            message: "Risk level and alert message are required"
        });
    }

    const newAlert = createAlert({
        riskLevel,
        riskScore,
        message,
        recommendedAction
    });

    res.status(201).json({
        success: true,
        message: "Emergency alert created successfully",
        alert: newAlert
    });
});

module.exports = {
    router,
    createAlert
};
