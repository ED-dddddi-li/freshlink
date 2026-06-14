// 鲜链智补原型 - 前端公共工具（学生4）
async function api(url, opts) {
  const res = await fetch(url, Object.assign({ headers: { "Content-Type": "application/json" } }, opts));
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || ("请求失败 " + res.status));
  return data;
}

function toast(msg, isError) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.className = "toast" + (isError ? " error" : "");
  el.style.display = "block";
  clearTimeout(el._t);
  el._t = setTimeout(() => (el.style.display = "none"), 3200);
}

function openModal(id) { document.getElementById(id).style.display = "flex"; }
function closeModal(id) { document.getElementById(id).style.display = "none"; }

function riskBadge(level) {
  return ["<span class='badge b-green'>绿·观察</span>",
          "<span class='badge b-yellow'>黄·关注</span>",
          "<span class='badge b-red'>红·紧急</span>"][level] || "";
}

function fmt(n) { return (n == null) ? "-" : Number(n).toLocaleString("zh-CN"); }
function esc(s) { const d = document.createElement("div"); d.textContent = s == null ? "" : String(s); return d.innerHTML; }
