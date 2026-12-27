-- =============================================================================
-- virtual_inventory CSV Import — MySQL LOAD DATA INFILE
-- =============================================================================
-- Sample file : virtual_inventory_sample.csv
-- Target table: server_inventory.virtual_inventory
--
-- BEFORE YOU RUN
-- ──────────────
-- 1. Check your MySQL secure_file_priv path:
--      SHOW VARIABLES LIKE 'secure_file_priv';
--    Copy the CSV into that folder, e.g.:
--      sudo cp virtual_inventory_sample.csv /var/lib/mysql-files/
--
-- 2. Or disable local-infile restriction and use LOCAL keyword (Method B).
--
-- Run this file:
--   mysql -u root -p server_inventory < import_virtual_inventory.sql
-- =============================================================================

USE server_inventory;

-- ─────────────────────────────────────────────────────────────────────────────
-- STEP 1 — Optional: inspect what is already in the table
-- ─────────────────────────────────────────────────────────────────────────────
SELECT COUNT(*) AS rows_before_import FROM virtual_inventory;


-- =============================================================================
-- METHOD A — LOAD DATA INFILE  (server-side file, fastest)
-- File must be on the MySQL SERVER at the secure_file_priv path.
-- =============================================================================

LOAD DATA INFILE '/var/lib/mysql-files/virtual_inventory_sample.csv'
    INTO TABLE virtual_inventory
    FIELDS TERMINATED BY ','
    OPTIONALLY ENCLOSED BY '"'
    LINES TERMINATED BY '\n'
    IGNORE 1 LINES                          -- skip the CSV header row
    (
        vm_name,
        host_server,
        hypervisor,
        vcpu,
        ram_gb,
        storage_gb,
        ip_address,
        os,
        environment,
        status,
        owner,
        project,
        notes
    );
-- id, created_at, updated_at are auto-filled by MySQL — do NOT include them.


-- =============================================================================
-- METHOD B — LOAD DATA LOCAL INFILE  (client-side file, use from your laptop)
-- Requires: --local-infile=1 flag when connecting:
--   mysql --local-infile=1 -u root -p server_inventory < import_virtual_inventory.sql
-- =============================================================================

/*
LOAD DATA LOCAL INFILE '/path/to/virtual_inventory_sample.csv'
    INTO TABLE virtual_inventory
    FIELDS TERMINATED BY ','
    OPTIONALLY ENCLOSED BY '"'
    LINES TERMINATED BY '\n'
    IGNORE 1 LINES
    (
        vm_name,
        host_server,
        hypervisor,
        vcpu,
        ram_gb,
        storage_gb,
        ip_address,
        os,
        environment,
        status,
        owner,
        project,
        notes
    );
*/


-- =============================================================================
-- METHOD C — INSERT + SELECT from a staging / temp table
-- Use this when LOAD DATA is blocked by permissions.
-- =============================================================================

/*
-- 1. Create a staging table that accepts any string (no ENUM restrictions)
CREATE TEMPORARY TABLE virt_staging (
    vm_name       VARCHAR(100),
    host_server   VARCHAR(100),
    hypervisor    VARCHAR(50),
    vcpu          VARCHAR(10),
    ram_gb        VARCHAR(10),
    storage_gb    VARCHAR(10),
    ip_address    VARCHAR(45),
    os            VARCHAR(100),
    environment   VARCHAR(20),
    status        VARCHAR(20),
    owner         VARCHAR(100),
    project       VARCHAR(100),
    notes         TEXT
);

-- 2. Load CSV into staging
LOAD DATA LOCAL INFILE '/path/to/virtual_inventory_sample.csv'
    INTO TABLE virt_staging
    FIELDS TERMINATED BY ','
    OPTIONALLY ENCLOSED BY '"'
    LINES TERMINATED BY '\n'
    IGNORE 1 LINES;

-- 3. Validate before inserting (check ENUM values)
SELECT DISTINCT environment FROM virt_staging;
SELECT DISTINCT status       FROM virt_staging;

-- 4. Insert validated rows into the real table
INSERT INTO virtual_inventory
    (vm_name, host_server, hypervisor, vcpu, ram_gb, storage_gb,
     ip_address, os, environment, status, owner, project, notes)
SELECT
    vm_name,
    NULLIF(TRIM(host_server), ''),
    NULLIF(TRIM(hypervisor), ''),
    NULLIF(TRIM(vcpu), ''),
    NULLIF(TRIM(ram_gb), ''),
    NULLIF(TRIM(storage_gb), ''),
    NULLIF(TRIM(ip_address), ''),
    NULLIF(TRIM(os), ''),
    -- only allow valid ENUM values; default to 'production' otherwise
    CASE WHEN TRIM(environment) IN ('production','staging','development','testing')
         THEN TRIM(environment) ELSE 'production' END,
    CASE WHEN TRIM(status) IN ('running','stopped','suspended','deleted')
         THEN TRIM(status) ELSE 'running' END,
    NULLIF(TRIM(owner), ''),
    NULLIF(TRIM(project), ''),
    NULLIF(TRIM(notes), '')
FROM virt_staging;

DROP TEMPORARY TABLE virt_staging;
*/


-- =============================================================================
-- METHOD D — Python Flask route (import via web UI)
-- Add this route to app.py so users can upload CSV from the browser.
-- =============================================================================

/*
Python / Flask snippet — paste into app.py:

import csv, io
from flask import request, flash, redirect, url_for

ALLOWED_ENVS    = {'production','staging','development','testing'}
ALLOWED_STATUS  = {'running','stopped','suspended','deleted'}

@app.route('/virtual/import', methods=['GET','POST'])
def virtual_import():
    if request.method == 'POST':
        f = request.files.get('csv_file')
        if not f or not f.filename.endswith('.csv'):
            flash('Please upload a valid .csv file.', 'danger')
            return redirect(url_for('virtual_import'))

        stream   = io.StringIO(f.stream.read().decode('utf-8-sig'))
        reader   = csv.DictReader(stream)
        inserted = 0
        skipped  = 0

        for row in reader:
            env    = row.get('environment','production').strip()
            status = row.get('status','running').strip()
            if env    not in ALLOWED_ENVS:   env    = 'production'
            if status not in ALLOWED_STATUS: status = 'running'

            vm_name = row.get('vm_name','').strip()
            if not vm_name:
                skipped += 1
                continue

            query("""
                INSERT INTO virtual_inventory
                    (vm_name, host_server, hypervisor, vcpu, ram_gb, storage_gb,
                     ip_address, os, environment, status, owner, project, notes)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON DUPLICATE KEY UPDATE
                    host_server=VALUES(host_server),
                    status=VALUES(status),
                    owner=VALUES(owner)
            """, (
                vm_name,
                row.get('host_server','').strip() or None,
                row.get('hypervisor','').strip()  or None,
                row.get('vcpu','').strip()         or None,
                row.get('ram_gb','').strip()       or None,
                row.get('storage_gb','').strip()   or None,
                row.get('ip_address','').strip()   or None,
                row.get('os','').strip()           or None,
                env, status,
                row.get('owner','').strip()   or None,
                row.get('project','').strip() or None,
                row.get('notes','').strip()   or None,
            ))
            inserted += 1

        flash(f'Import complete: {inserted} inserted, {skipped} skipped.', 'success')
        return redirect(url_for('virtual_list'))

    return render_template('virtual/import.html')
*/


-- ─────────────────────────────────────────────────────────────────────────────
-- STEP 2 — Verify import results
-- ─────────────────────────────────────────────────────────────────────────────
SELECT COUNT(*) AS rows_after_import FROM virtual_inventory;

-- Preview imported rows
SELECT
    id,
    vm_name,
    host_server,
    hypervisor,
    vcpu,
    ram_gb,
    storage_gb,
    ip_address,
    os,
    environment,
    status,
    owner,
    project,
    created_at
FROM virtual_inventory
ORDER BY id DESC
LIMIT 25;

-- Check for any ENUM mismatches (should return 0 rows if CSV values are correct)
SELECT vm_name, environment, status
FROM virtual_inventory
WHERE environment NOT IN ('production','staging','development','testing')
   OR status      NOT IN ('running','stopped','suspended','deleted');

-- Summary by environment
SELECT environment, status, COUNT(*) AS count
FROM virtual_inventory
GROUP BY environment, status
ORDER BY environment, status;


-- ─────────────────────────────────────────────────────────────────────────────
-- ROLLBACK — undo the import if something went wrong
-- ─────────────────────────────────────────────────────────────────────────────
-- Delete only the rows imported in this session (adjust the timestamp):
/*
DELETE FROM virtual_inventory
WHERE created_at >= '2024-01-01 00:00:00';    -- replace with actual import time
*/

-- Or truncate everything and start fresh (CAUTION — deletes ALL rows):
/*
TRUNCATE TABLE virtual_inventory;
*/
