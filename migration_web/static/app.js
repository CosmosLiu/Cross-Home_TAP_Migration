"use strict";
const $ = selector => document.querySelector(selector);
const paths = {
  grid: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  history: "M3 11a9 9 0 1 1 2.5 7M3 5v6h6m3-4v5l3 2",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 4 2.8Q12 12 12 14m0 3h.01",
  flask: "M9 3h6m-5 0v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8",
  file: "M14 2H6Q4 2 4 4v16q0 2 2 2h12q2 0 2-2V8zm0 0v6h6M8 13h8m-8 4h5",
  devices: "M11 17H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h13a2 2 0 0 1 2 2v1M9 17v3m-3 0h5m4-10h6q1 0 1 1v9q0 1-1 1h-6q-1 0-1-1v-9q0-1 1-1m3 8h.01",
  arrow: "M3 12h18m-7-7 7 7-7 7",
  upload: "M6 18H5a4.5 4.5 0 0 1-.3-9A7 7 0 0 1 18 8a5 5 0 0 1 .3 10H18m-6 3V10m-4 4 4-4 4 4",
  download: "M12 3v12m-5-5 5 5 5-5M4 16v3q0 2 2 2h12q2 0 2-2v-3",
  code: "m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16",
  plus: "M12 4v16M4 12h16",
  shield: "m12 2 8 3v6q0 7-8 11-8-4-8-11V5zm-4 10 3 3 5-6",
  close: "M6 6l12 12M18 6 6 18",
  check: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M7 12l3 3 7-7",
  copy: "M9 9h12v12H9zM5 15H3V3h12v2"
};
const icon = key => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${paths[key]}"/></svg>`;
document.querySelectorAll("[data-icon]").forEach(i => i.outerHTML = icon(i.dataset.icon));
const escapeHTML = value => String(value).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const sample = {
  source: `- id: 'motion_light_on'
  alias: 检测到运动时开灯
  triggers:
    - trigger: state
      entity_id: binary_sensor.hall_motion
      to: 'on'
  conditions: []
  actions:
    - action: light.turn_on
      target:
        entity_id: light.hall
      data:
        brightness_pct: 75
  mode: single
- id: 'motion_light_off'
  alias: 无活动两分钟后关灯
  triggers:
    - trigger: state
      entity_id: binary_sensor.hall_motion
      to: 'off'
      for: '00:02:00'
  actions:
    - action: light.turn_off
      target:
        entity_id: light.hall
  mode: restart
- id: 'hot_fan'
  alias: 室温超过 28 度时打开风扇
  triggers:
    - trigger: numeric_state
      entity_id: sensor.room_temperature
      above: 28
  actions:
    - action: fan.turn_on
      target:
        entity_id: fan.room
`,
  target: `devices:
  - entity_id: binary_sensor.entry_radar
    name: 玄关运动雷达
    type: motion_radar
    capabilities:
      events: [motion_detected, motion_cleared]
  - entity_id: light.entry_strip
    name: 玄关灯带
    type: light_strip
    capabilities:
      actions: [turn_on, turn_off, color_temperature_blink]
  - entity_id: sensor.living_temp
    name: 客厅温度
    device_class: temperature
  - entity_id: fan.living_room
    name: 客厅风扇
`
};
const files = {}, dialog = $("dialog"), records = [];
let choices = {}, result, timer, busy = false;

function notify(message) {
  clearTimeout(timer);
  $("#toast").textContent = message;
  $("#toast").hidden = false;
  timer = setTimeout(() => $("#toast").hidden = true, 4000);
}
function modal(title, html) {
  $("#dialogTitle").textContent = title;
  $("#content").innerHTML = html;
  dialog.showModal();
}
$("#close").onclick = () => dialog.close();
function show(id) {
  for (const name of ["import","review","result"]) $("#"+name).hidden = name !== id;
  window.scrollTo(0,0);
}
function download(name, text) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], {type:"text/yaml;charset=utf-8"}));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 3000);
}
async function api(data) {
  const response = await fetch("/api", {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
  const body = await response.json();
  if (!response.ok) throw Error(body.error || "处理失败，请检查文件");
  return body;
}
async function task(action) {
  if (busy) return;
  busy = true;
  const container = dialog.open ? dialog : $("main");
  container.inert = true;
  container.setAttribute("aria-busy", "true");
  const wait = setTimeout(() => notify("正在处理，请稍候…"),350);
  try {
    await action();
  } catch (err) {
    const text = err.message === "Failed to fetch" ? "无法连接本机迁移服务，请检查服务是否正在运行" : err.message;
    if (dialog.open && $(".error")) $(".error").textContent = text;
    else notify(text);
  } finally {
    busy = false;
    clearTimeout(wait);
    container.inert = false;
    container.removeAttribute("aria-busy");
    if ($("#toast").textContent.startsWith("正在处理")) $("#toast").hidden = true;
  }
}

const original = {};
function setFile(side, data) {
  const card = $("#"+side);
  const button = card.querySelector(".drop");
  const badge = card.querySelector(".badge");
  const actions = card.querySelector(".actions");
  choices = {};
  result = null;
  files[side] = data;
  card.classList.toggle("ready",!!data);
  if (data) {
    const n = side === "source" ? data.names.length+" 条规则" : Object.keys(data.devices).length+" 个实体";
    badge.textContent = "已导入";
    button.innerHTML = `${icon("check")}<strong>${escapeHTML(data.name)}</strong><small>${n} · 点击更换文件</small>`;
    actions.innerHTML = `<button data-edit="${side}">${icon("code")}查看与编辑</button><button data-remove="${side}">${icon("close")}移除文件</button>`;
  } else {
    badge.textContent = "待导入";
    button.innerHTML = original[side].drop;
    actions.innerHTML = original[side].actions;
  }
}
async function validate(side, raw, name) {
  if (new Blob([raw]).size > 2*1024*1024) throw Error("单个文件不能超过 2 MB");
  return {raw,name,...await api({[side]:raw})};
}
function edit(side) {
  const source = side === "source";
  modal(source ? "编辑源家庭 YAML" : "编辑目标家庭设备",`
    <p id="hint">${source ? "粘贴 Home Assistant 自动化 YAML，可包含多条规则。" : "每行输入一个实体 ID，或粘贴包含 entity_id 的 YAML / JSON 设备清单。"}</p>
    <textarea autofocus spellcheck="false" aria-label="配置内容" aria-describedby="hint"></textarea>
    <div class="error" role="alert"></div>
    <div class="foot"><button id="cancel" class="secondary">取消</button><button id="save" class="primary">确认导入</button></div>`);
  const area = $("textarea");
  area.placeholder = source ? sample.source.split("- id: 'motion_light_off'")[0] : "binary_sensor.entry_motion\nlight.entry_lamp";
  area.value = files[side]?.raw || "";
  $("#cancel").onclick = () => dialog.close();
  $("#save").onclick = () => task(async () => {
    const file = await validate(side,area.value,source ? "automations.yaml" : "目标设备清单");
    setFile(side,file);
    dialog.close();
  });
}
for (const side of ["source","target"]) {
  const card = $("#"+side), drop = card.querySelector(".drop"), input = card.querySelector("input");
  original[side] = {drop:drop.innerHTML,actions:card.querySelector(".actions").innerHTML};
  function importFile(list) {
    if (list.length !== 1) return notify("请一次导入一个文件");
    const file = list[0];
    if (file.size > 2*1024*1024) return notify("单个文件不能超过 2 MB");
    task(async () => {
      const text = new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
      setFile(side,await validate(side,text,file.name));
    });
  }
  drop.onclick = () => input.click();
  input.onchange = () => { if (input.files.length) importFile(input.files); input.value = ""; };
  card.ondragover = e => {e.preventDefault();card.classList.add("drag")};
  card.ondragleave = e => {if (!card.contains(e.relatedTarget)) card.classList.remove("drag")};
  card.ondrop = e => {e.preventDefault();card.classList.remove("drag");importFile(e.dataTransfer.files)};
  card.querySelector(".actions").onclick = e => {
    const action = e.target.closest("button")?.dataset;
    if (action?.edit) edit(side);
    if (action?.remove) setFile(side,null);
    if (action?.template) download(side === "source" ? "automations.yaml" : "devices.yaml",sample[side]);
  };
}
$("#example").onclick = () => {
  if ((files.source || files.target) && !confirm("加载示例会替换当前输入，是否继续？")) return;
  task(async () => {
    const pair = await Promise.all(["source","target"].map(s => validate(s,sample[s],s === "source" ? "automations.yaml" : "devices.yaml")));
    setFile("source",pair[0]);
    setFile("target",pair[1]);
  });
};

const labels = {
  ambiguous:"候选冲突", missing:"无匹配", unresolved_semantics:"待确认",
  manual:"手动指定", skip:"已跳过", replace:"自动匹配"
};
function statusOf(m) {
  if (m.status !== "replace") return labels[m.status];
  if (m.source === m.target) return "同 ID";
  return m.origin === "G1" ? "G1 缓存" : "同类匹配";
}
function mappingRow(m, index) {
  const opts = m.candidates.map(t => {
    const name = files.target.devices[t].name;
    const taken = Object.keys(choices).some(k => k !== m.source && choices[k] === t);
    return `<option value="${escapeHTML(t)}" ${taken ? "disabled" : ""} ${m.target===t ? "selected" : ""}>
      ${escapeHTML(name ? name+" · "+t : t)}${taken ? "（已指定）" : ""}</option>`;
  }).join("");
  return `<div class="row map">
    <div><label for="select-${index}">${escapeHTML(m.source)}</label><small>${escapeHTML(m.requirements.join(" · "))}</small></div>
    ${icon("arrow")}
    <select id="select-${index}" ${opts ? "" : "disabled"}>
      <option value="auto">${m.target ? "恢复自动匹配" : opts ? "请选择目标实体" : "没有兼容的目标实体"}</option>
      ${opts}
      <option value="" ${m.status==="skip" ? "selected" : ""}>跳过此实体</option>
    </select>
    <span class="tag ${m.target ? "ok" : "warn"}">${statusOf(m)}</span>
  </div>`;
}
function report(data) {
  return `<div class="panel"><h2>规则检查</h2>${data.rules.map(r =>
    `<div class="row"><div>${escapeHTML(r.name)}<small>${escapeHTML(r.reason || r.refs.join(" · "))}</small></div>
    <span class="tag ${r.reason ? "warn" : "ok"}">${r.reason ? "暂缓" : "可迁移"}</span></div>`
  ).join("")}</div>`;
}
function summary(data) {
  return `共 ${data.rules.length} 条自动化，${data.count} 条可迁移，${data.rules.length-data.count} 条暂缓。`;
}
function review() {
  $("#review").innerHTML = `
    <div class="heading"><div><h1>确认设备映射</h1><p role="status">${summary(result)}请核对设备位置和功能，只有绑定完整的规则会进入 YAML。</p></div>
      <button id="back" class="secondary">返回导入</button></div>
    ${result.mapping.length ? `<div class="panel">
      <div class="row"><h2>源实体与目标实体</h2><button id="reset">重置选择</button></div>
      ${result.mapping.map(mappingRow).join("")}
    </div>` : ""}
    ${report(result)}
    <div class="foot"><button class="primary" id="generate" ${result.count ? "" : "disabled"}>生成 YAML（${result.count} 条）${icon("arrow")}</button></div>`;
  $("#back").onclick = () => show("import");
  if ($("#reset")) $("#reset").onclick = () => match({});
  document.querySelectorAll("#review select").forEach((select,index) => {
    select.onchange = () => {
      const next = {...choices}, sid = result.mapping[index].source;
      if (select.value === "auto") delete next[sid];
      else next[sid] = select.value;
      match(next);
    };
  });
  $("#generate").onclick = () => {
    const record = {data:result, time:new Date().toLocaleString("zh-CN"), file:files.source.name};
    records.unshift(record);
    if (records.length > 10) records.pop();
    preview(record,true);
  };
}
function match(next,first=false) {
  task(async () => {
    try {
      result = await api({source:files.source.raw,target:files.target.raw,choices:next});
      choices = next;
    } finally {
      if (result) review();
    }
    if (first) show("review");
  });
}
$("#start").onclick = () => {
  const missing = ["source","target"].find(k => !files[k]);
  if (missing) {
    $("#"+missing+" .drop").focus();
    return notify(missing === "source" ? "请先导入源家庭自动化，也可以加载示例" : "请先导入目标家庭设备");
  }
  match(choices,true);
};
function preview(record, editable) {
  const data = record.data;
  $("#result").innerHTML = `
    <div class="heading"><div><h1>目标家庭 YAML</h1><p>${summary(data)}暂缓规则未写入文件。</p></div>
    <button id="again" class="secondary">${editable ? "调整映射" : "返回工作台"}</button></div>
    <div class="panel">
      <div class="row"><h2>${icon("file")} automations.yaml</h2><button id="copy">${icon("copy")}复制</button></div>
      <pre tabindex="0"><code></code></pre>
      <p>请先备份目标家庭的配置。合并时检查自动化 ID 是否重复、服务参数和设备能力是否兼容，再用 Home Assistant 检查配置。</p>
      <div class="foot"><button class="secondary left" id="new">新建迁移</button>
      <button class="primary" id="download">${icon("download")}下载 YAML</button></div>
    </div>${report(data)}`;
  $("#result code").textContent = data.yaml;
  $("#again").onclick = () => show(editable ? "review" : "import");
  $("#copy").onclick = async () => {
    try {
      await navigator.clipboard.writeText(data.yaml);
      notify("已复制 YAML");
    } catch {
      window.getSelection().selectAllChildren($("#result code"));
      notify("已选中内容，请按 Ctrl+C 复制");
    }
  };
  $("#download").onclick = () => download("automations.yaml",data.yaml);
  $("#new").onclick = () => {
    setFile("source",null);
    setFile("target",null);
    show("import");
  };
  show("result");
}
$("#workspace").onclick = () => show("import");
$("#history").onclick = () => {
  modal("迁移记录", `<p>仅保留当前页面最近 10 次生成结果，刷新或关闭页面后清除。</p>
    ${records.length ? records.map((r,i) => `
      <div class="row"><div>${escapeHTML(r.file)}<small>${escapeHTML(r.time)} · 已生成 ${r.data.count} 条规则</small></div>
      <button class="outline" data-record="${i}">查看</button></div>`).join("") : "<h3>暂无迁移记录</h3>"}`);
  document.querySelectorAll("[data-record]").forEach(btn => btn.onclick = () => {
    dialog.close();
    preview(records[Number(btn.dataset.record)],false);
  });
};
$("#guide").onclick = () => modal("使用指南", `
  <h3>1. 导入源家庭自动化</h3>
  <p>上传 UTF-8 编码的 automations.yaml，或粘贴单条规则、规则列表或 automation 配置段。单文件上限 2 MB。也可以从工作台加载示例体验整个流程。</p>
  <h3>2. 提供目标家庭设备</h3>
  <p>在 Home Assistant「开发者工具 → 状态」中查找实体 ID，每行输入一个。也可导入 /api/states 导出的 JSON，或填写下方 YAML 清单。请勿提供访问令牌。</p>
  <pre>devices:
  - entity_id: binary_sensor.hall_motion
    device_class: motion
    name: 玄关运动传感器
  - entity_id: light.hall
    name: 玄关灯</pre>
  <h3>3. 核对映射并下载</h3>
  <p>SRGM 汇总每个源实体在多条规则中的需求，优先保留同 ID 实体，并在一对一匹配中自动选择唯一可确定的目标。G1 缓存表示复用了论文实验的能力关系。同类匹配使用本地 HA 实体域和已知类型，不会调用外部模型。</p>
  <p>同类设备的房间和实际功能可能不同，请逐一核对。未确定的实体可手动指定，或跳过关联规则。无法直接迁移的模板、设备 ID 和区域引用需在目标家庭重新配置。</p>
  <h3>4. 在目标家庭检查</h3>
  <p>先备份原文件，再合并生成的 automations.yaml，检查 ID 和服务参数，使用 Home Assistant 的配置检查功能后再重新加载。平台不会连接或控制真实设备。</p>`);
