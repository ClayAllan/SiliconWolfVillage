// The reader gets only public rule definitions. Navigation stays on the device.
export default function ({parentElement, data, setTriggerValue}) {
  if (ArrayBuffer.isView(data) || data instanceof ArrayBuffer) data = JSON.parse(new TextDecoder().decode(data));
  const root = parentElement.querySelector(".cg");
  const {presets, skills, learn, practice} = data;
  const browse = presets.length > 1;
  const state = root.reader ??= {size:12, board:null, tab:"概览"};
  const s = state;
  setPortraitSheet(root, "--art", data.atlas, data.fallback);
  if (data.extraAtlas) setPortraitSheet(root, "--extra-art", data.extraAtlas, data.extraFallback);
  if (data.sheets) data.sheets.forEach(({url, fallback}, i) => setPortraitSheet(root, "--sheet-" + i, url, fallback));
  const lead = p => p.mech ? "机械狼" : p.roles["魔术师"] ? "魔术师" : p.roles["摄梦人"] ? "摄梦人" :
    p.roles["狼美人"] ? "狼美人" : p.roles["石像鬼"] ? "石像鬼" : p.roles["白痴"] ? "白痴" :
    p.roles["守墓人"] ? "守墓人" : p.roles["白狼王"] ? "白狼王" : !p.roles["猎人"] ? "守卫" : "预言家";
  const isWolf = r => ["狼人","机械狼","白狼王","狼美人","石像鬼"].includes(r);
  function el(type, cls, text) {
    const item = document.createElement(type);
    if (cls) item.className = cls;
    if (text) item.textContent = text;
    return item;
  }
  function button(label, cls, action, selected) {
    const b = el("button", cls, label);
    b.type = "button";
    if (selected !== undefined) b.setAttribute("aria-pressed", String(selected));
    b.onclick = action;
    return b;
  }
  function art(role) {
    const raw = skills[role].index;
    const index = raw % 8;
    const a = el("span","art");
    a.setAttribute("aria-hidden","true");
    const sheet = Math.floor(raw / 8);
    if (data.sheets && sheet > 0) a.style.backgroundImage = "var(--sheet-" + sheet + ")";
    else if (raw >= 8) a.style.backgroundImage = "var(--extra-art)";
    a.style.backgroundPosition = ((index % 4) * 100 / 3) + "% " + Math.floor(index / 4) * 100 + "%";
    return a;
  }
  function section(parent, title, text) {
    const box = el("div", "note");
    box.append(el("b", "", title), el("p", "", text));
    parent.append(box);
  }
  function change(values, focus) {
    Object.assign(s, values);
    draw();
    if (focus) root.querySelector(focus)?.focus({preventScroll:true});
  }
  function draw() {
    const page = el("div","book");
    if (browse) {
      const sizes = el("div","sizes");
      for (const size of [...new Set(presets.map(v => v.size))].sort((a,b) => a-b)) {
        sizes.append(button(size+" 人","",()=>change({size, board:presets.some(v=>v.size===size && v.board===s.board) ? s.board : null,
          role:null, learned:null},'.sizes [aria-pressed=true]'),s.size===size));
      }
      page.append(sizes);
    }
    const items = browse ? presets.filter(v=>v.size===s.size) : presets;
    const p = items.find(v=>v.board===s.board) || items[0];
    const names = Object.keys(p.roles);
    const gods = p.size - p.wolves - p.roles["平民"];
    const badges = el("div","badges");
    const banner = el("div", "banner");
    if (items.length>1) {
      const boards = el("div","boards");
      for (const v of items) {
        const b = button("", "", ()=>change({board:v.board, role:null, learned:null},'.boards [aria-pressed=true]'),p===v);
        b.setAttribute("aria-label",v.name);
        b.append(art(lead(v)),el("b","",v.name));
        boards.append(b);
      }
      page.append(boards);
    }
    const intro = el("div","intro");
    intro.append(el("small","",p.size+" 人  /  "+ (browse?"默认":"本局")+(p.election?"有警长竞选":"无警长竞选")),
      el("h2","",p.name+(p.trial?" · 试玩":"")),el("div","counts",p.wolves+" 狼　"+gods+" 神　"+p.roles["平民"]+" 民"));
    banner.append(art(lead(p)),intro);
    page.append(banner);
    const dualLabel = p.dualRole ? p.dualRole + "双边" : "守卫双边";
    for (const tag of p.tags.slice(0, (p.dual || p.dualRole) ? 3 : 2)) badges.append(el("span", tag === dualLabel ? "em" : "", tag));
    page.append(badges);
    const tabs=el("div","tabs");
    for (const tab of ["概览","身份","流程","问答"]) {
      tabs.append(button(tab, "", ()=>change({tab,role:null,learned:null},'.tabs [aria-pressed=true]'),s.tab===tab));
    }
    page.append(tabs);
    const content=el("div","content");
    const roles = el("div","portraits");
    const selected = s.role && names.includes(s.role) ? s.role : lead(p);
    const ordered = names.filter(r=>r!=="平民").concat("平民");
    for (const r of ordered) {
      const tone = isWolf(r)?"wolf":r==="平民"?"villager":"god";
      const b = button("",tone,()=>change({role:r,tab:"身份",learned:null},'.portraits [aria-pressed=true]'),
                       s.tab==="身份" ? r===selected : undefined);
      b.setAttribute("aria-label","查看"+r);
      b.append(art(r),el("span","",r));
      if (p.roles[r]>1) b.append(el("small","","×"+p.roles[r]));
      roles.append(b);
    }
    if (s.tab==="概览") {
      content.append(el("p","lead",p.mech?"机械狼单独行动。通灵师能验出具体身份，机械狼学习后会伪装成学到的身份。":
        p.roles["石像鬼"]?"石像鬼不进狼窝、不可自爆，每夜查验具体身份；普狼全灭后接替狼刀。守墓人每夜确认昨日放逐阵营。":
        p.roles["狼美人"]?"狼美人随狼队刀人后单独魅惑一人，非骑士决斗死亡时对方殉情。骑士可在白天讨论阶段翻牌决斗一次。":
        p.roles["摄梦人"]?"摄梦人每晚选一人梦游免疫夜伤，连梦两晚则梦死，摄梦人夜死则梦游者殉情。白狼王可在讨论期自爆带人。":
        p.roles["魔术师"]?"魔术师每晚最先睁眼交换两人号码牌，当夜狼刀、药剂与查验互换生效。白狼王可在讨论期自爆带人。":
        p.roles["白痴"]?"白痴被投票放逐时翻牌免死并失去投票权，保留白天发言权。夜间吃刀、中毒或中枪正常出局。":
        p.roles["白狼王"]?"白狼王与普狼共同落刀。竞选只能普通自爆，公布死讯后在讨论或放逐 PK 发言时可自爆带人。"+(p.roles["守墓人"]?"守墓人每夜确认昨日放逐结果。":""):
        "预言家查阵营，女巫掌握解药和毒药。"+(p.roles["猎人"]?"猎人出局时可能开枪。":"")+(p.roles["守卫"]?"守卫每晚可守护一人。":"")));
      content.append(roles);
      section(content, (p.dual || p.dualRole) ? "本群房规 · " + dualLabel : "胜负 · 屠边局", p.win);
      if(p.mech) section(content,"试行规则","机械狼暂定不能自爆。破盾刀须另选目标，穿守护、不穿解药。");
    } else if (s.tab==="身份") {
      content.append(roles);
      const bio=el("div","bio");
      const side=isWolf(selected)?"狼人阵营":selected==="平民"?"好人 · 平民":"好人 · 神职";
      const desc=el("div");
      desc.append(el("small","",side),el("h3","",selected));
      bio.append(art(selected),desc);
      content.append(bio,el("p","",skills[selected].text));
      if (selected === (p.dualRole || (p.dual ? "守卫" : ""))) section(content,"本群房规 · 双边","真" + selected + "计入两边。只剩" + selected + "一名好人时仍继续游戏。");
      if (selected==="机械狼") {
        const targets=ordered.filter(r=>r!=="机械狼");
        const target=targets.includes(s.learned)?s.learned:"狼人";
        const buttons=el("div","learn");
        content.append(el("b","label","学到谁？"));
        for(const r of targets) buttons.append(button(r,"",()=>change({learned:r},'.learn [aria-pressed=true]'),target===r));
        content.append(buttons);
        section(content,"学"+target,learn[target]);
        content.append(el("p","muted","猎人当晚生效，其余主动技能从下一夜开始。原玩家保留能力，机械狼始终属于狼队。"));
      }
    } else if (s.tab==="流程") {
      section(content,"01　首夜与后续夜晚",p.order.join(" → "));
      content.append(el("p","muted","闭眼后放下手机，等下一道口令。已出局的角色也保留口令。"+
        (p.mech?"机械狼每晚单独验枪，避免泄露学习结果。":"")));
      if(p.election) {
        section(content,"02　竞选与死讯","先竞选再报死讯。无人或全员上警，警徽流失。一人上警直接当选。警长放逐票计 1.5 票。"+p.badge);
        section(content,"竞选时自爆","自爆者先留遗言，再公布昨夜死讯，处理"+(p.roles["猎人"]?"猎人技能与":"")+"首夜遗言。满足胜负条件先结算。");
      } else {
        section(content,"02　公布死讯","天亮直接报出局座号或平安夜。首夜出局者有遗言。");
        if (browse) section(content,"可选 · 警长竞选","手动开启时先竞选，再报死讯。"+p.badge);
      }
      section(content,"03　发言与放逐","放逐平票先由平票者依次发言，其余存活玩家复投。再平或全员弃票，无人出局。");
      if (p.roles["白狼王"]) section(content,"白狼王带人","竞选时只能普通自爆。公布死讯后，在允许的讨论窗口选目标并再次确认。若最后一狼自爆，好人已胜，不再带人。");
      if (p.roles["骑士"]) section(content,"骑士决斗","公布昨夜死讯后的讨论阶段可发动一次决斗。中狼则狼直接出局、废除狼美人殉情并立刻入夜；中好人则骑士以死谢罪，白天继续。");
      if (p.roles["白痴"]) section(content,"白痴翻牌","被投票放逐时翻牌免死、保留发言权，失去投票权与原警徽，之后不能再被投票放逐。");
      section(content,"自爆时机","普狼可在允许的白天发言阶段打断他人，包括放逐 PK。投票、遗言和处理死亡技能时不能自爆。");
    } else {
      for (const [q,a] of p.qa) {
        const row=el("details");
        row.append(el("summary","",q),el("p","",a));
        content.append(row);
      }
    }
    page.append(content);
    if (practice) {
      const role=s.tab==="身份"?selected:null;
      page.append(button(role?"体验"+role:"体验这套板子","launch",()=>{
        setTriggerValue("practice",{size:p.size,board:p.board,role});
      }));
    }
    root.replaceChildren(page);
  }
  draw();
}
