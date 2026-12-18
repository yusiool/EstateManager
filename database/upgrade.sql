-- Extend existing tables without rewriting historical payments.
IF COL_LENGTH('owner','password') < 255 ALTER TABLE owner ALTER COLUMN password varchar(255) NOT NULL;
IF COL_LENGTH('staff','password') < 255 ALTER TABLE staff ALTER COLUMN password varchar(255) NOT NULL;
IF COL_LENGTH('house_usage','water_recorded') IS NULL
BEGIN
    ALTER TABLE house_usage ADD water_recorded bit, elec_recorded bit;
    EXEC('UPDATE house_usage SET water_recorded=IIF(water_meter>0 OR water_usage>0,1,0),
        elec_recorded=IIF(elec_meter>0 OR elec_usage>0,1,0)');
END;
IF OBJECT_ID('meter_review') IS NULL
CREATE TABLE meter_review(usage_id varchar(30) REFERENCES house_usage,kind varchar(8),
    status tinyint NOT NULL, note nvarchar(500),staff_name nvarchar(50),handled_time datetime,
    PRIMARY KEY(usage_id,kind));
IF COL_LENGTH('repair','worker_id') IS NULL
    ALTER TABLE repair ADD worker_id varchar(20) REFERENCES staff, applicant varchar(20) REFERENCES owner,
        parent_id varchar(30) REFERENCES repair, work_note nvarchar(1000), address nvarchar(200),
        estimate decimal(10,2), archived bit NOT NULL DEFAULT 0;
IF OBJECT_ID('repair_photo') IS NULL
    CREATE TABLE repair_photo(repair_id varchar(30) REFERENCES repair,photo_url nvarchar(200) PRIMARY KEY);
IF COL_LENGTH('bill','fee_kind') IS NULL
    ALTER TABLE bill ADD fee_kind varchar(10), repair_id varchar(30) REFERENCES repair;
IF OBJECT_ID('owner_wallet') IS NULL
    CREATE TABLE owner_wallet(owner_id varchar(20) PRIMARY KEY REFERENCES owner,
        balance decimal(12,2) NOT NULL DEFAULT 0 CHECK(balance>=0),update_time datetime DEFAULT GETDATE());
IF OBJECT_ID('wallet_entry') IS NULL
    CREATE TABLE wallet_entry(id varchar(36) PRIMARY KEY, owner_id varchar(20) NOT NULL REFERENCES owner,
        amount decimal(10,2) NOT NULL,balance decimal(12,2) NOT NULL,bill_id varchar(36) REFERENCES bill,
        created_at datetime2 NOT NULL DEFAULT SYSDATETIME());
GO
-- Only assign old name-based jobs when the name identifies exactly one worker.
UPDATE r SET worker_id=s.id
FROM repair r JOIN (SELECT staff_name,MIN(staff_id) id FROM staff WHERE role_type='05'
    GROUP BY staff_name HAVING COUNT(*)=1) s ON s.staff_name=r.repairman
WHERE r.worker_id IS NULL AND r.repairman IS NOT NULL;
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE name='ux_monthly_charge')
    CREATE UNIQUE INDEX ux_monthly_charge ON bill(house_id,bill_month,fee_kind)
    WHERE fee_kind IS NOT NULL AND repair_id IS NULL;
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE name='ux_repair_charge')
    CREATE UNIQUE INDEX ux_repair_charge ON bill(repair_id) WHERE repair_id IS NOT NULL;
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE name='ix_owner_house')
    CREATE INDEX ix_owner_house ON house_owner(owner_id,house_id);
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE name='ix_repair_queue')
    CREATE INDEX ix_repair_queue ON repair(worker_id,repair_status);
IF NOT EXISTS(SELECT 1 FROM sys.indexes WHERE name='ix_dispute')
    CREATE INDEX ix_dispute ON bill_dispute(bill_id,dispute_type,status);
GO
CREATE OR ALTER PROCEDURE dbo.EstateApplyProperty @month char(6), @rate decimal(10,2)
AS
BEGIN
    SET NOCOUNT ON;
    -- Caller owns the transaction. Never overwrite historical or paid charges.
    INSERT bill(bill_id,house_id,bill_month,owner_id,fee_kind,property_fee,total_fee,due_date)
    SELECT CONVERT(varchar(36),NEWID()),h.house_id,@month,MIN(ho.owner_id),'property',
        ROUND(h.area*@rate,2),ROUND(h.area*@rate,2),DATEADD(month,1,CONVERT(date,@month+'01',112))
    FROM house h JOIN house_owner ho ON ho.house_id=h.house_id
    WHERE NOT EXISTS (SELECT 1 FROM bill b WITH(UPDLOCK,HOLDLOCK)
        WHERE b.house_id=h.house_id AND b.bill_month=@month AND (b.property_fee>0 OR b.fee_kind='property'))
    GROUP BY h.house_id,h.area HAVING ROUND(h.area*@rate,2)>0;
    SELECT @@ROWCOUNT AS added;
END
