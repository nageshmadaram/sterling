-- Apply once to the candle database with the writer stopped. DDL, initial
-- population and trigger installation commit together. SQLite materializes
-- these per-series bounds in a table because it has no CREATE MATERIALIZED VIEW.
BEGIN IMMEDIATE;
CREATE TABLE replay_bounds_v1 (
    symbol TEXT NOT NULL, resolution TEXT NOT NULL,
    earliest INTEGER NOT NULL, latest INTEGER NOT NULL,
    PRIMARY KEY(symbol, resolution)
) WITHOUT ROWID;
INSERT INTO replay_bounds_v1
SELECT symbol, resolution, MIN(time), MAX(time) FROM ohlcv GROUP BY symbol, resolution;

CREATE TRIGGER replay_bounds_v1_insert AFTER INSERT ON ohlcv BEGIN
    INSERT INTO replay_bounds_v1 VALUES (NEW.symbol, NEW.resolution, NEW.time, NEW.time)
    ON CONFLICT(symbol,resolution) DO UPDATE SET
        earliest=min(earliest, excluded.earliest), latest=max(latest, excluded.latest);
END;
CREATE TRIGGER replay_bounds_v1_delete AFTER DELETE ON ohlcv
WHEN EXISTS (SELECT 1 FROM replay_bounds_v1 WHERE symbol=OLD.symbol
             AND resolution=OLD.resolution AND OLD.time IN (earliest, latest))
BEGIN
    DELETE FROM replay_bounds_v1 WHERE symbol=OLD.symbol AND resolution=OLD.resolution;
    INSERT INTO replay_bounds_v1
    SELECT OLD.symbol, OLD.resolution, min(time), max(time) FROM ohlcv
    WHERE symbol=OLD.symbol AND resolution=OLD.resolution HAVING count(*)>0;
END;
CREATE TRIGGER replay_bounds_v1_update AFTER UPDATE OF symbol,resolution,time ON ohlcv
WHEN (OLD.symbol,OLD.resolution,OLD.time) <> (NEW.symbol,NEW.resolution,NEW.time)
BEGIN
    DELETE FROM replay_bounds_v1 WHERE symbol=OLD.symbol AND resolution=OLD.resolution;
    INSERT INTO replay_bounds_v1
    SELECT OLD.symbol, OLD.resolution, min(time), max(time) FROM ohlcv
    WHERE symbol=OLD.symbol AND resolution=OLD.resolution HAVING count(*)>0;
    INSERT INTO replay_bounds_v1 VALUES (NEW.symbol, NEW.resolution, NEW.time, NEW.time)
    ON CONFLICT(symbol,resolution) DO UPDATE SET
        earliest=min(earliest, excluded.earliest), latest=max(latest, excluded.latest);
END;
COMMIT;
