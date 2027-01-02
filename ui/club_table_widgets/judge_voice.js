// This bridge consumes the public phase only. The judge's notes, cards and
// decisions never enter the player, including in the self-contained download.
const script = {
  guard:["guard", "守卫请睁眼，选择守护对象。"],
  magician:["magician", "魔术师请睁眼，选择交换两名玩家或不交换。"],
  dreamer:["dreamer", "摄梦人请睁眼，选择今晚的梦游者。"],
  wolf:["wolf", "狼人请睁眼，共同决定袭击目标。"],
  beauty:["beauty", "狼美人请睁眼，选择今晚魅惑的对象。"],
  gargoyle:["gargoyle", "石像鬼请睁眼，确认状态并行动。"],
  witch:["witch", "女巫请睁眼，确认是否使用药剂。"],
  seer:["seer", "预言家请睁眼，选择查验对象。"],
  grave:["grave", "守墓人请睁眼，确认放逐结果。"],
  hunter:["hunter", "猎人请睁眼，查看开枪状态。"],
  mech:["mech", "机械狼请睁眼，确认状态并行动。"],
  medium:["medium", "通灵师请睁眼，选择查验对象并查看结果。"],
  mechCheck:["mechCheck", "机械狼请睁眼，确认开枪状态。"],
  dawn:["dawn", "天亮了，请大家睁眼。"],
};
let player, config, last, lines = [], sync = 0;
function project() {
  if (!last || !config || !player) return;
  const {phase, paused, breakPhase} = last;
  // A device with no local Chinese voice can still play the generic
  // close-eyes clip. Keep its *Off suffix so the gap starts after playback.
  const clips = config.clips;
  const manualClose = clips?.dark && !clips.graveOff &&
    lines.some(line => line.clips.includes("graveOff")) &&
    !window.speechSynthesis?.getVoices().some(v => v.localService && /^zh([-_]|$)/i.test(v.lang));
  player.update({
    ...config, clips:manualClose ? {...clips, graveOff:clips.dark} : clips,
    turn:phase, paused, lines, sync, mechanical:!!last.mechanical,
    night:!!script[phase] && phase !== "dawn",
    breakPhase:config.breakDue && paused ? "overdue" : breakPhase,
  }, () => { sync++; project(); });
}
window.clubSound = bank => { config = bank; project(); };
window.addEventListener("club-cue", ({detail}) => {
  const phase = detail.phase;
  if (!player) {
    const root = document.getElementById("judge-audio");
    root.classList.add("table-widget");
    player = mount(root);
  }
  if (phase !== last?.phase) {
    lines = [];
    const prior = script[last?.phase];
    if (script[phase]) {
      if (prior && last.phase !== "dawn") {
        const close = last.phase === "mechCheck" ? "mechOff" : prior[0] ? prior[0] + "Off" : "";
        lines.push({text:prior[1].split("请")[0] + "请闭眼。", clips:close ? [close] : []});
      } else if (["guard","wolf","magician","dreamer"].includes(phase)) {
        lines.push({text:"天黑请闭眼。", clips:["dark"]});
      }
      lines.push({text:script[phase][1], clips:script[phase][0] ? [script[phase][0]] : []});
    }
  }
  last = detail;
  project();
});
window.addEventListener("pagehide", event => { if (!event.persisted) player?.destroy(); });
