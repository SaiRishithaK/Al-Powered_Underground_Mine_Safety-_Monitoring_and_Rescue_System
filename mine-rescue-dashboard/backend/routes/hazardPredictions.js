const express = require("express");
const fs = require("fs");
const path = require("path");
const { createAlert } = require("../alerts/alerts");

const router = express.Router();
const historyFile = path.join(__dirname, "../data/hazardPredictions.json");

function readHistory() {
    return JSON.parse(fs.readFileSync(historyFile, "utf8"));
}

function saveHistory(history) {
    fs.writeFileSync(historyFile, JSON.stringify(history, null, 2));
}

function isFiniteNumber(value) {
    return typeof value === "number" && Number.isFinite(value);
}

router.get("/", (req, res) => {
    try {
        const history = readHistory();
        const requestedLimit = Number.parseInt(req.query.limit, 10);
        const limit = Number.isFinite(requestedLimit)
            ? Math.max(1, Math.min(requestedLimit, 500))
            : 100;
        res.json({
            success: true,
            count: Math.min(history.length, limit),
            latest: history[0] || null,
            data: history.slice(0, limit)
        });
    } catch (error) {
        console.error("Unable to read hazard prediction history:", error);
        res.status(500).json({
            success: false,
            message: "Unable to read hazard prediction history"
        });
    }
});

router.post("/", (req, res) => {
    const prediction = req.body;
    const readings = prediction?.readings;
    const position = prediction?.position_ned;
    const validTimestamp =
        typeof prediction?.timestamp === "string" &&
        Number.isFinite(Date.parse(prediction.timestamp));
    const validReadings = readings &&
        ["methane_ppm", "carbon_monoxide_ppm", "temperature_c", "humidity_percent"]
            .every((name) => isFiniteNumber(readings[name]));
    const validPosition = position &&
        ["north_m", "east_m", "down_m"]
            .every((name) => isFiniteNumber(position[name]));

    if (
        !validTimestamp ||
        typeof prediction?.predicted_hazard_zone !== "boolean" ||
        !isFiniteNumber(prediction?.hazard_probability) ||
        prediction.hazard_probability < 0 ||
        prediction.hazard_probability > 1 ||
        typeof prediction?.model !== "string" ||
        typeof prediction?.sensor_source !== "string" ||
        !validReadings ||
        !validPosition
    ) {
        return res.status(400).json({
            success: false,
            message: "Invalid hazard prediction payload"
        });
    }

    try {
        const history = readHistory();
        const previousPrediction = history[0];
        const event = {
            id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
            timestamp: prediction.timestamp,
            received_at: new Date().toISOString(),
            model: prediction.model,
            sensor_source: prediction.sensor_source,
            predicted_hazard_zone: prediction.predicted_hazard_zone,
            hazard_probability: prediction.hazard_probability,
            position_ned: position,
            readings
        };
        history.unshift(event);
        if (history.length > 5000) history.length = 5000;
        saveHistory(history);

        let alert = null;
        if (
            event.predicted_hazard_zone &&
            previousPrediction?.predicted_hazard_zone !== true
        ) {
            alert = createAlert({
                riskLevel: "WARNING",
                riskScore: null,
                message: `Sensor model predicted a hazard (${(event.hazard_probability * 100).toFixed(1)}% probability)`,
                recommendedAction: "Verify readings with calibrated sensors and follow site safety procedures.",
                source: "sensor_model",
                model: event.model,
                predictionConfidence: event.hazard_probability,
                positionNed: event.position_ned,
                sensorReadings: event.readings,
                sampleTimestamp: event.timestamp
            });
        }

        const message = {
            type: "HAZARD_PREDICTION",
            data: event
        };
        const wss = req.app.get("wss");
        if (wss) {
            wss.clients.forEach((client) => {
                if (client.readyState === 1) {
                    client.send(JSON.stringify(message));
                }
            });
        }

        return res.status(201).json({
            success: true,
            event,
            alert
        });
    } catch (error) {
        console.error("Unable to save hazard prediction:", error);
        return res.status(500).json({
            success: false,
            message: "Unable to save hazard prediction"
        });
    }
});

module.exports = router;
