// The three inputs meet in one index. The illuminated exit represents the ranked output.
const canvas = document.getElementById('schematic');
const ctx = canvas.getContext('2d');

function draw() {
  if (!ctx || !canvas.clientWidth || !canvas.clientHeight) return;
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  const ratio = Math.min(devicePixelRatio || 1, 2);
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  const scale = Math.min(width / 500, height / 232);
  ctx.translate((width - 500 * scale) / 2, (height - 232 * scale) / 2);
  ctx.scale(scale, scale);
  function path(points, color, weight = 1, fill = null) {
    ctx.beginPath();
    points.forEach(([x,y], index) => index ? ctx.lineTo(x,y) : ctx.moveTo(x,y));
    if (fill) {ctx.closePath(); ctx.fillStyle = fill; ctx.fill();}
    ctx.strokeStyle = color; ctx.lineWidth = weight; ctx.stroke();
  }
  function dot(x,y,color,r = 3) {
    ctx.fillStyle = color; ctx.beginPath(); ctx.arc(x,y,r,0,Math.PI*2); ctx.fill();
  }
  function label(content,x,y,color) {
    ctx.font = '10px "Geist Mono", Consolas, monospace';
    ctx.fillStyle = color; ctx.fillText(content,x,y);
  }
  for (let x = -15; x < 525; x += 12) {
    for (let y = 1; y < 235; y += 12) dot(x,y,'#3b423e',0.65);
  }
  const inputs = [
    {name:'DOCS', y:55, color:'#91b5cf', end:75},
    {name:'FORUMS', y:112, color:'#a6bc7d', end:111},
    {name:'BLOGS', y:171, color:'#efa271', end:148}
  ];
  for (const {name,y,color,end} of inputs) {
    label(name,14,y-9,color);
    path([[15,y],[91,y],[116,end],[182,end],[205,end+12]],color,1.35);
    dot(15,y,color,2.6);dot(122,end,color,2);
  }
  // Parallel projection of sectioned index plates. Coordinates are in grid units.
  const iso = (u,v,level) => [245 + (u-v)*5.5, 27+(u+v)*2.8+level];
  for (const level of [76,57,38,19,0]) {
    const a=iso(0,0,level), b=iso(16,0,level), c=iso(16,16,level), d=iso(0,16,level);
    const color = level===38 ? '#ec8050' : '#9caa98';
    const lower = ([x,y]) => [x,y+5];
    path([d,c,lower(c),lower(d)],color,1,level===38?'#cd612f':'#384139');
    path([c,b,lower(b),lower(c)],color,1,level===38?'#ab4d28':'#252c27');
    path([a,b,c,d,a],color,1.1,level===38?'#78462f':'#2c352e');
    for(let k=2;k<16;k+=2){
      path([iso(k,0,level),iso(k,16,level)],level===38?'#ae6a45':'#526052',.65);
      path([iso(0,k,level),iso(16,k,level)],level===38?'#ae6a45':'#526052',.65);
    }
  }
  for (const [u,v] of [[3,5],[7,6],[10,9],[13,4],[12,12]]) {
    const corners=[[u,v],[u+1.2,v],[u+1.2,v+1.2],[u,v+1.2]].map(([x,y])=>iso(x,y,0));
    path(corners,'#ffae74',.8,'#f58a51');
  }
  path([[333,111],[353,111],[380,91],[478,91]],'#ff995d',1.8);
  for (const [i,n] of [55,39,25].entries()) {
    const y=105+i*7;path([[405,y],[405+n,y]],i===0?'#ff995d':'#8d785e',2.7);
  }
  label('RANKED HITS',399,80,'#e5d8bc'); dot(478,91,'#ff995d');
  label('SHARED INDEX',209,216,'#bbc2b4');
}
new ResizeObserver(draw).observe(canvas);
document.fonts.ready.then(draw);
