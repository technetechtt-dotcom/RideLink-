CREATE TABLE IF NOT EXISTS saved_routes(uid INTEGER NOT NULL REFERENCES users(id), origin TEXT NOT NULL, destination TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(uid,origin,destination));
CREATE TABLE IF NOT EXISTS route_alerts(uid INTEGER NOT NULL REFERENCES users(id), trip INTEGER NOT NULL REFERENCES trips(id), PRIMARY KEY(uid,trip));
CREATE INDEX IF NOT EXISTS idx_saved_routes ON saved_routes(origin,destination);
