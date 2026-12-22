import {phase, layer} from "./experience.js";

export function readSkin(key) {
  try {
    const png = localStorage.getItem(key);
    return png && png.length < 3400000 && /^data:image\/png;base64,[A-Za-z0-9+/=]+$/.test(png) ? png : "";
  } catch { return ""; }
}

export async function decodeSkin(file) {
  if (!file || file.size > 2097152) throw Error("请选择不超过 2 MB 的 PNG 图片。");
  const head = new DataView(await file.slice(0, 24).arrayBuffer());
  if (head.byteLength < 24 || head.getUint32(0)!==0x89504e47 || head.getUint32(4)!==0x0d0a1a0a ||
      head.getUint32(12)!==0x49484452 || head.getUint32(16)!==800 || head.getUint32(20)!==760)
    throw Error("请选择宽 800、高 760 像素的 PNG 图片。");
  const canvas = document.createElement("canvas");
  canvas.width = 800;
  canvas.height = 760;
  const ctx = canvas.getContext("2d");
  const img = new Image();
  const url = await new Promise((resolve,reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(Error("图片读取失败，请重新选择。"));
    reader.readAsDataURL(new Blob([file],{type:"image/png"}));
  });
  img.src = url;
  try { await img.decode(); } catch { throw Error("图片损坏，请重新导出 PNG。"); }
  ctx.drawImage(img,0,0);
  const pixels = ctx.getImageData(0,0,800,760).data;
  let ink = 0, clear = 0;
  for (let i=3;i<pixels.length;i+=4) {
    if (pixels[i]>32) ink++;
    if (!pixels[i]) clear++;
  }
  if (ink<1000 || clear<1000 || [0,799,759*800,760*800-1].some(i=>pixels[i*4+3]))
    throw Error("请保留宠物形象，把四角和背景设为透明。");
  // 只保存重新绘制的静态像素，不保留文件名、定位信息或原文件。
  return canvas.toDataURL("image/png");
}

export function importer(dialog, state, drawPet, saved) {
  const input = dialog.querySelector("input");
  const save = dialog.querySelector("[data-save]");
  const status = dialog.querySelector("[role=status]");
  let picture, generation = 0;
  const choose = async file => {
    const id = ++generation;
    save.disabled = true;
    status.textContent = "正在检查图片…";
    try {
      const png = await decodeSkin(file);
      if (id !== generation || !dialog.contains(input)) return;
      picture = png;
      dialog.querySelector(".fitting").innerHTML = drawPet(state.pet, state.equipped, png);
      status.textContent = "请检查装扮的位置。";
      save.disabled = false;
    } catch (e) {
      if (id === generation && dialog.contains(input)) {
        status.textContent = e.message;
        dialog.querySelector(".fitting").innerHTML = drawPet();
      }
    }
  };
  input.onchange = () => {
    if (input.files.length) choose(input.files[0]);
    input.value = "";
  };
  save.onclick = () => {
    if (!picture || save.disabled) return;
    try { localStorage.setItem(state.skinKey,picture); }
    catch { status.textContent = "浏览器无法保存，请检查存储空间和网站权限。"; return; }
    saved(picture);
  };
}

export function importView(portrait) {
  return `<div class="fitting">${portrait}</div>
    <label class="pick-file">选择图片<input type="file" accept="image/png,.png" aria-label="选择图片"></label>
    <small>透明 PNG · 800 × 760 像素 · 最大 2 MB</small>
    <small>只保存在当前浏览器，清除网站数据后会移除。请保留原图。</small>
    <details class="guide"><summary>怎么画才能戴上装扮？</summary>
    <p>正面坐姿，四角透明。额头居中，帽檐放在 (400, 260)，颈口在 (400, 560)，脚底在 y = 680。请把服饰和背景留空。</p>
    <a href="/static/otter.png" download="小海獭.png">下载小海獭示例</a></details>
    <p role="status"></p><button type="button" data-save disabled>应用外观</button>`;
}

export function album(s,pet,btn) {
  const stages=[[1,0],[2,50],[4,150]];
  const n=stages.filter(([level])=>level<=s.growth.level).length;
  const name=s.skin?"自定义伙伴":s.pet==="rabbit"?"白兔":"橘猫";
  return `<div class="row album-name"><strong>${name}</strong><small>成长阶段　${n} / 3</small></div>
  <div class="stages">${stages.map(([level,goal],i)=>{
    const opened=s.growth.xp>=goal;
    return `<div class="stage ${opened?"":"locked"} ${i===n-1?"current":""}">
      ${pet(s.pet,{},s.skin,level)}<strong>${phase(level)}</strong>
      <small>${!opened?"还差 "+(goal-s.growth.xp)+" 点":i===n-1?"当前阶段":"已解锁"}</small></div>`;
  }).join("")}</div>
  <div class="row album-name"><strong>装扮收藏</strong><small>${s.owned.length} / ${Object.keys(s.labels).length}</small></div>
  <div class="collection">${Object.entries(s.labels).map(([k,name])=>{
    const owned=s.owned.includes(k);
    const view={hat:"35 0 130 96",crown:"35 -6 130 96",bag:"8 92 100 88",scarf:"46 108 132 80",bow:"39 90 123 100",wings:"0 42 200 150"}[k];
    return `<div class="specimen ${owned?"":"locked"}"><svg aria-hidden="true" viewBox="${view}" stroke="#49392e" stroke-width="4" stroke-linejoin="round">${layer(k)}</svg>${name}<small>${owned?"已收集":s.prices[k]+" 星"}</small></div>`;
  }).join("")}</div>
  <div class="buttons">${btn("导入外观","import","soft")}${s.skin?btn("恢复原貌","restore","plain"):""}</div>`;
}

export function weekly(w,offset,active,esc,duration) {
  const days=w.days, peak=Math.max(60,...days.map(d=>d.seconds));
  const index=active??(w.elapsedDays-1);
  const d=days[index];
  const diff=w.total-w.previous;
  const compare=diff===0?"与上周同期持平":`比上周同期${diff>0?"多":"少"} ${duration(Math.abs(diff))}`;
  return `<section class="weekly">
    <div class="row"><h2>学习周报</h2><div class="week-buttons">
      <button class="soft" data-do="week:${offset+1}" ${offset===52?"disabled":""}>上周</button>
      ${offset?'<button class="plain" data-do="week:0">本周</button>':""}
      <button class="soft" data-do="week:${offset-1}" ${offset?"":"disabled"}>下周</button></div></div>
    <small>${days[0].day} 至 ${days[6].day}</small>
    <div class="numbers"><div><small>专注时长</small><strong>${duration(w.total)}</strong></div>
    <div><small>完成任务</small><strong>${w.completed} 项</strong></div>
    <div><small>达标天数</small><strong>${w.reached} / ${w.elapsedDays} 天</strong></div></div>
    <small class="compare">${compare}</small>
    <div class="bars" role="group" aria-label="每日专注时长">${days.map((day,i)=>{
      const h=day.seconds?Math.max(4,day.seconds/peak*84):0;
      const label="周"+"一二三四五六日"[i];
      const future=day.day>w.today;
      return `<button data-do="day:${i}" aria-pressed="${index===i}" ${future?"disabled":""} aria-label="${label} ${future?"未到":duration(day.seconds)}">
      <b>${future?"–":day.seconds&&day.seconds<60?"&lt;1":Math.floor(day.seconds/60)}</b>
      <svg viewBox="0 0 32 92" aria-hidden="true"><rect x="4" width="24" y="4" height="84" rx="9" class="track"/>
      <rect x="4" width="24" y="${88-h}" height="${h}" rx="${Math.min(h/2,9)}"/></svg>${label}</button>`;
    }).join("")}</div>
    <small>单位为分钟，点选日期查看明细。</small>
    <div class="day-card" aria-live="polite"><div class="row"><strong>${d.day.slice(5).replace("-"," 月 ")} 日</strong><span>${duration(d.seconds)} · ${d.seconds>=d.goal*60?"已达标":"目标 "+d.goal+" 分钟"}</span></div>
    ${d.tasks?.map(t=>`<div class="row daily-task"><span>${esc(t.title)}</span><span>${duration(t.seconds)}</span></div>`).join("")||"<small>这一天还没有专注记录。</small>"}</div></section>`;
}
