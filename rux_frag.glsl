#ifdef GL_FRAGMENT_PRECISION_HIGH
#define HP highp
#else
#define HP mediump
#endif
#ifdef RUX_HIGHP
precision HP float;
#else
precision mediump float;
#endif
uniform HP vec4 U[30];

// U0 (480/res, anticrénelage, luminosité, temps)   U1 (dérive x, y, échelle, lunettes)   U2 (couleur, larmes)
// U3..6 œil gauche, U7..10 œil droit : A (cx, cy, rx, ry)  B (paupière haut G, haut D, bas, arc souriant)
//   C (iris x, y, rayon, opacité)  D (halo, hauteur halo, trait fermé, demi-largeur paupière)
// U11,12 / U13,14 sourcils (centre, direction) (demi-longueur, flèche, opacité, épaisseur)
// U15 bouche (x, y coins, demi-largeur, langue)   U16 (milieu haut, milieu bas, ouverture, rondeur des courbes)
// U17 (joues, haut des lunettes, rayon verres, centre verres y)   U18 (-, inclinaison bouche, onde ampl., nb d'ondes)
// U19 (phase onde, spirale, yeux cœur, yeux humides)   U20 (flèche trait fermé G, D, décalage G, D)
// U21 (XD, réflexion, chargement, étincelles)   U22 (colère, sueur, étoiles, cœurs)   U23 (neige, chaleur, cœur doigts, main)
// U24 (anneaux d'écoute, pulsation, zzz, VOILE NOIR 0..1 : le visage s'éteint)   U25 (bouche ronde, cos, sin rotation, ROTATION DE L'ICÔNE rad)
// U26 (chiffre du compte à rebours, pop, prises faites, prises prévues)   U27 (taille de l'icône, ouverture de l'hexagone, flash, opacité des yeux)
// U28 (fusion des yeux 0..1, aplatissement en trait -0,1..1, -, -)

HP float T;
float AA;
const float PI = 3.14159265;

float cover(float d) { return clamp(0.5 - d / AA, 0.0, 1.0); }
vec3 over(vec3 c, vec3 s, float a) { return mix(c, s, a); }
float dot2(vec2 v) { return dot(v, v); }

float ellipseD(vec2 p, vec2 r) {
    float k0 = length(p / r);
    float k1 = length(p / (r * r));
    return k0 * (k0 - 1.0) / max(k1, 1e-4);
}
float segD(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a, ba = b - a;
    return length(pa - ba * clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0));
}
// chiffres 1, 2, 3 du compte à rebours (polylignes ; mêmes coordonnées que ShutterIris.GLYPHS), boîte [-0,4 ; 0,4] x [-0,7 ; 0,7]
float glyphD(vec2 p, float dg) {
    float d = 1e3;
    if (dg < 1.5) {
        d = min(segD(p, vec2(-0.22, -0.38), vec2(0.12, -0.70)), segD(p, vec2(0.12, -0.70), vec2(0.12, 0.70)));
    } else if (dg < 2.5) {
        d = min(segD(p, vec2(-0.36, -0.36), vec2(-0.22, -0.60)), segD(p, vec2(-0.22, -0.60), vec2(0.0, -0.70)));
        d = min(d, min(segD(p, vec2(0.0, -0.70), vec2(0.22, -0.60)), segD(p, vec2(0.22, -0.60), vec2(0.36, -0.36))));
        d = min(d, min(segD(p, vec2(0.36, -0.36), vec2(0.28, -0.12)), segD(p, vec2(0.28, -0.12), vec2(0.0, 0.20))));
        d = min(d, min(segD(p, vec2(0.0, 0.20), vec2(-0.40, 0.70)), segD(p, vec2(-0.40, 0.70), vec2(0.40, 0.70))));
    } else {
        d = min(segD(p, vec2(-0.34, -0.55), vec2(-0.15, -0.70)), segD(p, vec2(-0.15, -0.70), vec2(0.12, -0.70)));
        d = min(d, min(segD(p, vec2(0.12, -0.70), vec2(0.33, -0.52)), segD(p, vec2(0.33, -0.52), vec2(0.33, -0.25))));
        d = min(d, min(segD(p, vec2(0.33, -0.25), vec2(0.12, -0.05)), segD(p, vec2(0.12, -0.05), vec2(-0.08, -0.02))));
        d = min(d, min(segD(p, vec2(-0.08, -0.02), vec2(0.14, 0.0)), segD(p, vec2(0.14, 0.0), vec2(0.36, 0.20))));
        d = min(d, min(segD(p, vec2(0.36, 0.20), vec2(0.36, 0.50)), segD(p, vec2(0.36, 0.50), vec2(0.14, 0.70))));
        d = min(d, min(segD(p, vec2(0.14, 0.70), vec2(-0.14, 0.70)), segD(p, vec2(-0.14, 0.70), vec2(-0.36, 0.55))));
    }
    return d;
}
// arc « parabolique » : corde (centre a.xy, direction a.zw, demi-longueur b.x), flèche b.y
float arcD(vec2 p, vec4 a, vec2 b) {
    vec2 r = p - a.xy;
    float x = dot(r, a.zw);
    float y = dot(r, vec2(-a.w, a.z));
    float L = b.x;
    if (abs(x) > L) return length(vec2(abs(x) - L, y));
    float s = x / L;
    float yc = b.y * (1.0 - s * s);
    float sl = -2.0 * b.y * s / L;
    return abs(y - yc) * inversesqrt(1.0 + sl * sl);
}
// cœur (iq) : p normalisé, pointe en bas (repère y vers le bas)
float heartD(vec2 p, float s) {
    p = vec2(abs(p.x), 0.55 - p.y) / s;
    p.y += 0.0;
    float d;
    if (p.y + p.x > 1.0) d = sqrt(dot2(p - vec2(0.25, 0.75))) - 0.35355;
    else d = sqrt(min(dot2(p - vec2(0.0, 1.0)), dot2(p - 0.5 * max(p.x + p.y, 0.0)))) * sign(p.x - p.y);
    return d * s;
}
// étoile à 5 branches (iq)
float star5(vec2 p, float r, float rf) {
    const vec2 k1 = vec2(0.809016994, -0.587785252);
    const vec2 k2 = vec2(-0.809016994, -0.587785252);
    p.y = -p.y;
    p.x = abs(p.x);
    p -= 2.0 * max(dot(k1, p), 0.0) * k1;
    p -= 2.0 * max(dot(k2, p), 0.0) * k2;
    p.x = abs(p.x);
    p.y -= r;
    vec2 ba = rf * vec2(-k1.y, k1.x) - vec2(0.0, 1.0);
    float h = clamp(dot(p, ba) / dot(ba, ba), 0.0, r);
    return length(p - ba * h) * sign(p.y * ba.x - p.x * ba.y);
}
// étincelle à 4 branches
float sparkD(vec2 p, float s) {
    p = abs(p) / s;
    float d = min(p.x * 0.28 + p.y, p.x + p.y * 0.28) - 0.28;
    return d * s;
}
// arc de cercle (centre c, rayon r, début a0, ouverture sw, en radians) : distance au trait
float ringArc(vec2 p, float r, float a0, float sw) {
    float a = atan(p.y, p.x);
    float rel = mod(a - a0, 2.0 * PI);
    if (rel > sw) return 1e3;
    return abs(length(p) - r);
}
vec2 rot(vec2 p, float a) { float c = cos(a), s = sin(a); return vec2(c * p.x + s * p.y, -s * p.x + c * p.y); }

vec3 eye(vec3 c, vec2 q, vec4 A, vec4 B, vec4 C, vec4 D, vec3 col, float side, float bend, float yoff) {
    vec2 e = q - A.xy;
    vec2 r = A.zw;
    if (abs(e.x) > r.x * 1.6 || abs(e.y) > r.y * 1.75) return c;
    vec4 S = U[19]; vec4 X = U[21];

    // 1) halo
    if (D.x > 0.01) {
        vec2 g = vec2(r.x * 1.4875, D.y);
        float k = length(e / g);
        float a = k < 0.65 ? mix(0.588, 0.235, k / 0.65) : mix(0.235, 0.0, clamp((k - 0.65) / 0.35, 0.0, 1.0));
        c = over(c, col, a * min(D.x, 1.0));
    }

    float alt = max(S.y, S.z);
    // 2) globe visible = ovale ∩ sous la paupière haute ∩ au-dessus de la basse (∩ arc souriant)
    if (C.w > 0.01 && S.z < 0.99) {
        float dE = ellipseD(e, r);
        float W = D.w;
        float sl = (B.y - B.x) / (2.0 * W);
        float yl = B.x + (e.x + W) * sl;
        float d = max(max(dE, (yl - e.y) * inversesqrt(1.0 + sl * sl)), e.y - B.z);
        if (B.w > 0.0) {
            float s = clamp(e.x / W, -1.0, 1.0);
            float yh = r.y * 0.95 - B.w * (1.0 - s * s);
            float sh = 2.0 * B.w * s / W;
            d = max(d, (e.y - yh) * inversesqrt(1.0 + sh * sh));
        }
        float vis = cover(d) * C.w * (1.0 - S.z);
        if (vis > 0.0) {
            vec2 n = e / r - vec2(-0.25, -0.35);
            float gr = length(n) / 1.35;
            vec3 light = col + (1.0 - col) * 0.55;
            vec3 ec = gr < 0.55 ? mix(light, col, gr / 0.55) : mix(col, col * 0.62, clamp((gr - 0.55) / 0.45, 0.0, 1.0));
            vec2 ip = e - C.xy;
            float ir = C.z;
            float ia = 1.0 - S.y;   // iris masqué par la spirale
            if (ia > 0.01) {
                ec = over(ec, col * 0.42, cover(ellipseD(ip, vec2(ir, ir * 1.12))) * ia);
                float pr = ir * 0.62;
                ec = over(ec, vec3(0.024, 0.063, 0.157), cover(ellipseD(ip, vec2(pr, pr * 1.12))) * ia);
                // chargement : anneau sombre + arc lumineux qui tourne (synchro dans les deux yeux)
                if (X.z > 0.01) {
                    vec2 lp = ip / vec2(1.0, 1.1);
                    float lr = ir * 0.82;
                    ec = over(ec, col * 0.62, 0.9 * X.z * cover(abs(length(lp) - lr) - 3.5));
                    float a0 = -T * 4.18879;
                    ec = over(ec, col + (1.0 - col) * 0.92, X.z * cover(ringArc(lp, lr, a0, 1.745) - 3.0));
                    ec = over(ec, col + (1.0 - col) * 0.92, 0.47 * X.z * cover(ringArc(lp, lr, a0 - 0.96, 0.96) - 3.0));
                }
                // réflexion : arc qui tourne dans la pupille
                if (X.y > 0.01) {
                    vec2 tp = ip / vec2(1.0, 1.1);
                    float ar = pr * 0.66;
                    float a0 = T * 4.887;
                    ec = over(ec, col + (1.0 - col) * 0.6, 0.94 * X.y * cover(ringArc(tp, ar, a0, 2.094) - 2.0));
                    ec = over(ec, col + (1.0 - col) * 0.6, 0.31 * X.y * cover(ringArc(tp, ar, a0 - 1.22, 1.22) - 2.0));
                }
                // reflets
                vec2 h = ip - vec2(-0.38, -0.52) * ir;
                vec2 hr = vec2(0.9063 * h.x - 0.4226 * h.y, 0.4226 * h.x + 0.9063 * h.y);
                ec = over(ec, vec3(1.0), 0.92 * ia * cover(ellipseD(hr, vec2(0.30, 0.22) * ir)));
                ec = over(ec, vec3(1.0), 0.75 * ia * cover(length(ip - vec2(0.42, 0.45) * ir) - 0.11 * ir));
            }
            // yeux humides : nappe bleu clair qui monte + gros reflets
            if (S.w > 0.01) {
                float surf = r.y * (0.98 - 0.62 * S.w) + 2.5 * sin(T * 9.0);
                ec = over(ec, vec3(0.588, 0.843, 1.0), 0.78 * S.w * cover(surf - e.y));
                ec = over(ec, vec3(1.0), 0.94 * S.w * cover(length(ip - vec2(-0.15, -0.62) * ir) - 0.36 * ir * S.w));
                ec = over(ec, vec3(1.0), 0.94 * S.w * cover(length(ip - vec2(0.45, 0.05) * ir) - 0.18 * ir * S.w));
            }
            // spirale (étourdi) qui tourne
            if (S.y > 0.01) {
                float sr = min(r.x, r.y) * 0.86;
                vec2 sp = rot(e, T * 5.236);
                float rr = length(sp) / sr;
                float th = atan(sp.y, sp.x) / (2.0 * PI);
                float k = rr * 2.3 - th;
                float ds = abs(fract(k) - 0.5) / 2.3 * sr;
                float m = cover(rr * sr - sr);
                ec = over(ec, vec3(0.024, 0.063, 0.157), S.y * m * cover(ds - 3.75));
            }
            c = over(c, ec, vis);
        }
    }

    // yeux en cœur qui battent
    if (S.z > 0.01) {
        HP float bt = fract(T / 1.1);
        float beat = 1.0 + 0.10 * exp(-pow((bt - 0.08) * 18.0, 2.0)) + 0.07 * exp(-pow((bt - 0.30) * 18.0, 2.0));
        float hs = r.x * 1.22 * beat * (0.6 + 0.4 * S.z);
        float dh = heartD(e, hs);
        vec3 hc = col + (1.0 - col) * 0.15;
        hc = mix(hc + (1.0 - hc) * 0.35, hc * 0.8, clamp((e.y / hs + 0.5), 0.0, 1.0));
        c = over(c, hc, S.z * cover(dh));
        c = over(c, vec3(1.0), 0.8 * S.z * cover(ellipseD(rot(e - vec2(-0.42, -0.2) * hs, -0.5), vec2(0.16, 0.09) * hs)));
    }

    // 3) œil fermé : trait courbe lumineux (« ‿ », « ∩ » en pleurs, « ^ » en clin d'œil)
    if (D.z > 0.01) {
        float d = arcD(e, vec4(0.0, r.y * (0.62 + yoff), 1.0, 0.0), vec2(r.x * 0.85, r.y * bend)) - 4.0;
        c = over(c, col, cover(d) * D.z);
    }
    // rire XD : chevrons
    if (X.x > 0.01) {
        HP float sq = 1.0 + 0.08 * sin(T * 13.0);
        vec2 hp = vec2(r.x * 0.5 * side, 0.0); float tx = -r.x * 0.42 * side; float hy = r.y * 0.42 / sq;
        float d = min(segD(e, vec2(hp.x, -hy), vec2(tx, 0.0)), segD(e, vec2(tx, 0.0), vec2(hp.x, hy))) - 6.5;
        c = over(c, col, X.x * cover(d));
    }
    return c;
}

vec3 brow(vec3 c, vec2 q, vec4 A, vec4 B, vec3 col) {
    if (B.z < 0.01 || abs(q.x - A.x) > B.x + 30.0 || abs(q.y - A.y) > B.x + 30.0) return c;
    float d = arcD(q, A, B.xy) - B.w * 0.5;
    return over(c, col * 0.9, cover(d) * B.z);
}

// pièce de main (remplissage sombre + contour)
vec3 part(vec3 c, float d, vec3 inside, vec3 outline, float a) {
    c = over(c, inside, a * cover(d));
    return over(c, outline, a * cover(abs(d) - 2.25));
}

void main() {
    float px = U[0].x;
    AA = U[0].y;
    float bri = U[0].z;
    T = U[0].w;
    HP vec2 p = vec2(gl_FragCoord.x, (480.0 / px) - gl_FragCoord.y) * px;

    // fond : disque dégradé fixe
    float k = length((p - vec2(240.0, 216.0)) / 205.0);
    vec3 c = k < 0.55 ? mix(vec3(0.086, 0.180, 0.384), vec3(0.059, 0.125, 0.290), k / 0.55)
                      : mix(vec3(0.059, 0.125, 0.290), vec3(0.043, 0.094, 0.227), clamp((k - 0.55) / 0.45, 0.0, 1.0));

    vec3 c0 = c;   // fond seul (palette « face » de l'obturateur : le visage s'éteint vers ce fond)

    // repère du visage : dérive + respiration + tremblements, rotation (tête penchée), échelle
    HP vec2 q0 = p - vec2(240.0) - U[1].xy;
    vec2 q = vec2(U[25].y * q0.x + U[25].z * q0.y, -U[25].z * q0.x + U[25].y * q0.y) / U[1].z;
    vec3 col = U[2].rgb;
    vec3 lightCol = col + (1.0 - col) * 0.6;

    // (écran noir pendant l'obturateur : le visage n'est pas calculé — branche uniforme)
    if (U[24].w < 0.995 && abs(q.x) < 232.0 && abs(q.y) < 232.0) {
        // anneaux d'écoute
        vec4 H = U[24];
        if (H.x > 0.01) {
            for (int i = 0; i < 2; i++) {
                HP float ph = fract(T / 1.6 + float(i) * 0.5);
                float rr = 150.0 + 45.0 * ph;
                float wd = 5.0 - 3.0 * ph;
                float a = H.x * (1.0 - ph) * (0.18 + 0.12 * H.y);
                c = over(c, col, a * cover(abs(length(q - vec2(0.0, -10.0)) - rr) - wd * 0.5));
            }
        }

        c = eye(c, q, U[3], U[4], U[5], U[6], col, -1.0, U[20].x, U[20].z);
        c = eye(c, q, U[7], U[8], U[9], U[10], col, 1.0, U[20].y, U[20].w);
        c = brow(c, q, U[11], U[12], col);
        c = brow(c, q, U[13], U[14], col);

        // lunettes demi-lune (coaching)
        float ga = U[1].w;
        if (ga > 0.01 && q.y > U[17].y - 60.0 && q.y < U[17].y + 60.0) {
            vec3 fc = vec3(0.910, 0.729, 0.471);
            float top = U[17].y; float rr = U[17].z; float ccy = U[17].w;
            float ax = abs(q.x);
            vec2 lq = vec2(ax - 98.0, q.y);
            float dc = length(lq - vec2(0.0, ccy)) - rr;
            float lens = max(dc, top - q.y);
            c = over(c, vec3(0.588, 0.784, 0.824), 0.18 * ga * cover(lens));
            float dFrame = max(abs(dc) - 2.5, top - q.y);
            float dBar = length(vec2(max(abs(lq.x) - 70.0, 0.0), q.y - top)) - 2.5;
            float dBridge = arcD(q, vec4(0.0, top + 4.0, 1.0, 0.0), vec2(28.0, -8.0)) - 2.25;
            float dTemple = segD(vec2(ax, q.y), vec2(168.0, top + 4.0), vec2(212.0, top - 22.0)) - 2.0;
            c = over(c, fc, ga * cover(min(min(dFrame, dBar), dBridge)));
            c = over(c, fc, 0.75 * ga * cover(dTemple));
        }

        // joues (rosées ; bleutées quand il fait froid)
        float bl = U[17].x;
        if (bl > 0.01 && q.y > 25.0 && q.y < 75.0) {
            vec2 bq = vec2(abs(q.x) - 132.0, q.y - 50.0) / vec2(34.0, 14.0);
            vec3 bc = mix(vec3(1.0, 0.431, 0.588), vec3(0.6, 0.8, 1.0), U[23].x);
            c = over(c, bc, 0.38 * bl * clamp(1.0 - dot(bq, bq), 0.0, 1.0));
        }

        // bouche : deux courbes (haut / bas) entre les coins, inclinaison, ondulation ; grande ouverture → ovale
        vec4 M = U[15]; vec4 N = U[16]; vec4 R = U[18];
        float mx = q.x - M.x;
        float amp = R.z * (1.0 - clamp(N.z * 4.0, 0.0, 1.0));
        if (abs(mx) < M.z + 14.0 && q.y > min(M.y, N.x) - 20.0 - abs(R.y) - amp && q.y < N.y + 20.0 + abs(R.y)) {
            float s = mx / M.z;
            float dIn;
            if (abs(s) >= 1.0) {
                dIn = length(vec2(abs(mx) - M.z, q.y - (M.y - R.y * sign(mx))));
            } else {
                float w = 1.0 - s * s;
                float g = pow(w, N.w);
                float gp = N.w * pow(max(w, 0.02), N.w - 1.0) * (-2.0 * s / M.z);
                HP float wa = R.w * PI * s + U[19].x;
                float sw = sqrt(w);
                float wave = amp * sin(wa) * sw;
                float waveP = amp * R.w * PI * cos(wa) * sw / M.z;
                float base = M.y - R.y * s + wave;
                float baseP = -R.y / M.z + waveP;
                float yu = base + (N.x - M.y) * g;
                float yl = base + (N.y - M.y) * g;
                float du = (yu - q.y) * inversesqrt(1.0 + pow((N.x - M.y) * gp + baseP, 2.0));
                float dl = (q.y - yl) * inversesqrt(1.0 + pow((N.y - M.y) * gp + baseP, 2.0));
                dIn = max(du, dl);
            }
            float rnd = U[25].x;
            if (rnd > 0.01) {
                float cy = (N.x + N.y) * 0.5; float ry = max((N.y - N.x) * 0.5, 1.0);
                dIn = mix(min(dIn, 40.0), ellipseD(vec2(mx, q.y - cy), vec2(M.z, ry)), rnd);
            }
            if (dIn < 0.0) {
                vec3 ic = vec3(0.020, 0.047, 0.125);
                if (M.w > 0.01) {
                    float ty = N.y - (N.y - N.x) * 0.18 + 8.0;
                    ic = over(ic, col * 0.45, 0.85 * M.w * cover(ellipseD(vec2(mx, q.y - ty), vec2(M.z * 0.55, 22.0))));
                }
                c = over(c, ic, cover(dIn));
            }
            c = over(c, col, cover(abs(dIn) - 6.0));
        }

        // larmes : deux rivières bleues qui ondulent sous les yeux
        float tr = U[2].w;
        if (tr > 0.01 && q.y > 0.0 && q.y < 185.0 && abs(abs(q.x) - 106.0) < 32.0) {
            float f = clamp((q.y - 4.0) / 170.0, 0.0, 1.0);
            float sd = sign(q.x);
            float cx = 106.0 + 3.5 * sin(f * 8.0 - T * 9.0 + sd * 1.7);
            float hw = 9.0 + 9.0 * f;
            float dy = max(4.0 - q.y, q.y - 176.0);
            c = over(c, vec3(0.314, 0.667, 1.0), tr * cover(max(abs(abs(q.x) - cx) - hw, dy)));
            c = over(c, vec3(0.745, 0.922, 1.0), 0.8 * tr * cover(max(abs(abs(q.x) - cx + hw * 0.35) - hw * 0.18, dy + 6.0)));
        }

        // main du « 🤔 » : poing fixe, l'index tapote le coin de la bouche
        vec4 E = U[23];
        if (E.w > 0.01) {
            float a = smoothstep(0.0, 1.0, E.w);
            vec2 hq = q - vec2(72.0, 152.0 + (1.0 - a) * 80.0);
            if (hq.x > -60.0 && hq.x < 70.0 && hq.y > -70.0 && hq.y < 50.0) {
                vec3 ins = vec3(0.031, 0.071, 0.173);
                vec2 bq = abs(hq - vec2(29.0, 5.0)) - vec2(23.0, 29.0) + 18.0;
                float dPalm = length(max(bq, 0.0)) + min(max(bq.x, bq.y), 0.0) - 18.0;
                c = part(c, dPalm, ins, col, a);
                vec2 tq = rot(hq - vec2(40.0, -18.0), 0.6632) + vec2(40.0, -18.0);
                c = part(c, segD(tq, vec2(40.5, -33.5), vec2(40.5, -20.5)) - 6.5, ins, col, a);
                for (int k = 0; k < 3; k++) {
                    float fy = 22.0 - 13.5 * float(k);
                    float tip = -6.0 - 5.0 * float(k);
                    c = part(c, segD(hq, vec2(tip + 6.5, fy), vec2(27.5, fy)) - 6.5, ins, col, a);
                }
                HP float ph = mod(T, 1.8);
                float lift = ph < 0.30 ? sin(PI * ph / 0.30) : ((ph > 0.36 && ph < 0.64) ? 0.75 * sin(PI * (ph - 0.36) / 0.28) : 0.0);
                float ang = radians(205.0 - 30.0 * lift);
                vec2 iq = rot(hq - vec2(14.0, -16.0), ang);
                c = part(c, segD(iq, vec2(-0.5, 0.0), vec2(32.5, 0.0)) - 7.5, ins, col, a);
            }
        }

        // 💢 colère : 4 arcs qui pulsent
        vec4 F = U[22];
        if (F.x > 0.01) {
            vec2 aq = q - vec2(128.0, -142.0);
            if (dot(aq, aq) < 1600.0) {
                HP float pz = 1.0 + 0.12 * sin(T * 6.0);
                float sz = 15.0 * pz;
                float d = 1e3;
                for (int i = 0; i < 4; i++) {
                    vec2 rq = rot(aq, float(i) * PI * 0.5);
                    d = min(d, arcD(rq, vec4(0.0, -sz, 1.0, 0.0), vec2(sz * 0.5, sz * 0.35)));
                }
                c = over(c, vec3(1.0, 0.275, 0.235), F.x * cover(d - 2.5));
            }
        }
        // goutte de sueur qui glisse
        if (F.y > 0.01) {
            HP float ph = fract(T / 2.6);
            float a = F.y * smoothstep(0.0, 0.15, ph) * smoothstep(0.0, 0.25, 1.0 - ph);
            vec2 sq = (q - vec2(168.0, -112.0 + 34.0 * ph * ph)) / 9.0;
            if (dot(sq, sq) < 16.0) {
                float dC = length(sq) - 1.0;
                float dK = max(abs(sq.x) - (1.0 + sq.y / 2.2) * 0.95, max(-sq.y - 2.2, sq.y));
                c = over(c, vec3(0.667, 0.882, 1.0), a * cover(min(dC, dK) * 9.0));
            }
        }
        // étoiles qui tournent au-dessus de la tête (étourdi)
        if (F.z > 0.01 && q.y < -120.0) {
            for (int i = 0; i < 3; i++) {
                HP float ang = T * 3.927 + float(i) * 2.0944;
                float depth = 0.5 + 0.5 * sin(ang);
                vec2 sp = q - vec2(82.0 * cos(ang), -156.0 + 16.0 * sin(ang));
                float sz = (11.0 + 7.0 * depth) * F.z;
                c = over(c, vec3(1.0, 0.839, 0.431), F.z * (0.45 + 0.55 * depth) * cover(star5(sp, sz, 0.45)));
            }
        }
        // petits cœurs qui montent (amour)
        if (F.w > 0.01 && abs(q.x) > 110.0 && q.y < 40.0) {
            for (int i = 0; i < 3; i++) {
                HP float ph = fract(T / 3.0 + float(i) / 3.0);
                float a = F.w * smoothstep(0.0, 0.2, ph) * (1.0 - ph);
                float side = i == 1 ? -1.0 : 1.0;
                vec2 hp = q - vec2(side * (150.0 + 10.0 * float(i)) + 8.0 * sin(T * 2.2 + float(i)), 10.0 - 130.0 * ph);
                float sz = 14.0 + 8.0 * ph;
                c = over(c, col + (1.0 - col) * 0.1, a * cover(heartD(hp / 1.0, sz)));
            }
        }
        // étincelles (encouragement)
        vec4 X = U[21];
        if (X.w > 0.01) {
            vec2 pts[5];
            pts[0] = vec2(-170.0, 55.0); pts[1] = vec2(170.0, 48.0); pts[2] = vec2(-112.0, 140.0);
            pts[3] = vec2(118.0, 136.0); pts[4] = vec2(0.0, -178.0);
            for (int i = 0; i < 5; i++) {
                HP float tw = 0.5 + 0.5 * sin(T * 3.1 + float(i) * 1.9);
                float s = (7.0 + 9.0 * tw) * X.w;
                c = over(c, vec3(1.0, 0.839, 0.431), X.w * (0.45 + 0.55 * tw) * cover(sparkD(q - pts[i], s)));
            }
        }
        // neige, chaleur, cœur avec les doigts
        vec4 G = U[23];
        if (G.x > 0.01) {
            for (int i = 0; i < 9; i++) {
                float fi = float(i);
                HP float ph = fract(T * 0.11 + fi * 0.37);
                vec2 fp = vec2(-180.0 + fi * 45.0 + 10.0 * sin(T * 0.9 + fi), -200.0 + ph * 400.0);
                vec2 fq = q - fp;
                if (dot(fq, fq) < 200.0 && dot(fp, fp) < 196.0 * 196.0) {
                    float sz = 6.0 + mod(fi, 3.0) * 1.5;
                    float rr = T * 0.8 + fi;
                    float d = 1e3;
                    for (int k = 0; k < 3; k++) {
                        vec2 dd = sz * vec2(cos(rr + float(k) * 1.0472), sin(rr + float(k) * 1.0472));
                        d = min(d, segD(fq, -dd, dd));
                    }
                    c = over(c, vec3(0.882, 0.961, 1.0), 0.75 * G.x * cover(d - 1.3));
                }
            }
        }
        if (G.y > 0.01 && q.y < -140.0 && abs(q.x) < 70.0) {
            for (int k = 0; k < 3; k++) {
                float x0 = -46.0 + 46.0 * float(k);
                HP float ph = fract(T * 0.7 + float(k) * 0.33);
                float yb = -150.0 - 40.0 * ph;
                float f = clamp((yb - q.y) / 34.0, 0.0, 1.0);
                float xc = x0 + 6.0 * sin(f * 8.168 + T * 6.0 + float(k));
                float d = max(abs(q.x - xc) - 2.0, max(q.y - yb, yb - 34.0 - q.y));
                c = over(c, vec3(1.0, 0.667, 0.353), 0.6 * G.y * cover(d));
            }
        }
        if (G.z > 0.01) {
            float a = smoothstep(0.0, 1.0, G.z);
            HP float bob = 2.5 * sin(T * 5.712);
            vec2 hq = q - vec2(0.0, 178.0 + (1.0 - a) * 60.0 + bob);
            if (abs(hq.x) < 60.0 && abs(hq.y) < 60.0) {
                float dOut = abs(heartD(hq + vec2(0.0, 6.0), 40.0)) - 6.5;
                c = over(c, col, a * cover(dOut));
                HP float bt = fract(T / 1.1);
                float beat = 1.0 + 0.12 * exp(-pow((bt - 0.08) * 18.0, 2.0)) + 0.08 * exp(-pow((bt - 0.30) * 18.0, 2.0));
                c = over(c, vec3(1.0, 0.471, 0.667), a * cover(heartD(hq + vec2(0.0, 6.0), 15.0 * beat)));
            }
        }
        // « z » du sommeil
        if (H.z > 0.01 && q.x > 60.0 && q.y < -100.0) {
            for (int i = 0; i < 3; i++) {
                HP float ph = fract(T / 3.2 + float(i) / 3.0);
                float a = sin(ph * PI) * 0.8 * H.z;
                float sz = 7.0 + 9.0 * ph;
                vec2 zq = q - vec2(85.0 + 45.0 * ph, -118.0 - 70.0 * ph);
                float d = min(min(segD(zq, vec2(-sz, -sz), vec2(sz, -sz)), segD(zq, vec2(sz, -sz), vec2(-sz, sz))),
                              segD(zq, vec2(-sz, sz), vec2(sz, sz)));
                c = over(c, col, a * cover(d - (1.25 + 0.75 * ph)));
            }
        }
    }
    // fondu du visage : vers le NOIR (palette mono, v4) ou vers le FOND du visage (palette « face », v5)
    float PAL = U[28].z;
    vec3 outc = mix(c, c0 * PAL, U[24].w) * bri;
    // ---- obturateur « photo prise » v5 : aplats nets, couleur du visage figée (U[29].rgb) sur le fond du visage, ou blanc pur sur noir (mono).
    // Repère ÉCRAN (ne suit pas la dérive du visage). Mêmes formes que ShutterIris (rendu Canvas) : deux yeux-pilules qui fusionnent,
    // icône (disque, 6 lamelles, hexagone), flash, points. Inactif (branches uniformes sautées) quand U[24].w = 0 et U[27] = 0.
    vec4 I = U[27];
    HP vec2 s = p - vec2(240.0);
    vec3 sc = mix(vec3(1.0), U[29].rgb, PAL);                // couleur des formes (couleur du visage, sans la luminosité d'état : lisibilité)
    vec3 dk = c0 * (bri * PAL);                                // traits et hexagone : couleur du fond
    if (I.w > 0.003) {
        vec4 M = U[28];
        float grow = PAL * (1.0 - M.x);                        // palette « face » : la pilule part de la taille d'un œil
        float pa = 52.0 + 12.0 * grow + 10.0 * M.y;
        float pb = max(72.0 + 10.0 * grow + (7.0 - 72.0) * M.y, 4.0);
        float pr = min(pa, pb);
        float py = -43.0 * (1.0 - M.x);
        float px0 = 98.0 + (20.0 - 98.0) * M.x;
        float dl = length(max(abs(s - vec2(-px0, py)) - vec2(pa - pr, pb - pr), 0.0)) - pr;
        float dr = length(max(abs(s - vec2(px0, py)) - vec2(pa - pr, pb - pr), 0.0)) - pr;
        outc = over(outc, sc, I.w * cover(min(dl, dr)));
    }
    if (I.x > 0.003) {
        HP float r = length(s);
        float ro = 88.0 * I.x * (1.0 + 0.05 * I.z);
        float disc = cover(r - ro);
        outc = over(outc, mix(sc, sc + (1.0 - sc) * 0.88, I.z), disc);   // flash : couleur du visage éclaircie (quasi blanc)
        float kk = (1.0 - I.z) * disc;                                // traits et hexagone s'effacent au flash
        if (kk > 0.003) {
            float hr = (5.0 + 41.0 * clamp(I.y, 0.0, 1.0)) * I.x;
            HP float rot = U[25].w;
            // hexagone central (apothème = hr·cos 30°)
            HP float ang = atan(s.y, s.x) - rot;
            float af = mod(ang, 1.0471976) - 0.5235988;
            float dh = r * cos(af) - hr * 0.8660254;
            float black = cover(dh);
            // 6 traits : un par sommet, dans le prolongement du côté précédent
            float lw = 1.8 * I.x;
            for (int i = 0; i < 6; i++) {
                float a1 = rot + float(i) * 1.0471976;
                float a0 = a1 - 1.0471976;
                vec2 v1 = hr * vec2(cos(a1), sin(a1));
                vec2 v0 = hr * vec2(cos(a0), sin(a0));
                vec2 dv = normalize(v1 - v0);
                black = max(black, cover(segD(s, v1, v1 + dv * 2.2 * ro) - lw));
            }
            outc = over(outc, dk, kk * black);
            // chiffre du compte à rebours : blanc dans l'hexagone
            vec4 G = U[26];
            if (G.x > 0.5) {
                float gs = 0.78 * hr * G.y;
                outc = over(outc, sc, cover(glyphD(s / gs, G.x) * gs - 0.1 * gs));
            }
        }
        // points d'avancement (prises faites) sous l'icône
        vec4 G2 = U[26];
        if (G2.w > 0.5 && I.x > 0.5) {
            float al = clamp((I.x - 0.5) * 4.0, 0.0, 1.0);
            for (int i = 0; i < 4; i++) {
                if (float(i) < G2.w) {
                    float dd = length(s - vec2((float(i) - (G2.w - 1.0) * 0.5) * 26.0, 128.0));
                    float done = step(float(i) + 0.5, G2.z);
                    outc = over(outc, sc, al * mix(0.45 * cover(abs(dd - 6.0) - 1.1), cover(dd - 6.0), done));
                }
            }
        }
    }
    gl_FragColor = vec4(outc, 1.0);
}
