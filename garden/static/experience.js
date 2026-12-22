// 统一使用 200 × 190 的画布。背饰在身体后方，头饰和颈饰在前方。
const parts = {
  bag: '<g fill="#53b9b4"><rect x="29" y="110" width="61" height="53" rx="13"/><path d="M37 132h22v21H37z" fill="#92e2cd"/><path d="M40 140h8"/></g>',
  wings: '<path fill="#b9adf7" d="M64 150Q4 138 13 85Q39 86 66 120M136 150Q196 138 187 85Q161 86 134 120"/>',
  scarf: '<path fill="#ea7244" d="M111 141l39 28 9-17-32-17Z"/><path d="M57 127Q100 140 143 127V142Q100 156 57 142Z" fill="#e97952"/>',
  bow: '<path fill="#dc667b" d="M100 140Q62 110 74 154L100 143Q138 166 126 126Z"/><circle cx="100" cy="141" r="8" fill="#ffbd94"/>',
  hat: '<path d="M58 66Q100 -6 142 66Z" fill="#549878"/><rect x="50" y="60" width="100" height="11" rx="6" fill="#b0ddb5"/><circle cx="100" cy="29" r="8" fill="#fff9d8"/>',
  crown: '<path d="M71 64L60 24 85 39 100 15 115 39 140 24 129 64Z" fill="#ffcf53"/><rect x="68" y="57" width="64" height="10" rx="4" fill="#ffdf85"/><circle cx="100" cy="46" r="6" fill="#f58068"/>',
};
export function layer(key) {
  return key ? `<g data-piece="${key}">${parts[key]}</g>` : "";
}
export const phase = level => level >= 4 ? "星旅" : level >= 2 ? "萌芽" : "初见";
export function aura(level) {
  if (level < 2) return "";
  const star = '<path d="M0 -12Q2 -2 11 0Q2 2 0 12Q-2 2 -11 0Q-2 -2 0 -12Z" fill="#ffe27c" stroke="#c57e28" stroke-width="1.8"/>';
  return `<g class="aura">
    <path fill="#67bd77" stroke="#25674f" stroke-width="2" d="M23 65Q2 63 6 45Q23 47 23 65Q22 38 42 36Q46 57 23 65Z"/>
    <g transform="translate(170 68)">${star}</g>
    ${level>=4?`<g transform="translate(182 43) scale(.7)">${star}</g><g transform="translate(25 91)">${star}</g><ellipse fill="none" stroke="#f3b844" stroke-width="4" cx="100" cy="17" rx="35" ry="10"/>`:""}</g>`;
}
export function wardrobeView(s, btn) {
  const groups = {head:"头饰",neck:"颈饰",back:"背饰"};
  return Object.entries(groups).map(([slot,label])=>`<div class="closet-group"><h3>${label}</h3>${Object.entries(s.labels).filter(([key])=>s.slots[key]===slot).map(([key,name])=>{
    const worn=s.equipped[slot]===key;
    const box={head:"42 0 116 86",neck:"46 111 120 68",back:key==="bag"?"12 94 93 86":"0 60 200 110"}[slot];
    const action=s.owned.includes(key) ? btn(worn?"卸下":"穿戴",(worn?"remove:":"wear:")+key,worn?"soft":"") : btn(s.prices[key]+" 星兑换","buy:"+key,"soft");
    return `<article class="garment ${worn?"on":""}"><svg aria-hidden="true" viewBox="${box}" stroke="#49392e" stroke-width="4" stroke-linejoin="round">${layer(key)}</svg><strong>${name}</strong>${action}</article>`;
  }).join("")}</div>`).join("");
}
function cloud(score,goal) {
  const won=score>=goal;
  return `<div class="team ${won?"won":""}"><svg aria-hidden="true" viewBox="0 0 134 96">
    <path fill="${won?"#ffffff":"#b9b6ed"}" stroke="#545078" stroke-width="3" d="M34 80C0 80 0 40 25 39C23 11 61 1 73 25C95 9 113 32 106 46C135 48 133 81 101 81Z"/>
    <path d="${won?"M41 51q5-10 10 0m21 0q5-10 10 0M56 58q6 11 12 0":"M40 48q6 7 12 0m19 0q6 7 12 0M58 62q4-5 8 0"}" stroke="#433e66" stroke-linecap="round" stroke-width="4" fill="none"/>
    <path d="M32 59h9m41 0h9" stroke="#f09297" stroke-linecap="round" stroke-width="5"/>
    <path fill="#ffc855" d="m113 5 3 10 10 3-10 3-3 10-3-10-10-3 10-3Z"/></svg>
    <div><strong>${won?"已击退瞌睡云":"一起击退瞌睡云"}</strong><small>全队完成 ${score} / ${goal} 项</small><progress aria-label="团队进度" max="${goal}" value="${Math.min(goal,score)}"></progress></div></div>`;
}
function ranking(c) {
  const mine=c.items.find(r=>r.alias===c.myAlias);
  return `<div class="ranking"><div class="row"><strong>排行榜</strong>${mine?`<strong class="place">我的排名 · 第 ${mine.rank} 名</strong>`:""}</div>
    ${c.items.map(r=>`<div class="rank ${r===mine?"mine":""}"><span>第 ${r.rank} 名</span><strong>${r===mine?"我":r.alias}</strong><span>${r.score} 项</span></div>`).join("")||"<small>暂时没有人上榜</small>"}</div>`;
}
export function challengeView(c, admin, btn, esc, stamp, trial) {
  const closed=c.frozen?"班级已停用":c.disabled?"已停用":c.closed?"已关闭":c.ended?"已结束":c.left?"已退出":c.open?"进行中":"尚未开始";
  const allowed=c.joined&&!c.disabled&&!c.frozen&&c.items;
  const join=!trial&&c.open&&c.ownClass&&!c.joined&&!c.left;
  const toggle=allowed||(c.joined&&c.visible)?btn(c.visible?"隐藏":"上榜",(c.visible?"hide:":"show:")+c.id,"soft"):"";
  return `<section class="event">
    <div class="row"><h2>${esc(c.title)}</h2><small>${closed}</small></div>
    <small>${esc(c.room)} · ${stamp(c.begin).slice(0,-3)} 至 ${stamp(c.finish).slice(0,-3)}</small>
    ${c.teamGoal?(allowed?cloud(c.teamScore,c.teamGoal):`<p class="target">组队挑战 · 一起完成 ${c.teamGoal} 项任务</p>`):""}
    <div class="buttons">${join?btn("加入","join:"+c.id):""}${allowed?`<strong>我已完成 ${c.score} 项</strong>`:""}${toggle}
    ${c.joined&&!trial?btn("退出挑战","leave:"+c.id,"plain"):""}
    ${!trial&&c.creator&&!c.frozen&&!c.disabled&&!c.closed?btn("关闭挑战","stop:"+c.id,"plain"):""}
    ${admin&&!c.disabled?btn("停用","disable:"+c.id,"danger"):""}</div>
    ${allowed?ranking(c):""}</section>`;
}
