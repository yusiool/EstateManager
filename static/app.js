import { repairActions } from "./repairs.js";
import { now, monthKey, labels, cents, dashboard } from "./dashboard.js";
import { paths } from "./icons.js";
const { createApp } = Vue;
const http = axios.create({ baseURL: "/api/" });
http.interceptors.response.use((r) =>
  r.data.code === 200 ? r.data : Promise.reject(new Error(r.data.msg)),
);
const app = createApp({
  data: () => ({
    initializing: false,
    ready: false,
    user: {},
    account: "",
    password: "",
    identity: "业主",
    roles: ["业主", "管理员", "水费代表", "电费代表", "维修代表", "维修人员"],
    tab: "",
    modal: "",
    f: {},
    busy: false,
    message: "",
    error: false,
    today: now.toLocaleDateString("zh-CN", {
      month: "long",
      day: "numeric",
      weekday: "long",
    }),
    colors: {
      water: "#4ca99c",
      elec: "#f6b241",
      property: "#396ff1",
      repair: "#9573c6",
    },
    info: {},
    house: "",
    bills: [],
    orders: [],
    wallet: {},
    labels,
    filterHouse: "",
    billFilter: "",
    payStates: ["未缴", "部分缴费", "已结清"],
    methods: {
      wechat: "微信记账",
      alipay: "支付宝记账",
      cash: "现金记账",
      wallet: "钱包",
    },
    residents: {},
    field: "all",
    page: 1,
    keyword: "",

    seq: 0,
    services: [
      ["电路维修", "跳闸或短路"],
      ["水管维修", "管道漏水"],
      ["马桶疏通", "堵塞或返水"],
      ["空调维修", "无法制冷"],
      ["门锁维修", "锁芯故障"],
      ["燃气检查", "设施检查"],
      ["照明维修", "灯具损坏"],
      ["电梯报修", "电梯故障"],
    ],
    search: "",
    status: "",
    disputes: [],
    workers: [],
    catalog: {},
    houses: [],
    kind: "",
    month: "",
    thisMonth: monthKey(),
    meter: {},
    reading: "",
    usage: [],
    fees: [],
    rate: 1.5,
    states: ["待派单", "维修中", "已完工", "已转返修"],
  }),
  computed: {
    role() {
      return this.user.role;
    },
    owner() {
      return this.role === "owner";
    },
    roleName() {
      return this.roles[
        ["owner", "admin", "water", "elec", "manager", "worker"].indexOf(
          this.role,
        )
      ];
    },
    menu() {
      return this.owner
        ? [
            "我的首页",
            "我的账单",
            "钱包流水",
            "维修工单",
            "异常记录",
            "费用疑问",
          ]
        : this.role === "admin"
          ? ["业主管理"]
          : this.role === "manager"
            ? ["维修工单", "费用疑问"]
            : this.role === "worker"
              ? ["维修工单"]
              : ["抄表出账", "异常记录", "物业费", "费用疑问"];
    },
    ...dashboard,
    meterTitle() {
      return this.role === "water" ? "水" : "电";
    },
    unit() {
      return this.role === "water" ? "吨" : "度";
    },
    params() {
      return {
        houseId: this.filterHouse,
        month: this.month.replace("-", ""),
        type: this.kind,
      };
    },
    filteredOrders() {
      return this.orders.filter(
        (r) =>
          (this.status === "" || r.repair_status === this.status) &&
          [
            r.house_id,
            r.owner_name,
            r.device_name,
            r.repair_id,
            r.description,
          ].some((x) => x?.toLowerCase().includes(this.search.toLowerCase())),
      );
    },
    workTotal() {
      return (
        (Math.round(
          this.f.hours * this.catalog.rates[this.f.difficulty] * 100,
        ) +
          this.f.materials.reduce(
            (s, m) => s + cents(m.unitPrice) * m.quantity,
            0,
          )) /
        100
      );
    },
  },
  methods: {
    uuid: () => crypto.randomUUID(),
    money: (v) =>
      "¥" +
      Number(v || 0).toLocaleString("zh-CN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }),
    time: (t) => t?.slice(0, 19).replace("T", " "),
    ym: (m) => m?.slice(0, 4) + "-" + m?.slice(4),
    kinds: (b) => Object.keys(labels).filter((k) => b[k + "_fee"] > 0),
    notify(msg, error = false) {
      clearTimeout(this.timer);
      this.error = error;
      this.message = msg;
      this.timer = setTimeout(() => (this.message = ""), 4000);
    },
    async get(url, params) {
      return (await http.get(url, { params })).data;
    },
    async login(i) {
      const demo = i !== undefined,
        owner = demo ? i === 0 : this.identity === "业主",
        kind = owner ? "owner" : "staff";
      this.busy = true;
      try {
        this.user = (
          await http.post(kind + "/login", {
            [kind + "Id"]: demo ? (owner ? "O01" : "S0" + i) : this.account,
            password: demo ? "estate2026" : this.password,
          })
        ).data;
        this.password = "";
        this.initializing = true;
        await this.go(this.menu[0]);
      } finally {
        this.busy = false;
        this.initializing = false;
      }
    },
    async logout() {
      await http.post("logout");
      location.reload();
    },
    async go(p) {
      this.tab = p;
      this.usage = [];
      this.filterHouse = "";
      this.month = ["抄表出账", "物业费"].includes(p) ? monthKey() : "";
      await this.refresh();
    },
    async refresh() {
      if (this.owner) {
        [this.info, this.bills, this.wallet, this.orders] = await Promise.all(
          ["info", "billList", "wallet", "repairList"].map((v) =>
            this.get("owner/" + v),
          ),
        );
        this.house ||= this.info.houses[0]?.house_id;
      }
      if (this.role === "admin")
        this.residents = await this.get("admin/ownerList", {
          keyword: this.keyword,
          field: this.field,
          page: this.page,
        });
      if (this.role === "manager" || this.role === "worker") {
        this.orders = await this.get("repair/list");
        if (this.role === "manager")
          this.workers = await this.get("repair/workers");
        else this.catalog = await this.get("repair/materials");
      }
      if (this.tab === "费用疑问")
        this.disputes = await this.get(
          this.owner ? "owner/disputeList" : "staff/disputes",
        );
      if (this.owner && this.tab === "异常记录") {
        const records = await this.get("owner/abnormalUsageList", this.params);
        this.usage = records.flatMap((r) =>
          ["water", "elec"]
            .filter((k) => r[k + "_status"] && (!this.kind || k === this.kind))
            .map((k) => ({
              ...r,
              abnormal: 1,
              reading: r[k + "_meter"],
              used: r[k + "_usage"],
              fee: r[k + "_fee"],
              unit: k === "water" ? "吨" : "度",
              note: r[k + "_note"],
              status: r[k + "_review"],
            })),
        );
      }
      if (["water", "elec"].includes(this.role)) {
        const ticket = ++this.seq;
        this.meter = {};
        this.reading = "";
        const houses = await this.get("staff/houseList");
        if (ticket !== this.seq) return;
        this.houses = houses;
        if (this.tab === "抄表出账" && !this.filterHouse && this.month)
          this.filterHouse = houses[0]?.house_id || "";
        const params = this.params;
        if (this.tab === "物业费")
          this.fees = await this.get("staff/propertyFeeList", params);
        if (["抄表出账", "异常记录"].includes(this.tab)) {
          const [usage, meter] = await Promise.all([
            this.get(
              "staff/" +
                this.role +
                (this.tab === "抄表出账" ? "UsageList" : "AbnormalList"),
              params,
            ),
            params.houseId && params.month
              ? this.get("staff/getPrevMeter", params)
              : {},
          ]);
          if (ticket === this.seq) {
            this.usage = usage;
            this.meter = meter;
          }
        }
      }
    },
    show(m, f = {}) {
      this.modal = m;
      this.f = { ...f };
    },
    close() {
      if (!this.busy) this.modal = "";
    },
    openPay(b) {
      let amount = (cents(b.total_fee) - cents(b.paid_amount)) / 100;
      this.show("缴费", {
        ...b,
        billId: b.bill_id,
        amount,
        max: amount,
        payMethod: "wallet",
        requestId: this.uuid(),
      });
    },
    async write(method, url, d) {
      if (this.busy) return;
      this.busy = true;
      try {
        let res = await http.request({
          method,
          url,
          ...(method === "delete" ? { params: d } : { data: d }),
        });
        this.modal = "";
        this.notify(res.msg);
        await this.refresh();
      } finally {
        this.busy = false;
      }
    },
    act(title, ...args) {
      if (confirm("确认" + title + "？")) return this.write(...args);
    },
    async save() {
      let f = this.f;
      const routes = {
        缴费: ["put", "owner/payBill"],
        模拟充值: ["post", "owner/recharge"],
        新增业主: ["post", "admin/addOwner"],
        编辑业主: ["put", "admin/updateOwner"],
        账单疑问: ["post", "owner/submitDispute"],
        处理疑问: ["put", "staff/handleDispute"],
        复核读数: ["put", "staff/" + f.action],
        调整物业费: ["put", "staff/updatePropertyFee"],
        提交报修: ["post", "owner/addRepair"],
        指派维修: ["put", "repair/assignMan"],
        投诉并申请返修: ["put", "owner/repair/complain"],
        提交完工: ["put", "repair/submitWork"],
      };
      if (routes[this.modal]) return this.write(...routes[this.modal], f);
    },
    ...repairActions(http),
  },
  async mounted() {
    try {
      this.user = await this.get("session");
      if (this.user.id) await this.go(this.menu[0]);
    } finally {
      this.ready = true;
    }
  },
});
app.config.errorHandler = (e, vm) => {
  console.error(e);
  if (e.response?.status === 401 && vm?.user?.id) location.reload();
  else vm?.notify?.(e.response?.data?.msg || e.message, true);
};
app.component("ui-icon", {
  props: ["name"],
  setup() {
    return { paths };
  },
  template:
    '<svg class="icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path :d="paths[name]"/></svg>',
});
app.mount("#app");
