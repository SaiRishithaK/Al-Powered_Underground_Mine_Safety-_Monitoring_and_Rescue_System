
function calculateRisk(sensors) {
    let riskScore = 0;

    // Methane gas risk
    if (sensors.methane > 2.8) {
        riskScore += 30;
    }

    // Carbon monoxide risk
    if (sensors.co > 13) {
        riskScore += 25;
    }

    // Low oxygen risk
    if (sensors.oxygen < 20) {
        riskScore += 30;
    }

    // High temperature risk
    if (sensors.temperature > 35) {
        riskScore += 15;
    }

    // Worker detection
    if (sensors.workerDetected && riskScore > 20) {
        riskScore += 20;
    }

    // Maximum score is 100
    riskScore = Math.min(riskScore, 100);

    let riskLevel = "SAFE";
    let riskColor = "green";
    let recommendedAction = "CONTINUE MONITORING";

    if (riskScore >= 70) {
        riskLevel = "CRITICAL";
        riskColor = "red";
        recommendedAction = "EVACUATE / RESCUE TEAM ALERT";
    } else if (riskScore >= 40) {
        riskLevel = "WARNING";
        riskColor = "orange";
        recommendedAction = "INVESTIGATE HAZARD";
    } else if (riskScore >= 20) {
        riskLevel = "CAUTION";
        riskColor = "yellow";
        recommendedAction = "INCREASE MONITORING";
    }

    return {
        riskScore,
        riskLevel,
        riskColor,
        recommendedAction
    };
}

module.exports = calculateRisk;
