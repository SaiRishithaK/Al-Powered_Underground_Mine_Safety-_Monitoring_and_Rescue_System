const express = require("express");
const fs = require("fs");
const path = require("path");
const calculateRisk = require("../services/riskEngine");
const { createAlert } = require("../alerts/alerts");
const router = express.Router();

const dataFile = path.join(
    __dirname,
    "../data/sensors.json"
);
const historyFile = path.join(
    __dirname,
    "../data/sensorHistory.json"
);
// Read sensor data
function readSensorData() {
    return JSON.parse(
        fs.readFileSync(dataFile, "utf8")
    );
}

// Save sensor data
function saveSensorData(data) {
    fs.writeFileSync(
        dataFile,
        JSON.stringify(data, null, 2)
    );
}
// Save sensor history
function saveSensorHistory(data) {
    const history = JSON.parse(
        fs.readFileSync(historyFile, "utf8")
    );

    history.push({
        timestamp: new Date().toISOString(),
        methane: data.methane,
        co: data.co,
        oxygen: data.oxygen,
        temperature: data.temperature,
        humidity: data.humidity
    });

    fs.writeFileSync(
        historyFile,
        JSON.stringify(history, null, 2)
    );
}
// GET API
router.get("/", (req, res) => {
    try {
        const data = readSensorData();

        res.json({
            success: true,
            data: data
        });
    } catch (error) {
        res.status(500).json({
            success: false,
            message: "Unable to read sensor data"
        });
    }
});

// POST API
router.post("/", (req, res) => {
    try {
        const oldData = readSensorData();
        const newData = req.body;
// Validate sensor input
const requiredSensors = [
    "methane",
    "co",
    "oxygen",
    "temperature",
    "humidity",
    "battery"
];

for (const sensor of requiredSensors) {
    if (
        newData[sensor] === undefined ||
        typeof newData[sensor] !== "number" ||
        !Number.isFinite(newData[sensor])
    ) {
        return res.status(400).json({
            success: false,
            message: `Invalid or missing sensor value: ${sensor}`
        });
    }
}

// Validate sensor ranges
if (
    newData.methane < 0 ||
    newData.co < 0 ||
    newData.oxygen < 0 ||
    newData.oxygen > 100 ||
    newData.temperature < 0 ||
    newData.humidity < 0 ||
    newData.humidity > 100 ||
    newData.battery < 0 ||
    newData.battery > 100
) {
    return res.status(400).json({
        success: false,
        message: "Sensor values are outside valid ranges"
    });
}
        const updatedData = {
    ...oldData,
    ...newData,
    workerDetected: newData.workerDetected ?? oldData.workerDetected ?? false,
    position: {
        ...oldData.position,
        ...(newData.position || {})
    }
};
        // Calculate mine risk automatically
const riskResult = calculateRisk(updatedData);
console.log("RISK ENGINE RESULT:", riskResult);
// Update risk information
updatedData.riskScore = riskResult.riskScore;
updatedData.riskLevel = riskResult.riskLevel;
updatedData.riskColor = riskResult.riskColor;
updatedData.recommendedAction = riskResult.recommendedAction;
// Automatically create alert for dangerous conditions

// Create alert only when the risk level changes
if (
    (riskResult.riskLevel === "WARNING" ||
     riskResult.riskLevel === "CRITICAL") &&
    oldData.riskLevel !== riskResult.riskLevel
) {
    createAlert({
        riskLevel: riskResult.riskLevel,
        riskScore: riskResult.riskScore,
        message: `${riskResult.riskLevel} hazard detected in mine`,
        recommendedAction: riskResult.recommendedAction
    });
}

        saveSensorData(updatedData);
        // Save sensor reading to history
saveSensorHistory(updatedData);
// BROADCAST LIVE SENSOR DATA
const wss = req.app.get("wss");

if (wss) {
    wss.clients.forEach((client) => {
        if (client.readyState === 1) {
            client.send(JSON.stringify({
                type: "SENSOR_UPDATE",
                data: updatedData
            }));
        }
    });
}
        res.json({
            success: true,
            message: "Sensor data saved successfully",
            data: updatedData
        });

    } catch (error) {
        res.status(500).json({
            success: false,
            message: "Unable to save sensor data"
        });
    }
});
// GET Sensor History API
router.get("/history", (req, res) => {
    try {
        const history = JSON.parse(
            fs.readFileSync(historyFile, "utf8")
        );

        res.json({
            success: true,
            count: history.length,
            data: history
        });

    } catch (error) {
        res.status(500).json({
            success: false,
            message: "Unable to read sensor history"
        });
    }
});
module.exports = router;