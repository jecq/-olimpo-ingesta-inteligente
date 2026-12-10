-- Ejecutar una sola vez en Supabase SQL Editor antes de correr `alembic upgrade head`.
CREATE EXTENSION IF NOT EXISTS postgis;

SELECT PostGIS_Full_Version() AS postgis_version;
