CREATE TABLE rideData (
    sampleID INT NOT NULL,
    timestamp DATETIME NOT NULL,
    lat DECIMAL NOT NULL,
    lon DECIMAL NOT NULL,
    altitude_m DECIMAL NOT NULL,
    distance_m DECIMAL NOT NULL,
    speed_ms DECIMAL NOT NULL,
    heart_rate_bpm INTEGER NOT NULL,
    cadence_rpm INTEGER NOT NULL,
    power_w INTEGER NOT NULL,
    CONSTRAINT pk_RideData PRIMARY KEY (sampleID)
);