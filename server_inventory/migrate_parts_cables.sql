-- =============================================================================
-- InfraVault — Migration: Add Parts & Cable Inventory
-- Run: mysql -u root -p server_inventory < migrate_parts_cables.sql
-- =============================================================================
USE server_inventory;

-- ─── Parts Inventory ──────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS parts_inventory (
    id               INT AUTO_INCREMENT PRIMARY KEY,
    part_name        VARCHAR(150) NOT NULL,
    part_number      VARCHAR(100),
    asset_tag        VARCHAR(50),
    category         ENUM('CPU','RAM','PSU','NIC','HBA','RAID Controller',
                          'Cooling','Riser Card','Drive Backplane',
                          'Motherboard','Battery','Transceivers','Other') DEFAULT 'Other',
    manufacturer     VARCHAR(100),
    model            VARCHAR(150),
    serial_number    VARCHAR(100),
    description      TEXT,
    quantity         INT DEFAULT 1,
    quantity_min     INT DEFAULT 1,          -- low-stock alert threshold
    unit_cost        DECIMAL(10,2),
    total_cost       DECIMAL(10,2),
    location         VARCHAR(150),           -- shelf / bin / rack / datacenter
    bin_number       VARCHAR(50),
    compatible_with  TEXT,                   -- server models this part fits
    assigned_server  VARCHAR(100),
    vendor           VARCHAR(100),
    purchase_date    DATE,
    warranty_expiry  DATE,
    condition_state  ENUM('new','used','refurbished','faulty','scrap') DEFAULT 'new',
    status           ENUM('in_stock','in_use','reserved','ordered',
                          'returned','disposed') DEFAULT 'in_stock',
    notes            TEXT,
    created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

-- ─── Cable Inventory ──────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS cable_inventory (
    id               INT AUTO_INCREMENT PRIMARY KEY,
    cable_name       VARCHAR(150) NOT NULL,
    cable_type       ENUM('Cat5e','Cat6','Cat6A','Cat7','Cat8',
                          'Fiber LC-LC','Fiber SC-SC','Fiber LC-SC',
                          'DAC','AOC',
                          'SFP+','QSFP+','QSFP28',
                          'SAS','SATA','PCIe',
                          'USB','HDMI','DisplayPort','VGA',
                          'Console/RJ45','KVM','IEC C13','IEC C19',
                          'Power Extension','PDU Cord','Other') DEFAULT 'Other',
    asset_tag        VARCHAR(50),
    color            VARCHAR(50),
    length_m         DECIMAL(6,2),           -- length in metres
    speed_gbps       DECIMAL(8,2),           -- rated speed (Gbps)
    connector_a      VARCHAR(80),            -- e.g. SFP+, RJ45, LC
    connector_b      VARCHAR(80),
    manufacturer     VARCHAR(100),
    part_number      VARCHAR(100),
    serial_number    VARCHAR(100),
    quantity         INT DEFAULT 1,
    quantity_min     INT DEFAULT 1,
    unit_cost        DECIMAL(10,2),
    location         VARCHAR(150),
    bin_number       VARCHAR(50),
    from_device      VARCHAR(150),           -- source device / port
    to_device        VARCHAR(150),           -- destination device / port
    from_port        VARCHAR(80),
    to_port          VARCHAR(80),
    datacenter       VARCHAR(100),
    rack_location    VARCHAR(50),
    vendor           VARCHAR(100),
    purchase_date    DATE,
    condition_state  ENUM('new','used','damaged','disposed') DEFAULT 'new',
    status           ENUM('in_stock','in_use','reserved','disposed') DEFAULT 'in_stock',
    notes            TEXT,
    created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

-- ─── Sample Parts Data ────────────────────────────────────────────────────────
INSERT INTO parts_inventory
    (part_name, part_number, asset_tag, category, manufacturer, model,
     serial_number, description, quantity, quantity_min, unit_cost, total_cost,
     location, bin_number, compatible_with, vendor, purchase_date, warranty_expiry,
     condition_state, status)
VALUES
('Intel Xeon Gold 6248R CPU',      'CD8069504449401', 'PRT-001', 'CPU',
 'Intel', 'Xeon Gold 6248R', 'SN-CPU-001',
 '3.0GHz 24-Core Cascade Lake processor', 4, 1, 1200.00, 4800.00,
 'DC-East Spares Shelf', 'A-01', 'Dell PowerEdge R740, HPE DL380 Gen10',
 'Dell Technologies', '2023-01-10', '2026-01-09', 'new', 'in_stock'),

('Samsung 64GB DDR4 RDIMM',        'M393A8G40AB2-CWE', 'PRT-002', 'RAM',
 'Samsung', 'DDR4-3200 RDIMM 64GB', 'SN-RAM-001',
 '64GB DDR4-3200 ECC Registered DIMM', 16, 4, 280.00, 4480.00,
 'DC-East Spares Shelf', 'A-02', 'Dell PowerEdge R740, HPE DL380 Gen10',
 'Samsung', '2023-02-15', '2026-02-14', 'new', 'in_stock'),

('Dell 750W Platinum PSU',         '0WFRT', 'PRT-003', 'PSU',
 'Dell', '750W Hot-Plug Platinum PSU', 'SN-PSU-001',
 '750W Hot-Plug redundant power supply for Dell PowerEdge', 6, 2, 320.00, 1920.00,
 'DC-East Spares Shelf', 'B-01', 'Dell PowerEdge R740, R640, R540',
 'Dell Technologies', '2022-11-20', '2025-11-19', 'new', 'in_stock'),

('Mellanox ConnectX-4 25GbE NIC',  'MCX4121A-ACAT', 'PRT-004', 'NIC',
 'Mellanox', 'ConnectX-4 Lx 25GbE', 'SN-NIC-001',
 'Dual-port 25GbE SFP28 PCIe 3.0 x8 NIC', 8, 2, 450.00, 3600.00,
 'DC-West Spares Cabinet', 'C-01', 'Universal PCIe 3.0',
 'Mellanox/NVIDIA', '2022-09-05', '2025-09-04', 'new', 'in_stock'),

('HPE Smart Array P408i RAID Ctrl', '804331-B21', 'PRT-005', 'RAID Controller',
 'HPE', 'Smart Array P408i-a', 'SN-RAID-001',
 '12Gb SAS RAID controller with 2GB FBWC', 3, 1, 890.00, 2670.00,
 'DC-East Spares Shelf', 'B-02', 'HPE ProLiant DL380 Gen10, DL360 Gen10',
 'HPE', '2023-03-01', '2026-02-28', 'new', 'in_stock'),

('Noctua NF-F12 Cooling Fan',      'NF-F12-PWM', 'PRT-006', 'Cooling',
 'Noctua', 'NF-F12 PWM', 'SN-FAN-001',
 '120mm PWM high-performance cooling fan', 20, 5, 28.00, 560.00,
 'DC-West Spares Cabinet', 'D-01', 'Generic 120mm fan mount',
 'Noctua', '2023-04-10', NULL, 'new', 'in_stock'),

('Broadcom HBA 9400-16i',          '05-50031-02', 'PRT-007', 'HBA',
 'Broadcom', 'HBA 9400-16i', 'SN-HBA-001',
 '12Gb/s SAS/SATA Host Bus Adapter, 16 internal ports', 4, 1, 650.00, 2600.00,
 'DC-East Spares Shelf', 'C-02', 'Universal PCIe 3.0 x8',
 'Broadcom', '2022-08-22', '2025-08-21', 'new', 'in_stock'),

('Dell BOSS-S2 Boot Optimized SSD','400-BJYD', 'PRT-008', 'Drive Backplane',
 'Dell', 'BOSS-S2 M.2 480GB x2', 'SN-BOSS-001',
 'Boot Optimized Server Storage with 2x 480GB M.2 SSDs', 5, 1, 210.00, 1050.00,
 'DC-East Spares Shelf', 'A-03', 'Dell PowerEdge 14G/15G servers',
 'Dell Technologies', '2023-05-15', '2026-05-14', 'new', 'in_stock');

-- ─── Sample Cable Data ────────────────────────────────────────────────────────
INSERT INTO cable_inventory
    (cable_name, cable_type, asset_tag, color, length_m, speed_gbps,
     connector_a, connector_b, manufacturer, part_number, quantity, quantity_min,
     unit_cost, location, bin_number, from_device, to_device,
     datacenter, rack_location, vendor, purchase_date, condition_state, status)
VALUES
('Cat6A Patch Cable 1m Blue',  'Cat6A', 'CBL-001', 'Blue',  1.0,  10.0,
 'RJ45', 'RJ45', 'Panduit', 'UTPSP1BUY', 50, 10, 4.50,
 'DC-East Cable Tray', 'E-01', 'ToR Switch', 'Patch Panel',
 'DC-East', 'R12', 'Panduit', '2023-01-15', 'new', 'in_stock'),

('Cat6A Patch Cable 2m Yellow','Cat6A', 'CBL-002', 'Yellow',2.0,  10.0,
 'RJ45', 'RJ45', 'Panduit', 'UTPSP2YLY', 30, 5, 5.20,
 'DC-East Cable Tray', 'E-01', 'Server NIC', 'ToR Switch',
 'DC-East', 'R12', 'Panduit', '2023-01-15', 'new', 'in_stock'),

('10G SFP+ DAC 1m',            'DAC', 'CBL-003', 'Black', 1.0,  10.0,
 'SFP+', 'SFP+', 'Cisco', 'SFP-H10GB-CU1M', 20, 4, 18.00,
 'DC-East Cable Tray', 'E-02', 'Spine Switch', 'Leaf Switch',
 'DC-East', 'R10', 'Cisco', '2022-11-10', 'new', 'in_stock'),

('25G SFP28 DAC 3m',           'DAC', 'CBL-004', 'Black', 3.0,  25.0,
 'SFP28', 'SFP28', 'Mellanox', 'MCP2M00-A003', 16, 4, 35.00,
 'DC-East Cable Tray', 'E-02', 'ToR Switch', 'Server NIC',
 'DC-East', 'R12', 'Mellanox/NVIDIA', '2023-02-20', 'new', 'in_stock'),

('100G QSFP28 DAC 1m',         'QSFP28', 'CBL-005', 'Black', 1.0, 100.0,
 'QSFP28', 'QSFP28', 'Mellanox', 'MCP1600-C001', 8, 2, 65.00,
 'DC-East Cable Tray', 'E-03', 'Core Switch', 'Spine Switch',
 'DC-East', 'R01', 'Mellanox/NVIDIA', '2023-02-20', 'new', 'in_stock'),

('LC-LC Fiber OM4 10m',        'Fiber LC-LC', 'CBL-006', 'Aqua', 10.0, 40.0,
 'LC Duplex', 'LC Duplex', 'Leviton', 'OLCC2-T10', 12, 2, 22.00,
 'DC-West Fiber Tray', 'F-01', 'SAN Switch', 'Storage Array',
 'DC-West', 'R05', 'Leviton', '2022-10-05', 'new', 'in_stock'),

('SAS 12G Cable 0.5m',         'SAS', 'CBL-007', 'Red',   0.5,  12.0,
 'SFF-8643', 'SFF-8087', 'HPE', '716189-B21', 10, 2, 45.00,
 'DC-East Spares Shelf', 'F-02', 'RAID Controller', 'Drive Backplane',
 'DC-East', 'R12', 'HPE', '2022-09-15', 'new', 'in_stock'),

('IEC C13 Power Cable 2m',     'IEC C13', 'CBL-008', 'Black', 2.0, NULL,
 'IEC C13', 'IEC C14', 'APC', 'AP9870', 40, 10, 6.00,
 'DC-East Cable Tray', 'G-01', 'Server PSU', 'PDU',
 'DC-East', 'R12', 'APC', '2022-06-01', 'new', 'in_stock'),

('Console RJ45 Cable 1.8m',    'Console/RJ45', 'CBL-009', 'Light Blue', 1.8, NULL,
 'RJ45', 'DB9', 'Cisco', 'CAB-CONSOLE-RJ45', 10, 2, 12.00,
 'NOC Drawer', 'G-02', NULL, NULL,
 NULL, NULL, 'Cisco', '2022-05-10', 'new', 'in_stock'),

('Cat5e Patch Cable 0.5m Red', 'Cat5e', 'CBL-010', 'Red',   0.5,  1.0,
 'RJ45', 'RJ45', 'Belkin', 'A3L791-0.5M-RED-S', 25, 5, 2.80,
 'DC-West Cable Tray', 'E-04', 'Management Switch', 'IPMI/iDRAC Port',
 'DC-West', 'R01', 'Belkin', '2023-03-01', 'new', 'in_stock');
