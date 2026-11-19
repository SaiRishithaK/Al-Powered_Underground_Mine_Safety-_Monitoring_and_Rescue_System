# Mine Rescue Dashboard

## Run the dashboard

Install and start the Express/WebSocket backend in one PowerShell window:

```powershell
cd backend
npm install
npm start
```

From the dashboard folder, install and start the React app in a second window:

```powershell
npm install
npm run dev
```

The backend listens on `http://localhost:5000` and the dashboard connects to
its WebSocket at `ws://localhost:5000`.

## Hazard model integration

Person 2's sensor model publishes predictions to `POST /api/hazard-events`.
The backend persists the latest 5,000 events in
`backend/data/hazardPredictions.json`, exposes history at
`GET /api/hazard-events`, and broadcasts `HAZARD_PREDICTION` messages to
connected dashboards. An alert is created when predictions transition from
normal to hazard; repeated hazard samples do not create repeated alerts.

The dashboard displays model probability and the source sample's NED position.
NED coordinates remain in meters and are not plotted on the schematic map
because a map-coordinate calibration is not available. The model output is
separate from the backend's existing rule-based risk score.

See `..\person2\README.md` for the Python bridge command. The model and sample
data are a prototype and must not be used for operational mine-safety decisions.
