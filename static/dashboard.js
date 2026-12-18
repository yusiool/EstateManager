export const now = new Date();
export function monthKey(offset = 0) {
  const t = new Date(now.getFullYear(), now.getMonth() + offset, 1);
  return t.getFullYear() + "-" + String(t.getMonth() + 1).padStart(2, "0");
}
export const cents = (v) => Math.round(Number(v || 0) * 100);
export const labels = {
  water: "水费",
  elec: "电费",
  property: "物业费",
  repair: "维修费",
};

export const dashboard = {
  selectedHouse() {
    return this.info.houses?.find((h) => h.house_id === this.house);
  },
  due() {
    return (
      this.bills.reduce(
        (s, b) => s + cents(b.total_fee) - cents(b.paid_amount),
        0,
      ) / 100
    );
  },
  visibleBills() {
    return this.tab === "我的首页"
      ? this.bills.slice(0, 4)
      : this.bills.filter(
          (b) =>
            (!this.filterHouse || this.filterHouse === b.house_id) &&
            (this.billFilter === "" || this.billFilter === b.pay_status),
        );
  },
  trend() {
    const a = Array.from({ length: 6 }, (_, i) => {
      const m = monthKey(
        i -
          (this.bills.some((b) => b.bill_month === monthKey().replace("-", ""))
            ? 5
            : 6),
      ).replace("-", "");
      return {
        m,
        label: m.slice(4) + "月",
        value:
          this.bills
            .filter((b) => b.bill_month === m)
            .reduce((s, b) => s + cents(b.total_fee), 0) / 100,
      };
    });
    return a.map((p) => ({
      ...p,
      height: Math.max(
        1,
        (p.value * 68) / Math.max(1, ...a.map((x) => x.value)),
      ),
    }));
  },
  costs() {
    return Object.fromEntries(
      Object.keys(labels).map((k) => [
        k,
        this.bills
          .filter((b) => this.trend.some((t) => t.m === b.bill_month))
          .reduce((s, b) => s + cents(b[k + "_fee"]), 0) / 100,
      ]),
    );
  },
  totalCost() {
    return Object.values(this.costs).reduce((s, v) => s + cents(v), 0) / 100;
  },
  ring() {
    let p = 0;
    return !this.totalCost
      ? "#eef3fa"
      : "conic-gradient(" +
          Object.entries(this.costs)
            .map(
              ([k, v]) =>
                this.colors[k] +
                " " +
                p +
                "% " +
                (p += (100 * v) / this.totalCost) +
                "%",
            )
            .join(",") +
          ")";
  },
};
