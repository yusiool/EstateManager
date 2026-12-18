-- 维修材料明细表
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'repair_material')
CREATE TABLE repair_material (
    id INT IDENTITY(1,1) PRIMARY KEY,
    repair_id NVARCHAR(50) NOT NULL,
    material_name NVARCHAR(100) NOT NULL,
    quantity INT DEFAULT 0,
    unit_price DECIMAL(10,2) DEFAULT 0,
    subtotal DECIMAL(10,2) DEFAULT 0
);

-- 给 repair 表添加新字段（如不存在）
IF NOT EXISTS (SELECT * FROM sys.columns WHERE name = 'repair_type' AND object_id = OBJECT_ID('repair'))
    ALTER TABLE repair ADD repair_type NVARCHAR(50) DEFAULT '';

IF NOT EXISTS (SELECT * FROM sys.columns WHERE name = 'work_hours' AND object_id = OBJECT_ID('repair'))
    ALTER TABLE repair ADD work_hours DECIMAL(5,2) DEFAULT 0;

IF NOT EXISTS (SELECT * FROM sys.columns WHERE name = 'difficulty' AND object_id = OBJECT_ID('repair'))
    ALTER TABLE repair ADD difficulty NVARCHAR(20) DEFAULT 'normal';

IF NOT EXISTS (SELECT * FROM sys.columns WHERE name = 'scheduled_date' AND object_id = OBJECT_ID('repair'))
    ALTER TABLE repair ADD scheduled_date NVARCHAR(50) DEFAULT '';

-- 给 bill 表添加物业费和维修费字段（如不存在）
IF NOT EXISTS (SELECT * FROM sys.columns WHERE name = 'property_fee' AND object_id = OBJECT_ID('bill'))
    ALTER TABLE bill ADD property_fee DECIMAL(10,2) DEFAULT 0;

IF NOT EXISTS (SELECT * FROM sys.columns WHERE name = 'repair_fee' AND object_id = OBJECT_ID('bill'))
    ALTER TABLE bill ADD repair_fee DECIMAL(10,2) DEFAULT 0;

IF NOT EXISTS (SELECT * FROM sys.columns WHERE name = 'pay_method' AND object_id = OBJECT_ID('bill'))
    ALTER TABLE bill ADD pay_method NVARCHAR(20) DEFAULT '';

-- 给 house_usage 表添加水表电表读数和异常处理字段（如不存在）
IF NOT EXISTS (SELECT * FROM sys.columns WHERE name = 'water_meter' AND object_id = OBJECT_ID('house_usage'))
    ALTER TABLE house_usage ADD water_meter DECIMAL(10,2) DEFAULT 0;

IF NOT EXISTS (SELECT * FROM sys.columns WHERE name = 'elec_meter' AND object_id = OBJECT_ID('house_usage'))
    ALTER TABLE house_usage ADD elec_meter DECIMAL(10,2) DEFAULT 0;

IF NOT EXISTS (SELECT * FROM sys.columns WHERE name = 'abnormal_note' AND object_id = OBJECT_ID('house_usage'))
    ALTER TABLE house_usage ADD abnormal_note NVARCHAR(500) DEFAULT '';

IF NOT EXISTS (SELECT * FROM sys.columns WHERE name = 'abnormal_status' AND object_id = OBJECT_ID('house_usage'))
    ALTER TABLE house_usage ADD abnormal_status TINYINT DEFAULT 0;

IF NOT EXISTS (SELECT * FROM sys.columns WHERE name = 'handled_by' AND object_id = OBJECT_ID('house_usage'))
    ALTER TABLE house_usage ADD handled_by NVARCHAR(50) DEFAULT '';

IF NOT EXISTS (SELECT * FROM sys.columns WHERE name = 'handled_time' AND object_id = OBJECT_ID('house_usage'))
    ALTER TABLE house_usage ADD handled_time DATETIME NULL;

-- 账单疑惑工单表
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'bill_dispute')
CREATE TABLE bill_dispute (
    dispute_id NVARCHAR(50) PRIMARY KEY,
    bill_id NVARCHAR(100) NOT NULL,
    owner_id NVARCHAR(50) NOT NULL,
    house_id NVARCHAR(50) NOT NULL,
    bill_month NVARCHAR(10) NOT NULL,
    dispute_type NVARCHAR(20) NOT NULL,
    dispute_content NVARCHAR(1000) NOT NULL,
    status TINYINT DEFAULT 0,
    result_note NVARCHAR(500) DEFAULT '',
    handled_by NVARCHAR(50) DEFAULT '',
    handled_time DATETIME NULL,
    create_time DATETIME DEFAULT GETDATE()
);
