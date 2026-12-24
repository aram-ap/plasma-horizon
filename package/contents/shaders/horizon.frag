#version 440
// The apra.dev backgrounds: a scene in light, then a dither on top, then screen effects.
// Ported from src/home/engine.js in aram-ap.github.io. Run ./install.sh after editing.

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    // clock
    float time;       // scene time
    float timeNext;   // the time it is fading to when the clock wraps
    float timeFade;   // 0 = time only, 1 = timeNext only
    float twinkle;    // star phase, 0 to 2 pi
    float pulse;      // circuit phase, 0 to 2 pi
    float hue;        // radians added to every colour
    // scene: indexes match `scenes` in Horizon.qml
    float scene;
    float size;
    float tilt;       // radians
    float spin;
    float flatness;
    float disk;
    float diskWidth;
    float ring;
    float beaming;
    float light;      // radians
    float bands;
    float boardAspect;
    float waves;
    float lights;      // share of light slots that are filled
    float lightPhase;  // 0 to 256, wraps
    float lightLength; // in board lengths
    float lightPower;
    float lightGlow;
    // light
    float brightness;
    float contrast;
    float nebula;
    float nebulaScale;
    float stars;
    float starCell;   // device pixels
    float starTwinkle;
    float blend;
    float nebulaTint; // least share of the nebula colour in the haze
    // dither: indexes match `styles` in Horizon.qml
    float dither;
    float cell;       // device pixels
    float tones;
    float gap;
    float strength;
    float softness;
    float glyphCount;
    // effects
    float glow;
    float glowSize;
    float scanlines;
    float scanlineSize; // device pixels
    float grain;
    float vignette;
    vec2 resolution;  // device pixels
    vec2 centre;      // 0 to 1 from the top left
    vec2 mouse;       // device pixels, y up
    vec4 background;
    vec4 primary;
    vec4 secondary;
    vec4 ringColor;   // alpha 0 = use the scene's colours
    vec4 starColor;
    vec4 nebulaColor;
    // stars added by clicking: x, y (device pixels, y up), size 0 to 1
    vec4 click0; vec4 click1; vec4 click2; vec4 click3; vec4 click4; vec4 click5;
    vec4 click6; vec4 click7; vec4 click8; vec4 click9; vec4 click10; vec4 click11;
};
layout(binding = 1) uniform sampler2D glyphs;
layout(binding = 2) uniform sampler2D board;
layout(binding = 3) uniform sampler2D paths; // see tools/make-boards.py

// Evaluates EXPR, which uses t as the time, cross-fading while the clock wraps.
#define TIMED(OUT, EXPR) { float t = time; OUT = EXPR; if (timeFade > 0.) { t = timeNext; OUT = mix(OUT, EXPR, timeFade); } }

float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float starHash(vec2 p) { vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }

float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3. - 2. * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}

float fbm(vec2 p) {
    float a = .5, s = 0.;
    for (int i = 0; i < 4; i++) { s += a * noise(p); p = mat2(1.6, 1.2, -1.2, 1.6) * p; a *= .5; }
    return s;
}

float bayer2(vec2 a) { a = floor(a); return fract(a.x / 2. + a.y * a.y * .75); }
float bayer4(vec2 a) { return bayer2(.5 * a) * .25 + bayer2(a); }
float bayer8(vec2 a) { return bayer4(.5 * a) * .25 + bayer2(a); }

float haze(vec2 u, float t) {
    vec2 q = u * 1.5 * nebulaScale + vec2(t * .012, -t * .006);
    return fbm(q * 1.25 + 2.6 * fbm(q + vec2(1.7, 9.2)) + 3.);
}

// Streaks in the disk. Two copies with their angle seams on opposite sides, blended so neither shows.
float streaks(float er, float an, float t) {
    float a2 = an < 0. ? an + 6.2832 : an, x = er * 5. - t * .05, y = er * 1.5 - t * .12;
    return mix(fbm(vec2(x, a2 * 1.6 + y)), fbm(vec2(x, an * 1.6 + y)), .5 + .5 * cos(an));
}

vec3 rotateHue(vec3 c, float a) {
    const vec3 k = vec3(.57735);
    return clamp(c * cos(a) + cross(k, c) * sin(a) + k * dot(k, c) * (1. - cos(a)), 0., 1.);
}

// Lights running along the traces: brightness at board position s. Each net has light slots
// a fixed distance apart, moving away from the net's start, and a share of them are filled.
float traceLight(vec2 s) {
    const float spacing = .6;
    vec3 d = floor(textureLod(paths, s, 0.).rgb * 255. + .5);
    if (d.r < .5) return 0.;
    float along = (d.g * 256. + d.b) / 65535. * 8.;
    float pace = 1. + floor(fract(d.r * .618) * 3.) * .25; // quarters, so the phase wraps cleanly
    float x = lightPhase * pace + d.r * .381 - along / spacing, slot = floor(x);
    if (starHash(vec2(mod(slot, 64.), d.r)) >= lights) return 0.;
    float behind = (x - slot) * spacing;
    return exp(-behind / lightLength * 3.) * smoothstep(spacing, spacing * .8, behind);
}

float clickStar(vec4 s, vec2 c) {
    if (s.z <= 0.) return 0.;
    vec2 k = abs(c - floor(s.xy / cell));
    return k.x < .5 || k.y < .5 ? max(0., 1. - (k.x + k.y) / (1. + 7. * s.z * clamp(5. / cell, .25, 1.))) : 0.;
}

void main() {
    // y points up, as in WebGL
    vec2 px = vec2(qt_TexCoord0.x, 1. - qt_TexCoord0.y) * resolution;
    vec2 c = floor(px / cell), f = px / cell - c, cc = (c + .5) * cell;
    float mn = min(resolution.x, resolution.y);
    vec2 u = (cc - .5 * resolution) / mn, P = (vec2(centre.x, 1. - centre.y) - .5) * resolution / mn, p = u - P;
    vec2 rp = mat2(cos(tilt), -sin(tilt), sin(tilt), cos(tilt)) * p;

    // L: light. t: how much of the secondary colour. back: the nebula's share of L. rim, body: light from the ring and from what it sits against.
    float L = 0., t2 = 0., back = 0., rim = 0., body = 0., v = 0.;
    bool solid = false; // hides the stars
    float shadow = 0.;  // the inside of the black hole, where nothing may shine

    if ((nebula > 0. && scene > .5 && scene < 6.5) || (glow > 0. && scene > .5)) TIMED(v, haze(u, t))
    if (scene > .5 && scene < 6.5) {
        float nb = smoothstep(.47, .86, v) * .62 * nebula * mix(.3, 1., smoothstep(.04, .42, cc.y / resolution.y));
        back = L = nb * .75;
        t2 = 1. - smoothstep(.42, .7, nb);
    }

    if (scene < .5) {
        // none
    } else if (scene < 1.5) { // planet
        float pr = length(p) / size;
        if (pr < 1.) {
            solid = true; back = 0.;
            vec3 N = vec3(rp / size, sqrt(1. - pr * pr));
            float li = max(0., dot(vec3(p / size, N.z), normalize(vec3(.849 * cos(light), .849 * sin(light), .42)))), b;
            TIMED(b, fbm(vec2((atan(N.x, N.z) + t * .03 * spin) * 1.2, N.y * bands) + fbm(vec2(atan(N.x, N.z) + t * .03 * spin, N.y) * 3.) * .7))
            L = (.02 + li * (.42 + .95 * b) * .9) * smoothstep(1., .985, pr);
            t2 = smoothstep(.44, .6, b);
        }
    } else if (scene < 2.5) { // horizon
        vec2 k = rp + vec2(0., size * 2.);
        float rr = size * 2.3, d = length(k) / rr, sd = 1. - smoothstep(.2, .62, abs(k.x) / rr), cl;
        TIMED(cl, fbm(vec2(atan(k.x, k.y) * 3.2 + t * .02 * spin, d * 7.) + fbm(k * 3.) * .8))
        if (d < 1.) {
            solid = true; back = 0.;
            rim = exp((d - 1.) * 46.) * .6 * ring * sd;
            body = smoothstep(.62, 1., d) * (.1 + .95 * smoothstep(.3, .75, cl)) * .62 * sd;
            L = body + rim;
        } else {
            rim = exp(-(d - 1.) * 16.) * .62 * ring * sd;
            back *= .6;
            L = max(back, rim);
        }
        t2 = smoothstep(.52, .68, cl);
    } else if (scene < 3.5) { // nebula: already drawn
    } else if (scene < 4.5) { // black hole
        vec2 k = rp / size;
        float r = length(k);
        vec2 e = vec2(k.x, k.y * flatness);
        float er = length(e), envelope = smoothstep(.62, .8, er) * (1. - smoothstep(.8 + .3 * diskWidth, .8 + 1.3 * diskWidth, er)), st = 0.;
        if (envelope > 0. || r < 1.8) { // the streaks are invisible elsewhere
            float an = atan(e.y, e.x);
            TIMED(st, streaks(er, an, t * spin))
        }
        float dens = max(0., envelope * (.35 + 1.1 * st) * (1. - beaming * k.x)) * disk, far = smoothstep(-.08, .08, k.y);
        float halo = (exp(-abs(r - .62) * 26.) * .9 + exp(-abs(r - .72) * 7.) * .35 * (.4 + st)) * smoothstep(.54, .6, r) * ring;

        // back to front: nebula, far half of the disk, the hole, the photon ring, then the near half of the disk
        back *= smoothstep(.55, .6, r);
        float dk = dens * (1. - far * (1. - smoothstep(.57, .63, r))) * .85, front = dens * (1. - far), cover = smoothstep(.05, .45, front);
        float behind = max(back, dk);
        L = mix(max(behind, halo), max(behind, front * .85), cover);
        rim = halo * (1. - cover);
        body = max(dk, front);
        solid = r < .95;
        shadow = 1. - smoothstep(.57, .63, r);
        t2 = smoothstep(1., 1.7, er);
    } else if (scene < 5.5) { // dunes
        for (int i = 0; i < 5; i++) {
            float z = float(i), w;
            TIMED(w, fbm(vec2(u.x * (1.1 + z * .22) + z * 7.3 + t * .014 * (1. + z) * spin, z * 3.1)))
            float y = P.y + .22 - z * .15 * (.6 + size) + (w - .5) * (.34 + .06 * z);
            if (u.y < y) {
                solid = true; back = 0.;
                L = exp(-(y - u.y) * (9. - z)) * (.42 + .12 * z) + .03;
                t2 = step(3.5, z);
            }
        }
    } else if (scene < 6.5) { // circuit
        vec2 s = rp / (size * 2.6);
        s.x /= boardAspect;
        s += .5;
        s.y = 1. - s.y;
        float b = 0., run = 0.;
        if (s.x > 0. && s.x < 1. && s.y > 0. && s.y < 1.) {
            vec2 copper = textureLod(board, s, 0.).rg; // copper, closeness to the net that owns this spot
            b = copper.r;
            if (lights > 0.) run = traceLight(s) * lightPower * max(smoothstep(.85, 1., copper.g), copper.g * copper.g * lightGlow);
        }
        float pu = pow(.5 + .5 * sin(length(p) * 9. - pulse), 6.);
        back *= .5;
        body = b * (.2 + .75 * pu * waves);
        L = max(back, body);
        if (b > .2) { t2 = pu * waves; back = 0.; }
        if (run > 0.) {
            // the head takes the ring colour, or the primary one, and the tail the secondary
            float head = smoothstep(.35, .8, run);
            t2 = mix(t2, 1. - head, smoothstep(0., .25, run));
            rim = run * head;
            if (run > L) back = 0.;
            L = max(L, run);
        }
    }

    L += glow * .5 * smoothstep(glowSize, 0., length(cc - mouse) / mn) * (.3 + v) * step(.5, scene) * (1. - shadow);
    float lit = L;
    L = clamp(pow(clamp(L, 0., 1.), contrast) * brightness, 0., 1.);

    // ---- dither ----
    float th = dither < 1.5 ? bayer8(c) : dither < 2.5 ? bayer4(c) + .03 : dither < 3.5 ? bayer2(c) + .125 : dither < 4.5 ? hash(c + 3.)
             : dither > 8.5 ? fract(52.9829189 * fract(dot(c, vec2(.06711056, .00583715)))) : bayer8(c);
    if (dither < .5) th = bayer8(c) * .998 + .001;

    float o;
    if (dither < .5) { // halftone
        float d = sqrt(L) * .66;
        o = (1. - smoothstep(d - .07, d + .05, length(f - .5))) * step(.0015, L);
    } else if (dither < 4.5 || dither > 8.5) { // bayer8, bayer4, bayer2, noise, weave
        float g = step(gap * .5, f.x) * step(gap * .5, f.y) * step(f.x, 1. - gap * .5) * step(f.y, 1. - gap * .5);
        o = min(1., floor(L * tones + th) / tones) * g;
    } else if (dither < 5.5) { // lines
        o = (1. - smoothstep(L * .5 - .06, L * .5 + .06, abs(f.y - .5))) * step(.02, L);
    } else if (dither < 6.5) { // hatch
        float a = mod(px.x + px.y, cell * 1.5) / cell, b = mod(px.x - px.y, cell * 1.5) / cell;
        o = step(.12, L) * step(a, .3) * .8;
        o = max(o, step(.38, L) * step(b, .3));
        o = max(o, step(.66, L));
    } else if (dither < 7.5) { // ascii
        o = textureLod(glyphs, vec2((floor(min(L, .999) * glyphCount) + f.x) / glyphCount, 1. - f.y), 0.).r;
    } else o = L; // smooth
    o = mix(L, o, strength);

    float t = t2 * blend, ti = dither > 7.5 && dither < 8.5 ? t : t <= 0. ? 0. : step(th, min(t * 1.15, 1.));
    ti = mix(t, ti, strength);

    vec3 col = mix(primary.rgb, secondary.rgb, ti);
    if (ringColor.a > 0. && rim > 0.) col = mix(col, ringColor.rgb, smoothstep(.2, .8, rim / (rim + body)));
    if (back > 0.) col = mix(col, mix(starColor.rgb, nebulaColor.rgb, max(ti, nebulaTint)), smoothstep(.9, 1., back / max(lit, 1e-4)));

    o *= mix(1., .16 + .84 * smoothstep(0., .75, L), softness);

    bool ascii = dither > 6.5 && dither < 7.5;
    if (!solid && (ascii ? L * glyphCount < 1. : o < .3)) {
        vec2 sc = px / starCell, si = floor(sc);
        float s = starHash(si + 7.);
        if (s > 1. - .0075 * stars) {
            o = mix(1., .55 + .45 * sin(twinkle + s * 9000.), starTwinkle) * (dither < .5 ? step(length(sc - si - .5), .34) : 1.);
            if (ascii) o *= textureLod(glyphs, vec2((floor(.6 * glyphCount) + sc.x - si.x) / glyphCount, 1. - (sc.y - si.y)), 0.).r;
            col = starColor.rgb;
        }
    }

    float cs = max(max(max(clickStar(click0, c), clickStar(click1, c)), max(clickStar(click2, c), clickStar(click3, c))),
               max(max(max(clickStar(click4, c), clickStar(click5, c)), max(clickStar(click6, c), clickStar(click7, c))),
                   max(max(clickStar(click8, c), clickStar(click9, c)), max(clickStar(click10, c), clickStar(click11, c)))));
    if (cs > 0. && shadow < .5) { o = max(o, cs); col = starColor.rgb; }

    // ---- screen effects ----
    vec3 rgb = mix(background.rgb, col, clamp(o, 0., 1.));
    if (hue != 0.) rgb = rotateHue(rgb, hue);
    float n = hash(floor(px) + 11.);
    if (grain > 0.) rgb = mix(rgb, vec3(.6), grain * clamp(n * 1.4 - .4, 0., 1.));
    if (scanlines > 0.) rgb *= 1. - scanlines * step(mod(resolution.y - px.y, scanlineSize * 3.), scanlineSize);
    if (vignette > 0.) rgb *= 1. - vignette * smoothstep(.45, 1.1, length(qt_TexCoord0 - .5) * 1.5);
    if (dither > 7.5 && dither < 8.5) rgb += (n - .5) / 255.; // hides banding in smooth gradients
    fragColor = vec4(rgb, 1.) * qt_Opacity;
}
