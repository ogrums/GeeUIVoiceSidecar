/* Silhouette du RUX Letianpai (plastique clair, tête ronde, oreilles latérales,
   pieds à semelle rouge). Pas un scan, pas three.js : l'écran est la texture RuxFace.
   La lumière « antenne » est le bandeau des oreilles, comme sur le robot. */
(function (root) {
  const COLORS = {
    red: [0.88, 0.36, 0.29],
    green: [0.49, 0.73, 0.42],
    blue: [0.42, 0.64, 0.88],
    orange: [0.89, 0.60, 0.27],
    white: [0.96, 0.94, 0.90],
    yellow: [0.94, 0.76, 0.42],
    purple: [0.71, 0.54, 0.88],
    cyan: [0.43, 0.82, 0.82],
    black: [0.14, 0.14, 0.14]
  };
  const PLASTIC = [0.93, 0.93, 0.90];
  const JOINT = [0.20, 0.20, 0.22];
  const SOLE = [0.78, 0.20, 0.16];
  const BEZEL = [0.75, 0.77, 0.80];
  const LENS = [0.06, 0.06, 0.07];
  const DESK = [0.52, 0.38, 0.26];

  function id() {
    return new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  }
  function mul(a, b) {
    const o = new Float32Array(16);
    for (let c = 0; c < 4; c++) {
      for (let r = 0; r < 4; r++) {
        o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] + a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3];
      }
    }
    return o;
  }
  function mulVec(m, v) {
    return [
      m[0] * v[0] + m[4] * v[1] + m[8] * v[2] + m[12] * v[3],
      m[1] * v[0] + m[5] * v[1] + m[9] * v[2] + m[13] * v[3],
      m[2] * v[0] + m[6] * v[1] + m[10] * v[2] + m[14] * v[3],
      m[3] * v[0] + m[7] * v[1] + m[11] * v[2] + m[15] * v[3]
    ];
  }
  function persp(fovy, aspect, near, far) {
    const f = 1 / Math.tan(fovy / 2);
    const nf = 1 / (near - far);
    const o = new Float32Array(16);
    o[0] = f / aspect;
    o[5] = f;
    o[10] = (far + near) * nf;
    o[11] = -1;
    o[14] = 2 * far * near * nf;
    return o;
  }
  function look(eye, at, up) {
    let zx = eye[0] - at[0], zy = eye[1] - at[1], zz = eye[2] - at[2];
    let len = Math.hypot(zx, zy, zz) || 1;
    zx /= len; zy /= len; zz /= len;
    let xx = up[1] * zz - up[2] * zy;
    let xy = up[2] * zx - up[0] * zz;
    let xz = up[0] * zy - up[1] * zx;
    len = Math.hypot(xx, xy, xz) || 1;
    xx /= len; xy /= len; xz /= len;
    const yx = zy * xz - zz * xy;
    const yy = zz * xx - zx * xz;
    const yz = zx * xy - zy * xx;
    const o = new Float32Array(16);
    o[0] = xx; o[1] = xy; o[2] = xz;
    o[4] = yx; o[5] = yy; o[6] = yz;
    o[8] = zx; o[9] = zy; o[10] = zz;
    o[12] = -(xx * eye[0] + xy * eye[1] + xz * eye[2]);
    o[13] = -(yx * eye[0] + yy * eye[1] + yz * eye[2]);
    o[14] = -(zx * eye[0] + zy * eye[1] + zz * eye[2]);
    o[15] = 1;
    return o;
  }
  function trans(x, y, z) {
    const o = id();
    o[12] = x; o[13] = y; o[14] = z;
    return o;
  }
  function rotX(a) {
    const c = Math.cos(a), s = Math.sin(a), o = id();
    o[5] = c; o[6] = s; o[9] = -s; o[10] = c;
    return o;
  }
  function rotY(a) {
    const c = Math.cos(a), s = Math.sin(a), o = id();
    o[0] = c; o[2] = -s; o[8] = s; o[10] = c;
    return o;
  }
  function rotZ(a) {
    const c = Math.cos(a), s = Math.sin(a), o = id();
    o[0] = c; o[1] = s; o[4] = -s; o[5] = c;
    return o;
  }

  function assertCamera() {
    const clip = mulVec(mul(persp(Math.PI / 4, 1, 0.1, 10), look([0, 0, 4], [0, 0, 0], [0, 1, 0])), [0, 0, 0, 1]);
    if (Math.abs(clip[0] / clip[3]) > 1e-3 || Math.abs(clip[1] / clip[3]) > 1e-3) throw new Error("caméra décentrée");
    const right = mulVec(mul(persp(Math.PI / 4, 1, 0.1, 10), look([0, 0, 4], [0, 0, 0], [0, 1, 0])), [1, 0, 0, 1]);
    if (right[0] / right[3] <= 0) throw new Error("axe x inversé");
    const up = mulVec(mul(persp(Math.PI / 4, 1, 0.1, 10), look([0, 0, 4], [0, 0, 0], [0, 1, 0])), [0, 1, 0, 1]);
    if (up[1] / up[3] <= 0) throw new Error("axe y inversé");
  }
  assertCamera();

  function addBox(pos, nrm, sx, sy, sz) {
    const hx = sx / 2, hy = sy / 2, hz = sz / 2;
    const faces = [
      { n: [0, 0, 1], c: [[-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]] },
      { n: [0, 0, -1], c: [[1, -1, -1], [-1, -1, -1], [-1, 1, -1], [1, 1, -1]] },
      { n: [1, 0, 0], c: [[1, -1, 1], [1, -1, -1], [1, 1, -1], [1, 1, 1]] },
      { n: [-1, 0, 0], c: [[-1, -1, -1], [-1, -1, 1], [-1, 1, 1], [-1, 1, -1]] },
      { n: [0, 1, 0], c: [[-1, 1, 1], [1, 1, 1], [1, 1, -1], [-1, 1, -1]] },
      { n: [0, -1, 0], c: [[-1, -1, -1], [1, -1, -1], [1, -1, 1], [-1, -1, 1]] }
    ];
    for (const f of faces) {
      for (const i of [0, 1, 2, 0, 2, 3]) {
        const c = f.c[i];
        pos.push(c[0] * hx, c[1] * hy, c[2] * hz);
        nrm.push(f.n[0], f.n[1], f.n[2]);
      }
    }
  }
  function addSphere(pos, nrm, radius, stacks, slices) {
    const grid = [];
    for (let y = 0; y <= stacks; y++) {
      const phi = y / stacks * Math.PI;
      const row = [];
      for (let x = 0; x <= slices; x++) {
        const theta = x / slices * Math.PI * 2;
        row.push([Math.sin(phi) * Math.cos(theta), Math.cos(phi), Math.sin(phi) * Math.sin(theta)]);
      }
      grid.push(row);
    }
    function push(p) {
      pos.push(p[0] * radius, p[1] * radius, p[2] * radius);
      nrm.push(p[0], p[1], p[2]);
    }
    for (let y = 0; y < stacks; y++) {
      for (let x = 0; x < slices; x++) {
        const a = grid[y][x], b = grid[y + 1][x], c = grid[y + 1][x + 1], d = grid[y][x + 1];
        push(a); push(b); push(d);
        push(d); push(b); push(c);
      }
    }
  }
  function boxMesh(sx, sy, sz) {
    const pos = [], nrm = [];
    addBox(pos, nrm, sx, sy, sz);
    return { pos: pos, nrm: nrm };
  }
  function addCylinder(pos, nrm, radius, length, axis, slices) {
    slices = slices || 20;
    const h = length / 2;
    function put(p, n) {
      let x = p[0], y = p[1], z = p[2], nx = n[0], ny = n[1], nz = n[2];
      if (axis === "x") { const a = x; x = y; y = a; const b = nx; nx = ny; ny = b; }
      else if (axis === "z") { const a = y; y = z; z = a; const b = ny; ny = nz; nz = b; }
      pos.push(x, y, z);
      nrm.push(nx, ny, nz);
    }
    for (let i = 0; i < slices; i++) {
      const a0 = i / slices * Math.PI * 2;
      const a1 = (i + 1) / slices * Math.PI * 2;
      const c0 = Math.cos(a0), s0 = Math.sin(a0), c1 = Math.cos(a1), s1 = Math.sin(a1);
      const ring = [
        [[radius * c0, -h, radius * s0], [c0, 0, s0]],
        [[radius * c1, -h, radius * s1], [c1, 0, s1]],
        [[radius * c1, h, radius * s1], [c1, 0, s1]],
        [[radius * c0, h, radius * s0], [c0, 0, s0]]
      ];
      for (const k of [0, 1, 2, 0, 2, 3]) put(ring[k][0], ring[k][1]);
      put([0, h, 0], [0, 1, 0]); put([radius * c0, h, radius * s0], [0, 1, 0]); put([radius * c1, h, radius * s1], [0, 1, 0]);
      put([0, -h, 0], [0, -1, 0]); put([radius * c1, -h, radius * s1], [0, -1, 0]); put([radius * c0, -h, radius * s0], [0, -1, 0]);
    }
  }
  function addTorus(pos, nrm, ringR, tubeR, major, minor) {
    major = major || 28;
    minor = minor || 12;
    function at(a, b) {
      const ca = Math.cos(a), sa = Math.sin(a), cb = Math.cos(b), sb = Math.sin(b);
      return {
        p: [(ringR + tubeR * cb) * ca, (ringR + tubeR * cb) * sa, tubeR * sb],
        n: [cb * ca, cb * sa, sb]
      };
    }
    for (let i = 0; i < major; i++) {
      const a0 = i / major * Math.PI * 2, a1 = (i + 1) / major * Math.PI * 2;
      for (let j = 0; j < minor; j++) {
        const b0 = j / minor * Math.PI * 2, b1 = (j + 1) / minor * Math.PI * 2;
        const q = [at(a0, b0), at(a1, b0), at(a1, b1), at(a0, b1)];
        for (const k of [0, 1, 2, 0, 2, 3]) {
          pos.push(q[k].p[0], q[k].p[1], q[k].p[2]);
          nrm.push(q[k].n[0], q[k].n[1], q[k].n[2]);
        }
      }
    }
  }
  function meshOf(build) {
    const pos = [], nrm = [];
    build(pos, nrm);
    return { pos: pos, nrm: nrm };
  }

  const BODY_VS = [
    "attribute vec3 aPos;",
    "attribute vec3 aNrm;",
    "uniform mat4 uMvp;",
    "uniform mat4 uModel;",
    "varying vec3 vN;",
    "varying vec3 vP;",
    "void main() {",
    "  vec4 w = uModel * vec4(aPos, 1.0);",
    "  vP = w.xyz;",
    "  vN = mat3(uModel) * aNrm;",
    "  gl_Position = uMvp * vec4(aPos, 1.0);",
    "}"
  ].join("\n");
  const BODY_FS = [
    "precision mediump float;",
    "varying vec3 vN;",
    "varying vec3 vP;",
    "uniform vec3 uColor;",
    "uniform vec3 uLightPos;",
    "uniform vec3 uLightColor;",
    "uniform float uLightOn;",
    "uniform float uEmissive;",
    "uniform float uFlash;",
    "void main() {",
    "  vec3 n = normalize(vN);",
    "  vec3 key = normalize(vec3(0.35, 0.9, 0.4));",
    "  float ndl = clamp(dot(n, key), 0.0, 1.0);",
    "  vec3 col = uColor * (0.30 + 0.70 * ndl);",
    "  float rim = pow(1.0 - clamp(dot(n, normalize(vec3(0.15, 0.25, 1.0))), 0.0, 1.0), 2.2);",
    "  col += uColor * rim * 0.15;",
    "  if (uLightOn > 0.5) {",
    "    vec3 lp = uLightPos - vP;",
    "    float att = clamp(1.0 - length(lp) / 1.45, 0.0, 1.0);",
    "    col += uLightColor * clamp(dot(n, normalize(lp)), 0.0, 1.0) * att * 0.65;",
    "  }",
    "  col = mix(col, uLightColor, clamp(uEmissive, 0.0, 1.0));",
    "  col = mix(col, vec3(1.0), clamp(uFlash, 0.0, 1.0) * 0.55);",
    "  gl_FragColor = vec4(col, 1.0);",
    "}"
  ].join("\n");
  const SCREEN_VS = [
    "attribute vec3 aPos;",
    "attribute vec2 aUv;",
    "uniform mat4 uMvp;",
    "varying vec2 vUv;",
    "void main() {",
    "  vUv = aUv;",
    "  gl_Position = uMvp * vec4(aPos, 1.0);",
    "}"
  ].join("\n");
  const SCREEN_FS = [
    "precision mediump float;",
    "varying vec2 vUv;",
    "uniform sampler2D uTex;",
    "uniform float uFlash;",
    "void main() {",
    "  vec2 d = vUv - vec2(0.5);",
    "  if (dot(d, d) > 0.25) discard;",
    "  vec3 c = texture2D(uTex, vec2(vUv.x, vUv.y)).rgb;",
    "  c = mix(c, vec3(1.0), clamp(uFlash * 1.35, 0.0, 1.0));",
    "  gl_FragColor = vec4(c, 1.0);",
    "}"
  ].join("\n");

  function mount(canvas) {
    if (!root.RuxFace) throw new Error("RuxFace absent");
    const gl = canvas.getContext("webgl", { antialias: true, alpha: false });
    if (!gl) throw new Error("WebGL indisponible");
    const maxU = gl.getParameter(gl.MAX_FRAGMENT_UNIFORM_VECTORS);
    if (maxU < 30) throw new Error("GPU : " + maxU + " uniformes fragment, 30 requis pour RuxFace");
    const face = root.RuxFace.create(gl);

    function shader(type, src) {
      const s = gl.createShader(type);
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) || "shader");
      return s;
    }
    function program(vs, fs) {
      const p = gl.createProgram();
      gl.attachShader(p, shader(gl.VERTEX_SHADER, vs));
      gl.attachShader(p, shader(gl.FRAGMENT_SHADER, fs));
      gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p) || "programme");
      return p;
    }
    function gpuMesh(raw) {
      const pb = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, pb);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(raw.pos), gl.STATIC_DRAW);
      const nb = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, nb);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(raw.nrm), gl.STATIC_DRAW);
      return { pos: pb, nrm: nb, count: raw.pos.length / 3 };
    }
    const bodyProg = program(BODY_VS, BODY_FS);
    const screenProg = program(SCREEN_VS, SCREEN_FS);
    const meshes = {
      desk: gpuMesh(boxMesh(2.6, 0.08, 1.7)),
      shadow: gpuMesh(boxMesh(0.72, 0.012, 0.42)),
      head: gpuMesh(meshOf((p, n) => addSphere(p, n, 0.40, 18, 24))),
      torso: gpuMesh(meshOf((p, n) => addSphere(p, n, 0.26, 14, 18))),
      neck: gpuMesh(meshOf((p, n) => addCylinder(p, n, 0.09, 0.12, "y", 16))),
      bezel: gpuMesh(meshOf((p, n) => addTorus(p, n, 0.31, 0.028, 32, 10))),
      lens: gpuMesh(meshOf((p, n) => addSphere(p, n, 0.028, 8, 10))),
      ear: gpuMesh(meshOf((p, n) => addSphere(p, n, 1, 12, 16))),
      joint: gpuMesh(meshOf((p, n) => addSphere(p, n, 0.055, 8, 10))),
      thigh: gpuMesh(boxMesh(0.13, 0.24, 0.12)),
      shin: gpuMesh(boxMesh(0.12, 0.20, 0.11)),
      foot: gpuMesh(boxMesh(0.22, 0.07, 0.30)),
      sole: gpuMesh(boxMesh(0.23, 0.022, 0.31)),
      strip: gpuMesh(boxMesh(0.18, 0.11, 0.025))
    };
    const screen = {
      pos: gl.createBuffer(),
      uv: gl.createBuffer(),
      count: 6
    };
    gl.bindBuffer(gl.ARRAY_BUFFER, screen.pos);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([
      -0.255, -0.255, 0, 0.255, -0.255, 0, 0.255, 0.255, 0,
      -0.255, -0.255, 0, 0.255, 0.255, 0, -0.255, 0.255, 0
    ]), gl.STATIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, screen.uv);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([
      0, 0, 1, 0, 1, 1,
      0, 0, 1, 1, 0, 1
    ]), gl.STATIC_DRAW);

    const bLoc = {
      mvp: gl.getUniformLocation(bodyProg, "uMvp"),
      model: gl.getUniformLocation(bodyProg, "uModel"),
      color: gl.getUniformLocation(bodyProg, "uColor"),
      lightPos: gl.getUniformLocation(bodyProg, "uLightPos"),
      lightColor: gl.getUniformLocation(bodyProg, "uLightColor"),
      lightOn: gl.getUniformLocation(bodyProg, "uLightOn"),
      em: gl.getUniformLocation(bodyProg, "uEmissive"),
      flash: gl.getUniformLocation(bodyProg, "uFlash"),
      pos: gl.getAttribLocation(bodyProg, "aPos"),
      nrm: gl.getAttribLocation(bodyProg, "aNrm")
    };
    const sLoc = {
      mvp: gl.getUniformLocation(screenProg, "uMvp"),
      flash: gl.getUniformLocation(screenProg, "uFlash"),
      tex: gl.getUniformLocation(screenProg, "uTex"),
      pos: gl.getAttribLocation(screenProg, "aPos"),
      uv: gl.getAttribLocation(screenProg, "aUv")
    };

    let lightOn = false;
    let lightColor = COLORS.yellow.slice();
    let ear = 15, earTarget = 15;
    let gaitDir = 0, gaitTime = 0, phase = 0, amp = 0, lean = 0;
    let yaw = 0, yawTarget = 0;
    let flash = 0, clock = 0;
    let view = look([0.78, 0.82, 1.72], [0, 0.72, 0], [0, 1, 0]);

    function fit() {
      const cssW = canvas.clientWidth || 420;
      const cssH = Math.max(320, Math.round(cssW * 1.18));
      canvas.style.height = cssH + "px";
      const dpr = Math.min(root.devicePixelRatio || 1, 2);
      const w = Math.max(2, Math.round(cssW * dpr));
      const h = Math.max(2, Math.round(cssH * dpr));
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
    }

    function drawBody(mesh, model, color, emissive, vp) {
      gl.uniformMatrix4fv(bLoc.mvp, false, mul(vp, model));
      gl.uniformMatrix4fv(bLoc.model, false, model);
      gl.uniform3fv(bLoc.color, color);
      gl.uniform1f(bLoc.em, emissive);
      gl.bindBuffer(gl.ARRAY_BUFFER, mesh.pos);
      gl.enableVertexAttribArray(bLoc.pos);
      gl.vertexAttribPointer(bLoc.pos, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, mesh.nrm);
      gl.enableVertexAttribArray(bLoc.nrm);
      gl.vertexAttribPointer(bLoc.nrm, 3, gl.FLOAT, false, 0, 0);
      gl.drawArrays(gl.TRIANGLES, 0, mesh.count);
    }

    function frameScene(dt) {
      clock += dt;
      ear += (earTarget - ear) * (1 - Math.exp(-dt * 8));
      if (gaitDir) {
        phase += dt * 7.2 * gaitDir;
        gaitTime -= dt;
        if (gaitTime <= 0) gaitDir = 0;
      }
      amp += ((gaitDir ? 1 : 0) - amp) * (1 - Math.exp(-dt * 8));
      const leanTarget = gaitDir * -0.1;
      lean += (leanTarget - lean) * (1 - Math.exp(-dt * 6));
      if (Math.abs(yawTarget - yaw) > 0.004) {
        const step = Math.max(-dt * 2.6, Math.min(dt * 2.6, yawTarget - yaw));
        yaw += step;
      } else if (yawTarget !== 0) {
        yaw = 0;
        yawTarget = 0;
      }
      flash = Math.max(0, flash - dt * 1.7);
      const bob = Math.abs(Math.sin(phase * 2)) * 0.018 * amp;
      const creep = Math.sin(phase) * 0.03 * amp * (gaitDir || 0);
      const rootM = mul(rotY(yaw), mul(rotX(lean), trans(0, bob, creep)));
      const stepL = Math.sin(phase) * 0.62 * amp * (gaitDir || 1);
      const stepR = -stepL;
      function chain(side, step) {
        const hip = mul(rootM, trans(side * 0.145, 0.50, 0));
        const thigh = mul(hip, mul(rotZ(side * 0.10), mul(rotX(step), trans(0, -0.12, 0))));
        const kneeBend = 0.18 + Math.max(0, step) * 1.05;
        const shin = mul(thigh, mul(trans(0, -0.12, 0), mul(rotX(-kneeBend), trans(0, -0.10, 0))));
        const ankle = mul(shin, trans(0, -0.10, 0));
        const foot = mul(ankle, mul(rotY(side * 0.18), mul(rotX(-(step - kneeBend)), trans(0, -0.045, 0.05))));
        return { hip: hip, thigh: thigh, shin: shin, foot: foot };
      }
      const left = chain(-1, stepL);
      const right = chain(1, stepR);
      const lift = (ear - 15) * Math.PI / 180;
      const head = mul(rootM, trans(0, 1.02, 0));
      const headScale = id();
      headScale[0] = 1.04; headScale[5] = 0.98; headScale[10] = 0.82;
      const torsoScale = id();
      torsoScale[0] = 1.15; torsoScale[5] = 0.85; torsoScale[10] = 0.78;
      const earScale = id();
      earScale[0] = 0.24; earScale[5] = 0.17; earScale[10] = 0.15;
      const earL = mul(head, mul(trans(-0.50, 0.02, 0), mul(rotZ(lift * 0.65), earScale)));
      const earR = mul(head, mul(trans(0.50, 0.02, 0), mul(rotZ(-lift * 0.65), earScale)));
      const lightPos = [head[12], head[13] + 0.05, head[14] + 0.2];

      fit();
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.enable(gl.DEPTH_TEST);
      gl.clearColor(0.17, 0.16, 0.15, 1);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      const proj = persp(32 * Math.PI / 180, canvas.width / Math.max(1, canvas.height), 0.05, 30);
      const vp = mul(proj, view);
      gl.useProgram(bodyProg);
      gl.uniform3fv(bLoc.lightPos, lightPos);
      gl.uniform3fv(bLoc.lightColor, lightColor);
      gl.uniform1f(bLoc.lightOn, lightOn ? 1 : 0);
      gl.uniform1f(bLoc.flash, flash);
      const offStrip = lightOn ? lightColor : [0.55, 0.56, 0.58];
      drawBody(meshes.desk, trans(0, -0.04, 0), DESK, 0, vp);
      drawBody(meshes.shadow, mul(rootM, trans(0, 0.008, 0.04)), [0.28, 0.20, 0.14], 0, vp);
      drawBody(meshes.joint, left.hip, JOINT, 0, vp);
      drawBody(meshes.joint, right.hip, JOINT, 0, vp);
      drawBody(meshes.thigh, left.thigh, PLASTIC, 0, vp);
      drawBody(meshes.thigh, right.thigh, PLASTIC, 0, vp);
      drawBody(meshes.joint, mul(left.thigh, trans(0, -0.12, 0)), JOINT, 0, vp);
      drawBody(meshes.joint, mul(right.thigh, trans(0, -0.12, 0)), JOINT, 0, vp);
      drawBody(meshes.shin, left.shin, PLASTIC, 0, vp);
      drawBody(meshes.shin, right.shin, PLASTIC, 0, vp);
      drawBody(meshes.foot, left.foot, PLASTIC, 0, vp);
      drawBody(meshes.foot, right.foot, PLASTIC, 0, vp);
      drawBody(meshes.sole, mul(left.foot, trans(0, -0.04, 0)), SOLE, 0, vp);
      drawBody(meshes.sole, mul(right.foot, trans(0, -0.04, 0)), SOLE, 0, vp);
      drawBody(meshes.torso, mul(mul(rootM, trans(0, 0.64, 0)), torsoScale), PLASTIC, 0, vp);
      drawBody(meshes.neck, mul(rootM, trans(0, 0.84, 0)), PLASTIC, 0, vp);
      drawBody(meshes.head, mul(head, headScale), PLASTIC, 0, vp);
      drawBody(meshes.ear, earL, PLASTIC, 0, vp);
      drawBody(meshes.ear, earR, PLASTIC, 0, vp);
      drawBody(meshes.strip, mul(head, mul(trans(-0.52, 0.02, 0.12), rotZ(lift * 0.65))), offStrip, lightOn ? 1 : 0, vp);
      drawBody(meshes.strip, mul(head, mul(trans(0.52, 0.02, 0.12), rotZ(-lift * 0.65))), offStrip, lightOn ? 1 : 0, vp);
      drawBody(meshes.bezel, mul(head, trans(0, 0.02, 0.33)), BEZEL, lightOn ? 0.35 : 0, vp);
      drawBody(meshes.lens, mul(head, trans(0, 0.32, 0.24)), LENS, 0, vp);

      gl.useProgram(screenProg);
      gl.uniform1f(sLoc.flash, flash);
      gl.uniform1i(sLoc.tex, 0);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, face.texture);
      const screenM = mul(head, trans(0, 0.02, 0.36));
      gl.uniformMatrix4fv(sLoc.mvp, false, mul(vp, screenM));
      gl.bindBuffer(gl.ARRAY_BUFFER, screen.pos);
      gl.enableVertexAttribArray(sLoc.pos);
      gl.vertexAttribPointer(sLoc.pos, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, screen.uv);
      gl.enableVertexAttribArray(sLoc.uv);
      gl.vertexAttribPointer(sLoc.uv, 2, gl.FLOAT, false, 0, 0);
      gl.drawArrays(gl.TRIANGLES, 0, screen.count);
    }

    let last = (root.performance || performance).now();
    function tick(now) {
      const dt = Math.max(0, Math.min(0.05, (now - last) / 1000));
      last = now;
      face.frame(dt);
      face.draw();
      frameScene(dt);
      root.requestAnimationFrame(tick);
    }
    face.frame(0.016);
    face.draw();
    frameScene(0.016);
    root.requestAnimationFrame(tick);
    root.addEventListener("resize", fit);

    return {
      setTag: function (code) { return face.setTag(code); },
      setEmotion: function (name) { face.setEmotion(name); },
      setParams: function (params, holdMs) { face.setParams(params, holdMs); },
      setLevel: function (lvl, holdMs) { face.setLevel(lvl, holdMs); },
      setLight: function (on, color) {
        lightOn = !!on;
        if (on && COLORS[color]) lightColor = COLORS[color].slice();
      },
      setEars: function (angle) { earTarget = angle; },
      setMotor: function (cmd, durationMs) {
        if (cmd === "stop") { gaitDir = 0; gaitTime = 0; return; }
        if (cmd === "home") {
          gaitDir = 0;
          gaitTime = 0;
          yawTarget = yaw - Math.PI * 2;
          return;
        }
        gaitDir = cmd === "back" ? -1 : 1;
        const ms = (typeof durationMs === "number" && durationMs > 0) ? durationMs : 1200;
        gaitTime = ms / 1000;
      },
      flash: function () { flash = 1; },
      label: function () { return face.label(); }
    };
  }

  root.RuxBody = { mount: mount, _assertCamera: assertCamera };
})(typeof window !== "undefined" ? window : globalThis);
