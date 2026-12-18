"""Integration tests with real commits in the dedicated local test database."""

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

os.environ["DB_NAME"] = "EstateManagerTests"

from app import app
from config import DB_NAME
from services.meter import previous
from setup_db import setup
from utils.db import execute, uid


class EstateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if DB_NAME != "EstateManagerTests":
            raise RuntimeError("Only run against the isolated test database")
        setup()
        cls.clients = {}
        for name in ("O01", "O02", "S01", "S02", "S03", "S04", "S05"):
            cls.clients[name] = cls.login(name)

    @staticmethod
    def login(name):
        c = app.test_client()
        kind = "owner" if name.startswith("O") else "staff"
        result = c.post(
            "/api/" + kind + "/login",
            json={kind + "Id": name, "password": "estate2026"},
        )
        assert result.status_code == 200, result.json
        return c

    def setUp(self):
        self.h = uid("T")
        with app.test_request_context():
            execute("INSERT house VALUES(?,'A','1','2','3',100)", self.h)
            execute("INSERT house_owner(house_id,owner_id) VALUES(?,'O01')", self.h)
            from flask import g

            g.db.commit()
        self.m = {"houseId": self.h, "month": "202501"}

    def call(self, user, method, path, status=200, **d):
        options = {"query_string": d} if method in ("GET", "DELETE") else {"json": d}
        r = self.clients[user].open("/api/" + path, method=method, **options)
        self.assertEqual(r.status_code, status, (path, r.json))
        self.assertEqual(r.json["code"], status)
        return r.json.get("data")

    def bills(self):
        return [
            b
            for b in self.call("O01", "GET", "owner/billList")
            if b["house_id"] == self.h
        ]

    def water(self, value):
        self.call("S02", "POST", "staff/waterInput", waterMeter=value, **self.m)
        self.call("S02", "POST", "staff/generateWaterBill", **self.m)
        return self.bills()[0]["bill_id"]

    def test_meter_order_and_single_property_charge(self):
        self.call("S03", "POST", "staff/elecInput", elecMeter=100, **self.m)
        self.water(8)
        self.call("S03", "POST", "staff/generateElecBill", **self.m)
        self.call("S03", "POST", "staff/generateElecBill", 409, **self.m)
        for _ in range(2):
            self.call(
                "S02",
                "POST",
                "staff/batchPropertyFee",
                month=self.m["month"],
                ratePerSqm=1.5,
            )
        self.assertEqual(sorted(b["total_fee"] for b in self.bills()), [20, 55, 150])

    def test_review_one_meter_only(self):
        self.call("S02", "POST", "staff/waterInput", waterMeter=20, **self.m)
        self.call("S03", "POST", "staff/elecInput", elecMeter=400, **self.m)
        self.call("S02", "POST", "staff/generateWaterBill", 409, **self.m)
        record = self.call("S02", "GET", "staff/waterAbnormalList", **self.m)[0]
        self.call(
            "S02",
            "PUT",
            "staff/approveAbnormal",
            usageId=record["usage_id"],
            note="复核无误",
        )
        self.call("S02", "POST", "staff/generateWaterBill", **self.m)
        self.call("S03", "POST", "staff/generateElecBill", 409, **self.m)
        self.assertEqual(
            self.call("O01", "GET", "owner/abnormalUsageList", **self.m)[0][
                "elec_status"
            ],
            1,
        )

    def test_calendar_gap_zero_and_reversal(self):
        self.assertEqual(previous("202501"), "202412")
        self.call(
            "S02",
            "POST",
            "staff/waterInput",
            waterMeter=7,
            houseId=self.h,
            month="202412",
        )
        self.call("S02", "POST", "staff/waterInput", 409, waterMeter=6, **self.m)
        self.call(
            "S02",
            "POST",
            "staff/waterInput",
            409,
            waterMeter=8,
            houseId=self.h,
            month="202502",
        )
        self.call("S02", "POST", "staff/waterInput", waterMeter=7, **self.m)
        record = self.call("S02", "GET", "staff/waterUsageList", **self.m)[0]
        self.assertEqual((record["prev_meter"], record["used"]), (7, 0))

    def test_money_and_retry(self):
        bid = self.water(1.32)
        self.call("O01", "POST", "owner/recharge", requestId=uid("K"), amount=5)
        balance = lambda: self.call("O01", "GET", "owner/wallet")["balance"]
        start = balance()
        for key, n in [("a", 1.1), ("a", 1.1), ("b", 1.7), ("c", 0.5)]:
            self.call(
                "O01",
                "PUT",
                "owner/payBill",
                billId=bid,
                amount=n,
                requestId=key + bid,
                payMethod="wallet",
            )
        self.assertEqual(self.bills()[0]["pay_status"], 2)
        self.assertAlmostEqual(start - balance(), 3.3)

    def test_concurrent_final_payment(self):
        bid = self.water(1.32)
        self.call(
            "O01",
            "PUT",
            "owner/payBill",
            billId=bid,
            amount=1.1,
            requestId=uid("K"),
            payMethod="cash",
        )

        def pay(i):
            c = self.login("O01")
            return c.put(
                "/api/owner/payBill",
                json=dict(billId=bid, amount=2.2, requestId=uid("K"), payMethod="cash"),
            ).status_code

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(pay, range(2))), [200, 409])
        self.assertEqual(self.bills()[0]["paid_amount"], 3.30)

    def test_ledger_rollback(self):
        bid = self.water(3)
        before = self.call("O01", "GET", "owner/wallet")
        from werkzeug.exceptions import Conflict

        with patch(
            "services.billing.changed", side_effect=Conflict("injected after debit")
        ):
            self.call(
                "O01",
                "PUT",
                "owner/payBill",
                409,
                billId=bid,
                amount=1,
                requestId=uid("K"),
                payMethod="wallet",
            )
        self.assertEqual(before, self.call("O01", "GET", "owner/wallet"))
        self.assertEqual(self.bills()[0]["paid_amount"], 0)

    def test_dispute_recomputes_bill(self):
        bid = self.water(7)
        payload = dict(billId=bid, disputeType="water", disputeContent="请核对")
        self.call("O01", "POST", "owner/submitDispute", **payload)
        self.call("O01", "POST", "owner/submitDispute", 409, **payload)
        item = next(
            x for x in self.call("S02", "GET", "staff/disputes") if x["bill_id"] == bid
        )
        self.call(
            "S02",
            "PUT",
            "staff/handleDispute",
            disputeId=item["dispute_id"],
            resultNote="已修正",
            reading=6,
        )
        self.assertEqual(self.bills()[0]["total_fee"], 15)

    def complete(self):
        self.call(
            "O01",
            "POST",
            "owner/addRepair",
            houseId=self.h,
            deviceName="灯具",
            desc="不亮",
        )
        orders = lambda u: [
            r
            for r in self.call(u, "GET", "owner/repairList")
            if r["house_id"] == self.h
        ]
        self.assertFalse(orders("O02"))
        rid = orders("O01")[0]["repair_id"]
        self.call("O01", "PUT", "owner/repair/satisfy", 409, repairId=rid)
        self.call("S04", "PUT", "repair/assignMan", repairId=rid, workerId="S05")
        data = dict(
            repairId=rid,
            hours=1.5,
            difficulty="一般",
            repairType="照明",
            description="更换灯泡",
            materials=[dict(name="灯泡(LED)", quantity=2, unitPrice=1)],
        )
        self.call("S05", "PUT", "repair/submitWork", **data)
        self.call("S05", "PUT", "repair/submitWork", 409, **data)
        self.assertFalse(self.bills())
        return rid

    def test_repair_charge_and_archive(self):
        rid = self.complete()
        self.call("O01", "PUT", "owner/repair/satisfy", repairId=rid)
        self.call("O01", "PUT", "owner/repair/satisfy", 409, repairId=rid)
        b = self.bills()[0]
        self.assertEqual(b["total_fee"], 144)
        self.call("S04", "DELETE", "repair/clearRepair", 409, repairId=rid)
        self.call(
            "O01",
            "PUT",
            "owner/payBill",
            billId=b["bill_id"],
            amount=144,
            requestId=uid("K"),
            payMethod="cash",
        )
        self.call("S04", "DELETE", "repair/clearRepair", repairId=rid)

    def test_rework(self):
        rid = self.complete()
        self.call(
            "O01", "PUT", "owner/repair/complain", repairId=rid, reason="仍未修复"
        )
        children = [
            r for r in self.call("S04", "GET", "repair/list") if r["parent_id"] == rid
        ]
        self.assertEqual([r["repair_status"] for r in children], [0])
        self.assertFalse(self.bills())

    def test_admin(self):
        oid = uuid4().hex[:12]
        data = dict(
            ownerId=oid, name="测试业主", phone="13800000000", password="temporary-demo"
        )
        self.call("S01", "POST", "admin/addOwner", **data)
        data.update(name="新姓名", password="")
        self.call("S01", "PUT", "admin/updateOwner", **data)
        result = self.call("S01", "GET", "admin/searchOwner", keyword=oid)
        self.assertEqual(result["items"][0]["name"], "新姓名")
        self.call("S01", "DELETE", "admin/delOwner", ownerId=oid)
