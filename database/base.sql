-- New installations only. Existing databases use init_tables.sql + upgrade.sql.
CREATE TABLE owner(owner_id varchar(20) PRIMARY KEY, name nvarchar(50) NOT NULL,
    password varchar(255) NOT NULL, phone varchar(20) NOT NULL);
CREATE TABLE staff(staff_id varchar(20) PRIMARY KEY,staff_name nvarchar(50) NOT NULL,
    password varchar(255) NOT NULL, role_type char(2) NOT NULL,phone varchar(20),manage_zone varchar(20) NOT NULL);
CREATE TABLE house(house_id varchar(30) PRIMARY KEY,zone_code varchar(20) NOT NULL,
    building_no varchar(20) NOT NULL,unit_no varchar(20) NOT NULL,room_no varchar(20) NOT NULL,
    area decimal(8,2) NOT NULL CHECK(area>0));
CREATE TABLE house_owner(house_id varchar(30) REFERENCES house,owner_id varchar(20) REFERENCES owner,
    identity_type int DEFAULT 1,check_in_date date,PRIMARY KEY(house_id,owner_id));
CREATE TABLE house_usage(usage_id varchar(30) PRIMARY KEY,house_id varchar(30) NOT NULL REFERENCES house,
    bill_month char(6) NOT NULL,water_usage decimal(10,2) NOT NULL DEFAULT 0,
    elec_usage decimal(10,2) NOT NULL DEFAULT 0,water_status tinyint DEFAULT 0,elec_status tinyint DEFAULT 0,
    CONSTRAINT uq_house_month UNIQUE(house_id,bill_month));
CREATE TABLE repair(repair_id varchar(30) PRIMARY KEY,house_id varchar(30) NOT NULL REFERENCES house,
    device_name nvarchar(100) NOT NULL,description nvarchar(max) NOT NULL,
    repair_status tinyint NOT NULL DEFAULT 0,repairman nvarchar(50),cost decimal(10,2) DEFAULT 0,
    apply_time datetime NOT NULL DEFAULT GETDATE(),labor_cost decimal(10,2),material_cost decimal(10,2),
    owner_satisfaction int DEFAULT 0,complaint_reason nvarchar(500),complaint_status int DEFAULT 0);
CREATE TABLE bill(bill_id varchar(36) PRIMARY KEY,house_id varchar(30) NOT NULL REFERENCES house,
    bill_month char(6) NOT NULL,water_usage decimal(10,2) NOT NULL DEFAULT 0,elec_usage decimal(10,2) NOT NULL DEFAULT 0,
    water_fee decimal(10,2) NOT NULL DEFAULT 0,elec_fee decimal(10,2) NOT NULL DEFAULT 0,
    total_fee decimal(10,2) NOT NULL DEFAULT 0,pay_status tinyint NOT NULL DEFAULT 0,
    paid_amount decimal(10,2) NOT NULL DEFAULT 0,due_date date NOT NULL,owner_id varchar(20) REFERENCES owner);
CREATE TABLE payment_record(record_id varchar(36) PRIMARY KEY,bill_id varchar(36) NOT NULL REFERENCES bill,
    pay_time datetime NOT NULL DEFAULT GETDATE(),pay_amount decimal(10,2) NOT NULL,
    pay_method tinyint NOT NULL,operator_id varchar(20),remark nvarchar(200));
