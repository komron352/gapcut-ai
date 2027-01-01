// The AI core: a WebGL picture of what the app is doing right now.
// Nothing here runs on its own account: the state comes from the app, the wave from the microphone or the voice.
"use strict";
const Core = (() => {
  const N = 32;
  const VERT = "attribute vec2 p;varying vec2 uv;void main(){uv=p;gl_Position=vec4(p,0.,1.);}";
  const FRAG = `precision highp float;
varying vec2 uv;
uniform float spin, glow, level, pull, scan, run, load, check, clock;
uniform float wave[${N}];
const vec3 VIOLET=vec3(.56,.24,1.), GOLD=vec3(1.,.60,.13), HOT=vec3(1.,.93,.84);
float hash(float n){return fract(sin(n*127.1)*43758.5453);}
mat2 rot(float a){float c=cos(a),s=sin(a);return mat2(c,-s,s,c);}
// where the view ray meets a tilted ring: radius, angle in the ring, light from its slope
vec3 plate(vec2 p,float ax,float ay){
  vec3 n=normalize(vec3(sin(ay),sin(ax)*cos(ay),cos(ax)*cos(ay)));
  vec3 ro=vec3(0.,0.,3.),rd=normalize(vec3(p,-3.));
  vec3 q=ro-rd*dot(ro,n)/dot(rd,n);
  vec3 u=normalize(vec3(n.z,0.,-n.x)),v=cross(n,u);
  vec2 k=vec2(dot(q,u),dot(q,v));
  return vec3(length(k),atan(k.y,k.x),q.z);
}
float line(float d,float w){return smoothstep(w,0.,abs(d));}
float soft(float d,float w){d/=w;return exp(-d*d);}
vec3 ring(vec2 p,float r,float w,float speed,float ax,float ay,float cells,float fill,vec3 tint,float flow){
  vec3 h=plate(p,ax,ay);
  float a=h.y/6.28318+spin*speed,d=h.x-r;
  float id=floor(a*cells),f=fract(a*cells);
  float on=step(hash(mod(id,cells)+r*57.),fill)*smoothstep(0.,.03,f)*smoothstep(1.,.97,f);
  float body=smoothstep(w,w*.72,abs(d))*on;
  float t=fract(a-spin*flow);                       // energy running around the ring
  float stream=pow(t,7.)+.5*pow(fract(t+.5),14.);
  float light=.24+1.9*stream+1.1*pow(max(0.,cos(h.y-clock*.35+r*9.)),10.);
  float depth=.75+.5*h.z;
  vec3 c=mix(tint,HOT,clamp(stream*.45,0.,1.))*body*light*mix(1.,1.7,tint.r-tint.b>0.?1.:0.);
  c+=tint*(line(abs(d)-w*1.05,.006)*(.35+stream))*1.1;
  c+=tint*soft(d,.05)*(.1+.55*stream)*glow;
  return c*depth;
}
float sample32(float x){
  x=clamp(x,0.,1.)*float(${N - 1});
  float s=0.;
  for(int i=0;i<${N};i++){float w=max(0.,1.-abs(x-float(i)));s+=wave[i]*w;}
  return s;
}
void main(){
  vec2 p=uv*1.32;
  float r=length(p),ang=atan(p.y,p.x),size=1.+level*.1;
  vec3 c=vec3(0.);
  vec2 q=p/size;
  c+=ring(q,.97,.062,.050,.13*sin(clock*.21),.16*cos(clock*.17),10.,.66,VIOLET,.9);
  c+=ring(p/(1.-level*.05),.80,.020,-.085,.30*sin(clock*.19+1.),.24*cos(clock*.23),16.,.8,mix(VIOLET,GOLD,.35),-1.3);
  c+=ring(p/(1.+level*.16),.69,.036,.120,.26*cos(clock*.16),.30*sin(clock*.2+2.),9.,.5,GOLD,1.1);
  c+=ring(p/(1.-level*.07),.565,.010,-.16,.42*sin(clock*.25),.36*cos(clock*.18+1.),24.,.9,mix(GOLD,VIOLET,.5),-1.6);
  c+=VIOLET*line(r-1.17*size,.008)*.28;
  c+=VIOLET*soft(r-.97*size,.2)*.17*glow;
  // gold flares on both sides
  float side=abs(abs(p.x)-1.17*size);
  c+=GOLD*(.0035/(side*side+p.y*p.y*6.+.0025))*glow*.5;
  // thinking: two scanners; executing: one bright comet
  float s1=fract((ang+clock*5.2)/6.28318),s2=fract((ang-clock*3.7)/6.28318+.4);
  c+=scan*VIOLET*pow(s1,5.)*smoothstep(1.,.3,r)*smoothstep(.1,.5,r)*.75;
  c+=scan*GOLD*pow(s2,18.)*soft(r-.88,.05)*1.6;
  float e=fract((ang-clock*4.4)/6.28318);
  c+=run*mix(GOLD,HOT,pow(e,8.))*pow(e,3.)*soft(r-.88,.028)*2.2;
  // progress, clockwise from the top
  float turn=fract(.25-ang/6.28318);
  c+=mix(VIOLET,GOLD,turn)*step(turn,load)*line(r-1.075,.02)*1.5;
  // particles: float around, fall into the centre while thinking
  for(int i=0;i<26;i++){
    float k=float(i),h=hash(k),h2=hash(k+40.);
    float fall=fract(h+clock*(.1+.25*h2)*pull);
    float pr=mix(.42+.85*h2+.05*sin(clock*.6+k),(1.25)*(1.-fall)+.05,pull);
    float pa=h*6.28318+clock*(.05+.1*h2)*(h>.5?1.:-1.)+pull*fall*2.4;
    vec2 d=p-pr*vec2(cos(pa),sin(pa));
    float tw=.55+.45*sin(clock*(1.+h2)+k*3.);
    c+=mix(VIOLET,GOLD,step(.55,h2))*(.00028/(dot(d,d)+.00012))*tw*(.35+.5*glow)*smoothstep(1.3,1.1,r);
  }
  // the wave in the middle, drawn from real sound
  float x=p.x/.56;
  if(abs(x)<1.){
    float env=(1.-x*x);
    float s=sample32(x*.5+.5);
    float breath=(.17+.035*sin(clock*1.3))*(1.-.75*min(1.,level*2.));
    float a=(breath+abs(s)*.42)*env;
    float curl=sin(x*3.14159);
    vec3 wv=vec3(0.);
    for(int i=0;i<7;i++){
      float k=float(i)/6.;
      float y=mix(-1.,1.,k)*a*curl+s*.2*env*(1.-k);
      float m=mix(1.,-1.,k)*a*curl*.6+s*.16*env*k;
      wv+=mix(VIOLET,vec3(.85,.5,1.),k)*(.0042/(abs(p.y-y)+.006)+.0022/(abs(p.y-m)+.006));
    }
    c+=wv*smoothstep(0.,.75,env)*soft(p.y,.42)*(.42+.5*glow)*(1.-check)*(1.-.5*scan);
  }
  // done: the check mark draws itself
  if(check>.001){
    vec2 A=vec2(-.2,-.01),B=vec2(-.05,-.17),C=vec2(.24,.18);
    float t1=clamp(check*2.5,0.,1.),t2=clamp(check*2.5-1.,0.,1.);
    vec2 b=B-A,g=C-B;
    float d=length(p-A-b*min(clamp(dot(p-A,b)/dot(b,b),0.,1.),t1));
    if(t2>0.)d=min(d,length(p-B-g*min(clamp(dot(p-B,g)/dot(g,g),0.,1.),t2)));
    c+=GOLD*(smoothstep(.034,.02,d)*1.2+soft(d,.07)*.55)+GOLD*soft(r-.42*check,.03)*(1.-check)*2.;
  }
  c*=smoothstep(1.32,1.16,max(r,0.));
  c=1.-exp(-c*1.5);
  gl_FragColor=vec4(c,max(c.r,max(c.g,c.b)));
}`;
  // what every state looks like: speed, glow, particle pull, scanners, comet
  const LOOK = {
    idle: [1, .55, 0, 0, 0], listening: [2.2, 1.15, 0, 0, 0], recognizing: [5, .9, .8, .7, 0],
    thinking: [7, .9, 1, 1, 0], executing: [4, 1.05, 0, 0, 1], speaking: [2, 1, 0, 0, 0]
  };
  let canvas, gl, at = {}, state = "idle", since = 0, last = 0, drawn = 0, spin = 0, clock = 0, running = false, shown = true;
  let look = LOOK.idle.slice(), level = 0, wantLevel = 0, load = 0, check = 0, checking = false, heardAt = 0;
  const wave = new Float32Array(N), want = new Float32Array(N);
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  let scale = Math.min(devicePixelRatio || 1, 2), slow = 0;

  function build() {
    gl = canvas.getContext("webgl", { alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: "low-power" });
    if (!gl) return;
    const program = gl.createProgram();
    for (const [type, text] of [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, FRAG]]) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, text);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) { console.error(gl.getShaderInfoLog(shader)); gl = null; return; }
      gl.attachShader(program, shader);
    }
    gl.linkProgram(program);
    gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(gl.getAttribLocation(program, "p"));
    gl.vertexAttribPointer(gl.getAttribLocation(program, "p"), 2, gl.FLOAT, false, 0, 0);
    at = {};
    for (const name of ["spin", "glow", "level", "pull", "scan", "run", "load", "check", "clock", "wave"]) at[name] = gl.getUniformLocation(program, name);
  }
  function size() {
    const side = Math.round(canvas.clientWidth * scale);
    if (side && canvas.width !== side) canvas.width = canvas.height = side;
  }
  function frame(now) {
    if (!running) return;
    requestAnimationFrame(frame);
    const quiet = state === "idle" && !checking;
    if (quiet && now - drawn < 31) return; // 30 frames are enough for the slow idle turn; 60 otherwise
    const dt = Math.max(0, Math.min(.1, (now - last) / 1000 || 0)); // the first frame can be older than `last`
    last = now;
    // a weak phone: fewer pixels instead of fewer frames
    if (!quiet && drawn) {
      slow = now - drawn > 24 ? slow + 1 : Math.max(0, slow - .5);
      if (slow > 30 && scale > .8) { scale *= .8; slow = 0; }
    }
    drawn = now;
    size();
    const ease = 1 - Math.exp(-dt * 5), quick = 1 - Math.exp(-dt * 18), target = LOOK[state];
    for (let i = 0; i < 5; i++) look[i] += (target[i] - look[i]) * ease;
    if (now - heardAt > 250) { wantLevel = 0; want.fill(0); } // no sound has come: the wave rests
    level += (wantLevel - level) * quick;
    for (let i = 0; i < N; i++) wave[i] += (want[i] - wave[i]) * quick;
    const motion = calm.matches ? .25 : 1;
    clock += dt * motion;
    spin += dt * look[0] * motion;
    const waited = (now - since) / 1000;
    // the length of an answer is unknown, so the arc slows down as it waits and closes when the answer is here
    const goal = state === "recognizing" ? .25 : state === "thinking" ? .3 + .6 * (1 - Math.exp(-waited / 5)) : state === "executing" ? .92 : 0;
    load = goal ? load + (goal - load) * (1 - Math.exp(-dt * 3)) : Math.max(0, load - dt * 2);
    check = checking ? Math.min(1, check + dt * 2.2) : Math.max(0, check - dt * 4);
    if (!gl) return;
    gl.viewport(0, 0, canvas.width, canvas.height);
    const breath = state === "idle" ? .16 * Math.sin(clock * 1.5) : 0;
    const values = { spin, glow: look[1] + breath + level * .7, level, pull: look[2], scan: look[3], run: look[4] * (1 - check), load, check, clock };
    for (const name in values) gl.uniform1f(at[name], values[name]);
    gl.uniform1fv(at.wave, wave);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function wake() {
    const should = !document.hidden && shown;
    if (should && !running) { running = true; last = performance.now(); drawn = 0; requestAnimationFrame(frame); }
    running = should;
  }
  return {
    start(element) {
      canvas = element;
      build();
      canvas.addEventListener("webglcontextlost", e => e.preventDefault());
      canvas.addEventListener("webglcontextrestored", build);
      document.addEventListener("visibilitychange", wake);
      wake();
    },
    /** Move the core to another page; it sleeps when its page is not visible. */
    place(parent) { shown = !!parent; if (parent && canvas.parentNode !== parent) parent.prepend(canvas); wake(); },
    state(next) { if (next !== state) { state = next; since = performance.now(); } },
    /** Real sound: loudness 0..1 and 32 samples -1..1. */
    sound(loudness, samples) {
      heardAt = performance.now();
      wantLevel = Math.min(1, loudness);
      for (let i = 0; i < N; i++) want[i] = samples[i] || 0;
    },
    success(on) { checking = on; if (on) check = 0; },
    info: () => ({ state, running, level, load, check, scale, gl: !!gl })
  };
})();
