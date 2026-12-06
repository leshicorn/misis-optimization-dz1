CREATE SCHEMA IF NOT EXISTS aleksei_romanenkov;
SET search_path TO aleksei_romanenkov;

CREATE EXTENSION IF NOT EXISTS pg_stat_statements SCHEMA public;

CREATE TABLE IF NOT EXISTS users (
    id       serial PRIMARY KEY,
    login    text NOT NULL,
    password text NOT NULL,
    role     text NOT NULL
);

CREATE TABLE IF NOT EXISTS specialists (
    id             serial PRIMARY KEY,
    full_name      text NOT NULL,
    specialization text NOT NULL,
    room           text NOT NULL,
    active         boolean NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS services (
    id           serial PRIMARY KEY,
    name         text NOT NULL,
    specialization text NOT NULL,
    duration_min integer NOT NULL,
    price        numeric(10, 2) NOT NULL
);

CREATE TABLE IF NOT EXISTS specialist_services (
    specialist_id integer NOT NULL REFERENCES specialists(id),
    service_id    integer NOT NULL REFERENCES services(id),
    PRIMARY KEY (specialist_id, service_id)
);

CREATE TABLE IF NOT EXISTS slots (
    id            serial PRIMARY KEY,
    specialist_id integer NOT NULL REFERENCES specialists(id),
    starts_at     timestamptz NOT NULL,
    duration_min  integer NOT NULL
);

CREATE TABLE IF NOT EXISTS appointments (
    id           serial PRIMARY KEY,
    slot_id      integer NOT NULL REFERENCES slots(id),
    specialist_id integer NOT NULL REFERENCES specialists(id),
    service_id   integer NOT NULL REFERENCES services(id),
    patient_name text NOT NULL,
    status       text NOT NULL DEFAULT 'booked',
    created_at   timestamptz NOT NULL DEFAULT now(),
    cancelled_at timestamptz,
    CONSTRAINT appointments_status_check CHECK (status IN ('booked', 'cancelled'))
);
