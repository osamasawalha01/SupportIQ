-- Run once as cluster administrator using psql in a dedicated database.
-- Assign each role its password interactively using psql's \password command.
\set ON_ERROR_STOP on
BEGIN;
CREATE ROLE supportiq_migrate LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;
CREATE ROLE supportiq_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;
REVOKE ALL ON DATABASE :"DBNAME" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"DBNAME" TO supportiq_migrate, supportiq_app;
CREATE SCHEMA supportiq AUTHORIZATION supportiq_migrate;
COMMIT;
