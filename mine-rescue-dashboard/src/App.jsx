import { useEffect, useState } from "react";
import "./App.css";

function App() {

  const exportSensorHistory = () => {
    if (sensorHistory.length === 0) {
      alert("No sensor history available!");
      return;
    }

    const headers = [
      "Timestamp",
      "Methane",
      "Carbon Monoxide",
      "Oxygen",
      "Temperature",
      "Humidity"
    ];

    const rows = sensorHistory.map((reading) => [
      reading.timestamp || "",
      reading.methane,
      reading.co,
      reading.oxygen,
      reading.temperature,
      reading.humidity
    ]);

    const csvContent = [
      headers.join(","),
      ...rows.map((row) => row.join(","))
    ].join("\n");

    const blob = new Blob([csvContent], {
      type: "text/csv;charset=utf-8;"
    });

    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = url;
    link.download = "MineGuard_Sensor_History.csv";
    link.click();

    URL.revokeObjectURL(url);
  };

  const [backendConnected, setBackendConnected] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);
  const [alerts, setAlerts] = useState([]);
  const [modelPrediction, setModelPrediction] = useState(null);
  const [time, setTime] = useState(new Date());
  const [backendRisk, setBackendRisk] = useState({
  riskScore: 0,
  riskLevel: "SAFE",
  riskColor: "green",
  recommendedAction: "CONTINUE MONITORING",
});
useEffect(() => {
  fetch("http://localhost:5000/api/health")
    .then((response) => {
      if (!response.ok) {
        throw new Error("Backend connection failed");
      }
      setBackendConnected(true);
    })
    .catch(() => {
      setBackendConnected(false);
    });
}, []);
  const [robot, setRobot] = useState({
    x: 45,
    y: 45,
    battery: 85,
    signal: 94,
    location: "TUNNEL B-03",
    distance: 1.42,
  });

  const [sensors, setSensors] = useState({
    methane: 2.3,
    co: 10,
    oxygen: 20.5,
    temperature: 32,
    humidity: 70,
  });
const [sensorHistory, setSensorHistory] = useState([]);

  const [workerDetected, setWorkerDetected] = useState(true);
  const [workerPosition] = useState({
  x: 89,
  y: 43
});







const obstacles = [
  { x: 62, y: 35, label: "ROCK 01" },
  { x: 72, y: 65, label: "ROCK 02" },
  { x: 35, y: 72, label: "DEBRIS 01" }
];

const nearestObstacle = obstacles.reduce((nearest, obstacle) => {
  const distance = Math.hypot(
    robot.x - obstacle.x,
    robot.y - obstacle.y
  );

  return distance < nearest.distance
    ? { ...obstacle, distance }
    : nearest;
}, { distance: Infinity });

const obstacleDistance = nearestObstacle.distance.toFixed(1);
const obstacleWarning = nearestObstacle.distance < 10;

const rescueRoute = obstacleWarning
  ? [
      { x: robot.x, y: robot.y },
      {
        x: Math.max(5, Math.min(95,
          nearestObstacle.x + (robot.x <= nearestObstacle.x ? 12 : -12)
        )),
        y: Math.max(5, Math.min(95,
          nearestObstacle.y + (robot.y <= nearestObstacle.y ? -12 : 12)
        ))
      },
      { x: workerPosition.x, y: workerPosition.y }
    ]
  : [
      { x: robot.x, y: robot.y },
      {
        x: robot.x + (workerPosition.x - robot.x) * 0.25,
        y: robot.y + 5
      },
      {
        x: robot.x + (workerPosition.x - robot.x) * 0.50,
        y: robot.y + (workerPosition.y - robot.y) * 0.35
      },
      {
        x: robot.x + (workerPosition.x - robot.x) * 0.75,
        y: workerPosition.y - 5
      },
      { x: workerPosition.x, y: workerPosition.y }
    ];

const rescueDistance = Math.sqrt(
  Math.pow(workerPosition.x - robot.x, 2) +
  Math.pow(workerPosition.y - robot.y, 2)
).toFixed(1);

const [cameraStatus, setCameraStatus] = useState("OFFLINE");
const [cameraFeed, setCameraFeed] = useState("");
const [thermalTemperature, setThermalTemperature] = useState(32);
  const [communication, setCommunication] = useState({
    status: "CONNECTED",
    signal: 94,
    latency: 42,
    packets: 1284,
  });


  // ---------------- WEBSOCKET CONNECTION ----------------
useEffect(() => {
  const ws = new WebSocket("ws://localhost:5000");

  ws.onopen = () => {
    console.log("MineGuard WebSocket Connected");
    setWsConnected(true);
  };

  ws.onmessage = (event) => {
    const data = JSON.parse(event.data);
    console.log("WebSocket Message:", data);

    if (data.type === "SENSOR_UPDATE") {
      setWorkerDetected(Boolean(data.data.workerDetected));
    console.log("LIVE SENSOR UPDATE RECEIVED:", data.data);

    setSensors((previousSensors) => ({
        ...previousSensors,
        ...data.data
    }));

    setBackendRisk({
        riskScore: data.data.riskScore,
        riskLevel: data.data.riskLevel,
        riskColor: data.data.riskColor,
        recommendedAction: data.data.recommendedAction
    });
    setSensorHistory((previous) => [
  ...previous,
  {
    timestamp: new Date().toISOString(),
    methane: data.data.methane,
    co: data.data.co,
    oxygen: data.data.oxygen,
    temperature: data.data.temperature,
    humidity: data.data.humidity,
  },
].slice(-20));
    } else if (data.type === "HAZARD_PREDICTION") {
      setModelPrediction(data.data);
}
};

  ws.onclose = () => {
    setWsConnected(false);
    console.log("WebSocket Disconnected");
  };

  ws.onerror = (error) => {
    console.error("WebSocket Error:", error);
  };

  return () => {
    ws.close();
  };
}, []);
  // ---------------- LIVE CLOCK ----------------
  // ---------------- THERMAL CAMERA SIMULATION ----------------
useEffect(() => {
  const thermalTimer = setInterval(() => {
    setThermalTemperature(
      Number((30 + Math.random() * 15).toFixed(1))
    );
  }, 3000);

  return () => clearInterval(thermalTimer);
}, []);
  useEffect(() => {
    const timer = setInterval(() => {
      setTime(new Date());
    }, 1000);

    return () => clearInterval(timer);
  }, []);

  // ---------------- ROBOT + COMMUNICATION SIMULATION ----------------
  useEffect(() => {
    const robotTimer = setInterval(() => {
      setRobot((previous) => {
        let newX = previous.x + 1.2;

        if (newX > 82) {
          newX = 20;
        }

        const robotSignal = 88 + Math.random() * 10;

        return {
          ...previous,
          x: newX,
          battery: Math.max(20, previous.battery - 0.03),
          signal: robotSignal,
          distance: previous.distance + 0.01,
        };
      });

      setCommunication((previous) => {
        const signal = Math.floor(82 + Math.random() * 18);
        const latency = Math.floor(35 + Math.random() * 35);

        return {
          status: signal < 86 ? "WEAK" : "CONNECTED",
          signal,
          latency,
          packets: previous.packets + Math.floor(3 + Math.random() * 8),
        };
      });
    }, 1500);

    return () => clearInterval(robotTimer);
  }, []);

  
// ---------------- BACKEND SENSOR + HISTORY CONNECTION ----------------
useEffect(() => {
  const fetchSensors = async () => {
    try {
      const response = await fetch("http://localhost:5000/api/sensors");

      if (!response.ok) {
        throw new Error("Sensor API failed");
      }

      const result = await response.json();
      const newSensors = result.data;

      setBackendRisk({
        riskScore: newSensors.riskScore,
        riskLevel: newSensors.riskLevel,
        riskColor: newSensors.riskColor,
        recommendedAction: newSensors.recommendedAction,
      });

      setSensors(newSensors);
setWorkerDetected(Boolean(newSensors.workerDetected));
      // Fetch actual stored sensor history
      const historyResponse = await fetch(
        "http://localhost:5000/api/sensors/history"
      );

      if (!historyResponse.ok) {
        throw new Error("Sensor history API failed");
      }

      const historyResult = await historyResponse.json();
      setSensorHistory(historyResult.data);

    } catch (error) {
      console.error("Sensor connection error:", error);
    }
  };

  fetchSensors();

  const sensorTimer = setInterval(fetchSensors, 5000);

  return () => clearInterval(sensorTimer);
}, []);

// ---------------- BACKEND ALERT CONNECTION ----------------
useEffect(() => {
  const fetchAlerts = async () => {
    try {
      const response = await fetch("http://localhost:5000/api/alerts");

      if (!response.ok) {
        throw new Error("Alert API failed");
      }

      const result = await response.json();
      setAlerts(result.alerts);
    } catch (error) {
      console.error("Alert connection error:", error);
    }
  };

  fetchAlerts();

  const alertTimer = setInterval(fetchAlerts, 3000);

  return () => clearInterval(alertTimer);
}, []);

// ---------------- MODEL HAZARD PREDICTION CONNECTION ----------------
useEffect(() => {
  const fetchLatestPrediction = async () => {
    try {
      const response = await fetch("http://localhost:5000/api/hazard-events?limit=1");
      if (!response.ok) {
        throw new Error("Hazard prediction API failed");
      }

      const result = await response.json();
      setModelPrediction(result.latest);
    } catch (error) {
      console.error("Hazard prediction connection error:", error);
    }
  };

  fetchLatestPrediction();
  const predictionTimer = setInterval(fetchLatestPrediction, 5000);
  return () => clearInterval(predictionTimer);
}, []);
// ---------------- BACKEND SENSOR CONNECTION ----------------
useEffect(() => {
  const fetchSensors = async () => {
    try {
      const response = await fetch("http://localhost:5000/api/sensors");

      if (!response.ok) {
        throw new Error("Sensor API failed");
      }

      const result = await response.json();
      const newSensors = result.data;

      setBackendRisk({
        riskScore: newSensors.riskScore,
        riskLevel: newSensors.riskLevel,
        riskColor: newSensors.riskColor,
        recommendedAction: newSensors.recommendedAction,
      });

      setSensors(newSensors);

      setSensorHistory((previous) => [
        ...previous.slice(-11),
        {
          methane: newSensors.methane,
          co: newSensors.co,
          oxygen: newSensors.oxygen,
          temperature: newSensors.temperature,
        },
      ]);
    } catch (error) {
      console.error("Sensor connection error:", error);
    }
  };

  fetchSensors();

  const sensorTimer = setInterval(fetchSensors, 3000);

  return () => clearInterval(sensorTimer);
}, []);
  // ---------------- AI RISK ENGINE ----------------
 
// ---------------- BACKEND AI RISK ENGINE ----------------
const riskScore = backendRisk.riskScore;
const riskLevel = backendRisk.riskLevel;
const riskColor = backendRisk.riskColor;
const recommendedAction = backendRisk.recommendedAction;
  const hazardLevel = riskLevel;
  const hazardColor = riskColor;

  return (
    <div className="app">
      {/* ================= SIDEBAR ================= */}
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">🚨</div>
          <div>
            <h2>M.R.C</h2>
            <span>CONTROL SYSTEM</span>
          </div>
        </div>

        <div className="nav-title">MAIN MENU</div>

        <nav>
          <div className="nav-item active"><span>⌂</span>Dashboard</div>
          <div className="nav-item"><span>🤖</span>Robot</div>
          <div className="nav-item"><span>◈</span>Mine Map</div>
          <div className="nav-item"><span>☣</span>Sensors</div>
          <div className="nav-item"><span>⚠</span>Alerts</div>
        </nav>

        <div className="sidebar-bottom">
          <div className="connection">
            <span className="pulse"></span>
            <div>
              <b>NETWORK</b>
              <small>Connected</small>
            </div>
          </div>
          <div className="version">MRC v1.0 • SOFTWARE PROTOTYPE</div>
        </div>
      </aside>

      {/* ================= MAIN ================= */}
      <main className="main">
        {/* TOP BAR */}
        <header className="topbar">
          <div>
            <div className="eyebrow">UNDERGROUND SAFETY COMMAND</div>
            <h1>MINE RESCUE CONTROL</h1>
          </div>

          <div className="top-right">
            <div className="clock">
              <span>LOCAL TIME</span>
              <strong>{time.toLocaleTimeString()}</strong>
            </div>
            <div className="online-badge">
  <span></span>
  {backendConnected ? "BACKEND CONNECTED" : "BACKEND OFFLINE"}
</div>
          </div>
        </header>

        {/* QUICK STATS */}
        <section className="quick-stats">
          <div className="stat-card">
            <div className="stat-icon cyan">🤖</div>
            <div>
              <span>ROBOT STATUS</span>
              <strong>AUTONOMOUS</strong>
            </div>
            <small className="green">● ACTIVE</small>
          </div>

          <div className="stat-card">
            <div className="stat-icon blue">📍</div>
            <div>
              <span>CURRENT LOCATION</span>
              <strong>{robot.location}</strong>
            </div>
            <small>DEPTH 142M</small>
          </div>

          <div className="stat-card">
            <div className="stat-icon yellow">🔋</div>
            <div>
              <span>BATTERY</span>
              <strong>{robot.battery.toFixed(0)}%</strong>
            </div>
            <small className="green">GOOD</small>
          </div>

          <div className="stat-card">
            <div className="stat-icon purple">📡</div>
            <div>
              <span>SIGNAL</span>
              <strong>{robot.signal.toFixed(0)}%</strong>
            </div>
            <small className="green">STABLE</small>
          </div>

          <div className="stat-card">
            <div className="stat-icon cyan">📡</div>
            <div>
              <span>COMMUNICATION</span>
              <strong>{communication.status}</strong>
            </div>
            <small className={communication.status === "CONNECTED" ? "green" : "orange"}>
              {communication.latency} ms
            </small>
          </div>
        </section>

        {/* MAP + CAMERA */}
        <section className="main-grid">
          <div className="panel map-panel">
            <div className="panel-header">
              <div>
                <span className="panel-label">LIVE NAVIGATION</span>
                <h2>Underground Mine Map</h2>
              </div>
<div style={{ display: "flex", gap: "10px", alignItems: "center" }}>
  <div className="live-tag"><span></span>LIVE</div>

  <div
    style={{
      padding: "7px 10px",
      borderRadius: "6px",
      fontSize: "10px",
      fontWeight: "bold",
      background: workerDetected ? "#063d2b" : "#30343b",
      color: workerDetected ? "#00ff99" : "#aaaaaa",
      border: `1px solid ${workerDetected ? "#00ff99" : "#555"}`
    }}
  >
{workerDetected
  ? `● RESCUE ACTIVE | DISTANCE: ${rescueDistance} UNITS`
  : "● STANDBY"}
  </div>
</div>            </div>

            <div className="map-area">
              <div className="grid-lines"></div>
{workerDetected && (
  <svg
    className="rescue-route"
    viewBox="0 0 100 100"
    preserveAspectRatio="none"
  >
    <polyline
      points={rescueRoute.map((point) => `${point.x},${point.y}`).join(" ")}
      fill="none"
      stroke="#00ff99"
      strokeWidth="0.8"
      strokeDasharray="2 1"
    />
  </svg>
)}
              <div className="map-tunnel main-tunnel"></div>
              <div className="map-tunnel tunnel-up"></div>
              <div className="map-tunnel tunnel-down"></div>
              <div className="map-tunnel tunnel-right"></div>

              <span className="map-label entrance">ENTRANCE</span>
              <span className="map-label zone-a">ZONE A</span>
              <span className="map-label zone-b">ZONE B</span>
              <span className="map-label zone-c">ZONE C</span>

              <div
                className="map-robot"
                style={{ left: `${robot.x}%`, top: `${robot.y}%` }}
              >
                <div className="robot-ring"></div>
                <div className="robot-dot">🤖</div>
                {sensors.roverId || "ROVER_01"}
              </div>

              {workerDetected && (
  <div
    className="map-worker"
    style={{
      left: `${workerPosition.x}%`,
      top: `${workerPosition.y}%`
    }}
  >
    👷
    <span>PERSON</span>
  </div>
)}

              <div
                className={`hazard-zone ${hazardColor}`}
                style={{
                  left: `${Math.min(robot.x + 8, 90)}%`,
                  top: `${Math.max(robot.y - 8, 15)}%`,
                }}
              >
                <div className="hazard-zone-ring"></div>
                <div className="hazard-zone-ring ring-2"></div>
                <div className="map-hazard">
                  <div className="hazard-pulse"></div>
                  <span className="hazard-icon">⚠</span>
                  <span>
                    {riskLevel === "CRITICAL"
                      ? "CRITICAL"
                      : riskLevel === "WARNING"
                      ? "WARNING"
                      : riskLevel === "CAUTION"
                      ? "CAUTION"
                      : "MONITOR"}
                  </span>
                </div>
              </div>

              <div className="coordinates">
                X: {robot.x.toFixed(2)} &nbsp; Y: {robot.y.toFixed(2)} &nbsp; Z: -142M
              </div>
            </div>
          </div>

          <div className="panel camera-panel">
            <div className="panel-header">
              <div>
                <span className="panel-label">ROBOT VISION</span>
                <h2>Camera Feed</h2>
              </div>
              <span className="camera-status">CAM-01</span>
            </div>

            <div className="camera-screen">
              <div className="thermal-info">
                <div className="thermal-screen">
  <div className="thermal-glow"></div>
  <div className="thermal-crosshair">+</div>
  <span className="thermal-label">THERMAL CAMERA — SIMULATION MODE</span>
  <span className="thermal-scale">45°C ━ HIGH</span>
</div>
  <div>
    <span>THERMAL TEMPERATURE</span>
    <strong>{thermalTemperature} °C</strong>
  </div>

  <div>
    <span>THERMAL STATUS</span>
    <strong style={{
      color: thermalTemperature > 40 ? "#ff4444" : "#00d68f"
    }}>
      {thermalTemperature > 40 ? "HIGH TEMPERATURE" : "NORMAL"}
    </strong>
  </div>
</div>
              <div className="scan-line"></div>
              <div className="camera-placeholder">
                <div className="camera-symbol">◉</div>
                <strong>NO LIVE FEED</strong>
                <span>Waiting for robot camera...</span>
              </div>
              <div className="camera-corner top-left"></div>
              <div className="camera-corner top-right"></div>
              <div className="camera-corner bottom-left"></div>
              <div className="camera-corner bottom-right"></div>
              <div className="camera-info">CAM-01 | 1080P | 30 FPS</div>
            </div>
          </div>
        </section>

        {/* LOWER GRID */}
        <section className="lower-grid">
          {/* ENVIRONMENT */}
          <div className="panel environment-panel">
            <div className="panel-header">
              <div>
                <span className="panel-label">ENVIRONMENT MONITORING</span>
                <h2>Mine Conditions</h2>
              </div>
              <span className={`safe-badge ${hazardColor}`}>● {hazardLevel}</span>
            </div>

            <div className="sensor-cards">
              <div className="sensor-card">
                <div className="sensor-top"><span>CH₄</span><span>GAS</span></div>
                <strong>{sensors.methane}<span>%</span></strong>
                <div className="meter"><i style={{ width: `${Math.min(sensors.methane * 20, 100)}%` }}></i></div>
                <small>LIVE READING</small>
              </div>

              <div className="sensor-card">
                <div className="sensor-top"><span>CO</span><span>GAS</span></div>
                <strong>{sensors.co}<span> ppm</span></strong>
                <div className="meter"><i style={{ width: `${Math.min(sensors.co * 4, 100)}%` }}></i></div>
                <small>LIVE READING</small>
              </div>

              <div className="sensor-card">
                <div className="sensor-top"><span>O₂</span><span>AIR</span></div>
                <strong>{sensors.oxygen}<span>%</span></strong>
                <div className="meter"><i style={{ width: `${Math.min(sensors.oxygen * 4, 100)}%` }}></i></div>
                <small>ATMOSPHERE</small>
              </div>

              <div className="sensor-card">
                <div className="sensor-top"><span>TEMP</span><span>THERMAL</span></div>
                <strong>{sensors.temperature}<span>°C</span></strong>
                <div className="meter"><i style={{ width: `${Math.min(sensors.temperature * 2, 100)}%` }}></i></div>
                <small>LIVE READING</small>
              </div>
            </div>

            {/* SENSOR TREND */}
            <div className="sensor-trend">
              <div className="trend-header">
                <div>
                  <div style={{ display: "flex", gap: "12px", alignItems: "center" }}>
  <span className="trend-live">● LIVE</span>

  <button
    onClick={exportSensorHistory}
    style={{
      background: "#087f8c",
      color: "white",
      border: "none",
      padding: "9px 14px",
      borderRadius: "7px",
      cursor: "pointer",
      fontWeight: "bold"
    }}
  >
    ↓ EXPORT CSV
  </button>
</div>
                  <h3>Environmental Trend</h3>
                </div>
                <span className="trend-live">● LIVE</span>
              </div>

             
<div className="trend-chart">
  {sensorHistory.map((reading, index) => (
    <div className="trend-column" key={index}>
      <div
        className="trend-bar methane-bar"
        title={`Methane: ${reading.methane}`}
        style={{ height: `${Math.min(reading.methane * 20, 100)}%` }}
      ></div>

      <div
        className="trend-bar co-bar"
        title={`CO: ${reading.co}`}
        style={{ height: `${Math.min(reading.co * 4, 100)}%` }}
      ></div>

      <div
        className="trend-bar temp-bar"
        title={`Temperature: ${reading.temperature}`}
        style={{ height: `${Math.min(reading.temperature * 2, 100)}%` }}
      ></div>

      <div
        className="trend-bar oxygen-bar"
        title={`Oxygen: ${reading.oxygen}`}
        style={{ height: `${Math.min(reading.oxygen * 4, 100)}%` }}
      ></div>
    </div>
  ))}
</div>


              <div className="trend-legend">
                <span><i className="legend-methane"></i>CH₄</span>
                <span><i className="legend-co"></i>CO</span>
                <span><i className="legend-temp"></i>TEMP</span>
                <span><i className="legend-oxygen"></i>O₂</span>
              </div>
            </div>
          </div>

          {/* AI RISK ENGINE */}
          <div className="panel ai-panel">
            <div className="panel-header">
              <div>
                <span className="panel-label">INTELLIGENCE MODULE</span>
                <h2>AI Risk Detection</h2>
              </div>
<div className="ai-status">SIMULATION MODE</div>
<div className="ai-row">
  <span>🧠 Sensor Hazard Model</span>
  <b className={modelPrediction ? "green" : "orange"}>
    {modelPrediction ? "OUTPUT RECEIVED" : "WAITING"}
  </b>
</div>

<div className="ai-row">
  <span>🤖 Rover Hardware</span>
  <b className="orange">PENDING</b>
</div>
            </div>

            <div className={`risk-display ${riskColor}`}>
              <div className="risk-circle">
                <strong>{riskScore}</strong>
                <span>/100</span>
              </div>
              <div className="risk-info">
                <span>CURRENT RISK LEVEL</span>
                <strong>{riskLevel}</strong>
                <small>{recommendedAction}</small>
              </div>
            </div>

            <div className="ai-row">
              <span>👷 Worker Detection</span>
              <b className={workerDetected ? "green" : ""}>{workerDetected ? "DETECTED" : "NOT DETECTED"}</b>
            </div>

            <div className="ai-row">
              <span>☣ Gas Risk</span>
              <b className={sensors.methane > 2.8 || sensors.co > 13 ? "orange" : "green"}>
                {sensors.methane > 2.8 || sensors.co > 13 ? "HIGH" : "NORMAL"}
              </b>
            </div>

            <div className="ai-row">
              <span>🌡 Thermal Risk</span>
              <b className={sensors.temperature > 35 ? "orange" : "green"}>
                {sensors.temperature > 35 ? "HIGH" : "NORMAL"}
              </b>
            </div>

            <div className="ai-row">
              <span>🧠 AI Confidence</span>
              <b>{workerDetected ? "96.4%" : "—"}</b>
            </div>
          </div>
        </section>

        {/* BOTTOM */}
        <section className="bottom-grid">
          {/* RESCUE ALERT */}
          <div className="panel alert-panel">
            <div className="panel-header">
              <div>
                <span className="panel-label">RESCUE ALERT SYSTEM</span>
                <h2>RECENT ALERT HISTORY</h2>
              </div>
              <span className={`alert-count ${riskColor}`}>
                {riskLevel === "CRITICAL" ? "CRITICAL" : riskLevel === "WARNING" ? "WARNING" : "MONITORING"}
              </span>
            </div>
<div className="backend-alert-list">
  {alerts.length > 0 ? (
    alerts.slice(0, 5).map((alert) => (
      <div
        className={`rescue-alert ${alert.riskColor || riskColor}`}
        key={alert.id}
      >
        <div className="rescue-alert-icon">
          {alert.riskLevel === "CRITICAL" ? "🚨" : "⚠️"}
        </div>

        <div className="rescue-alert-content">
          <strong>{alert.riskLevel} HAZARD DETECTED</strong>
          <span>{alert.message}</span>
          {alert.riskScore != null && (
            <small>RISK SCORE: {alert.riskScore}/100</small>
          )}
          {alert.predictionConfidence != null && (
            <small>
              MODEL PROBABILITY: {(alert.predictionConfidence * 100).toFixed(1)}%
            </small>
          )}
          {alert.positionNed && (
            <small>
              POSITION N/E/D: {alert.positionNed.north_m.toFixed(1)} / {alert.positionNed.east_m.toFixed(1)} / {alert.positionNed.down_m.toFixed(1)} m
            </small>
          )}
          <small>{alert.recommendedAction}</small>
        </div>
      </div>
    ))
  ) : (
    <div className="rescue-alert">
      <div className="rescue-alert-content">
        <strong>NO ACTIVE ALERTS</strong>
        <span>Waiting for backend alerts...</span>
      </div>
    </div>
  )}
</div>

            <div className="rescue-info-grid">
              <div><span>ROBOT</span><strong>ROVER-01</strong></div>
              <div><span>LOCATION</span><strong>{robot.location}</strong></div>
              <div><span>WORKER</span><strong className={workerDetected ? "alert-green" : ""}>{workerDetected ? "DETECTED" : "NONE"}</strong></div>
              <div><span>ACTION</span><strong>{recommendedAction}</strong></div>
            </div>
          </div>

          {/* SENSOR MODEL OUTPUT */}
          <div className="panel model-prediction-panel">
            <div className="panel-header">
              <div>
                <span className="panel-label">PERSON 2 SENSOR MODEL</span>
                <h2>Hazard Prediction</h2>
              </div>
              <span className={`safe-badge ${modelPrediction?.predicted_hazard_zone ? "orange" : "green"}`}>
                {modelPrediction ? "MODEL OUTPUT" : "WAITING"}
              </span>
            </div>
            {modelPrediction ? (
              <div className="model-prediction-body">
                <strong className={modelPrediction.predicted_hazard_zone ? "orange" : "green"}>
                  {modelPrediction.predicted_hazard_zone ? "HAZARD PREDICTED" : "NO HAZARD PREDICTED"}
                </strong>
                <div className="model-prediction-details">
                  <div>
                    <span>HAZARD PROBABILITY</span>
                    <b>{(modelPrediction.hazard_probability * 100).toFixed(1)}%</b>
                  </div>
                  <div>
                    <span>MODEL</span>
                    <b>{modelPrediction.model}</b>
                  </div>
                  <div>
                    <span>POSITION N/E/D (M)</span>
                    <b>
                      {modelPrediction.position_ned.north_m.toFixed(1)} / {modelPrediction.position_ned.east_m.toFixed(1)} / {modelPrediction.position_ned.down_m.toFixed(1)}
                    </b>
                  </div>
                  <div>
                    <span>LAST SENSOR SAMPLE</span>
                    <b>{new Date(modelPrediction.timestamp).toLocaleString()}</b>
                  </div>
                </div>
                <small className="model-disclaimer">
                  Model prediction is separate from the dashboard's rule-based risk score. Prototype data is not safety-certified.
                </small>
              </div>
            ) : (
              <div className="model-prediction-body model-empty-state">
                No model output received. Start the backend, then run the Person 2 prediction bridge.
              </div>
            )}
          </div>

          {/* COMMUNICATION */}
          <div className="panel mission-panel">
            <div className="panel-header">
              <div>
                <span className="panel-label">COMMUNICATION LINK</span>
                <h2>Rover → Surface</h2>
              </div>
              <span className={`safe-badge ${communication.status === "CONNECTED" ? "green" : "orange"}`}>
                ● {communication.status}
              </span>
            </div>

            <div className="mission-details">
              <div>
                <span>SIGNAL</span>
                <strong>{communication.signal}%</strong>
              </div>
              <div>
                <span>LATENCY</span>
                <strong>{communication.latency} ms</strong>
              </div>
              <div>
                <span>PACKETS</span>
                <strong>{communication.packets.toLocaleString()}</strong>
              </div>
              <div>
                <span>ROVER</span>
                <strong>ROVER-01</strong>
              </div>
            </div>

            <div className="mission-progress">
              <div className="progress-head">
                <span>AREA SCAN</span>
                <b>68%</b>
              </div>
              <div className="progress-bar"><i></i></div>
            </div>

            <div className="mission-details">
              <div>
                <span>Distance</span>
                <strong>{robot.distance.toFixed(2)} KM</strong>
              </div>
              <div>
                <span>Runtime</span>
                <strong>LIVE</strong>
              </div>
            </div>
          </div>
        </section>

        <footer>
          MINE RESCUE CONTROL SYSTEM &nbsp; • &nbsp; SOFTWARE PROTOTYPE &nbsp; • &nbsp; LIVE SIMULATION
        </footer>
      </main>
    </div>
  );
}


export default App;
