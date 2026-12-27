-- ─────────────────────────────────────────────────────────────────────────────
-- InfraVault — Migration: Add GPU & Storage Inventory
-- Run: mysql -u root -p server_inventory < migrate_gpu_storage.sql
-- ─────────────────────────────────────────────────────────────────────────────

USE server_inventory;

-- GPU Inventory Table
CREATE TABLE IF NOT EXISTS gpu_inventory (
    id INT AUTO_INCREMENT PRIMARY KEY,
    gpu_name VARCHAR(150) NOT NULL,
    asset_tag VARCHAR(50),
    manufacturer VARCHAR(100),          -- NVIDIA, AMD, Intel
    model VARCHAR(150),                 -- A100, H100, RTX 4090, etc.
    serial_number VARCHAR(100),
    vram_gb INT,
    tdp_watts INT,
    slot_type VARCHAR(50),              -- PCIe 4.0 x16, PCIe 5.0 x16, SXM
    cuda_cores INT,
    tensor_cores INT,
    host_server VARCHAR(100),
    slot_position VARCHAR(50),          -- Slot 1, Slot 2, etc.
    ip_address VARCHAR(45),             -- if compute GPU with own mgmt IP
    purpose VARCHAR(100),               -- ML training, inference, rendering, compute
    driver_version VARCHAR(50),
    firmware_version VARCHAR(50),
    environment ENUM('production','staging','development','testing') DEFAULT 'production',
    status ENUM('active','inactive','faulty','maintenance','decommissioned') DEFAULT 'active',
    purchase_date DATE,
    assigned_to VARCHAR(150),
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

-- Storage Inventory Table
CREATE TABLE IF NOT EXISTS storage_inventory (
    id INT AUTO_INCREMENT PRIMARY KEY,
    device_name VARCHAR(150) NOT NULL,
    asset_tag VARCHAR(50),
    storage_type ENUM('SSD','HDD','NVMe','SAN','NAS','Tape','Object','Cloud') DEFAULT 'SSD',
    manufacturer VARCHAR(100),
    model VARCHAR(150),
    serial_number VARCHAR(100),
    capacity_tb DECIMAL(10,2),
    interface VARCHAR(50),              -- SATA, SAS, NVMe, FC, iSCSI, SMB, NFS
    form_factor VARCHAR(50),            -- 2.5", 3.5", M.2, U.2, Rack 2U, etc.
    rpm INT,                            -- for HDDs
    host_server VARCHAR(100),           -- physical host or storage array
    array_name VARCHAR(100),            -- storage array / NAS device name
    raid_group VARCHAR(50),             -- RAID-5, RAID-10, JBOD, etc.
    mount_point VARCHAR(150),           -- /data, \\nas\share, etc.
    ip_address VARCHAR(45),
    filesystem VARCHAR(50),             -- ext4, NTFS, XFS, ZFS, APFS, etc.
    used_tb DECIMAL(10,2),
    iops INT,
    throughput_gbps DECIMAL(5,2),
    environment ENUM('production','staging','development','testing') DEFAULT 'production',
    status ENUM('active','inactive','faulty','degraded','maintenance','decommissioned') DEFAULT 'active',
    purchase_date DATE,
    assigned_to VARCHAR(150),
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

-- ─── Sample GPU Data ──────────────────────────────────────────────────────────
INSERT INTO gpu_inventory (gpu_name, asset_tag, manufacturer, model, serial_number, vram_gb, tdp_watts, slot_type, cuda_cores, tensor_cores, host_server, slot_position, purpose, driver_version, environment, status, purchase_date, assigned_to) VALUES
('gpu-ml-001', 'GPU-001', 'NVIDIA', 'A100 80GB SXM4', 'SN-GPU-A100-001', 80, 400, 'SXM4', 6912, 432, 'srv-prod-001', 'SXM Slot 1', 'ML training', '535.104.12', 'production', 'active', '2023-01-15', 'ml-team'),
('gpu-ml-002', 'GPU-002', 'NVIDIA', 'A100 80GB SXM4', 'SN-GPU-A100-002', 80, 400, 'SXM4', 6912, 432, 'srv-prod-001', 'SXM Slot 2', 'ML training', '535.104.12', 'production', 'active', '2023-01-15', 'ml-team'),
('gpu-inf-001', 'GPU-003', 'NVIDIA', 'RTX 4090', 'SN-GPU-4090-001', 24, 450, 'PCIe 4.0 x16', 16384, 512, 'srv-prod-002', 'Slot 1', 'inference', '536.23', 'production', 'active', '2023-06-10', 'ai-team'),
('gpu-dev-001', 'GPU-004', 'AMD', 'Radeon RX 7900 XTX', 'SN-GPU-AMD-001', 24, 355, 'PCIe 4.0 x16', 12288, NULL, 'srv-dev-001', 'Slot 1', 'rendering', '23.9.1', 'development', 'active', '2023-03-20', 'dev-team');

-- ─── Sample Storage Data ──────────────────────────────────────────────────────
INSERT INTO storage_inventory (device_name, asset_tag, storage_type, manufacturer, model, serial_number, capacity_tb, interface, form_factor, host_server, array_name, raid_group, mount_point, ip_address, filesystem, used_tb, iops, throughput_gbps, environment, status, purchase_date, assigned_to) VALUES
('nas-prod-01', 'STG-001', 'NAS', 'NetApp', 'AFF A400', 'SN-NAS-001', 200.00, 'NFS/SMB', 'Rack 2U', NULL, 'nas-prod-01', 'RAID-DP', '/mnt/nas/prod', '10.10.5.10', 'WAFL', 120.50, 250000, 12.00, 'production', 'active', '2022-08-01', 'storage-team'),
('san-prod-01', 'STG-002', 'SAN', 'Pure Storage', 'FlashArray //X70', 'SN-SAN-001', 500.00, 'FC/iSCSI', 'Rack 3U', NULL, 'san-prod-01', 'RAID-3D', NULL, '10.10.5.20', NULL, 380.00, 1500000, 32.00, 'production', 'active', '2022-05-15', 'storage-team'),
('nvme-srv-001', 'STG-003', 'NVMe', 'Samsung', 'PM9A3 7.68TB', 'SN-NVM-001', 7.68, 'NVMe PCIe 4.0', 'U.2 2.5"', 'srv-prod-001', NULL, 'RAID-5', '/data', NULL, 'XFS', 4.20, 800000, 6.90, 'production', 'active', '2022-03-15', 'ops-team'),
('hdd-backup-01', 'STG-004', 'HDD', 'Seagate', 'Exos X20 20TB', 'SN-HDD-001', 20.00, 'SAS 12Gb', '3.5"', 'srv-dev-001', NULL, 'JBOD', '/backup', NULL, 'ext4', 14.00, 210, 0.25, 'production', 'active', '2021-11-20', 'backup-team');
