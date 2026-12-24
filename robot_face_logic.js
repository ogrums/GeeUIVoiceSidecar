  const EYE_L = 0, EYE_R = 4, LOOK_X = 8, LOOK_Y = 9, PUPIL = 10, EYE_W = 11, EYE_H = 12, HAPPY = 13, BROWS = 14;
  const MOUTH_OPEN = 15, MOUTH_SMILE = 16, MOUTH_W = 17, TEARS = 18, BLUSH = 19, GLASSES = 20;
  const GLOW = 21, BRIGHT = 22, COL_R = 23, COL_G = 24, COL_B = 25, BREATH = 26, BREATH_RATE = 27;
  const MOUTH_SHIFT = 28, MOUTH_TILT = 29, MOUTH_WAVE = 30, SHAKE = 31, SCALE = 32, SWAY = 33, HEAD_TILT = 34, SOB = 35;
  const PUPIL_JITTER = 36, ACCENT = 37, THINK = 38, HAND = 39, ANGER = 40, SWEAT = 41, SPIRAL = 42, ORBIT = 43;
  const HEART_EYE = 44, HEARTS = 45, WET = 46, XD = 47, WINK = 48, SNOW = 49, HEAT = 50, FINGER_HEART = 51;
  const LOADER = 52, HALO = 53, ZZZ = 54, N = 55;
  const TAU = Math.PI * 2;
  const FACE_SCALE = 0.9;

  function base() {
    const v = new Float32Array(N);
    v[EYE_L] = v[EYE_R] = 1;
    v[PUPIL] = v[EYE_W] = v[EYE_H] = v[SCALE] = v[BRIGHT] = 1;
    v[MOUTH_SMILE] = 0.3; v[MOUTH_W] = 1; v[GLOW] = 0.6;
    v[COL_R] = 0.37; v[COL_G] = 0.89; v[COL_B] = 1;
    v[BREATH] = 0.3; v[BREATH_RATE] = 0.25;
    return v;
  }
  function browsLike(v, raise, frown, angry, worry) {
    raise = raise || 0; frown = frown || 0; angry = angry || 0; worry = worry || 0;
    v[EYE_L + 3] = (32 * raise - 2 * angry + 8 * worry) / 20;
    v[EYE_L + 2] = (24 * angry - 22 * worry) / 24;
    v[EYE_R + 3] = (6 * frown - 2 * angry + 8 * worry) / 20;
    v[EYE_R + 2] = (14 * frown + 24 * angry - 22 * worry) / 24;
  }
  function color(v, r, g, b) { v[COL_R] = r; v[COL_G] = g; v[COL_B] = b; }
  function eyes(v, open) { v[EYE_L] = v[EYE_R] = open; }

  const PRESETS = {
    idle(v) { eyes(v, 0.62); v[EYE_H] = 0.97; v[MOUTH_SMILE] = 0.25; v[MOUTH_W] = 0.85; v[GLOW] = 0.45; v[BRIGHT] = 0.85; v[BREATH] = 1; v[BREATH_RATE] = 0.18; },
    listening(v) { eyes(v, 1); v[EYE_W] = 1.04; v[EYE_H] = 1.06; v[PUPIL] = 1.08; v[MOUTH_SMILE] = 0.35; v[MOUTH_W] = 0.8; v[GLOW] = 1; v[HALO] = 1; v[BREATH] = 0.3; v[BREATH_RATE] = 0.3; },
    thinking(v) { eyes(v, 1); v[EYE_R] = 0.76; v[LOOK_X] = 0.5; v[LOOK_Y] = -0.55; v[MOUTH_SMILE] = -0.12; v[MOUTH_W] = 0.42; v[MOUTH_SHIFT] = 0.7; v[MOUTH_TILT] = 0.5; v[GLOW] = 0.6; v[BROWS] = 1; browsLike(v, 1, 1, 0, 0); v[HAND] = 1; v[THINK] = 1; v[BREATH] = 0.35; v[BREATH_RATE] = 0.22; },
    speaking(v) { eyes(v, 0.92); v[MOUTH_SMILE] = 0.3; v[MOUTH_W] = 1; v[GLOW] = 0.8; },
    happy(v) { eyes(v, 1); v[HAPPY] = 0.62; v[MOUTH_SMILE] = 1; v[MOUTH_OPEN] = 0.32; v[MOUTH_W] = 1.2; v[GLOW] = 0.85; v[BREATH] = 0.5; v[BREATH_RATE] = 0.3; },
    surprised(v) { eyes(v, 1); v[EYE_W] = 1.1; v[EYE_H] = 1.16; v[PUPIL] = 0.78; v[MOUTH_OPEN] = 0.75; v[MOUTH_SMILE] = 0; v[MOUTH_W] = 0.42; v[GLOW] = 1; v[BREATH] = 0.2; },
    sad(v) { eyes(v, 0.7); v[EYE_L + 1] = v[EYE_R + 1] = 0.55; v[LOOK_Y] = 0.45; v[EYE_H] = 0.95; v[MOUTH_SMILE] = -0.8; v[MOUTH_W] = 0.75; v[GLOW] = 0.35; v[BRIGHT] = 0.85; color(v, 0.4, 0.62, 1); v[BREATH] = 0.6; v[BREATH_RATE] = 0.15; },
    sleepy(v) { eyes(v, 0.03); v[LOOK_Y] = 0.3; v[MOUTH_SMILE] = 0.15; v[MOUTH_W] = 0.55; v[MOUTH_OPEN] = 0.05; v[GLOW] = 0.2; v[BRIGHT] = 0.65; v[ZZZ] = 1; v[BREATH] = 1.4; v[BREATH_RATE] = 0.12; },
    angry(v) { eyes(v, 0.78); v[EYE_L + 1] = v[EYE_R + 1] = -0.62; v[EYE_H] = 0.94; v[PUPIL] = 0.72; v[MOUTH_SMILE] = -0.35; v[MOUTH_W] = 0.62; v[MOUTH_WAVE] = 1; v[GLOW] = 0.75; color(v, 1, 0.42, 0.24); v[BROWS] = 1; browsLike(v, 0, 0, 1, 0); v[SHAKE] = 1.3; v[ANGER] = 1; v[BREATH] = 0.6; v[BREATH_RATE] = 0.45; },
    scared(v) { eyes(v, 1); v[EYE_W] = 1.08; v[EYE_H] = 1.12; v[PUPIL] = 0.46; v[PUPIL_JITTER] = 1; v[MOUTH_SMILE] = -0.25; v[MOUTH_W] = 0.85; v[MOUTH_WAVE] = 1; v[GLOW] = 0.6; v[BRIGHT] = 0.95; color(v, 0.66, 0.84, 1); v[BROWS] = 1; browsLike(v, 0, 0, 0, 1); v[SHAKE] = 1.6; v[SCALE] = 0.93; v[SWEAT] = 1; v[BREATH] = 0.5; v[BREATH_RATE] = 0.6; },
    dizzy(v) { eyes(v, 1); v[SPIRAL] = 1; v[MOUTH_SMILE] = -0.05; v[MOUTH_W] = 0.6; v[MOUTH_WAVE] = 1; v[MOUTH_SHIFT] = -0.25; v[MOUTH_TILT] = 0.6; v[GLOW] = 0.6; color(v, 0.72, 0.66, 1); v[SWAY] = 1; v[ORBIT] = 1; v[BREATH] = 0.4; v[BREATH_RATE] = 0.3; },
    love(v) { eyes(v, 1); v[HEART_EYE] = 1; v[MOUTH_SMILE] = 0.95; v[MOUTH_OPEN] = 0.14; v[MOUTH_W] = 0.95; v[GLOW] = 0.8; color(v, 1, 0.46, 0.72); v[BLUSH] = 1; v[HEARTS] = 1; v[BREATH] = 0.5; v[BREATH_RATE] = 0.3; },
    crying(v) { eyes(v, 1); v[EYE_W] = 1.06; v[EYE_H] = 1.1; v[PUPIL] = 1.22; v[LOOK_Y] = -0.1; v[MOUTH_SMILE] = -0.35; v[MOUTH_W] = 0.5; v[MOUTH_WAVE] = 0.7; v[GLOW] = 0.7; color(v, 0.45, 0.68, 1); v[BROWS] = 1; browsLike(v, 0, 0, 0, 1.1); v[WET] = 1; v[BREATH] = 0.4; v[BREATH_RATE] = 0.6; },
    laugh(v) { eyes(v, 0.03); v[XD] = 1; v[MOUTH_OPEN] = 0.62; v[MOUTH_SMILE] = 1; v[MOUTH_W] = 1.15; v[SOB] = 0.55; v[GLOW] = 0.85; color(v, 1, 0.84, 0.38); v[BREATH] = 0.5; v[BREATH_RATE] = 0.4; },
    disgust(v) { eyes(v, 0.56); v[EYE_R] = 0.34; v[EYE_L + 1] = v[EYE_R + 1] = -0.12; v[LOOK_X] = -0.75; v[LOOK_Y] = 0.1; v[MOUTH_SMILE] = -0.5; v[MOUTH_W] = 0.6; v[MOUTH_TILT] = -0.7; v[MOUTH_SHIFT] = -0.25; v[MOUTH_WAVE] = 0.35; v[BROWS] = 1; browsLike(v, 0, 0, 0.45, 0); v[HEAD_TILT] = -0.6; v[GLOW] = 0.5; color(v, 0.62, 0.86, 0.45); v[BREATH] = 0.4; v[BREATH_RATE] = 0.25; },
    wink(v) { eyes(v, 1); v[HAPPY] = 0.45; v[WINK] = 1; v[MOUTH_SMILE] = 0.9; v[MOUTH_OPEN] = 0.08; v[MOUTH_W] = 0.95; v[MOUTH_SHIFT] = 0.2; v[MOUTH_TILT] = 0.35; v[HEAD_TILT] = 0.5; v[GLOW] = 0.85; v[BREATH] = 0.4; v[BREATH_RATE] = 0.3; },
    pout(v) { eyes(v, 0.7); v[EYE_L + 1] = v[EYE_R + 1] = -0.25; v[LOOK_X] = 0.35; v[LOOK_Y] = 0.35; v[PUPIL] = 0.9; v[MOUTH_SMILE] = -0.65; v[MOUTH_W] = 0.42; v[BROWS] = 1; browsLike(v, 0, 0, 0.55, 0); v[GLOW] = 0.5; v[BRIGHT] = 0.92; v[BREATH] = 0.6; v[BREATH_RATE] = 0.2; },
    bored(v) { eyes(v, 0.42); v[LOOK_X] = -0.8; v[LOOK_Y] = 0.7; v[MOUTH_SMILE] = -0.1; v[MOUTH_W] = 0.6; v[MOUTH_SHIFT] = -0.3; v[GLOW] = 0.35; v[BRIGHT] = 0.8; v[BREATH] = 1.3; v[BREATH_RATE] = 0.12; },
    cold(v) { eyes(v, 0.8); v[EYE_H] = 0.95; v[PUPIL] = 0.8; v[MOUTH_SMILE] = -0.2; v[MOUTH_W] = 0.7; v[MOUTH_WAVE] = 1; v[SHAKE] = 1.1; v[SNOW] = 1; v[BLUSH] = 0.8; v[BROWS] = 1; browsLike(v, 0, 0, 0, 0.6); v[GLOW] = 0.55; color(v, 0.72, 0.92, 1); v[BREATH] = 0.5; v[BREATH_RATE] = 0.5; },
    hot(v) { eyes(v, 0.5); v[EYE_L + 1] = v[EYE_R + 1] = 0.3; v[LOOK_Y] = 0.2; v[MOUTH_OPEN] = 0.22; v[MOUTH_SMILE] = -0.1; v[MOUTH_W] = 0.7; v[HEAT] = 1; v[SWEAT] = 1; v[BLUSH] = 0.7; v[GLOW] = 0.8; color(v, 1, 0.58, 0.3); v[BREATH] = 0.8; v[BREATH_RATE] = 0.6; },
    fingerheart(v) { eyes(v, 1); v[HAPPY] = 0.55; v[MOUTH_SMILE] = 0.9; v[MOUTH_OPEN] = 0.1; v[MOUTH_W] = 0.75; v[BLUSH] = 0.8; v[FINGER_HEART] = 1; v[GLOW] = 0.8; color(v, 1, 0.56, 0.76); v[BREATH] = 0.4; v[BREATH_RATE] = 0.3; },
    waiting(v) { eyes(v, 0.9); v[LOOK_Y] = -0.25; v[PUPIL] = 0.95; v[LOADER] = 1; v[MOUTH_SMILE] = 0.1; v[MOUTH_W] = 0.4; v[GLOW] = 0.7; color(v, 0.6, 0.72, 1); v[BREATH] = 0.4; v[BREATH_RATE] = 0.3; },
    perplexed(v) { eyes(v, 1); v[EYE_R] = 0.85; v[LOOK_X] = -0.35; v[LOOK_Y] = -0.45; v[BROWS] = 1; browsLike(v, 1, 0.6, 0, 0); v[MOUTH_SMILE] = -0.2; v[MOUTH_W] = 0.45; v[MOUTH_SHIFT] = -0.4; v[MOUTH_TILT] = -0.6; v[MOUTH_WAVE] = 0.25; v[HEAD_TILT] = -0.8; v[GLOW] = 0.6; v[BREATH] = 0.35; v[BREATH_RATE] = 0.22; },
    embarrassed(v) { eyes(v, 0.8); v[HAPPY] = 0.3; v[LOOK_X] = 0.7; v[LOOK_Y] = 0.35; v[MOUTH_SMILE] = 0.35; v[MOUTH_W] = 0.8; v[MOUTH_WAVE] = 0.3; v[SWEAT] = 1; v[BLUSH] = 1; v[BROWS] = 1; browsLike(v, 0, 0, 0, 0.6); v[HEAD_TILT] = 0.4; v[GLOW] = 0.6; v[BREATH] = 0.4; v[BREATH_RATE] = 0.3; },
    resigned(v) { eyes(v, 0.45); v[EYE_L + 1] = v[EYE_R + 1] = 0.35; v[LOOK_Y] = 0.6; v[BROWS] = 1; browsLike(v, 0, 0, 0, 0.7); v[MOUTH_SMILE] = -0.35; v[MOUTH_W] = 0.7; v[GLOW] = 0.35; v[BRIGHT] = 0.85; color(v, 0.48, 0.72, 1); v[BREATH] = 1.4; v[BREATH_RATE] = 0.12; },
    yawn(v) { eyes(v, 0.4); v[LOOK_Y] = 0.2; v[MOUTH_SMILE] = 0.1; v[MOUTH_W] = 0.7; v[GLOW] = 0.3; v[BRIGHT] = 0.8; v[BROWS] = 0.6; v[BREATH] = 1; v[BREATH_RATE] = 0.15; },
    coaching(v) { eyes(v, 0.64); v[EYE_H] = 0.96; v[LOOK_Y] = -0.42; v[EYE_L + 1] = v[EYE_R + 1] = 0.08; v[PUPIL] = 0.95; v[MOUTH_SMILE] = 0.18; v[MOUTH_W] = 0.52; v[GLOW] = 0.55; v[BRIGHT] = 0.95; color(v, 0.55, 0.9, 0.78); v[GLASSES] = 1; v[BREATH] = 0.45; v[BREATH_RATE] = 0.2; },
    cheer(v) { eyes(v, 0.9); v[HAPPY] = 0.28; v[EYE_H] = 1.03; v[MOUTH_SMILE] = 0.95; v[MOUTH_OPEN] = 0.18; v[MOUTH_W] = 1.15; v[GLOW] = 0.95; color(v, 0.45, 1, 0.62); v[ACCENT] = 1; v[BREATH] = 0.5; v[BREATH_RATE] = 0.35; }
  };
  PRESETS.finger_heart = PRESETS.fingerheart;
  function cryBurst() {
    const v = base();
    eyes(v, 0.03); v[EYE_H] = 0.95; v[MOUTH_OPEN] = 1; v[MOUTH_SMILE] = -0.9; v[MOUTH_W] = 1.08;
    v[GLOW] = 0.35; color(v, 0.45, 0.66, 1); v[BROWS] = 1; browsLike(v, 0, 0, 0, 1.4); v[TEARS] = 1; v[SOB] = 1;
    v[BREATH] = 0.5; v[BREATH_RATE] = 0.5;
    return v;
  }
  const EMO = { happy: "happy", sad: "sad", angry: "angry", fear: "scared", surprise: "surprised", disgust: "disgust", neutral: "speaking" };

  function smooth01(x) { const c = Math.max(0, Math.min(1, x)); return c * c * (3 - 2 * c); }
  function put(u, i, a, b, c, d) { const o = i * 4; u[o] = a; u[o + 1] = b; u[o + 2] = c; u[o + 3] = d; }

  function create(gl) {
    const vs = gl.createShader(gl.VERTEX_SHADER);
    gl.shaderSource(vs, VERT);
    gl.compileShader(vs);
    const fs = gl.createShader(gl.FRAGMENT_SHADER);
    gl.shaderSource(fs, FRAG);
    gl.compileShader(fs);
    if (!gl.getShaderParameter(fs, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(fs));
    const prog = gl.createProgram();
    gl.attachShader(prog, vs); gl.attachShader(prog, fs);
    gl.bindAttribLocation(prog, 0, "aPos");
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
    const locU = gl.getUniformLocation(prog, "U");
    const tri = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, tri);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);

    const res = 360;
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, res, res, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    const fbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);

    const target = base();
    const cur = base();
    const vel = new Float32Array(N);
    const work = new Float32Array(N);
    const uniforms = new Float32Array(120);
    let preset = "idle";
    let time = 0, presetSince = 0, burst = false;
    let nextBlink = 1.5, blinkStart = -1, blinkDur = 0.16;
    let nextSac = 1, sacX = 0, sacY = 0, sacTX = 0, sacTY = 0;
    let level = 0, syl = 0, sylDur = 0.2, sylAmp = 0.5, sylPause = 0;
    let lookX = 0, lookY = 0, useLook = false;
    let label = "repos";
    const tagBy = {};
    TAGS.forEach((t) => { tagBy[t.tag] = t; });
    PRESETS.idle(target);

    function apply(name, look) {
      const key = PRESETS[name] ? name : "idle";
      preset = key; burst = false; presetSince = time;
      const v = base();
      PRESETS[key](v);
      if (look && (look.x || look.y)) { v[LOOK_X] = look.x; v[LOOK_Y] = look.y; useLook = true; lookX = look.x; lookY = look.y; }
      else useLook = false;
      target.set(v);
    }
    function setTag(code) {
      const tag = tagBy[String(code || "").toLowerCase()] || null;
      const state = tag && tag.state && PRESETS[tag.state] ? tag.state : "idle";
      label = tag ? tag.name : code;
      apply(state, tag ? { x: tag.lx, y: tag.ly } : null);
      return { code: code, name: label, state: state };
    }
    function setEmotion(name) {
      apply(EMO[name] || "speaking", null);
      label = name || "parole";
    }

    function frame(dt) {
      const d = Math.max(0, Math.min(0.1, dt));
      time += d;
      const since = time - presetSince;
      if (preset === "crying" && since > 2.4 && !burst) { target.set(cryBurst()); burst = true; }
      const w = 9;
      let sd = d;
      while (sd > 1e-5) {
        const h = Math.min(sd, 1 / 60); sd -= h;
        for (let i = 0; i < N; i++) {
          const a = w * w * (target[i] - cur[i]) - 2 * w * vel[i];
          vel[i] += a * h;
          cur[i] += vel[i] * h;
        }
      }
      work.set(cur);
      const r = work;
      if (preset === "thinking") {
        r[LOOK_X] += 0.18 * Math.sin(time * TAU / 5.2);
        r[LOOK_Y] += 0.08 * Math.sin(time * TAU / 3.7 + 0.8);
      }
      const winkNow = r[WINK] > 0.01 ? (() => {
        const ph = since % 3.4;
        return r[WINK] * smooth01((ph - 0.3) / 0.15) * (1 - smooth01((ph - 1.7) / 0.2));
      })() : 0;
      if (time >= nextBlink) {
        blinkStart = time; blinkDur = 0.16 + Math.random() * 0.08;
        nextBlink = time + 2.5 + Math.random() * 3.5;
        if (Math.random() < 0.15) nextBlink = time + 0.35;
      }
      const bp = (time - blinkStart) / blinkDur;
      const blink0 = (bp >= 0 && bp <= 1) ? 1 - (bp < 0.4 ? bp / 0.4 : 1 - (bp - 0.4) / 0.6) : 1;
      const blink = blink0 + (1 - blink0) * Math.max(r[SPIRAL], Math.max(r[HEART_EYE], r[XD]));
      if (time >= nextSac) {
        sacTX = (Math.random() - 0.5) * 0.24; sacTY = (Math.random() - 0.5) * 0.16;
        nextSac = time + 1.2 + Math.random() * 2.3;
      }
      const ks = 1 - Math.exp(-18 * d);
      sacX += (sacTX - sacX) * ks; sacY += (sacTY - sacY) * ks;
      let sim = 0;
      if (preset === "speaking") {
        if (sylPause > 0) sylPause -= d;
        else {
          syl += d / sylDur;
          if (syl >= 1) {
            syl = 0; sylDur = 0.16 + Math.random() * 0.14; sylAmp = 0.35 + Math.random() * 0.6;
            if (Math.random() < 0.12) sylPause = 0.25 + Math.random() * 0.35;
          }
          sim = sylAmp * Math.pow(Math.sin(Math.PI * syl), 0.7);
        }
      }
      level += (sim - level) * (1 - Math.exp(-(sim > level ? 30 : 14) * d));
      const breath = Math.sin(time * TAU * r[BREATH_RATE]);
      const bri = Math.max(0.1, Math.min(1, r[BRIGHT] * (1 - 0.07 * (0.5 + 0.5 * Math.sin(time * TAU / 37)))));
      let tx = 7 * Math.sin(time * TAU / 53) + 2.5 * Math.sin(time * TAU / 17.3 + 1.3);
      let ty = 5 * Math.sin(time * TAU / 71 + 0.7) + 2 * Math.sin(time * TAU / 23.1) + breath * 2.2 * r[BREATH];
      if (r[SHAKE] > 0.02) {
        tx += r[SHAKE] * (Math.sin(time * 47) + 0.5 * Math.sin(time * 83 + 1.1)) * 0.8;
        ty += r[SHAKE] * (Math.sin(time * 53 + 0.4) + 0.5 * Math.sin(time * 71 + 2.3)) * 0.6;
      }
      if (r[SOB] > 0.02) {
        const sp = time % 1.5;
        const j = Math.exp(-Math.pow((sp - 0.10) * 22, 2)) + 0.7 * Math.exp(-Math.pow((sp - 0.34) * 22, 2));
        ty -= r[SOB] * 7 * j;
      }
      let rotDeg = r[HEAD_TILT] * 8;
      if (r[SWAY] > 0.01) { tx += r[SWAY] * 6 * Math.sin(time * TAU / 2.4 + 0.7); rotDeg += r[SWAY] * 5 * Math.sin(time * TAU / 2.4); }
      const rot = rotDeg * Math.PI / 180;
      const faceScale = FACE_SCALE * r[SCALE] * (1 + 0.006 * breath * r[BREATH]);
      const u = uniforms;
      put(u, 0, 480 / res, (480 / res) / faceScale, bri, time % 1000);
      put(u, 1, tx, ty, faceScale, smooth01(r[GLASSES]));
      put(u, 2, Math.max(0, Math.min(1, r[COL_R])), Math.max(0, Math.min(1, r[COL_G])), Math.max(0, Math.min(1, r[COL_B])), Math.max(0, Math.min(1, r[TEARS])));
      let lx = r[LOOK_X] + sacX, ly = r[LOOK_Y] + sacY;
      if (r[WET] > 0.01) { lx += r[WET] * 0.03 * Math.sin(time * 31); ly += r[WET] * 0.025 * Math.sin(time * 27 + 1); }
      if (r[PUPIL_JITTER] > 0.01) { lx += r[PUPIL_JITTER] * 0.07 * Math.sin(time * 71); ly += r[PUPIL_JITTER] * 0.06 * Math.sin(time * 59 + 2); }
      lx = Math.max(-1.2, Math.min(1.2, lx)); ly = Math.max(-1.2, Math.min(1.2, ly));
      const rx = 64 * r[EYE_W], ry = 82 * r[EYE_H];
      const halo = Math.max(0, Math.min(1, r[HALO]));
      const pulse = 0.5 + 0.5 * Math.sin(time * TAU / 1.6);
      const glow = Math.max(0, Math.min(1.4, r[GLOW] + 0.25 * pulse * halo + 0.18 * level));
      const inv = Math.max(0, Math.min(1, r[TEARS]));
      for (const side of [-1, 1]) {
        const eo = side < 0 ? r[EYE_L] : r[EYE_R];
        const lid = side < 0 ? r[EYE_L + 1] : r[EYE_R + 1];
        const browA = side < 0 ? r[EYE_L + 2] : r[EYE_R + 2];
        const browH = side < 0 ? r[EYE_L + 3] : r[EYE_R + 3];
        const openEye = side > 0 ? eo * (1 - winkNow) : eo;
        let open = openEye * blink + 0.04 * breath * r[BREATH] * (1 - openEye + 0.1) * smooth01((openEye - 0.12) / 0.2);
        open = Math.max(0, Math.min(1, open));
        const baseU = side < 0 ? 3 : 7;
        put(u, baseU, side * 98 + lx * 12, -42 + ly * 9, rx, ry);
        const W = rx * 1.4, y0c = ry * 0.62, k3 = Math.max(0, Math.min(1, open / 0.3));
        const topC = open >= 0.3 ? -ry * 1.12 + (1 - open) * ry * 2.12 : y0c + (ry * 0.364 - y0c) * k3;
        const tilt = lid * ry * 0.6 * 1.4;
        const yLeft = side < 0 ? topC + tilt : topC - tilt;
        const yRight = side < 0 ? topC - tilt : topC + tilt;
        const bottom = y0c + (ry * 1.15 - y0c) * k3;
        const happyH = (r[HAPPY] > 0.01 && open >= 0.3) ? r[HAPPY] * ry * 1.45 : -1;
        put(u, baseU + 1, yLeft, yRight, bottom, happyH);
        const alt = Math.max(0, Math.min(1, Math.max(r[SPIRAL], r[HEART_EYE])));
        const fade = smooth01((open - 0.04) / 0.12) * (1 - Math.max(0, Math.min(1, r[XD])));
        put(u, baseU + 2, lx * rx * 0.34, ly * ry * 0.30, rx * 0.56 * r[PUPIL], fade);
        const glowA = Math.max(0, Math.min(1.4, glow * (0.35 + 0.65 * open) * smooth01((open - 0.05) / 0.25)));
        const closed = (open < 0.18 ? 1 - open / 0.18 : 0) * (1 - Math.max(0, Math.min(1, r[XD]))) * (1 - alt);
        put(u, baseU + 3, glowA, ry * (0.6 + open) * 0.85, closed, W);
        const a = Math.max(0, Math.min(1, Math.max(r[BROWS], r[GLASSES])));
        const bb = side < 0 ? 11 : 13;
        if (a < 0.01) { put(u, bb, 0, 0, 1, 0); put(u, bb + 1, 1, 0, 0, 1); continue; }
        const by = (-42 + ly * 4.5) - ry * 0.98 - browH * 20 + (1 - a) * 12;
        const bx = side * 98;
        const x0 = bx - side * 40, y0 = by + 8 + browA * 24;
        const xc = bx + side * 5, yc = by - 10;
        const x2 = bx + side * 46, y2 = by + 2 - browA * 7.2;
        const mxc = (x0 + x2) / 2, myc = (y0 + y2) / 2;
        let dx = x2 - x0, dy = y2 - y0;
        const len = Math.hypot(dx, dy) || 1; dx /= len; dy /= len;
        const qx = 0.25 * x0 + 0.5 * xc + 0.25 * x2 - mxc;
        const qy = 0.25 * y0 + 0.5 * yc + 0.25 * y2 - myc;
        const bulge = qx * -dy + qy * dx;
        put(u, bb, mxc, myc, dx, dy);
        put(u, bb + 1, len / 2, bulge, Math.max(0, Math.min(1, 0.75 * a + 0.15 * r[BROWS])), 6 + 4 * Math.max(browA, 0) + 1.5 * r[TEARS]);
      }
      const wob = r[TEARS] * (0.07 * Math.sin(time * 23) + 0.04 * Math.sin(time * 37 + 1));
      const pant = r[HEAT] * (0.13 + 0.13 * Math.sin(time * TAU * 1.6));
      const o = Math.max(0, Math.min(1.2, r[MOUTH_OPEN] + level * 0.9 + wob + pant));
      const wMul = r[MOUTH_W] * (1 - 0.28 * level);
      const smile = r[MOUTH_SMILE] * (1 - 0.4 * level);
      const my = 112, hw = 58 * wMul, cornerY = my - smile * 14;
      const upperMid = my + smile * 8 - o * 10 - o * o * 16;
      const lowerMid = my + smile * 8 + o * 64;
      put(u, 15, lx * 6 + r[MOUTH_SHIFT] * 30, cornerY, hw, smooth01((o - 0.25) / 0.1));
      put(u, 16, upperMid, lowerMid, o, 1 - 0.15 * Math.min(o, 1));
      const ga = smooth01(r[GLASSES]);
      const top = -42 + ry * 0.12 + (1 - ga) * 70;
      const lw = 70, sag = 50 * 0.94, rr = (lw * lw + sag * sag) / (2 * sag);
      put(u, 17, Math.max(0, Math.min(1, r[BLUSH])), top, rr, top + sag - rr);
      let waves = 2, speed = 3, ampBase = 9;
      if (preset === "angry") { waves = 3; speed = 1.5; ampBase = 6; }
      else if (preset === "scared") { waves = 2; speed = 9; ampBase = 9 * (1 + 0.35 * Math.sin(time * 37)); }
      else if (preset === "crying") { waves = 2; speed = 13; ampBase = 9; }
      else if (preset === "cold") { waves = 3; speed = 16; ampBase = 6; }
      put(u, 18, 0, r[MOUTH_TILT] * 9, Math.max(0, Math.min(1, r[MOUTH_WAVE])) * ampBase, waves);
      put(u, 19, (time * speed) % 6283.2, Math.max(0, Math.min(1, r[SPIRAL])), Math.max(0, Math.min(1, r[HEART_EYE])), Math.max(0, Math.min(1, r[WET])));
      const invR = Math.max(inv, winkNow * 0.8);
      put(u, 20, 0.16 * (1 - 2.3 * inv), 0.16 * (1 - 2.3 * invR), 0, -0.25 * winkNow);
      put(u, 21, Math.max(0, Math.min(1, r[XD])), Math.max(0, Math.min(1, r[THINK])), Math.max(0, Math.min(1, r[LOADER])), Math.max(0, Math.min(1, r[ACCENT])));
      put(u, 22, Math.max(0, Math.min(1, r[ANGER])), Math.max(0, Math.min(1, r[SWEAT])), Math.max(0, Math.min(1, r[ORBIT])), Math.max(0, Math.min(1, r[HEARTS])));
      put(u, 23, Math.max(0, Math.min(1, r[SNOW])), Math.max(0, Math.min(1, r[HEAT])), Math.max(0, Math.min(1, r[FINGER_HEART])), Math.max(0, Math.min(1, r[HAND])));
      put(u, 24, halo, pulse, Math.max(0, Math.min(1, r[ZZZ])), 0);
      const round = smooth01((o - 0.5) / 0.4) * smooth01((0.8 - wMul) / 0.3);
      put(u, 25, round, Math.cos(rot), Math.sin(rot), 0);
      put(u, 26, 0, 1, 0, 0);
      put(u, 27, 0, 0, 0, 0);
      put(u, 28, 0, 0, 1, 0);
      put(u, 29, r[COL_R], r[COL_G], r[COL_B], 0);
    }

    function draw() {
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
      gl.viewport(0, 0, res, res);
      gl.useProgram(prog);
      gl.bindBuffer(gl.ARRAY_BUFFER, tri);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
      gl.uniform4fv(locU, uniforms);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    }
    return { setTag, setEmotion, frame, draw, texture: tex, label: () => label };
  }

  return { create: create };
})();
