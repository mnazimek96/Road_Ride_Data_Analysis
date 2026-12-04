-- Analysis

SELECT
    MAX(distance_m)/1000 AS total_distance_km,
    AVG(speed_ms) * 3.6 AS average_speed_km_h,
    MAX(speed_ms) * 3.6 AS max_speed_km_h,
    AVG(heart_rate_bpm) AS average_heart_rate_bpm,
    MAX(heart_rate_bpm) AS max_heart_rate_bpm,
    AVG(cadence_rpm) AS average_cadence_rpm,
    MAX(cadence_rpm) AS max_cadence_rpm,
    AVG(power_w) AS average_power_watts,
    MAX(altitude_m) AS total_elevation_gain_m,
    DATEDIFF(SECOND, MIN(timestamp), MAX(timestamp)) AS total_duration_seconds
FROM dbo.rideData;

SELECT
    CASE
        WHEN power_w < 100 THEN '0-99 W'
        WHEN power_w < 150 THEN '100-149 W'
        WHEN power_w < 200 THEN '150-199 W'
        WHEN power_w < 250 THEN '200-249 W'
        ELSE '250+ W'
    END AS power_zones,
    COUNT(*) AS records_count
FROM dbo.rideData
GROUP BY
    CASE
        WHEN power_w < 100 THEN '0-99 W'
        WHEN power_w < 150 THEN '100-149 W'
        WHEN power_w < 200 THEN '150-199 W'
        WHEN power_w < 250 THEN '200-249 W'
        ELSE '250+ W'
    END;