// Weight ranges of the packaged WOFF2 files that differ from 100–900.
const weights = {
  "dm-sans": "100 1000",
  "eb-garamond": "400 800",
  "figtree": "300 900",
  "ibm-plex-sans": "100 700",
  "instrument-sans": "400 700",
  "instrument-serif": "400",
  "jetbrains-mono": "100 800",
  "latinmodern-math": "400",
  "lora": "400 700",
  "manrope": "200 800",
  "merriweather": "300 900",
  "nunito-sans": "200 1000",
  "oxanium": "200 800",
  "playfair-display": "400 900",
  "source-sans-3": "200 900",
  "space-grotesk": "300 700",
};

async function loadFont(id, family) {
  const response = await fetch("/preview-fonts/" + id + ".woff2");
  if (!response.ok) throw new Error("Could not load font " + id);
  const face = new FontFace(family, await response.arrayBuffer(), {
    weight: weights[id] ?? "100 900",
  });
  await face.load();
  document.fonts.add(face);
}

export function createHost() {
  const fonts = new Map();
  return {
    call() {
      throw new Error("No request handlers");
    },
    post(name, data) {
      if (name === "reloadPage") window.location.reload();
      if (name !== "previewFont" || !/^\d+:[a-z0-9-]+$/.test(data)) return;
      const [index, id] = data.split(":");
      if (fonts.has(id)) return;
      const family = id === "latinmodern-math" ? "Latin Modern Math" : "Foundation Preview " + index.padStart(2, "0");
      fonts.set(id, loadFont(id, family).catch(() => fonts.delete(id)));
    },
  };
}

// NSH imports web.host in parallel with Wasm. createHost runs too late
// for a loading screen. Optional graphics must never block app startup.
try {
  showSplash();
} catch (error) {
  console.warn("Splash unavailable", error);
}

// Adapted from Longbridge NSH website/src/components/HeroArches.astro
// https://github.com/longbridge/nsh/blob/2a2d83bb34c0b9f3d14b5caadb8b6d79c84d6824/website/src/components/HeroArches.astro
// Flow field and refraction adapted from the same project, with a blue palette.
// https://github.com/longbridge/nsh/blob/789c2c041d9d0ea35ef136452c2ce2ce8a26883b/website/src/home/hero.js
// Copyright 2026 Longbridge. Apache-2.0, see HeroArches.LICENSE.txt.
// Foundation uses blue glass, a centered composition and the host loading lifecycle.
function showSplash() {
  const status = document.getElementById("status");
  if (!status || status.hidden || status.classList.contains("failed")) return;
  const style = document.createElement("style");
  style.textContent = `
#status:not(.failed) {
  background: #fff;
  overflow: hidden;
}
#foundation-splash {
  position: absolute;
  inset: 0;
  margin: auto;
  width: 100%;
  height: 100%;
  pointer-events: auto;
  touch-action: manipulation;
  cursor: pointer;
}
#foundation-bead {
  /* Shift the original green reflection to match the blue arch. */
  filter: hue-rotate(110deg);
  position: absolute;
  pointer-events: none;
  opacity: 0;
}
#foundation-bead.ready { opacity: 1; }
@media (prefers-reduced-motion: no-preference) {
  #foundation-bead { transition: opacity .7s; }
}
#status:has(#foundation-splash) .spinner { display: none; }
#status:not(.failed) .spinner { border-top-color: #0080ff; }
@media (prefers-color-scheme: dark) {
  #status:not(.failed) { background: #0a0c10; }
  /* Same glass and reflections. A narrow backlight separates the dark rim
     from the black center of the arch. */
  #foundation-bead {
    filter: hue-rotate(110deg) brightness(1.16)
      drop-shadow(0 0 1px #bdeaff) drop-shadow(0 0 3px #368eff80);
  }
}
@media (prefers-reduced-motion: reduce) {
  #foundation-splash { cursor: default; }
  #status .spinner { animation: none; }
}
/* NSH hides the host before the first application render. Only retain the
   overlay during this gap, until the host removes its canvas. */
#status[hidden]:has(#foundation-splash) { display: flex !important; }
`;
  document.head.append(style);
  const canvas = document.createElement("canvas");
  const gl = canvas.getContext("webgl", { alpha: true, antialias: false, depth: false, powerPreference: "low-power" });
  if (!gl) return;

  const VERT = 'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}';
  const FIELD = `precision highp float;
uniform vec2 uRes,uSize; uniform float uT; uniform vec3 uArch,uPtr;
float h21(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float vn(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*f*(f*(f*6.-15.)+10.);
  return mix(mix(h21(i),h21(i+vec2(1,0)),f.x),mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x),f.y);}
void main(){
  vec2 p=vec2(gl_FragCoord.x,uSize.y-gl_FragCoord.y)/uSize*uRes;
  float k=1./max(uRes.y,640.),t=uT*.095;vec2 q=p*k;
  // the pointer parts the stream a little, like a finger in water
  vec2 m=(p-uPtr.xy)*k;float near=uPtr.z*exp(-dot(m,m)*14.);q-=m*near*.45;
  vec2 w=vec2(vn(q*1.1+vec2(t*.7,-t*.4)),vn(q*1.1+vec2(5.2-t*.5,1.3+t*.6)))-.5;
  vec2 f=q+w*.85;
  // the body: wide pools that drift, run together and go out
  float body=vn(f*vec2(1.0,1.5)+vec2(-t*.55,t*.30)+3.);
  // it fills the empty parts of the page: above the arches and beside them; the arches keep clear ground
  vec2 e=(p-vec2(uArch.x-uArch.z*(.55+.35*sin(t*1.1)),uRes.y*(.20+.05*sin(t*1.6))))/vec2(uArch.z*1.9,uRes.y*.34);body+=.36*exp(-dot(e,e))+near*.12;
  vec2 a0=(p-vec2(uArch.x,uRes.y-uArch.y*.8))/(uArch.z*1.02);
  float calm=.34*exp(-pow(dot(a0,a0),2.)*.7);
  body=smoothstep(.36,.98,body-calm);
  // the stream: long folds of light that slide along inside the body, some sharp on one side, soft on the other
  float s=(f.y*1.25-f.x*.62)*10.5+w.x*5.2+vn(f*2.1+vec2(-t*1.1,t*.4))*2.6-t*3.4;
  float a=fract(s/6.2832),fold=pow(smoothstep(0.,.80,a),2.2)*smoothstep(1.,.84,a);
  float some=.45+.55*vn(vec2(floor(s/6.2832)*7.3,f.x*1.4+t));
  gl_FragColor=vec4(body,body*fold*some*1.30,0.,1.);
}`;
  const FRAG = `precision highp float;
uniform vec2 uRes; uniform float uDpr, uT, uDark, uFloor, uSun; uniform vec3 uArch; uniform float uLit[8];
const vec3 BLUE = vec3(.0,.5,1.);
float h21(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float vn(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
  return mix(mix(h21(i),h21(i+vec2(1,0)),f.x),mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){return .55*vn(p)+.3*vn(p*2.03+7.)+.15*vn(p*4.1+13.);}
uniform sampler2D uField;
vec3 base(){return uDark>.5?vec3(.0392,.0471,.0627):vec3(1.);}
vec3 sky(vec2 p){
  vec2 l=texture2D(uField,vec2(p.x/uRes.x,1.-p.y/uRes.y)).rg;
  vec2 z=p/max(uRes.y,640.);
  float ice=smoothstep(.58,.84,vn(z*1.55+vec2(uT*.045,-uT*.03)+11.));
  vec3 c;
  if(uDark>.5){
    c=mix(base(),mix(vec3(.03,.067,.15),vec3(.035,.095,.14),ice),smoothstep(0.,.85,l.r));
    c=mix(c,mix(vec3(.055,.22,.54),vec3(.075,.30,.49),ice),smoothstep(.05,.75,l.g)*.90);
    c=mix(c,mix(vec3(.12,.58,1.),vec3(.29,.80,1.),ice),smoothstep(.50,1.15,l.g)*.72);
  }else{
    c=mix(base(),mix(vec3(.87,.938,1.),vec3(.886,.973,1.),ice),smoothstep(0.,.85,l.r));
    c=mix(c,mix(vec3(.46,.747,1.),vec3(.51,.866,1.),ice),smoothstep(.05,.70,l.g)*.90);
    c=mix(c,mix(vec3(.09,.53,1.),vec3(.24,.76,1.),ice),smoothstep(.50,1.10,l.g)*.80);
  }
  return c;
}
// Keep the same light source on the center tube and the traveling wave.
// t runs from the inside (-1) to the outside (+1) of each glass arch.
vec3 blueGlass(float t, float angle, float halfWidth){
  float light=.5+.5*cos(angle+.785);
  float crown=smoothstep(.32,1.,light);
  float depth=1.-abs(t);
  vec3 body=mix(vec3(.035,.46,.95),vec3(.25,.72,1.),crown);
  vec3 rim=mix(vec3(.005,.22,.68),vec3(.04,.57,1.),light);
  vec3 col=mix(rim,body,smoothstep(.025,.40,depth));
  col=mix(col,vec3(.65,.91,1.),(.09+.26*crown)*(1.-t*t));
  // A narrow white reflection and a cooler bounce on the inner wall.
  // Give each streak at least a device pixel on small displays.
  float width=max(.065,1./(halfWidth*uDpr));
  vec2 line=(vec2(t)-vec2(.76,-.70))/width;
  vec2 shine=exp(-line*line);
  col=mix(col,vec3(.55,.93,1.),shine.y*(.36+.48*light));
  col=mix(col,vec3(1.),shine.x*(.12+.86*smoothstep(.74,.99,light)));
  return col*(uDark>.5?.90:1.);
}
// The arch's color at x (its distance from the axis over R): rings, the gap,
// the tube and the core with the bead. Not premultiplied.
vec4 shade(float x, vec2 p, vec2 g, float al){
  float R=uArch.z;
  vec3 L=normalize(vec3(-.42,.62,.66));
  vec3 col; float alpha=1.;
  float t0=uT;
  if(x>.37){
    float u=(x-.37)/.07875, i=min(floor(u),7.), t=2.*(u-i)-1.;
    float h=sqrt(max(0.,1.-t*t*.94));
    vec3 n=normalize(vec3(g*t,h+.08));
    vec2 lq=vec2(al*1.45+t*.3+i*.21,x*3.4-t0*.05);
    float w=fbm(lq+vec2(t0*.035,0.));
    float fold=sin(al*2.3+w*6.2+t0*.11+n.x*1.7)*.5+.5;
    float ch=uDark>.5?smoothstep(.38,1.,fold):smoothstep(.16,.96,fold);
    float apex=exp(-pow((al-uSun+sin(t0*.09)*.10)*(5.2+i*.25),2.));
    float spec=pow(max(dot(n,L),0.),26.);
    float lit=0.;
    for(int k=0;k<8;k++){if(float(k)==i)lit=uLit[k];}
    // The seam's distance in pixels, so its lines stay crisp at any size.
    float ed=(1.-abs(t))*.039375*R;
    // Each arch is a rod of clear glass: it turns over the strip of light behind it.
    float foot=uFloor-p.y; // the feet stand on clear ground: the light in the glass goes out before it reaches them
    vec3 thru=sky(p+vec2(g.x,-g.y)*t*R*-.30+vec2(0.,-R*.12));
    thru=mix(base(),thru,smoothstep(R*.04,R*.34,foot));
    if(uDark>.5){
      // Dark glass: smoky and translucent, as light's is frosted, with the
      // contrast of polished glass: the light pools in one bright streak over
      // the crown and a few narrow folds, each tube glints along its crest
      // and each seam carries a hairline.
      col=mix(vec3(.085,.098,.115),vec3(.44,.48,.53),ch*ch);
      col+=vec3(.90,.94,1.)*apex*h*(.55+.6*ch);
      col+=vec3(1.)*spec*.55;
      col*=mix(.36,1.,smoothstep(1.,.6,abs(t)));
      col+=vec3(.70,.75,.83)*smoothstep(.2,.0,abs(t+.5))*(.12+.42*ch);
      col*=mix(.30,1.,smoothstep(0.,1.4,ed))*mix(.84,1.,smoothstep(1.,6.,ed));
      col=mix(col,vec3(.80,.87,.96),smoothstep(.9,0.,abs(ed-2.1))*.46);
      vec3 more=max(thru-base(),0.);
      col+=more*(.70+.55*ch)*mix(.45,1.,h);alpha=1.;
    }else{
      col=mix(vec3(.900,.910,.925),vec3(.996,.998,1.),ch);
      col=mix(col,vec3(1.),apex*h*.4);
      col+=vec3(1.)*spec*.5;
      // The seam is a narrow shadow with a hairline of light just inside it,
      // sized in pixels so it stays crisp whatever the arch's size.
      col*=mix(vec3(.60,.65,.72),vec3(1.),smoothstep(0.,1.3,ed))*mix(.955,1.,smoothstep(1.,6.,ed));
      col=mix(col,vec3(1.),smoothstep(1.,0.,abs(ed-2.1))*.95);
      col*=mix(vec3(1.),thru,.94);
      col=mix(col,vec3(1.),clamp(apex*h*.42+spec*.45,0.,1.));alpha=1.;
    }
    if(lit>.01){
      col=mix(col,blueGlass(t,al,.039375*R),lit);
      alpha=mix(alpha,1.,lit);
    }
  }else if(x>.32){
    float k=(x-.32)/.05;
    if(uDark>.5){
      col=vec3(.012,.014,.018)+BLUE*exp(-k*3.4)*.24;
    }else{
      // In light the gap is white, a faint shade at its walls, lit by the
      // tube's blue glow.
      float wall=smoothstep(.3,0.,k)+smoothstep(.7,1.,k);
      col=mix(vec3(1.),vec3(.9,.91,.93),wall*.5);
      col=mix(col,vec3(.0,.5,1.),exp(-k*3.4)*.3);
    }
  }else if(x>.18){
    col=blueGlass((x-.25)/.07,al+.055*sin(t0*.2),.07*R);
  }else{
    float s=smoothstep(.18,.08,x);
    col=uDark>.5?mix(vec3(.04,.05,.06),vec3(.008,.009,.012),s):mix(vec3(.86,.87,.9),vec3(.97,.973,.98),s);
  }
  return vec4(col,alpha);
}
// The edge between two parts of the arch nearest to x: a seam between rings,
// or the ring / gap / tube / core edges.
float seam(float x){
  if(x>.37)return .37+min(floor((x-.37)/.07875+.5),7.)*.07875;
  if(x>.345)return .37;
  if(x>.25)return .32;
  return .18;
}
vec4 arch(vec2 p){
  float R=uArch.z;
  vec2 q=vec2(p.x-uArch.x,uRes.y-p.y-uArch.y);
  float r,al; vec2 g;
  if(q.y>0.){r=length(q);g=q/max(r,.001);al=atan(q.x,q.y);}
  else{r=abs(q.x);g=vec2(q.x<0.?-1.:1.,0.);al=g.x*(1.5708-q.y/R*1.25);}
  // x is a true distance over R, so a device pixel is dp in x: every edge
  // below is one device pixel wide, neither blurred nor stepped.
  float x=r/R, dp=1./(R*uDpr);
  float mask=clamp(.5+(1.-x)/dp,0.,1.);
  mask*=smoothstep(0.,R*.27,uFloor-p.y);
  if(mask<=0.)return vec4(0.);
  vec4 c=shade(x,p,g,al);
  c.rgb*=c.a;
  // Within a pixel of an edge, the part beyond it covers the rest of the pixel.
  float b=seam(x), e=(x-b)/dp;
  if(abs(e)<.5){
    float s=e>=0.?1.:-1.;
    vec4 o=shade(b-s*max(abs(x-b),1e-5),p,g,al);
    o.rgb*=o.a;
    c=mix(o,c,.5+abs(e));
  }
  return c*mask;
}
void main(){
  vec2 p=vec2(gl_FragCoord.x,uRes.y*uDpr-gl_FragCoord.y)/uDpr;
  vec4 a=arch(p);
  vec3 ground=sky(p)+(h21(gl_FragCoord.xy+fract(uT))-.5)/200.;
  ground=mix(ground,base(),smoothstep((uRes.y-uFloor)*1.05,0.,uRes.y-p.y));
  gl_FragColor=vec4(a.rgb+ground*(1.-a.a),1.);
}`;

  function link(fragment) {
    const program = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, fragment]]) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
      gl.deleteShader(shader);
    }
    gl.bindAttribLocation(program, 0, "a");
    gl.linkProgram(program);
    return program;
  }
  const field = link(FIELD), program = link(FRAG);
  if (![field, program].every(p => gl.getProgramParameter(p, gl.LINK_STATUS))) return;
  // The flow needs only 1/25 of the pixels. Sample it again through the glass.
  const texture = gl.createTexture(), targetBuffer = gl.createFramebuffer();
  gl.bindTexture(gl.TEXTURE_2D, texture);
  for (const axis of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T])
    gl.texParameteri(gl.TEXTURE_2D, axis, gl.CLAMP_TO_EDGE);
  for (const filter of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER])
    gl.texParameteri(gl.TEXTURE_2D, filter, gl.LINEAR);
  gl.bindFramebuffer(gl.FRAMEBUFFER, targetBuffer);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
  const flow = Object.fromEntries(["uRes", "uSize", "uT", "uArch", "uPtr"]
    .map(name => [name, gl.getUniformLocation(field, name)]));
  let fw, fh, sun = -.5;
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  const u = name => gl.getUniformLocation(program, name);
  const highlight = u("uSun"), time = u("uT"), lights = u("uLit[0]");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const dark = matchMedia("(prefers-color-scheme: dark)");
  const lit = new Float32Array(8);
  // The background flows immediately. Only the first ring sweep waits 500 ms.
  const start = performance.now(), idleStart = start + 500;
  let waveAt = idleStart, step = 170, inward = false;
  let pulseAt = -Infinity, pulseRing = 0, floorY;
  let pointerInside = false, pointerStrength = 0;
  let frame, last = -Infinity, hover = -1, x = 0, y = 0, radius, center, baseline;
  canvas.setAttribute("aria-hidden", "true");
  canvas.id = "foundation-splash";
  // Original NSH website/src/home/bead-light.webp at 789c2c041d9d,
  // Apache-2.0. The transparent margins register the bead with the arch.
  const bead = new Image();
  bead.id = "foundation-bead";
  bead.alt = "";
  bead.onload = () => bead.classList.add("ready");
  let beadX = 0, beadY = 0;
  bead.src = "/bead-light.webp";
  status.append(canvas, bead);
  function draw(now) {
    if (document.hidden) return;
    if (!reduced.matches) frame = requestAnimationFrame(draw);
    if (last !== -Infinity && status.hidden) return;
    if (now - last < 1000 / 30 - 1) return;
    const lastDraw = last;
    last = now;
    const elapsed = reduced.matches ? 0 : now - start;
    // A tap takes priority over hover and restarts the idle sweep timer.
    const sinceTap = now - pulseAt;
    const pulse = sinceTap / 110;
    if (pulse >= 10) pulseAt = -Infinity;
    if (now > waveAt + 10 * step || (hover >= 0 && now >= waveAt)) {
      waveAt = now + 12000 + Math.random() * 12000;
      step = 150 + Math.random() * 80;
      inward = Math.random() < .35;
    }
    const wave = (now - waveAt) / step;
    const blend = 1 - Math.pow(.72, (now - lastDraw) * .03);
    for (let i = 0; i < lit.length; i++) {
      const phase = pulse - Math.abs(i - pulseRing);
      const k = inward ? 7 - i : i;
      const active = pulse < 10 ? phase >= 0 && phase < 2
        : hover >= 0 ? hover === i : wave > k && wave < k + 2;
      lit[i] = reduced.matches ? 0 : lit[i] + (Number(active) - lit[i]) * blend;
    }
    const seconds = 40 + elapsed / 1000;
    const target = Number(pointerInside);
    pointerStrength = reduced.matches ? 0 : pointerStrength
      + (target - pointerStrength) * (1 - Math.pow(.84, (now - lastDraw) * .03));
    const dx = x - center, dy = y - (canvas.clientHeight - baseline);
    const distance = Math.hypot(dx, dy) || 1;
    const pull = Math.min(distance * .02, radius * .012) * pointerStrength;
    const ease = 1 - Math.pow(.86, Math.min((now - lastDraw) / 33, 3));
    beadX += (dx / distance * pull - beadX) * ease;
    beadY += (dy / distance * pull - beadY) * ease;
    bead.style.translate = `${beadX.toFixed(2)}px ${beadY.toFixed(2)}px`;
    const angle = Math.atan2(dx, Math.max(-dy, distance * .25));
    const turn = -.5 + (Math.max(-1.2, Math.min(1.2, angle)) + .5) * .75 * pointerStrength;
    sun += (turn - sun) * (1 - Math.pow(.9, (now - lastDraw) * .03));
    gl.useProgram(field);
    gl.bindFramebuffer(gl.FRAMEBUFFER, targetBuffer);
    gl.viewport(0, 0, fw, fh);
    gl.uniform1f(flow.uT, seconds);
    gl.uniform3f(flow.uPtr, x, y, pointerStrength);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.useProgram(program);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.uniform1f(time, seconds);
    gl.uniform1f(highlight, sun);
    gl.uniform1fv(lights, lit);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function resize() {
    cancelAnimationFrame(frame);
    if (reduced.matches) {
      leave();
      pulseAt = -Infinity;
      pointerStrength = 0;
      beadX = beadY = 0;
      sun = -.5;
    }
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    const dpr = Math.min(devicePixelRatio, 2, Math.sqrt(360000 / (w * h)));
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    center = w / 2;
    radius = Math.min(w * .34, h * .40, 330);
    floorY = h / 2 + radius * .67;
    baseline = h - floorY + radius * .34;
    // The original mark spans 104 × 100 units, with a 44-unit arch radius.
    const unit = radius * .32 / 44;
    bead.style.left = `${center - 52 * unit}px`;
    bead.style.top = `${h - baseline - 50 * unit}px`;
    bead.style.width = `${104 * unit}px`;
    bead.style.height = `${100 * unit}px`;
    fw = Math.ceil(w / 5);
    fh = Math.ceil(h / 5);
    gl.bindFramebuffer(gl.FRAMEBUFFER, targetBuffer);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, fw, fh, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) return dispose();
    gl.useProgram(field);
    gl.uniform2f(flow.uRes, w, h);
    gl.uniform2f(flow.uSize, fw, fh);
    gl.uniform3f(flow.uArch, center, baseline, radius);
    gl.useProgram(program);
    gl.uniform1f(u("uFloor"), floorY);
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.uniform2f(u("uRes"), w, h);
    gl.uniform1f(u("uDpr"), dpr);
    gl.uniform1f(u("uDark"), Number(dark.matches));
    gl.uniform3f(u("uArch"), center, baseline, radius);
    last = -Infinity;
    draw(performance.now());
  }
  function ringAt(event) {
    const rect = canvas.getBoundingClientRect();
    x = event.clientX - rect.left;
    y = event.clientY - rect.top;
    const distance = Math.hypot(x - center, Math.max(0, rect.height - y - baseline)) / radius;
    return y < floorY && distance >= .37 && distance < 1
      ? Math.min(7, Math.floor((distance - .37) / .07875)) : -1;
  }
  function move(event) {
    if (reduced.matches) return;
    pointerInside = true;
    const ring = ringAt(event);
    hover = event.pointerType === "mouse" ? ring : -1;
    return ring;
  }
  function leave() {
    pointerInside = false;
    hover = -1;
  }
  function tap(event) {
    if (reduced.matches || event.button !== 0 || !event.isPrimary) return;
    // A short tap can end before the next render. Leave a fading highlight.
    const ring = move(event);
    if (event.pointerType !== "mouse") pointerStrength = 1;
    pulseRing = Math.max(0, ring);
    pulseAt = performance.now();
    waveAt = pulseAt + 12000 + Math.random() * 12000;
  }
  function dispose() {
    observer.disconnect();
    clearTimeout(deadline);
    canvas.removeEventListener("webglcontextlost", dispose);
    cancelAnimationFrame(frame);
    window.removeEventListener("resize", resize);
    canvas.removeEventListener("pointermove", move);
    canvas.removeEventListener("pointerleave", leave);
    canvas.removeEventListener("pointerdown", tap);
    document.removeEventListener("visibilitychange", resize);
    reduced.removeEventListener("change", resize);
    dark.removeEventListener("change", resize);
    bead.remove();
    canvas.remove();
    gl.getExtension("WEBGL_lose_context")?.loseContext();
  }
  // The host hides #status before it mounts the application. Hand off as
  // soon as the first real screen is present, without imposing a minimum wait.
  const app = document.getElementById("app");
  let deadline;
  const observer = new MutationObserver(() => {
    if (status.classList.contains("failed")) return dispose();
    if (!status.hidden) return;
    if (!app || app.querySelector("[data-testid],button,a[href]")) return dispose();
    // An unfamiliar renderer must never leave a splash over a usable app.
    if (!deadline) deadline = setTimeout(dispose, 3000);
  });
  observer.observe(status, { attributes: true, attributeFilter: ["hidden", "class"] });
  if (app) observer.observe(app, { childList: true, subtree: true });
  window.addEventListener("resize", resize);
  canvas.addEventListener("pointermove", move);
  canvas.addEventListener("pointerleave", leave);
  canvas.addEventListener("pointerdown", tap);
  document.addEventListener("visibilitychange", resize);
  reduced.addEventListener("change", resize);
  dark.addEventListener("change", resize);
  canvas.addEventListener("webglcontextlost", dispose, { once: true });
  resize();
}
