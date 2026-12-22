-- Migration 001: application database access restrictions.

REVOKE ALL ON DATABASE :"db_name" FROM PUBLIC;
REVOKE CREATE, TEMPORARY ON DATABASE :"db_name" FROM :"app_user";
GRANT CONNECT ON DATABASE :"db_name" TO :"app_user";

REVOKE ALL ON SCHEMA public FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM :"app_user";
GRANT USAGE ON SCHEMA public TO :"app_user";

REVOKE CONNECT, TEMPORARY ON DATABASE postgres, template1 FROM PUBLIC;
REVOKE CONNECT, TEMPORARY ON DATABASE postgres, template1 FROM :"app_user";

ALTER ROLE :"app_user" IN DATABASE :"db_name"
    SET statement_timeout = '10s';

ALTER ROLE :"app_user" IN DATABASE :"db_name"
    SET lock_timeout = '3s';

ALTER ROLE :"app_user" IN DATABASE :"db_name"
    SET idle_in_transaction_session_timeout = '30s';
