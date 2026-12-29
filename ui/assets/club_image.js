// Reuse the locked public artwork. An unavailable portrait must not block export.
window.clubImage = async function(report, avatarOf) {
  let photos = [];
  if (window.clubAvatars && avatarOf) {
    const load = [report.judge, ...report.players.map(p => p.name)].map(name =>
      window.clubAvatars.crop(avatarOf(name)).catch(() => null));
    photos = await Promise.race([Promise.all(load), new Promise(resolve => setTimeout(() => resolve([]), 1500))]);
  }
  const cv=document.createElement('canvas'), ctx=cv.getContext('2d');
  function portrait(photo, x, y) {
    if (!photo) return;
    ctx.save();
    ctx.beginPath();ctx.arc(x+19,y+19,19,0,Math.PI*2);ctx.clip();
    ctx.drawImage(...photo,x,y,38,38);
    ctx.restore();
  }
  const font='24px "PingFang SC","Microsoft YaHei",sans-serif';
  ctx.font=font;
  const lines=[];
  for(const item of report.timeline) {
    let text='◆  ';
    for(const c of item) {
      if(ctx.measureText(text+c).width>636) {lines.push(text);text='    ';}
      text+=c;
    }
    lines.push(text);
  }
  const sheets=Math.max(1,Math.ceil(lines.length/72));
  const dialog=document.createElement('dialog');
  dialog.style.cssText='width:min(96%,480px);padding:12px;background:#102431;color:#ffebc5;border:1px solid #a58351;border-radius:14px;max-height:90vh;overflow:auto';
  const close=document.createElement('button');
  close.textContent='关闭长图  ×';
  close.onclick=()=>dialog.close();
  dialog.append(close);
  dialog.onclose=()=>dialog.remove();
  for(let page=0;page<sheets;page++) {
    const part=lines.slice(page*72,(page+1)*72);
    cv.width=720;cv.height=740+part.length*40;
    const bg=ctx.createLinearGradient(0,0,550,760);
    bg.addColorStop(0,'#204758');bg.addColorStop(1,'#081723');
    ctx.fillStyle=bg;ctx.fillRect(0,0,720,cv.height);
    function text(v,x,y,f=font,col='#ebf4f6',width=640){
      ctx.fillStyle=col;ctx.font=f;ctx.fillText(v,x,y,width);
    }
    text('硅 基 狼 村    /    真 人 法 官    ·    '+report.board,38,60,font,'#edca8f');
    text(report.winner+'阵营获胜',38,139,'bold 52px serif','#ffedca');
    portrait(photos[0],40,164);
    text('法官  '+report.judge,photos[0]?88:40,192,font,'#b7ced6',448);
    ctx.fillStyle='#ffdf9f';ctx.beginPath();ctx.arc(604,113,56,0,Math.PI*2);ctx.fill();
    ctx.fillStyle='#183544';ctx.beginPath();ctx.arc(582,98,51,0,Math.PI*2);ctx.fill();
    report.players.forEach(({name,role},i)=>{
      const x=38+(i%2)*330,y=225+Math.floor(i/2)*60;
      ctx.fillStyle='#193545';ctx.fillRect(x,y,312,54);
      text(String(i+1).padStart(2,'0'),x+12,y+35,font,'#e9c27b');
      const photo=photos[i+1];
      portrait(photo,x+48,y+8);
      text(name,x+(photo?94:56),y+35,font,'#f0f6f4',photo?124:162);
      text(role,x+224,y+35,font,['狼人','机械狼','白狼王'].includes(role)?'#f9aca1':'#99dcce',80);
    });
    text('对局时间线',40,636,'bold 28px serif','#edca8f');
    part.forEach((line,i)=>text(line,40,687+40*i));
    text('SWV    /    '+report.event_id+'     ·     '+(page+1)+' / '+sheets,40,cv.height-27,'18px sans-serif','#9fb0bc');
    const link=document.createElement('a'),img=new Image();
    link.href=img.src=cv.toDataURL('image/png');
    link.download='狼村战报-'+report.event_id+'-'+(page+1)+'.png';
    link.textContent='下载第 '+(page+1)+' 张 · 手机可长按保存';
    link.style.cssText='display:block;color:#ffdf9f;margin:10px 0';
    img.style.cssText='display:block;width:100%;margin:8px 0';
    img.alt='终局战报 '+(page+1);
    link.append(img);dialog.append(link);
  }
  document.body.append(dialog);dialog.showModal();
};
