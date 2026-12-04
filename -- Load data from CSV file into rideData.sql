-- Load data from CSV file into rideData table

BULK INSERT dbo.rideData
FROM '/var/opt/mssql/data/data_with_id.csv'
WITH (
    FORMAT = 'CSV',
    FIRSTROW = 2,
    FIELDTERMINATOR = ',',
    ROWTERMINATOR = '0x0a',
    TABLOCK
);