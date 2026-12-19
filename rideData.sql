CREATE TABLE rideData (
    sampleID INT NOT NULL,
    timestamp DATETIME NOT NULL,
    lat DECIMAL(10, 7) NOT NULL,
    lon DECIMAL(10, 7) NOT NULL,
    altitude_m DECIMAL(8, 2) NOT NULL,
    distance_m DECIMAL(12, 3) NOT NULL,
    speed_ms DECIMAL(8, 3) NOT NULL,
    heart_rate_bpm INTEGER NOT NULL,
    cadence_rpm INTEGER NOT NULL,
    power_w INTEGER NOT NULL,
    CONSTRAINT pk_RideData PRIMARY KEY (sampleID)
);