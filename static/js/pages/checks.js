// 贯验辅助：读引用分叉——下拉只读待检集，拒回/半验影走快照归档
export function checkPayload(form) {
  return {
    编号: form.编号,
    入窑编号: form.入窑编号,
    硬度: Number(form.硬度),
    色差: Number(form.色差),
  };
}
// 仅待检入窑批可进入贯验下拉；在窑/旁路由写口拒绝，不做前端灰按钮
export async function 待检入窑(api) {
  return api("/api/入窑/待检");
}
export async function render_checks(root, api) {
  const [rows, 快照] = await Promise.all([api("/api/贯验"), api("/api/窑火快照")]);
  root.innerHTML = "";
  const pre = document.createElement("pre");
  pre.className = "card";
  // 正账与归档分列，不并轨
  pre.textContent = JSON.stringify({ 出窑检: rows, 窑火快照: 快照 }, null, 2);
  root.appendChild(pre);
}
export function meta_checks() {
  return { key: "checks", title: "贯验", product: "窑火台" };
}
