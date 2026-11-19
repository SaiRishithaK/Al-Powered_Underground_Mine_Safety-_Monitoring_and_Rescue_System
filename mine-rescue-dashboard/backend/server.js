const express = require("express");
const cors = require("cors");
const http = require("http");
const WebSocket = require("ws");

const app = express();
const server = http.createServer(app);
const wss = new WebSocket.Server({ server });
app.set("wss", wss);
wss.on("connection", (ws) => {
    console.log("New dashboard connected through WebSocket");

    ws.send(JSON.stringify({
        type: "CONNECTED",
        message: "MineGuard AI WebSocket connected"
    }));

    ws.on("close", () => {
        console.log("Dashboard WebSocket disconnected");
    });
});
const PORT = 5000;

const sensorRoutes = require("./routes/sensors");
const hazardPredictionRoutes = require("./routes/hazardPredictions");
const { router: alertRoutes } = require("./alerts/alerts");
app.use(cors());
app.use(express.json());

// Home
app.get("/", (req, res) => {
    res.json({
        success: true,
        message: "Mine Rescue Backend is running"
    });
});

// Health check
app.get("/api/health", (req, res) => {
    res.json({
        success: true,
        status: "ONLINE",
        service: "Mine Rescue Backend",
        timestamp: new Date().toISOString()
    });
});

// Sensor API
app.use("/api/sensors", sensorRoutes);
app.use("/api/hazard-events", hazardPredictionRoutes);
app.use("/api/alerts", alertRoutes);
console.log("🚨 ALERT API REGISTERED");
// Start server
server.listen(PORT, () => {
    console.log(`🚨 Mine Rescue Backend running on http://localhost:${PORT}`);
    console.log("🚀 MineGuard AI WebSocket Server is ready");
});