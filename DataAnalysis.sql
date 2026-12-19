/*
    Cycling analysis for dbo.rideData (SQL Server)

    Set FTP and maximum heart rate below to enable individualized zones.
    Rolling power bests assume approximately one sample per second. Metrics
    based on interval deltas use the current sample's sensor values for the
    time since the previous sample.
*/

DECLARE @FTP_W decimal(8, 2) = NULL;       -- e.g. 250.00
DECLARE @MaxHR_BPM int = NULL;              -- e.g. 190
DECLARE @MovingSpeedThreshold_ms decimal(6, 2) = 1.00;

IF NOT EXISTS (SELECT 1 FROM dbo.rideData)
    THROW 50000, 'dbo.rideData is empty; load ride samples before running the analysis.', 1;

DROP TABLE IF EXISTS #RideMetrics;

WITH Lagged AS (
    SELECT
        sampleID,
        [timestamp],
        lat,
        lon,
        altitude_m,
        distance_m,
        speed_ms,
        heart_rate_bpm,
        cadence_rpm,
        power_w,
        LAG([timestamp]) OVER (ORDER BY [timestamp], sampleID) AS previous_timestamp,
        LAG(distance_m) OVER (ORDER BY [timestamp], sampleID) AS previous_distance_m,
        LAG(altitude_m) OVER (ORDER BY [timestamp], sampleID) AS previous_altitude_m
    FROM dbo.rideData
)
SELECT
    *,
    CASE
        WHEN previous_timestamp IS NOT NULL
        THEN DATEDIFF(SECOND, previous_timestamp, [timestamp])
    END AS interval_seconds,
    CASE
        WHEN previous_distance_m IS NOT NULL
        THEN distance_m - previous_distance_m
    END AS interval_distance_m,
    CASE
        WHEN previous_altitude_m IS NOT NULL
        THEN altitude_m - previous_altitude_m
    END AS interval_elevation_change_m
INTO #RideMetrics
FROM Lagged;

/* 1. Overall ride summary */
SELECT
    MIN([timestamp]) AS ride_start,
    MAX([timestamp]) AS ride_end,
    DATEDIFF(SECOND, MIN([timestamp]), MAX([timestamp])) AS elapsed_seconds,
    DATEDIFF(SECOND, MIN([timestamp]), MAX([timestamp])) / 60.0 AS elapsed_minutes,
    (MAX(distance_m) - MIN(distance_m)) / 1000.0 AS distance_km,
    SUM(CASE WHEN interval_seconds > 0
                  AND speed_ms >= @MovingSpeedThreshold_ms
             THEN interval_seconds ELSE 0 END) AS moving_seconds,
    SUM(CASE WHEN interval_seconds > 0
                  AND speed_ms < @MovingSpeedThreshold_ms
             THEN interval_seconds ELSE 0 END) AS stopped_seconds,
    SUM(CASE WHEN interval_seconds > 0
             THEN interval_distance_m ELSE 0 END) / 1000.0 AS distance_from_samples_km,
    SUM(CASE WHEN interval_seconds > 0
                  AND interval_elevation_change_m > 0
             THEN interval_elevation_change_m ELSE 0 END) AS elevation_gain_m,
    SUM(CASE WHEN interval_seconds > 0
                  AND interval_elevation_change_m < 0
             THEN -interval_elevation_change_m ELSE 0 END) AS elevation_loss_m,
    MIN(altitude_m) AS minimum_altitude_m,
    MAX(altitude_m) AS maximum_altitude_m,
    MAX(speed_ms) * 3.6 AS maximum_recorded_speed_kmh,
    SUM(CASE WHEN interval_seconds > 0
             THEN speed_ms * interval_seconds ELSE 0 END)
        / NULLIF(SUM(CASE WHEN interval_seconds > 0 THEN interval_seconds ELSE 0 END), 0)
        * 3.6 AS time_weighted_speed_kmh,
    SUM(CASE WHEN interval_seconds > 0 AND speed_ms >= @MovingSpeedThreshold_ms
             THEN speed_ms * interval_seconds ELSE 0 END)
        / NULLIF(SUM(CASE WHEN interval_seconds > 0
                               AND speed_ms >= @MovingSpeedThreshold_ms
                          THEN interval_seconds ELSE 0 END), 0)
        * 3.6 AS moving_average_speed_kmh,
    SUM(CASE WHEN interval_seconds > 0
             THEN CONVERT(float, power_w) * interval_seconds ELSE 0 END)
        / 1000.0 AS estimated_work_kj,
    SUM(CASE WHEN interval_seconds > 0
             THEN CONVERT(float, power_w) * interval_seconds ELSE 0 END)
        / NULLIF(SUM(CASE WHEN interval_seconds > 0 THEN interval_seconds ELSE 0 END), 0)
        AS time_weighted_average_power_w,
    AVG(CASE WHEN heart_rate_bpm > 0 THEN CONVERT(float, heart_rate_bpm) END)
        AS average_recorded_heart_rate_bpm,
    MAX(NULLIF(heart_rate_bpm, 0)) AS maximum_recorded_heart_rate_bpm,
    AVG(CASE WHEN cadence_rpm > 0 THEN CONVERT(float, cadence_rpm) END)
        AS average_nonzero_cadence_rpm,
    MAX(NULLIF(cadence_rpm, 0)) AS maximum_recorded_cadence_rpm,
    AVG(CONVERT(float, power_w)) AS average_sample_power_w,
    MAX(power_w) AS maximum_recorded_power_w
FROM #RideMetrics;

/* 2. Per-kilometre splits (sample-boundary approximation) */
WITH RideStart AS (
    SELECT MIN(distance_m) AS starting_distance_m
    FROM #RideMetrics
),
SplitSamples AS (
    SELECT
        rm.*,
        FLOOR((rm.distance_m - rs.starting_distance_m) / 1000.0) + 1 AS kilometre_split
    FROM #RideMetrics AS rm
    CROSS JOIN RideStart AS rs
)
SELECT
    kilometre_split,
    MIN([timestamp]) AS split_start,
    MAX([timestamp]) AS split_end,
    SUM(CASE WHEN interval_seconds > 0 THEN interval_seconds ELSE 0 END) AS sample_time_seconds,
    SUM(CASE WHEN interval_seconds > 0 THEN interval_distance_m ELSE 0 END) AS distance_m,
    SUM(CASE WHEN interval_seconds > 0 THEN interval_distance_m ELSE 0 END)
        / NULLIF(SUM(CASE WHEN interval_seconds > 0 THEN interval_seconds ELSE 0 END), 0)
        * 3.6 AS average_speed_kmh,
    AVG(NULLIF(heart_rate_bpm, 0)) AS average_heart_rate_bpm,
    AVG(NULLIF(cadence_rpm, 0)) AS average_cadence_rpm,
    AVG(CONVERT(float, power_w)) AS average_power_w
FROM SplitSamples
GROUP BY kilometre_split
ORDER BY kilometre_split;

/* 3. Power distribution and time in absolute power bands */
SELECT
    CASE
        WHEN power_w = 0 THEN '0 W'
        WHEN power_w < 100 THEN '1-99 W'
        WHEN power_w < 150 THEN '100-149 W'
        WHEN power_w < 200 THEN '150-199 W'
        WHEN power_w < 250 THEN '200-249 W'
        WHEN power_w < 300 THEN '250-299 W'
        ELSE '300+ W'
    END AS power_band,
    COUNT(*) AS sample_count,
    SUM(CASE WHEN interval_seconds > 0 THEN interval_seconds ELSE 0 END) AS time_seconds,
    AVG(CONVERT(float, power_w)) AS average_sample_power_w,
    MAX(power_w) AS maximum_power_w
FROM #RideMetrics
GROUP BY
    CASE
        WHEN power_w = 0 THEN '0 W'
        WHEN power_w < 100 THEN '1-99 W'
        WHEN power_w < 150 THEN '100-149 W'
        WHEN power_w < 200 THEN '150-199 W'
        WHEN power_w < 250 THEN '200-249 W'
        WHEN power_w < 300 THEN '250-299 W'
        ELSE '300+ W'
    END
ORDER BY MIN(power_w);

/* 4. FTP power zones (Coggan-style boundaries; requires FTP_W above) */
SELECT
    CASE
        WHEN @FTP_W IS NULL THEN 'Set @FTP_W to calculate FTP zones'
        WHEN power_w < @FTP_W * 0.55 THEN 'Z1 Recovery'
        WHEN power_w < @FTP_W * 0.75 THEN 'Z2 Endurance'
        WHEN power_w < @FTP_W * 0.90 THEN 'Z3 Tempo'
        WHEN power_w < @FTP_W * 1.05 THEN 'Z4 Threshold'
        WHEN power_w < @FTP_W * 1.20 THEN 'Z5 VO2max'
        WHEN power_w < @FTP_W * 1.50 THEN 'Z6 Anaerobic'
        ELSE 'Z7 Neuromuscular'
    END AS ftp_power_zone,
    SUM(CASE WHEN interval_seconds > 0 THEN interval_seconds ELSE 0 END) AS time_seconds,
    COUNT(*) AS sample_count,
    AVG(CONVERT(float, power_w)) AS average_power_w
FROM #RideMetrics
WHERE power_w > 0
GROUP BY
    CASE
        WHEN @FTP_W IS NULL THEN 'Set @FTP_W to calculate FTP zones'
        WHEN power_w < @FTP_W * 0.55 THEN 'Z1 Recovery'
        WHEN power_w < @FTP_W * 0.75 THEN 'Z2 Endurance'
        WHEN power_w < @FTP_W * 0.90 THEN 'Z3 Tempo'
        WHEN power_w < @FTP_W * 1.05 THEN 'Z4 Threshold'
        WHEN power_w < @FTP_W * 1.20 THEN 'Z5 VO2max'
        WHEN power_w < @FTP_W * 1.50 THEN 'Z6 Anaerobic'
        ELSE 'Z7 Neuromuscular'
    END
ORDER BY MIN(power_w);

/* 5. Heart-rate distribution by percentage of maximum heart rate */
SELECT
    CASE
        WHEN @MaxHR_BPM IS NULL THEN 'Set @MaxHR_BPM to calculate HR zones'
        WHEN heart_rate_bpm < @MaxHR_BPM * 0.60 THEN 'Z1 <60%'
        WHEN heart_rate_bpm < @MaxHR_BPM * 0.70 THEN 'Z2 60-69%'
        WHEN heart_rate_bpm < @MaxHR_BPM * 0.80 THEN 'Z3 70-79%'
        WHEN heart_rate_bpm < @MaxHR_BPM * 0.90 THEN 'Z4 80-89%'
        ELSE 'Z5 >=90%'
    END AS heart_rate_zone,
    SUM(CASE WHEN interval_seconds > 0 THEN interval_seconds ELSE 0 END) AS time_seconds,
    COUNT(*) AS sample_count,
    AVG(CONVERT(float, heart_rate_bpm)) AS average_heart_rate_bpm,
    MAX(heart_rate_bpm) AS maximum_heart_rate_bpm
FROM #RideMetrics
WHERE heart_rate_bpm > 0
GROUP BY
    CASE
        WHEN @MaxHR_BPM IS NULL THEN 'Set @MaxHR_BPM to calculate HR zones'
        WHEN heart_rate_bpm < @MaxHR_BPM * 0.60 THEN 'Z1 <60%'
        WHEN heart_rate_bpm < @MaxHR_BPM * 0.70 THEN 'Z2 60-69%'
        WHEN heart_rate_bpm < @MaxHR_BPM * 0.80 THEN 'Z3 70-79%'
        WHEN heart_rate_bpm < @MaxHR_BPM * 0.90 THEN 'Z4 80-89%'
        ELSE 'Z5 >=90%'
    END
ORDER BY MIN(heart_rate_bpm);

/* 6. Speed, cadence, and 15-minute time distributions */
SELECT
    CASE
        WHEN speed_ms < 2.78 THEN '0-10 km/h'
        WHEN speed_ms < 5.56 THEN '10-20 km/h'
        WHEN speed_ms < 8.33 THEN '20-30 km/h'
        WHEN speed_ms < 11.11 THEN '30-40 km/h'
        ELSE '40+ km/h'
    END AS speed_band,
    SUM(CASE WHEN interval_seconds > 0 THEN interval_seconds ELSE 0 END) AS time_seconds,
    COUNT(*) AS sample_count
FROM #RideMetrics
GROUP BY
    CASE
        WHEN speed_ms < 2.78 THEN '0-10 km/h'
        WHEN speed_ms < 5.56 THEN '10-20 km/h'
        WHEN speed_ms < 8.33 THEN '20-30 km/h'
        WHEN speed_ms < 11.11 THEN '30-40 km/h'
        ELSE '40+ km/h'
    END
ORDER BY MIN(speed_ms);

SELECT
    CASE
        WHEN cadence_rpm = 0 THEN '0 rpm'
        WHEN cadence_rpm < 60 THEN '1-59 rpm'
        WHEN cadence_rpm < 80 THEN '60-79 rpm'
        WHEN cadence_rpm < 100 THEN '80-99 rpm'
        ELSE '100+ rpm'
    END AS cadence_band,
    SUM(CASE WHEN interval_seconds > 0 THEN interval_seconds ELSE 0 END) AS time_seconds,
    COUNT(*) AS sample_count
FROM #RideMetrics
GROUP BY
    CASE
        WHEN cadence_rpm = 0 THEN '0 rpm'
        WHEN cadence_rpm < 60 THEN '1-59 rpm'
        WHEN cadence_rpm < 80 THEN '60-79 rpm'
        WHEN cadence_rpm < 100 THEN '80-99 rpm'
        ELSE '100+ rpm'
    END
ORDER BY MIN(cadence_rpm);

WITH RideStart AS (
    SELECT MIN([timestamp]) AS start_timestamp
    FROM #RideMetrics
),
TimedSamples AS (
    SELECT
        rm.*,
        DATEDIFF(SECOND, rs.start_timestamp, rm.[timestamp]) / 900 AS elapsed_15_minute_bin
    FROM #RideMetrics AS rm
    CROSS JOIN RideStart AS rs
)
SELECT
    elapsed_15_minute_bin,
    MIN([timestamp]) AS bin_start,
    MAX([timestamp]) AS bin_end,
    AVG(CONVERT(float, speed_ms)) * 3.6 AS average_speed_kmh,
    AVG(CONVERT(float, power_w)) AS average_power_w,
    AVG(NULLIF(heart_rate_bpm, 0)) AS average_heart_rate_bpm,
    AVG(NULLIF(cadence_rpm, 0)) AS average_cadence_rpm,
    SUM(CASE WHEN interval_seconds > 0 THEN interval_elevation_change_m ELSE 0 END)
        AS net_elevation_change_m
FROM TimedSamples
GROUP BY elapsed_15_minute_bin
ORDER BY elapsed_15_minute_bin;

/* 7. Elevation gain and loss by kilometre */
WITH RideStart AS (
    SELECT MIN(distance_m) AS starting_distance_m
    FROM #RideMetrics
)
SELECT
    FLOOR((rm.distance_m - rs.starting_distance_m) / 1000.0) + 1 AS kilometre_bin,
    MIN(rm.altitude_m) AS minimum_altitude_m,
    MAX(rm.altitude_m) AS maximum_altitude_m,
    SUM(CASE WHEN rm.interval_seconds > 0
                  AND rm.interval_elevation_change_m > 0
             THEN rm.interval_elevation_change_m ELSE 0 END) AS elevation_gain_m,
    SUM(CASE WHEN rm.interval_seconds > 0
                  AND rm.interval_elevation_change_m < 0
             THEN -rm.interval_elevation_change_m ELSE 0 END) AS elevation_loss_m
FROM #RideMetrics AS rm
CROSS JOIN RideStart AS rs
GROUP BY FLOOR((rm.distance_m - rs.starting_distance_m) / 1000.0) + 1
ORDER BY kilometre_bin;

/* 8. Best rolling average power efforts (approximately 1 Hz samples) */
WITH RollingPower AS (
    SELECT
        [timestamp],
        power_w,
        AVG(CONVERT(float, power_w)) OVER (
            ORDER BY [timestamp], sampleID ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
        ) AS avg_5_sample_power_w,
        COUNT(*) OVER (
            ORDER BY [timestamp], sampleID ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
        ) AS samples_5,
        AVG(CONVERT(float, power_w)) OVER (
            ORDER BY [timestamp], sampleID ROWS BETWEEN 59 PRECEDING AND CURRENT ROW
        ) AS avg_60_sample_power_w,
        COUNT(*) OVER (
            ORDER BY [timestamp], sampleID ROWS BETWEEN 59 PRECEDING AND CURRENT ROW
        ) AS samples_60,
        AVG(CONVERT(float, power_w)) OVER (
            ORDER BY [timestamp], sampleID ROWS BETWEEN 299 PRECEDING AND CURRENT ROW
        ) AS avg_300_sample_power_w,
        COUNT(*) OVER (
            ORDER BY [timestamp], sampleID ROWS BETWEEN 299 PRECEDING AND CURRENT ROW
        ) AS samples_300,
        AVG(CONVERT(float, power_w)) OVER (
            ORDER BY [timestamp], sampleID ROWS BETWEEN 1199 PRECEDING AND CURRENT ROW
        ) AS avg_1200_sample_power_w,
        COUNT(*) OVER (
            ORDER BY [timestamp], sampleID ROWS BETWEEN 1199 PRECEDING AND CURRENT ROW
        ) AS samples_1200
    FROM #RideMetrics
)
SELECT '5 seconds' AS effort, MAX(avg_5_sample_power_w) AS best_average_power_w
FROM RollingPower WHERE samples_5 = 5
UNION ALL
SELECT '1 minute', MAX(avg_60_sample_power_w)
FROM RollingPower WHERE samples_60 = 60
UNION ALL
SELECT '5 minutes', MAX(avg_300_sample_power_w)
FROM RollingPower WHERE samples_300 = 300
UNION ALL
SELECT '20 minutes', MAX(avg_1200_sample_power_w)
FROM RollingPower WHERE samples_1200 = 1200;

/* 9. Approximate normalized power, intensity factor, and TSS (requires FTP_W) */
WITH RollingPower30 AS (
    SELECT
        AVG(CONVERT(float, power_w)) OVER (
            ORDER BY [timestamp], sampleID ROWS BETWEEN 29 PRECEDING AND CURRENT ROW
        ) AS rolling_30_sample_average_power_w,
        COUNT(*) OVER (
            ORDER BY [timestamp], sampleID ROWS BETWEEN 29 PRECEDING AND CURRENT ROW
        ) AS sample_count
    FROM #RideMetrics
),
NormalizedPower AS (
    SELECT POWER(AVG(POWER(rolling_30_sample_average_power_w, 4.0)), 0.25)
        AS normalized_power_w
    FROM RollingPower30
    WHERE sample_count = 30
),
RideDuration AS (
    SELECT SUM(CASE WHEN interval_seconds > 0 THEN interval_seconds ELSE 0 END)
        AS duration_seconds
    FROM #RideMetrics
)
SELECT
    np.normalized_power_w,
    @FTP_W AS ftp_w,
    np.normalized_power_w / NULLIF(@FTP_W, 0) AS intensity_factor,
    CASE
        WHEN @FTP_W > 0
        THEN duration.duration_seconds / 3600.0
             * POWER(np.normalized_power_w / @FTP_W, 2) * 100.0
    END AS estimated_training_stress_score
FROM NormalizedPower AS np
CROSS JOIN RideDuration AS duration;

/* 10. Power-to-heart-rate relationship by power band */
SELECT
    CASE
        WHEN power_w < 100 THEN '0-99 W'
        WHEN power_w < 150 THEN '100-149 W'
        WHEN power_w < 200 THEN '150-199 W'
        WHEN power_w < 250 THEN '200-249 W'
        ELSE '250+ W'
    END AS power_band,
    COUNT(*) AS sample_count,
    AVG(CONVERT(float, power_w)) AS average_power_w,
    AVG(NULLIF(heart_rate_bpm, 0)) AS average_heart_rate_bpm,
    AVG(CONVERT(float, power_w)) / NULLIF(AVG(NULLIF(heart_rate_bpm, 0)), 0)
        AS power_to_heart_rate_ratio
FROM #RideMetrics
WHERE heart_rate_bpm > 0
GROUP BY
    CASE
        WHEN power_w < 100 THEN '0-99 W'
        WHEN power_w < 150 THEN '100-149 W'
        WHEN power_w < 200 THEN '150-199 W'
        WHEN power_w < 250 THEN '200-249 W'
        ELSE '250+ W'
    END
ORDER BY MIN(power_w);

/* 11. Recording quality, gaps, sensor zeros, and distance consistency */
SELECT
    COUNT(*) AS sample_count,
    COUNT(DISTINCT [timestamp]) AS distinct_timestamp_count,
    SUM(CASE WHEN interval_seconds IS NOT NULL AND interval_seconds <= 0 THEN 1 ELSE 0 END)
        AS non_increasing_timestamp_intervals,
    SUM(CASE WHEN interval_seconds > 1 THEN 1 ELSE 0 END) AS gaps_over_one_second,
    MAX(CASE WHEN interval_seconds > 0 THEN interval_seconds END) AS largest_sample_gap_seconds,
    SUM(CASE WHEN interval_distance_m < 0 THEN 1 ELSE 0 END) AS negative_distance_steps,
    SUM(CASE WHEN speed_ms = 0 THEN 1 ELSE 0 END) AS zero_speed_samples,
    SUM(CASE WHEN heart_rate_bpm = 0 THEN 1 ELSE 0 END) AS zero_heart_rate_samples,
    SUM(CASE WHEN cadence_rpm = 0 THEN 1 ELSE 0 END) AS zero_cadence_samples,
    SUM(CASE WHEN power_w = 0 THEN 1 ELSE 0 END) AS zero_power_samples,
    (MAX(distance_m) - MIN(distance_m))
        - SUM(CASE WHEN interval_seconds > 0 THEN interval_distance_m ELSE 0 END)
        AS distance_delta_discrepancy_m
FROM #RideMetrics;

/* 12. GPS start/end points and route bounds */
WITH OrderedPoints AS (
    SELECT
        lat,
        lon,
        [timestamp],
        ROW_NUMBER() OVER (ORDER BY [timestamp], sampleID) AS first_point,
        ROW_NUMBER() OVER (ORDER BY [timestamp] DESC, sampleID DESC) AS last_point
    FROM #RideMetrics
)
SELECT
    MAX(CASE WHEN first_point = 1 THEN lat END) AS start_latitude,
    MAX(CASE WHEN first_point = 1 THEN lon END) AS start_longitude,
    MAX(CASE WHEN last_point = 1 THEN lat END) AS end_latitude,
    MAX(CASE WHEN last_point = 1 THEN lon END) AS end_longitude,
    MIN(lat) AS minimum_latitude,
    MAX(lat) AS maximum_latitude,
    MIN(lon) AS minimum_longitude,
    MAX(lon) AS maximum_longitude
FROM OrderedPoints;

DROP TABLE IF EXISTS #RideMetrics;
