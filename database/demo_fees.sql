-- Only for demo fixtures. Fill missing charges from the seeded meter history once.
INSERT bill(bill_id,house_id,bill_month,owner_id,fee_kind,water_usage,elec_usage,
           water_fee,elec_fee,total_fee,due_date)
SELECT CONCAT(LEFT(f.kind,1),u.usage_id),u.house_id,u.bill_month,ho.owner_id,f.kind,
       IIF(f.kind='water',u.water_usage,0),IIF(f.kind='elec',u.elec_usage,0),
       IIF(f.kind='water',f.amount,0),IIF(f.kind='elec',f.amount,0),f.amount,
       DATEADD(month,1,CONVERT(date,u.bill_month+'01',112))
FROM house_usage u JOIN house_owner ho ON u.house_id=ho.house_id
CROSS APPLY (VALUES ('water',ROUND(u.water_usage*2.5,2)),('elec',ROUND(u.elec_usage*0.55,2))) f(kind,amount)
WHERE u.usage_id LIKE 'U[123][1-6]' AND NOT EXISTS(
    SELECT 1 FROM bill b WHERE b.house_id=u.house_id AND b.bill_month=u.bill_month AND b.fee_kind=f.kind);
