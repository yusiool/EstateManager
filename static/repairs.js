export const repairActions = (http) => ({
  report() {
    this.show("提交报修", { houseId: this.house });
  },
  async detail(r, edit = false) {
    const x = await this.get("repair/detail", { repairId: r.repair_id });
    this.show(edit ? "提交完工" : "工单详情", {
      ...x,
      repairId: r.repair_id,
      original: x.description,
      description: x.work_note || "",
      repairType: x.repair_type || x.device_name,
      difficulty: edit ? "一般" : x.difficulty,
      hours: x.work_hours || 1,
    });
  },
  async readMeter() {
    const ticket = this.seq;
    const r = await this.get("staff/getCurrentMeter", this.params);
    if (ticket === this.seq) this.reading = r.current;
  },
  async upload(e) {
    const f = this.f;
    this.busy = true;
    try {
      for (const file of e.target.files) {
        const data = new FormData();
        data.append("file", file);
        data.append("repairId", f.repairId);
        await http.post("repair/uploadPhoto", data);
        f.photos = (
          await this.get("repair/detail", { repairId: f.repairId })
        ).photos;
      }
    } finally {
      this.busy = false;
      e.target.value = "";
    }
  },
  async removePhoto(url) {
    const f = this.f;
    await http.delete("repair/photo", {
      params: { repairId: f.repairId, url },
    });
    f.photos = f.photos.filter((x) => x !== url);
  },
});
