import {readSkin, importer, importView, album, weekly} from "./studio.js";
import {aura, layer, phase, wardrobeView, challengeView} from "./experience.js";
const $ = (s) => document.querySelector(s),
  main = $("main"),
  modal = $("dialog");
let state,
  tab = "今天",
  base,
  toastTimer,
  busy = false;
const esc = (x) =>
  String(x ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const btn = (label, action, c = "") =>
  `<button type="button" data-do="${action}" class="${c}">${label}</button>`;
function note(t) {
  let n = $("#toast");
  n.textContent = t;
  n.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (n.hidden = true), 4500);
}
async function api(path, data, method = data ? "POST" : "GET") {
  const token = document.cookie
    .split("; ")
    .find((x) => x.startsWith("csrftoken="))
    ?.slice(10);
  let r;
  try {
    r = await fetch("/api/" + path, {
      method,
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": token || "",
        "Idempotency-Key": crypto.randomUUID(),
      },
      body: data ? JSON.stringify(data) : undefined,
    });
  } catch {
    throw Error("网络连接已中断。重新连接后，请先刷新页面，查看操作是否成功。");
  }
  if (r.status === 401 && path === "me") return null;
  if (r.status === 401 && path !== "auth/login") {
    state = null;
    draw();
    throw Error("登录已失效，请重新登录。");
  }
  if (!r.ok)
    throw Error(
      (await r.json().catch(() => ({}))).error ||
        "暂时无法完成操作，请刷新页面后重试。",
    );
  return r.json();
}
function pet(kind = state?.pet, wear = state?.equipped || {}, skin = state?.skin, level = state?.growth?.level || 1) {
  if (skin) return `<svg aria-hidden="true" class="pet" viewBox="0 0 200 190">
    ${aura(level)}<ellipse cx="100" cy="170" rx="76" ry="10" fill="#326651" opacity=".14"/>
    <g stroke="#49392e" stroke-width="4" stroke-linejoin="round">${layer(wear.back)}
    <image href="${skin}" width="200" height="190"/>
    ${layer(wear.neck)}${layer(wear.head)}</g></svg>`;
  const ears =
    kind === "rabbit"
      ? "M64 90Q30 -10 69 10Q88 15 94 87M111 82Q128 -9 150 11Q169 25 140 89"
      : "M48 102L49 43Q49 33 59 39L94 65M106 65L142 39Q152 34 152 45L153 105";
  return `<svg aria-hidden="true" class="pet" viewBox="0 0 200 190" aria-label="${kind === "rabbit" ? "白兔" : "橘猫"}">
 ${aura(level)}
 <ellipse cx="100" cy="170" rx="76" ry="10" fill="#326651" opacity=".14"/>
 <g stroke="#49392e" stroke-width="4" stroke-linecap="round" fill="${kind === "rabbit" ? "#fffcf1" : "#ffbc68"}">
 <path d="M138 154Q178 172 177 132Q168 120 160 141L136 136Z"/>
 ${layer(wear.back)}
 <rect x="55" y="100" width="90" height="70" rx="32"/>
 <ellipse cx="100" cy="148" rx="26" ry="21" fill="#fff4db" stroke="none"/>
 <path d="M72 159v9m56-9v9"/>
 <path d="${ears}"/>
 <path d="M67 67Q100 52 133 67M152 78Q180 138 100 136Q20 138 48 78" />
 <ellipse cx="100" cy="99" rx="54" ry="36" stroke="none"/>
 <path d="M74 95v5m52-5v5m-34 10q4 6 8 0q4 6 8 0" stroke-width="5" fill="none"/>
 <path d="M60 109h8m64 0h8" stroke="#f28e7b" stroke-width="7"/>
 ${layer(wear.neck)}${layer(wear.head)}
 </g></svg>`;
}
function form(id, html, label) {
  return `<form id="${id}">${html}<button>${label}</button></form>`;
}
const field = (label, name, type = "text", v = "", attrs = "") =>
  `<label>${label}<input required name="${name}" type="${type}" value="${esc(v)}" ${attrs}></label>`;
function popup(t, body) {
  modal.innerHTML =
    btn("关闭", "close", "plain right") + "<h2>" + t + "</h2>" + body;
  modal.showModal();
}
function taskForm(t = {}) {
  return form(
    "task",
    field(
      "任务名称",
      "title",
      "text",
      t.title,
      'maxlength="60" placeholder="整理类图笔记"',
    ) +
      field(
        "计划时长（分钟）",
        "minutes",
        "number",
        t.minutes || 25,
        'min="1" max="180"',
      ) +
      `<input type="hidden" name="id" value="${t.id || ""}">`,
    "保存",
  );
}
function pages(a, n, count) {
  return (
    (n > 1 ? btn("上一页", a + ":" + (n - 1), "soft") : "") +
    (count > n * 20 ? btn("下一页", a + ":" + (n + 1), "soft") : "")
  );
}
function home() {
  const s = state.current,
    t = state.tasks.find((x) => x.id === s?.task);
  const head = s
    ? `<small>${s.paused ? "已暂停" : "正在专注"} · ${esc(s.title)} · 计划 ${s.limit / 60} 分钟</small><h1 id="clock"></h1>${controls(s)}${btn("结束专注", "end:" + s.id, "dark")}`
    : `<small>${esc(state.room)} · ${state.admin ? "管理员" : state.leader ? "负责人" : state.host ? "挑战发起者" : "学习者"}　/　${esc(state.name)}</small><h1>今天想学什么？</h1>${state.trial?(state.tasks.some(t=>t.status==="ready")?"":btn("＋ 一分钟练习","practice")):btn("＋ 新建任务", "new")}`;
  return `<section class="hero"><div>${head}</div>${pet()}</section>${summary()}
 <section><h2>学习任务</h2>${
   state.tasks
     .map(
       (
         x,
       ) => `<article><i class="${x.status}"></i><div><strong>${esc(x.title)}</strong><small>${x.minutes} 分钟 · ${{ ready: "待开始", active: s?.paused ? "已暂停" : "专注中", done: "已完成" }[x.status]}</small></div>
 <aside>${x.status === "ready" ? (state.trial?"":btn("编辑", "edit:" + x.id, "plain")) + (s ? "" : btn("开始", "start:" + x.id)) : ""}${state.trial?"":more(x)}</aside></article>`,
     )
     .join("") || "<p>还没有任务。点“新建任务”设置学习时长。</p>"
 }${pages("tasks", taskPage, state.count)}</section>`;
}
function tick() {
  let s = state?.current;
  if (!s) return;
  let n =
    s.seconds + (s.paused ? 0 : Math.floor((performance.now() - base) / 1000));
  n = Math.min(
    n,
    s.limit || state.tasks.find((t) => t.id === s.task)?.minutes * 60 || 0,
  );
  if (n >= s.limit) tryComplete(s);
  if (!$("#clock")) return;
  $("#clock").textContent =
    String(Math.floor(n / 60)).padStart(2, 0) +
    ":" +
    String(n % 60).padStart(2, 0);
  remind(s, n);
}
setInterval(tick, 300);
let retryAt = 0;
const completed = $("#completed");
completed.querySelector("button").onclick=()=>completed.close();
async function tryComplete(s) {
  if (busy || modal.open || completed.open || document.hidden ||
      !navigator.onLine || performance.now() < retryAt) return;
  busy = true;
  main.setAttribute("aria-busy","true");
  try {
    const result = await api("sessions/" + s.id + "/complete", {});
    if (result.current) {
      state.current = result.current;
      base = performance.now();
      if (tab === "今天") draw();
      return;
    }
    if (!result.success) return await refresh();
    state.current=null;
    const upgraded=result.level>state.growth.level;
    state.growth.level=result.level;
    completed.querySelector("strong").textContent=s.title;
    completed.querySelector("p").textContent=success(result)+(upgraded?`伙伴升到 ${result.level} 级了！`:"");
    completed.querySelector(".portrait").innerHTML=pet();
    completed.showModal();
    if (!editingChallenge() && !document.querySelector("#range:focus-within")) await refresh();
  } catch (error) {
    retryAt = performance.now()+5000;
    note(error.message);
    if (!completed.open && navigator.onLine) await refresh().catch(()=>{});
  } finally {
    busy=false;
    main.removeAttribute("aria-busy");
  }
}
function draw() {
  $("#user").innerHTML = state ? (state.admin ? '<a href="/manage">管理后台</a>' : "")+'<a href="/class">班级</a>'+(state.trial?'<span class="trial-tag">共享试用</span>':'<a href="/account">账号</a>')+' '+btn("退出登录", "logout", "plain") : "";
  $("#nav").innerHTML = state?.pet
    ? tabs
        .map((k) =>
          btn(
            k === "通知" && state.unread ? k + " · " + state.unread : k,
            "tab:" + k,
            tab === k ? "chosen" : "plain",
          ),
        )
        .join("")
    : "";
  if (!state)
    main.innerHTML = `<section class="login"><div class="sky">${pet("cat")}</div><h2>登录小栖</h2>${form("login", field("账号", "username") + field("密码", "password", "password"), "登录")}<a class="below" href="/register">注册账号</a></section>`;
  else if (!state.pet)
    main.innerHTML = `<section><h1>选择学习伙伴</h1><p>选定后不能更换。</p><div class="choice">${btn(pet("cat") + "橘猫", "pick:cat", "soft")}${btn(pet("rabbit") + "白兔", "pick:rabbit", "soft")}</div></section>`;
  else main.innerHTML = tab === "今天" ? home() : page();
  tick();
}
async function refresh() {
  state = await api("me");
  if (!state) tab = "今天";
  if (state?.pet) state.skin = readSkin(state.skinKey);
  base = performance.now();
  if (state && tab === "今天") {
    const t = await api("tasks?page=" + taskPage);
    state.tasks = t.items;
    state.count = t.count;
  }
  if (state && tab === "通知")
    notices = await api("me/notices?page=" + noticePage);
  if (state && tab === "统计") report = await api("me/week?offset="+weekOffset);
  if (state && tab === "统计") stats = await api("me/stats" + (period || "?") + (period ? "&" : "") + "detail=1");
  if (state && tab === "挑战") {
    challenges = (await api("challenges")).items;
    for (const c of challenges)
      if (c.joined && !c.disabled)
        Object.assign(c, await api("challenges/" + c.id + "/board"));
  }
  if (state && tab === "伙伴")
    ledger = await api("me/rewards?page=" + ledgerPage);
  draw();
  if (state && new URLSearchParams(location.search).has("resume")) {
    if (!state.current) note("没有正在计时或已暂停的任务。新建任务后，点“开始”就能计时。");
    history.replaceState(null, "", "/");
  }
}
async function run(fn) {
  if (busy) return;
  busy = true;
  main.setAttribute("aria-busy", "true");
  try {
    await fn();
    modal.close();
    await refresh();
  } catch (e) {
    if (modal.open) {
      modal.querySelector(".error")?.remove();
      modal.insertAdjacentHTML(
        "beforeend",
        '<p class="error">' + esc(e.message) + "</p>",
      );
    } else note(e.message);
  } finally {
    busy = false;
    main.removeAttribute("aria-busy");
  }
}
document.addEventListener(
  "invalid",
  (e) => {
    const input = e.target;
    const label = input.closest("label")?.textContent || "内容";
    const hint = input.validity.valueMissing
      ? "请填写" + label + "。"
      : input.type === "number"
        ? label + "应为 " + input.min + " 至 " + input.max + " 的整数。"
        : "请检查" + label + "的格式。";
    input.setCustomValidity(hint);
  },
  true,
);
document.addEventListener("input", (e) => {
  if (e.target.setCustomValidity) e.target.setCustomValidity("");
});
document.addEventListener("submit", (e) => {
  e.preventDefault();
  const d = Object.fromEntries(new FormData(e.target)),
    id = e.target.getAttribute("id");
  run(async () => {
    if (id === "login") await api("auth/login", d);
    else if (id === "task")
      await api(
        "tasks" + (d.id ? "/" + d.id : ""),
        { title: d.title, minutes: Number(d.minutes) },
        d.id ? "PATCH" : "POST",
      );
    else await submitExtra(id, d);
  });
});
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-do]");
  if (!el) return;
  const [a, id] = el.dataset.do.split(":");
  $("#toast").hidden = true;
  if (a === "close") return modal.close();
  if (a === "tab") {
    if (busy) return;
    window.scrollTo(0,0);
    tab = id;
    return run(async () => {});
  }
  if (a === "album" || a === "import") {
    if (busy) return;
    modal.classList.toggle("album",a==="album");
    if (a==="album") popup("宠物图鉴", album(state, pet, btn));
    else {
      popup("导入外观",importView(pet()));
      importer(modal,state,pet,skin=>{
        state.skin=skin;
        modal.close();
        draw();
      });
    }
    return;
  }
  if (a === "restore") {
    if (confirm("恢复原貌会移除这个浏览器中当前账号的自定义图片。确定恢复吗？")) {
      try { localStorage.removeItem(state.skinKey); }
      catch { return note("浏览器无法移除图片，请检查网站权限。"); }
      state.skin="";
      modal.close();
      draw();
    }
    return;
  }
  if (a === "day") {
    activeDay=Number(id);
    $(".weekly").outerHTML=weekly(report,weekOffset,activeDay,esc,duration);
    $(".bars [aria-pressed=true]").focus({preventScroll:true});
    return;
  }
  if (a === "goal")
    return popup(
      "每日目标",
      form(
        "goal",
        field(
          "分钟",
          "minutes",
          "number",
          state.today.goal,
          'min="1" max="480"',
        ),
        "保存",
      ),
    );
  if (a === "new" || a === "edit")
    return popup(
      a === "new" ? "新建任务" : "编辑任务",
      taskForm(state.tasks.find((t) => t.id == id)),
    );
  run(async () => {
    if (a === "logout") {
      await api("auth/logout", {});
      tab = "今天";
      taskPage = ledgerPage = noticePage = 1;
      period = "";
      weekOffset=0;activeDay=null;
    } else if (a === "pick") await api("me/pet", { kind: id }, "PUT");
    else if (a === "start") await api("tasks/" + id + "/sessions", {});
    else if (["pause", "resume", "end"].includes(a)) {
      if (
        a === "end" &&
        !confirm(
          state.current.seconds +
            (state.current.paused
              ? 0
              : Math.floor((performance.now() - base) / 1000)) <
            state.current.limit
            ? "还没到计划时长。现在结束，本次不计入统计，也不会发放奖励。确定结束吗？"
            : "已到计划时长。结束专注并领取奖励吗？",
        )
      )
        return;
      const r = await api("sessions/" + id + "/" + a, {
        version: state.current.version,
      });
      if (a === "end")
        note(
          r.success
            ? success(r)
            : "本次专注 " +
                duration(r.seconds) +
                "，未达到计划时长。可以重新开始。",
        );
    } else await action(a, id, el);
  });
});
const tabs = ["今天", "伙伴", "挑战", "统计", "通知"];

const stamp = (d) =>
  new Date(d).toLocaleString("zh-CN", {
    timeZone: "Asia/Shanghai",
    hour12: false,
  });
let weekOffset=0,activeDay=null,report;
modal.addEventListener("close",()=>{if (!modal.open) modal.classList.remove("album");});
let ledger,
  ledgerPage = 1;
let challenges = [],
  stats,
  notices,
  period = "",
  taskPage = 1,
  noticePage = 1;
function duration(n) {
  if (n === 0) return "0 分钟";
  const minutes = Math.floor(n / 60),
    seconds = n % 60;
  return [minutes ? minutes + " 分钟" : "", seconds ? seconds + " 秒" : ""]
    .filter(Boolean)
    .join(" ");
}
function summary() {
  const d = state.today;
  return `<section class="row"><div>今日专注　<strong>${duration(d.seconds)}</strong><small>目标 ${d.goal} 分钟 · 已完成 ${d.completed} 项</small></div><progress max="${d.goal * 60}" value="${d.seconds}"></progress>${state.trial?"":btn("调整目标", "goal", "soft")}</section>`;
}
function remind(s, n) {
  const key = "break-" + s.id + "-" + s.version;
  if (
    !s.paused &&
    state.remind &&
    s.continuous + Math.floor((performance.now() - base) / 1000) >= 1500 &&
    n < s.limit &&
    !localStorage.getItem(key)
  ) {
    localStorage.setItem(key, "1");
    note("已连续专注 25 分钟。休息时记得暂停计时。");
  }
}
function editingChallenge() {
  return Array.from(document.querySelectorAll("#publish input:not(:disabled)")).some(x=>x.type==="checkbox"?x.checked:x.value);
}
function sync() {
  if (busy || !state || document.hidden || modal.open || completed.open || !navigator.onLine) return;
  if (tab !== "今天" && tab !== "挑战" && tab !== "伙伴") return;
  if (document.querySelector("main input:focus,main form:focus-within") ||
      editingChallenge()) return;
  run(async () => {});
}
window.addEventListener("online",sync);
document.addEventListener("visibilitychange",sync);
setInterval(sync, 15000);
async function submitExtra(id, d) {
  if (id === "goal")
    await api("me/goals/today", { minutes: Number(d.minutes) }, "PUT");
  if (id === "range") {
    if (d.from > d.to) throw Error("结束日期不能早于开始日期。");
    if ((Date.parse(d.to) - Date.parse(d.from)) / 86400000 >= 366)
      throw Error("一次最多查询 366 天，请缩短日期范围。");
    period = "?from=" + d.from + "&to=" + d.to;
  }
  if (id === "publish")
    await api("challenges", {
      title: d.title,
      begin: d.begin + ":00+08:00",
      finish: d.finish + ":00+08:00",
      teamGoal: d.team ? Number(d.target) : null,
    });
}
async function action(a, id, el) {
  if (a === "week") {
    weekOffset=Number(id);
    activeDay=null;
  }
  if (a==="practice") {
    await api("tasks",{title:"一分钟练习",minutes:1});
    taskPage=1;
  }
  if (a === "pref")
    await api("me/preferences", { remind: !state.remind }, "PUT");
  if (a === "read") await api("me/notices/" + id + "/read", {}, "PUT");
  if (a === "tasks") taskPage = Number(id);
  if (a === "notices") noticePage = Number(id);
  if (a === "delete") {
    const task = state.tasks.find((t) => t.id == id);
    const p = await api("tasks/" + id + "/deletion-preview");
    if (p.deleted) return note("这项任务已删除。");
    if (
      confirm(
        task.status === "done"
          ? `确定删除“${task.title}”吗？删除后还剩 ${p.after.xp} 点经验和 ${p.after.balance} 颗可用星星。${p.after.debt ? "下次获得奖励时，将先抵扣 " + p.after.debt + " 星。" : ""}已兑换的装扮会保留。`
          : `确定删除“${task.title}”吗？删除后无法恢复。`,
      )
    )
      await api("tasks/" + id, { expected: p.current }, "DELETE");
  }
  let path = "challenges/" + id + "/";
  if (a === "join") await api(path + "me", {}, "PUT");
  if (a === "leave" && confirm("退出后不能再参加本期挑战。确定退出吗？"))
    await api(path + "me", {}, "DELETE");
  if (a === "show" || a === "hide")
    await api(path + "visibility", { visible: a === "show" }, "PUT");
  if (a === "stop" && confirm("关闭后将停止报名和计分。确定关闭吗？"))
    await api(path + "close", {});
  if (a === "disable") {
    const reason = prompt(
      "停用后成员将无法查看榜单。请填写停用原因（最多 200 字）。",
    );
    if (reason !== null && !reason.trim()) throw Error("请填写停用原因。");
    if (reason) await api("admin/" + path + "disable", { reason });
  }
  if (
    a === "buy" &&
    confirm("用 " + state.prices[id] + " 星兑换" + state.labels[id] + "吗？")
  )
    await api("me/purchases", { item: id });
  if (a === "wear" || a === "remove") await api("me/outfit", {item:id, remove:a==="remove"}, "PUT");
  if (a === "ledger") ledgerPage = Number(id);
}
function page() {
  if (tab === "统计")
    return `${weekly(report,weekOffset,activeDay,esc,duration)}<section><h2>学习记录</h2>${form("range", field("开始日期", "from", "date", stats.days[0].day) + field("结束日期", "to", "date", stats.days.at(-1).day), "查询")}<p>共专注 ${duration(stats.total)}</p>${stats.days.map((d) => `<article><div>${d.day}<small>目标 ${d.goal} 分钟</small>${d.tasks ? `<details><summary>任务明细</summary>${d.tasks.map(t=>`<p>${esc(t.title)} · ${duration(t.seconds)}</p>`).join("")}</details>` : ""}</div>${duration(d.seconds)} · 完成 ${d.completed} 项</article>`).join("")}</section>`;
  if (tab === "通知")
    return `<section>${state.trial?"":btn((state.remind ? "关闭" : "开启") + "休息提示", "pref", "right soft")}<h2>通知 · ${notices.unread} 条未读</h2><p>开启后，连续专注 25 分钟会收到休息提示。</p>${notices.items.map((n) => `<article><div>${esc(n.text)}<small>${stamp(n.created)}</small></div>${n.read ? "已读" : btn("标为已读", "read:" + n.id)}</article>`).join("") || "暂无通知"}${pages("notices", noticePage, notices.count)}</section>`;
  if (tab === "挑战")
    return (
      (state.host && !state.trial
        ? "<section><h2>发起班级挑战</h2>" +
          form(
            "publish",
            field("主题", "title") +
              field("开始时间（北京时间）", "begin", "datetime-local") +
              field("截止时间（北京时间）", "finish", "datetime-local") +
              '<label class="team-check"><input name="team" type="checkbox">组队挑战</label><label hidden id="team-goal">全队目标（项）<input type="number" name="target" disabled min="1" max="999" value="10" required></label>',
            "发布",
          ) +
          "</section>"
        : "") +
      `<div class="row event-heading"><h2>班级挑战</h2><span class="hint"><button type="button" aria-label="排行榜说明" aria-describedby="privacy">?</button><span role="tooltip" id="privacy">排行榜不公开姓名</span></span></div>` +
      challenges.map(c=>challengeView(c,state.admin,btn,esc,stamp,state.trial)).join("") +
      (challenges.length ? "" : `<section>${state.classId?"本班暂无挑战。":'<a href="/class">加入班级</a>后就能参加挑战。'}</section>`)
    );
  const g = state.growth;
  if (tab === "伙伴")
    return `<section class="hero"><div><small>${phase(g.level)} · 等级 ${g.level} · ${g.xp} 点经验</small><h1>可用 ${g.balance} 星</h1><progress aria-label="升级进度" max="50" value="${g.xp%50}"></progress><small>还差 ${50-g.xp%50} 点经验${[1,3].includes(g.level)?"进入「"+phase(g.level+1)+"」":"升级"}</small>${g.debt ? `<small>待抵扣 ${g.debt} 星，今后从奖励中扣回。</small>` : ""}</div>${pet()}</section>
 <div class="studio-tools">${btn("宠物图鉴","album","soft")}${btn("导入外观","import","soft")}</div>
 <section><h2>衣橱</h2><div class="closet">${wardrobeView(state,btn)}</div></section>
 <section><h2>奖励明细</h2>${ledger.items.map((x) => `<article><div>#${x.id}　${x.item ? "兑换" + state.labels[x.item] : x.original_id ? "撤回奖励 #" + x.original_id : x.task_id ? "任务 #" + x.task_id : "额外奖励"}<small>${stamp(x.created)}</small></div>${x.xp ? x.xp + " 点经验　" : ""}${x.stars > 0 ? "+" : ""}${x.stars} 星</article>`).join("") || "完成第一项任务后，可以在这里核对奖励。"}${ledgerPage > 1 ? btn("上一页", "ledger:" + (ledgerPage - 1)) : ""}${ledger.count > ledgerPage * 20 ? btn("下一页", "ledger:" + (ledgerPage + 1)) : ""}</section>`;
}
const controls = (s) =>
    btn(s.paused ? "继续" : "暂停", (s.paused ? "resume:" : "pause:") + s.id),
  more = (x) =>
    x.status !== "active" ? btn("删除", "delete:" + x.id, "plain") : "",
  success = (r) =>
    "已专注 " +
    duration(r.seconds) +
    "，获得 " +
    r.xp +
    " 点经验和 " +
    r.stars +
    " 星。";
document.addEventListener("change",e=>{
  if (e.target.name==="team") {
    $("#team-goal").hidden=!e.target.checked;
    $("#team-goal input").disabled=!e.target.checked;
  }
});
document.addEventListener("click",e=>{
  const hint=e.target.closest(".hint button");
  if (hint) hint.focus();
});
document.addEventListener("keydown",e=>{
  if(e.key==="Escape" && e.target.closest(".hint")) e.target.blur();
});
run(async()=>{});
