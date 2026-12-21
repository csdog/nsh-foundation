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

// Keep the iframe inline so scrolling, clipping and overlays remain native.
// moveBefore preserves its browsing context. Ordinary append would reload it.
function examplePlayer() {
  let idle;
  const frames = new Map();
  const appearance = new MutationObserver(() => {
    for (const frame of frames.values()) {
      frame.contentWindow?.dispatchEvent(new Event("example-theme"));
    }
  });

  function release(id) {
    const frame = frames.get(id);
    frames.delete(id);
    if (!frames.size) appearance.disconnect();
    if (!frame?.isConnected) return;
    if (!frame.dataset.ready || !document.body.moveBefore || !frame.contentWindow) {
      frame.remove();
      return;
    }
    idle?.remove();
    frame.hidden = true;
    frame.contentWindow.dispatchEvent(new Event("example-stop"));
    document.body.moveBefore(frame, null);
    idle = frame;
  }

  function run(id) {
    if (typeof id !== "string" || !/^[A-Za-z0-9_]+$/.test(id)) return;
    const slot = document.querySelector(`[data-testid="tsx-example-${id}"]`);
    if (!slot || slot.querySelector("iframe")) return;
    const frame = idle ?? document.createElement("iframe");
    const root = slot.closest(".nsh-root");
    if (root && !frames.size) appearance.observe(root, { attributes: true, attributeFilter: ["class"] });
    frames.set(id, frame);
    frame.title = "Native Shell example " + id;
    frame.dataset.example = id;
    if (idle) {
      idle = undefined;
      slot.moveBefore(frame, null);
      frame.hidden = false;
      frame.contentWindow.dispatchEvent(new Event("example-run"));
    } else {
      frame.src = "/examples/index.html?id=" + id;
      frame.style.cssText = "width:100%;height:100%;border:none";
      slot.append(frame);
    }
  }
  return { run, release };
}

export function createHost() {
  const fonts = new Map();
  const examples = examplePlayer();
  return {
    call() {
      throw new Error("No request handlers");
    },
    post(name, data) {
      if (name === "runExample") return requestAnimationFrame(() => examples.run(data));
      if (name === "releaseExample") return examples.release(data);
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
// Copyright 2026 Longbridge. Apache-2.0, see HeroArches.LICENSE.txt.
// Foundation uses blue glass, a centered composition and the host loading lifecycle.
function showSplash() {
  const status = document.getElementById("status");
  if (!status || status.hidden || status.classList.contains("failed")) return;
  const style = document.createElement("style");
  style.textContent = `
#status:not(.failed) {
  background: #f9fafb;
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
#status:has(#foundation-splash) .spinner { display: none; }
#status:not(.failed) .spinner { border-top-color: #0080ff; }
@media (prefers-color-scheme: dark) {
  #status:not(.failed) { background: #08090b; }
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
  const gl = canvas.getContext("webgl", { alpha: true, antialias: false, depth: false });
  if (!gl) return;

  const VERT = 'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}';
  const FRAG = `precision highp float;
uniform vec2 uRes; uniform float uDpr, uT, uDark, uFloor; uniform vec3 uArch; uniform vec3 uPtr; uniform float uLit[8];
const vec3 BLUE = vec3(.0,.5,1.);
float h21(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float vn(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
  return mix(mix(h21(i),h21(i+vec2(1,0)),f.x),mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){return .55*vn(p)+.3*vn(p*2.03+7.)+.15*vn(p*4.1+13.);}
vec4 over(vec4 top, vec4 under){return top+under*(1.-top.a);}
vec4 dots(vec2 p){
  const float cell=15.;
  vec2 id=floor(p/cell), c=(id+.5)*cell;
  float patch_=smoothstep(.42,.74,vn(id*.05+vec2(3.,uT*.012)));
  float fine=vn(id*.31+11.);
  float rad=cell*(.05+.27*patch_*fine);
  float near=uPtr.z*exp(-dot(c-uPtr.xy,c-uPtr.xy)/14000.);
  rad+=cell*.14*near;
  float a=smoothstep(rad+.7,rad-.7,length(p-c));
  // A few dots light in blue and go out again: each cell draws a new lot
  // every few seconds, at its own offset, so they come irregularly; one in
  // about forty wins, more inside a patch, and fades in and out.
  float off=h21(id+vec2(3.1,7.7))*9.;
  float clock=uT*.22+off;
  float lot=h21(id*1.37+floor(clock));
  float lit=smoothstep(.93-.04*patch_,.985,lot)*pow(sin(fract(clock)*3.14159),2.);
  // And along a golden-angle spiral from the arch, a slow wave of them.
  vec2 rel=c-vec2(uArch.x,uRes.y-uArch.y);
  float ang=atan(rel.y,rel.x), rr=length(rel);
  float arm=cos(ang*1.-log(max(rr,1.))*5.236+uT*.35);
  lit=max(lit,smoothstep(.985,1.,arm)*smoothstep(.55,.8,fine)*smoothstep(1400.,200.,rr)*.8);
  // Only dots the field already shows light: the ground between stays open.
  lit*=smoothstep(.25,.6,patch_);
  rad+=cell*.06*lit;
  a=smoothstep(rad+.7,rad-.7,length(p-c));
  float o=(uDark>.5?.34:.4)*(.35+.65*patch_+near)*a;
  vec3 col=uDark>.5?vec3(.74,.78,.82):vec3(.34,.38,.46);
  vec3 tint=uDark>.5?BLUE:vec3(.0,.4,1.);
  float lo=mix(o,(uDark>.5?.9:.85)*a,lit);
  col=mix(col,tint,lit);
  return vec4(col*lo,lo) * mix(.56,1.,near);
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
    float apex=exp(-pow((al-.02+sin(t0*.09)*.2)*(7.5+i*.3),2.));
    float spec=pow(max(dot(n,L),0.),26.);
    float cit=smoothstep(.56,.74,fbm(lq*.72+vec2(19.,t0*.018)))*smoothstep(.2,1.,fold);
    float lit=0.;
    for(int k=0;k<8;k++){if(float(k)==i)lit=uLit[k];}
    // The seam's distance in pixels, so its lines stay crisp at any size.
    float ed=(1.-abs(t))*.039375*R;
    if(uDark>.5){
      // Dark glass: smoky and translucent, as light's is frosted, with the
      // contrast of polished glass: the light pools in one bright streak over
      // the crown and a few narrow folds, each tube glints along its crest
      // and each seam carries a hairline.
      col=mix(vec3(.10,.115,.14),vec3(.46,.50,.57),ch*ch);
      col+=vec3(.9,.93,.97)*apex*h*(.55+.6*ch);
      col+=vec3(1.)*spec*.55;
      col=mix(col,BLUE*(.4+.9*ch),cit*.6);
      col*=mix(.36,1.,smoothstep(1.,.6,abs(t)));
      col+=vec3(.72,.76,.82)*smoothstep(.2,.0,abs(t+.5))*(.12+.42*ch);
      col*=mix(.55,1.,smoothstep(.2,2.4,ed));
      col=mix(col,vec3(.80,.84,.90),smoothstep(1.,0.,abs(ed-2.1))*.38);
      alpha=mix(.66,.92,h);
    }else{
      col=mix(vec3(.75,.77,.81),vec3(.985,.988,.995),ch);
      col=mix(col,vec3(1.),apex*h*.4);
      col+=vec3(1.)*spec*.5;
      col=mix(col,vec3(.0,.48,1.)*(.72+.42*ch),cit*.86);
      // The seam is a narrow shadow with a hairline of light just inside it,
      // sized in pixels so it stays crisp whatever the arch's size.
      col*=mix(.8,1.,smoothstep(.2,2.4,ed));
      col=mix(col,vec3(1.),smoothstep(1.,0.,abs(ed-2.1))*.55);
      alpha=mix(.57,.89,h);
    }
    col=mix(col,(uDark>.5?BLUE*(.42+.95*h):vec3(.0,.35,.96)*(.72+.42*h)),lit*.76);
    if(lit>.01)alpha=mix(alpha,1.,lit);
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
    float t=(x-.25)/.07, h=sqrt(max(0.,1.-t*t));
    vec3 n=normalize(vec3(g*t,h+.05));
    float dif=max(dot(n,L),0.);
    vec3 lo=uDark>.5?vec3(.0,.12,.52):vec3(.0,.14,.62);
    vec3 hi=uDark>.5?vec3(.18,.62,1.):vec3(.0,.5,1.);
    col=mix(lo,hi,smoothstep(.02,.92,dif+h*.22));
    col+=vec3(.82,.94,1.)*pow(max(dot(n,L),0.),38.)*.9;
    col*=.92+.1*sin(al*3.+t0*.2);
  }else{
    float s=smoothstep(.18,.08,x);
    col=uDark>.5?mix(vec3(.04,.05,.06),vec3(.008,.009,.012),s):mix(vec3(.86,.87,.9),vec3(.97,.973,.98),s);
    vec2 bc=vec2(uArch.x,uRes.y-uArch.y+.06*R);
    vec2 toPtr=uPtr.xy-bc;
    bc+=toPtr/max(length(toPtr),1.)*min(length(toPtr)*.02,.014*R)*uPtr.z;
    vec2 b=(p-bc)/(.082*R); b.y=-b.y;
    float d=dot(b,b);
    if(d<1.15){
      vec3 n=vec3(b,sqrt(max(0.,1.-min(d,1.))));
      float dif=max(dot(n,L),0.), sp=pow(dif,44.);
      vec3 c=uDark>.5?mix(vec3(.30,.33,.37),vec3(.97),dif*dif):mix(vec3(.05,.06,.07),vec3(.34,.36,.40),dif*dif);
      c+=vec3(1.)*sp*.9;
      // The bead's rim covers one device pixel.
      col=mix(col,c,clamp(.5+(1.-sqrt(d))*.082*R*uDpr,0.,1.));
    }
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
float gCover;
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
  mask*=smoothstep(0.,min(56.,R*.18),uFloor-p.y);
  gCover=mask;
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
  // The glass hides the field beneath it.
  gl_FragColor=over(a,dots(p)*(1.-gCover));
}`;

  const program = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, FRAG]]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
    gl.deleteShader(shader);
  }
  gl.bindAttribLocation(program, 0, "a");
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return;
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  const u = name => gl.getUniformLocation(program, name);
  const time = u("uT"), lights = u("uLit[0]"), pointer = u("uPtr");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const dark = matchMedia("(prefers-color-scheme: dark)");
  const lit = new Float32Array(8);
  const start = performance.now();
  let pulseAt = -Infinity, pulseRing = 0, floorY;
  let pointerInside = false, pointerStrength = 0;
  let frame, last = -Infinity, hover = -1, x = 0, y = 0, radius, center, baseline;
  canvas.setAttribute("aria-hidden", "true");
  canvas.id = "foundation-splash";
  status.append(canvas);
  function draw(now) {
    if (document.hidden) return;
    if (!reduced.matches) frame = requestAnimationFrame(draw);
    if (now - last < 1000 / 30 - 1) return;
    const lastDraw = last;
    last = now;
    const elapsed = reduced.matches ? 0 : now - start;
    // A tap takes priority over hover and restarts the idle sweep timer.
    const sinceTap = now - pulseAt;
    const pulse = sinceTap / 110;
    const wave = ((Number.isFinite(sinceTap) ? sinceTap : elapsed) % 4800 - 100) / 170;
    const blend = 1 - Math.pow(.72, (now - lastDraw) * .03);
    for (let i = 0; i < lit.length; i++) {
      const phase = pulse - Math.abs(i - pulseRing);
      const active = pulse < 10 ? phase >= 0 && phase < 2
        : hover >= 0 ? hover === i : wave > i && wave < i + 2;
      lit[i] = reduced.matches ? 0 : lit[i] + (Number(active) - lit[i]) * blend;
    }
    gl.uniform1f(time, 40 + elapsed / 1000);
    // The dot field responds across the canvas, independently of ring hits.
    const target = Number(pointerInside);
    pointerStrength = reduced.matches ? 0 : pointerStrength
      + (target - pointerStrength) * (1 - Math.pow(.84, (now - lastDraw) * .03));
    gl.uniform3f(pointer, x, y, pointerStrength);
    gl.uniform1fv(lights, lit);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function resize() {
    cancelAnimationFrame(frame);
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    const dpr = Math.min(devicePixelRatio, 2, Math.sqrt(1800000 / (w * h)));
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    center = w / 2;
    radius = Math.min(w * .34, h * .40, 330);
    floorY = h / 2 + radius * .67;
    baseline = h - floorY + radius * .34;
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
