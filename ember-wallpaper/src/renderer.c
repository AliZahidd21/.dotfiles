#define GL_GLEXT_PROTOTYPES
#include "renderer.h"

#include <EGL/egl.h>
#include <GL/gl.h>
#include <GL/glext.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define BLOOM_MIPS 6

typedef struct {
    float pos_seed[4];
    float vel_heat[4];
    float extra[4];
} ParticleGPU;

struct Renderer {
    int width;
    int height;
    int num_particles;

    double time_sec;
    double flow_time;
    float orbit_angle;
    float prev_pulse;

    GLuint cs_prog;
    GLuint particle_prog;
    GLuint prefilter_prog;
    GLuint downsample_prog;
    GLuint upsample_prog;
    GLuint composite_prog;

    GLuint ssbo;
    GLuint empty_vao;

    GLuint scene_fbo;
    GLuint scene_tex;

    GLuint bloom_fbo[BLOOM_MIPS];
    GLuint bloom_tex[BLOOM_MIPS];
    int bloom_w[BLOOM_MIPS];
    int bloom_h[BLOOM_MIPS];
};

static uint32_t xorshift32(uint32_t *state) {
    uint32_t x = *state;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    *state = x;
    return x;
}

static float randf(uint32_t *state) {
    return (float)(xorshift32(state) & 0x00FFFFFF) / 16777216.0f;
}

static GLuint compile_shader(GLenum type, const char *src, const char *label) {
    GLuint sh = glCreateShader(type);
    glShaderSource(sh, 1, &src, NULL);
    glCompileShader(sh);
    GLint ok = 0;
    glGetShaderiv(sh, GL_COMPILE_STATUS, &ok);
    if (!ok) {
        char log[2048];
        glGetShaderInfoLog(sh, sizeof(log), NULL, log);
        fprintf(stderr, "[shader:%s] compile error:\n%s\n", label, log);
        glDeleteShader(sh);
        return 0;
    }
    return sh;
}

static GLuint link_program(GLuint *shaders, int count, const char *label) {
    GLuint prog = glCreateProgram();
    for (int i = 0; i < count; i++) glAttachShader(prog, shaders[i]);
    glLinkProgram(prog);
    GLint ok = 0;
    glGetProgramiv(prog, GL_LINK_STATUS, &ok);
    if (!ok) {
        char log[2048];
        glGetProgramInfoLog(prog, sizeof(log), NULL, log);
        fprintf(stderr, "[program:%s] link error:\n%s\n", label, log);
        glDeleteProgram(prog);
        prog = 0;
    }
    for (int i = 0; i < count; i++) glDeleteShader(shaders[i]);
    return prog;
}

/* ==================== SHADERS ==================== */

static const char *CS_PARTICLES =
"#version 430 core\n"
"layout(local_size_x = 256) in;\n"
"\n"
"struct Particle {\n"
"    vec4 pos_seed;\n"
"    vec4 vel_heat;\n"
"    vec4 extra;\n"
"};\n"
"\n"
"layout(std430, binding = 0) buffer Particles {\n"
"    Particle particles[];\n"
"};\n"
"\n"
"uniform int   uCount;\n"
"uniform float uDt;\n"
"uniform float uTime;\n"
"uniform float uFlowTime;\n"
"uniform float uShellRadius;\n"
"uniform float uShellSpread;\n"
"uniform float uSpring;\n"
"uniform float uDamping;\n"
"uniform float uSwirl;\n"
"uniform float uTurbulence;\n"
"uniform float uNoiseScale;\n"
"uniform float uImpulse;\n"
"uniform float uPulseBurst;\n"
"uniform float uVerticalBias;\n"
"\n"
"vec3 mod289(vec3 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }\n"
"vec4 mod289(vec4 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }\n"
"vec4 permute(vec4 x) { return mod289(((x * 34.0) + 1.0) * x); }\n"
"vec4 taylorInvSqrt(vec4 r) { return 1.79284291400159 - 0.85373472095314 * r; }\n"
"\n"
"float snoise(vec3 v) {\n"
"    const vec2 C = vec2(1.0 / 6.0, 1.0 / 3.0);\n"
"    const vec4 D = vec4(0.0, 0.5, 1.0, 2.0);\n"
"    vec3 i  = floor(v + dot(v, C.yyy));\n"
"    vec3 x0 = v - i + dot(i, C.xxx);\n"
"    vec3 g  = step(x0.yzx, x0.xyz);\n"
"    vec3 l  = 1.0 - g;\n"
"    vec3 i1 = min(g.xyz, l.zxy);\n"
"    vec3 i2 = max(g.xyz, l.zxy);\n"
"    vec3 x1 = x0 - i1 + C.xxx;\n"
"    vec3 x2 = x0 - i2 + C.yyy;\n"
"    vec3 x3 = x0 - D.yyy;\n"
"    i = mod289(i);\n"
"    vec4 p = permute(permute(permute(\n"
"             i.z + vec4(0.0, i1.z, i2.z, 1.0))\n"
"           + i.y + vec4(0.0, i1.y, i2.y, 1.0))\n"
"           + i.x + vec4(0.0, i1.x, i2.x, 1.0));\n"
"    float n_ = 0.142857142857;\n"
"    vec3 ns = n_ * D.wyz - D.xzx;\n"
"    vec4 j = p - 49.0 * floor(p * ns.z * ns.z);\n"
"    vec4 x_ = floor(j * ns.z);\n"
"    vec4 y_ = floor(j - 7.0 * x_);\n"
"    vec4 x = x_ * ns.x + ns.yyyy;\n"
"    vec4 y = y_ * ns.x + ns.yyyy;\n"
"    vec4 h = 1.0 - abs(x) - abs(y);\n"
"    vec4 b0 = vec4(x.xy, y.xy);\n"
"    vec4 b1 = vec4(x.zw, y.zw);\n"
"    vec4 s0 = floor(b0) * 2.0 + 1.0;\n"
"    vec4 s1 = floor(b1) * 2.0 + 1.0;\n"
"    vec4 sh = -step(h, vec4(0.0));\n"
"    vec4 a0 = b0.xzyw + s0.xzyw * sh.xxyy;\n"
"    vec4 a1 = b1.xzyw + s1.xzyw * sh.zzww;\n"
"    vec3 p0 = vec3(a0.xy, h.x);\n"
"    vec3 p1 = vec3(a0.zw, h.y);\n"
"    vec3 p2 = vec3(a1.xy, h.z);\n"
"    vec3 p3 = vec3(a1.zw, h.w);\n"
"    vec4 norm = taylorInvSqrt(vec4(dot(p0,p0), dot(p1,p1), dot(p2,p2), dot(p3,p3)));\n"
"    p0 *= norm.x; p1 *= norm.y; p2 *= norm.z; p3 *= norm.w;\n"
"    vec4 m = max(0.6 - vec4(dot(x0,x0), dot(x1,x1), dot(x2,x2), dot(x3,x3)), 0.0);\n"
"    m = m * m;\n"
"    return 42.0 * dot(m * m, vec4(dot(p0,x0), dot(p1,x1), dot(p2,x2), dot(p3,x3)));\n"
"}\n"
"\n"
"vec3 snoiseVec3(vec3 x) {\n"
"    float s  = snoise(x);\n"
"    float s1 = snoise(vec3(x.y - 19.1, x.z + 33.4, x.x + 47.2));\n"
"    float s2 = snoise(vec3(x.z + 74.2, x.x - 124.5, x.y + 99.4));\n"
"    return vec3(s, s1, s2);\n"
"}\n"
"\n"
"vec3 curlNoise(vec3 p) {\n"
"    const float e = 0.08;\n"
"    vec3 dx = vec3(e, 0.0, 0.0);\n"
"    vec3 dy = vec3(0.0, e, 0.0);\n"
"    vec3 dz = vec3(0.0, 0.0, e);\n"
"    vec3 p_x0 = snoiseVec3(p - dx); vec3 p_x1 = snoiseVec3(p + dx);\n"
"    vec3 p_y0 = snoiseVec3(p - dy); vec3 p_y1 = snoiseVec3(p + dy);\n"
"    vec3 p_z0 = snoiseVec3(p - dz); vec3 p_z1 = snoiseVec3(p + dz);\n"
"    float x = (p_y1.z - p_y0.z) - (p_z1.y - p_z0.y);\n"
"    float y = (p_z1.x - p_z0.x) - (p_x1.z - p_x0.z);\n"
"    float z = (p_x1.y - p_x0.y) - (p_y1.x - p_y0.x);\n"
"    return vec3(x, y, z) / (2.0 * e);\n"
"}\n"
"\n"
"/* Gradient of scalar simplex noise for luminous filament ridge attraction */\n"
"vec4 snoiseGrad(vec3 p) {\n"
"    const float e = 0.06;\n"
"    float n0 = snoise(p);\n"
"    float gx = (snoise(p + vec3(e, 0.0, 0.0)) - snoise(p - vec3(e, 0.0, 0.0))) / (2.0 * e);\n"
"    float gy = (snoise(p + vec3(0.0, e, 0.0)) - snoise(p - vec3(0.0, e, 0.0))) / (2.0 * e);\n"
"    float gz = (snoise(p + vec3(0.0, 0.0, e)) - snoise(p - vec3(0.0, 0.0, e))) / (2.0 * e);\n"
"    return vec4(gx, gy, gz, n0);\n"
"}\n"
"\n"
"void main() {\n"
"    uint id = gl_GlobalInvocationID.x;\n"
"    if (int(id) >= uCount) return;\n"
"\n"
"    Particle p = particles[id];\n"
"    vec3 pos = p.pos_seed.xyz;\n"
"    vec3 vel = p.vel_heat.xyz;\n"
"    float radialSeed = p.pos_seed.w;\n"
"    float phase = p.extra.z;\n"
"\n"
"    float r = length(pos);\n"
"    if (r < 1e-3 || r > 32.0 || isnan(r)) {\n"
"        float a = phase * 6.2831853;\n"
"        float z = clamp(radialSeed, -0.95, 0.95);\n"
"        float s = sqrt(max(0.0, 1.0 - z * z));\n"
"        pos = vec3(s * cos(a), z, s * sin(a)) * uShellRadius;\n"
"        vel = vec3(0.0);\n"
"        r = uShellRadius;\n"
"    }\n"
"    vec3 dir = pos / r;\n"
"\n"
"    /* 1. Crisp spherical shell restoring spring */\n"
"    /* ~70% form crisp curved fiery veins on the shell; ~30% float as delicate outer sparks */\n"
"    bool isRibbon = (phase <= 0.70);\n"
"    float spreadMul = isRibbon ? 0.24 : 0.42;\n"
"    float targetR = max(0.5, uShellRadius + radialSeed * uShellSpread * spreadMul);\n"
"    vec3 fSpring = (dir * targetR - pos) * (uSpring * 2.6);\n"
"\n"
"    /* 2. Coherent 3D vortex swirl around the sphere */\n"
"    vec3 axis = normalize(vec3(0.22 * sin(uTime * 0.13), 1.0, 0.22 * cos(uTime * 0.11)));\n"
"    vec3 tangent = cross(axis, dir);\n"
"    float tLen = length(tangent);\n"
"    if (tLen > 1e-4) tangent /= tLen;\n"
"    vec3 fSwirl = tangent * (uSwirl * 0.42);\n"
"\n"
"    /* 3. Zero-drift evolving 3D curl potential (never drags particles into a pole!) */\n"
"    vec3 flowOff = vec3(\n"
"        sin(uFlowTime * 0.37) * 1.85,\n"
"        cos(uFlowTime * 0.29) * 1.85,\n"
"        sin(uFlowTime * 0.43 + 1.3) * 1.85\n"
"    );\n"
"    vec3 np = pos * (uNoiseScale * 0.54) + flowOff;\n"
"    vec4 g1 = snoiseGrad(np);\n"
"    vec4 g2 = snoiseGrad(np + vec3(31.4, -17.8, 23.1));\n"
"\n"
"    /* Divergence-free stream velocity projected mostly tangentially along the spherical shell */\n"
"    vec3 stream = cross(g1.xyz, g2.xyz);\n"
"    float sLen = length(stream);\n"
"    if (sLen > 1e-4) stream *= min(sLen, 2.2) / sLen;\n"
"    vec3 streamTan = stream - dir * dot(stream, dir) * 0.65;\n"
"    vec3 fTurb = streamTan * (uTurbulence * 0.55);\n"
"\n"
"    /* Tangential ridge convergence -> thin glowing tendrils wrapped cleanly around the sphere */\n"
"    vec3 fRidge = vec3(0.0);\n"
"    float ridgeProx = 0.0;\n"
"    if (isRibbon) {\n"
"        vec3 toLine = -(g1.xyz * g1.w + g2.xyz * g2.w);\n"
"        toLine -= dir * dot(toLine, dir) * 0.75;\n"
"        float d2 = g1.w * g1.w + g2.w * g2.w;\n"
"        ridgeProx = exp(-d2 * 26.0);\n"
"        fRidge = toLine * (11.5 + uTurbulence * 0.65);\n"
"    } else {\n"
"        vec3 c = curlNoise(np * 0.7);\n"
"        fTurb += (c - dir * dot(c, dir) * 0.5) * (uTurbulence * 0.22);\n"
"    }\n"
"\n"
"    /* 4. Gentle spherical vertical cradle bias (positive = glowing bowl at bottom, 0 = uniform) */\n"
"    vec3 gravDir = vec3(0.0, -sign(uVerticalBias), 0.0);\n"
"    vec3 gravTan = gravDir - dir * dot(gravDir, dir);\n"
"    float poleDamp = 1.0 - max(0.0, dot(dir, gravDir)) * 0.72;\n"
"    vec3 fBias = gravTan * (abs(uVerticalBias) * 1.45 * poleDamp);\n"
"\n"
"    /* 5. Beat impulse + crackling radial pulse */\n"
"    float spatialWave = snoise(pos * 0.45 + vec3(0.0, uTime * 0.5, 0.0));\n"
"    vec3 fImpulse = (dir * (0.15 + 0.85 * spatialWave) + streamTan * 0.35) * (uImpulse * 0.06);\n"
"    vec3 beatKick = (dir * 0.42 + streamTan * 0.42) * (uPulseBurst * (isRibbon ? 0.48 : 0.80));\n"
"\n"
"    vel += (fSpring + fSwirl + fTurb + fRidge + fBias + fImpulse) * uDt + beatKick;\n"
"    vel *= exp(-uDamping * uDt);\n"
"    pos += vel * uDt;\n"
"\n"
"    /* Soft outer radial leash so the orb keeps a crisp spherical silhouette */\n"
"    float maxR = uShellRadius + uShellSpread * 0.52;\n"
"    float newR = length(pos);\n"
"    if (newR > maxR) {\n"
"        pos *= mix(1.0, maxR / newR, 1.0 - exp(-uDt * 8.0));\n"
"    }\n"
"\n"
"    /* Heat stays rich burnt-orange on dust, blazing bright orange-gold right on the razor threads */\n"
"    float spd = length(vel);\n"
"    float heatTarget = clamp((spd - 0.5) / 6.2 + ridgeProx * 0.58 + uPulseBurst * 0.28, 0.0, 1.0);\n"
"    float heat = mix(p.vel_heat.w, heatTarget, 1.0 - exp(-uDt * 9.0));\n"
"\n"
"    p.pos_seed.xyz = pos;\n"
"    p.vel_heat = vec4(vel, heat);\n"
"    particles[id] = p;\n"
"}\n";

static const char *VS_PARTICLES =
"#version 430 core\n"
"struct Particle {\n"
"    vec4 pos_seed;\n"
"    vec4 vel_heat;\n"
"    vec4 extra;\n"
"};\n"
"\n"
"layout(std430, binding = 0) readonly buffer Particles {\n"
"    Particle particles[];\n"
"};\n"
"\n"
"uniform mat4  uView;\n"
"uniform mat4  uProj;\n"
"uniform vec2  uResolution;\n"
"uniform float uParticleSize;\n"
"uniform float uGlow;\n"
"uniform float uColorShift;\n"
"uniform vec3  uColorA;\n"
"uniform vec3  uColorB;\n"
"uniform vec3  uColorC;\n"
"uniform float uDensityScale;\n"
"uniform float uShellRadius;\n"
"uniform float uVerticalBias;\n"
"\n"
"out vec2 vUV;\n"
"out vec3 vColor;\n"
"\n"
"const vec2 CORNERS[4] = vec2[4](\n"
"    vec2(-1.0, -1.0),\n"
"    vec2( 1.0, -1.0),\n"
"    vec2(-1.0,  1.0),\n"
"    vec2( 1.0,  1.0)\n"
");\n"
"\n"
"void main() {\n"
"    Particle p = particles[gl_InstanceID];\n"
"    vec3 pos = p.pos_seed.xyz;\n"
"    vec3 vel = p.vel_heat.xyz;\n"
"    float heat = p.vel_heat.w;\n"
"    float sizeMul = p.extra.x;\n"
"    float colorJit = p.extra.y;\n"
"\n"
"    vec4 viewPos = uView * vec4(pos, 1.0);\n"
"    vec4 clipPos = uProj * viewPos;\n"
"    if (clipPos.w <= 0.1) {\n"
"        gl_Position = vec4(2.0, 2.0, 2.0, 1.0);\n"
"        vUV = vec2(0.0);\n"
"        vColor = vec3(0.0);\n"
"        return;\n"
"    }\n"
"\n"
"    vec2 ndc = clipPos.xy / clipPos.w;\n"
"\n"
"    /* Ultra-fine pinpoint ember dots so intricate interior threads stay crisp & see-through */\n"
"    float pxRadius = (uParticleSize * sizeMul * uResolution.y * 0.76) / max(clipPos.w, 1.0);\n"
"    pxRadius = clamp(pxRadius, 0.82, 2.05);\n"
"\n"
"    vec2 corner = CORNERS[gl_VertexID];\n"
"    vec2 pxOffset = corner * pxRadius;\n"
"    vec2 finalNDC = ndc + (pxOffset * 2.0) / uResolution;\n"
"\n"
"    gl_Position = vec4(finalNDC * clipPos.w, clipPos.z, clipPos.w);\n"
"    vUV = corner;\n"
"\n"
"    /* 3-stop Ember color ramp: rich fiery lava-orange threads -> hot gold-white knots */\n"
"    float t = clamp(heat * 0.42 + colorJit * 0.12 + uColorShift * 0.18, 0.0, 1.0);\n"
"    vec3 col = t < 0.5\n"
"        ? mix(uColorA, uColorB, t * 2.0)\n"
"        : mix(uColorB, uColorC, (t - 0.5) * 2.0);\n"
"\n"
"    /* Cubic heat curve + vertical bowl feathering (warm glowing bottom, soft feathered top) */\n"
"    float depthFade = clamp(34.0 / max(clipPos.w, 8.0), 0.30, 1.40);\n"
"    float normY = clamp(pos.y / max(uShellRadius, 1.0), -1.0, 1.0);\n"
"    float biasedY = (uVerticalBias >= 0.0) ? normY : -normY;\n"
"    float vertFade = mix(1.0, mix(1.40, 0.14, smoothstep(-0.55, 0.85, biasedY)), clamp(abs(uVerticalBias), 0.0, 1.0));\n"
"    float spark = 0.11 + 2.35 * pow(heat, 3.0);\n"
"    vColor = col * (uGlow * uDensityScale * depthFade * vertFade * spark);\n"
"}\n";

static const char *FS_PARTICLES =
"#version 430 core\n"
"in vec2 vUV;\n"
"in vec3 vColor;\n"
"out vec4 fragColor;\n"
"\n"
"void main() {\n"
"    float r2 = dot(vUV, vUV);\n"
"    if (r2 > 1.0) discard;\n"
"    float core = exp(-r2 * 5.2);\n"
"    float a = core * smoothstep(1.0, 0.45, r2);\n"
"    fragColor = vec4(vColor * a, 1.0);\n"
"}\n";

static const char *VS_FULLSCREEN =
"#version 430 core\n"
"out vec2 vUV;\n"
"void main() {\n"
"    vec2 pos = vec2((gl_VertexID == 1) ? 3.0 : -1.0, (gl_VertexID == 2) ? 3.0 : -1.0);\n"
"    vUV = pos * 0.5 + 0.5;\n"
"    gl_Position = vec4(pos, 0.0, 1.0);\n"
"}\n";

static const char *FS_PREFILTER =
"#version 430 core\n"
"in vec2 vUV;\n"
"out vec4 fragColor;\n"
"uniform sampler2D uSrc;\n"
"uniform vec2 uTexel;\n"
"uniform float uThreshold;\n"
"\n"
"vec3 softThresh(vec3 c) {\n"
"    float br = max(c.r, max(c.g, c.b));\n"
"    float knee = uThreshold * 0.5 + 1e-4;\n"
"    float soft = clamp(br - uThreshold + knee, 0.0, 2.0 * knee);\n"
"    soft = (soft * soft) / (4.0 * knee + 1e-4);\n"
"    float contrib = max(soft, br - uThreshold) / max(br, 1e-4);\n"
"    return c * contrib;\n"
"}\n"
"\n"
"float karis(vec3 c) {\n"
"    float l = dot(c, vec3(0.2126, 0.7152, 0.0722));\n"
"    return 1.0 / (1.0 + l);\n"
"}\n"
"\n"
"void main() {\n"
"    /* 9-tap prefilter preserves tiny HDR ember hotspots during 1/2 downsample */\n"
"    vec3 sum = vec3(0.0);\n"
"    for (int y = -1; y <= 1; y++) {\n"
"        for (int x = -1; x <= 1; x++) {\n"
"            vec3 s = texture(uSrc, vUV + uTexel * vec2(float(x), float(y))).rgb;\n"
"            sum += min(softThresh(s), vec3(16.0));\n"
"        }\n"
"    }\n"
"    fragColor = vec4(sum * (1.0 / 6.0), 1.0);\n"
"}\n";

static const char *FS_DOWNSAMPLE =
"#version 430 core\n"
"in vec2 vUV;\n"
"out vec4 fragColor;\n"
"uniform sampler2D uSrc;\n"
"uniform vec2 uTexel;\n"
"\n"
"void main() {\n"
"    vec2 t = uTexel;\n"
"    vec3 a = texture(uSrc, vUV + vec2(-2.0,  2.0) * t).rgb;\n"
"    vec3 b = texture(uSrc, vUV + vec2( 0.0,  2.0) * t).rgb;\n"
"    vec3 c = texture(uSrc, vUV + vec2( 2.0,  2.0) * t).rgb;\n"
"    vec3 d = texture(uSrc, vUV + vec2(-2.0,  0.0) * t).rgb;\n"
"    vec3 e = texture(uSrc, vUV).rgb;\n"
"    vec3 f = texture(uSrc, vUV + vec2( 2.0,  0.0) * t).rgb;\n"
"    vec3 g = texture(uSrc, vUV + vec2(-2.0, -2.0) * t).rgb;\n"
"    vec3 h = texture(uSrc, vUV + vec2( 0.0, -2.0) * t).rgb;\n"
"    vec3 i = texture(uSrc, vUV + vec2( 2.0, -2.0) * t).rgb;\n"
"    vec3 j = texture(uSrc, vUV + vec2(-1.0,  1.0) * t).rgb;\n"
"    vec3 k = texture(uSrc, vUV + vec2( 1.0,  1.0) * t).rgb;\n"
"    vec3 l = texture(uSrc, vUV + vec2(-1.0, -1.0) * t).rgb;\n"
"    vec3 m = texture(uSrc, vUV + vec2( 1.0, -1.0) * t).rgb;\n"
"\n"
"    vec3 col = e * 0.125;\n"
"    col += (a + c + g + i) * 0.03125;\n"
"    col += (b + d + f + h) * 0.0625;\n"
"    col += (j + k + l + m) * 0.125;\n"
"    fragColor = vec4(col, 1.0);\n"
"}\n";

static const char *FS_UPSAMPLE =
"#version 430 core\n"
"in vec2 vUV;\n"
"out vec4 fragColor;\n"
"uniform sampler2D uSrc;\n"
"uniform vec2 uTexel;\n"
"\n"
"void main() {\n"
"    vec2 t = uTexel * 1.25;\n"
"    vec3 a = texture(uSrc, vUV + vec2(-1.0,  1.0) * t).rgb;\n"
"    vec3 b = texture(uSrc, vUV + vec2( 0.0,  1.0) * t).rgb;\n"
"    vec3 c = texture(uSrc, vUV + vec2( 1.0,  1.0) * t).rgb;\n"
"    vec3 d = texture(uSrc, vUV + vec2(-1.0,  0.0) * t).rgb;\n"
"    vec3 e = texture(uSrc, vUV).rgb;\n"
"    vec3 f = texture(uSrc, vUV + vec2( 1.0,  0.0) * t).rgb;\n"
"    vec3 g = texture(uSrc, vUV + vec2(-1.0, -1.0) * t).rgb;\n"
"    vec3 h = texture(uSrc, vUV + vec2( 0.0, -1.0) * t).rgb;\n"
"    vec3 i = texture(uSrc, vUV + vec2( 1.0, -1.0) * t).rgb;\n"
"    vec3 col = (e * 4.0 + (b + d + f + h) * 2.0 + (a + c + g + i)) * (1.0 / 16.0);\n"
"    fragColor = vec4(col, 1.0);\n"
"}\n";

static const char *FS_COMPOSITE =
"#version 430 core\n"
"in vec2 vUV;\n"
"out vec4 fragColor;\n"
"uniform sampler2D uScene;\n"
"uniform sampler2D uBloom;\n"
"uniform float uBloomStrength;\n"
"\n"
"vec3 aces(vec3 x) {\n"
"    const float a = 2.51;\n"
"    const float b = 0.03;\n"
"    const float c = 2.43;\n"
"    const float d = 0.59;\n"
"    const float e = 0.14;\n"
"    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);\n"
"}\n"
"\n"
"void main() {\n"
"    vec3 scene = texture(uScene, vUV).rgb;\n"
"    vec3 bloom = texture(uBloom, vUV).rgb;\n"
"    /* Clean deep obsidian-slate canvas matching SoundViz */\n"
"    vec2 centered = vUV * 2.0 - 1.0;\n"
"    float vig = 1.0 - dot(centered, centered) * 0.15;\n"
"    vec3 bg = vec3(0.0025, 0.0028, 0.0038) * clamp(vig, 0.4, 1.0);\n"
"    vec3 hdr = bg + scene + bloom * (uBloomStrength * 0.54);\n"
"    vec3 mapped = aces(hdr * 1.18);\n"
"    vec3 srgb = pow(mapped, vec3(1.0 / 2.2));\n"
"    /* Tiny ordered dither to eliminate 8-bit dark gradient banding */\n"
"    float n = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);\n"
"    srgb += (n - 0.5) / 255.0;\n"
"    fragColor = vec4(clamp(srgb, 0.0, 1.0), 1.0);\n"
"}\n";

/* ==================== MATRIX HELPERS ==================== */

static void mat4_perspective(float out[16], float fovy_rad, float aspect, float zn, float zf) {
    float f = 1.0f / tanf(fovy_rad * 0.5f);
    memset(out, 0, 16 * sizeof(float));
    out[0] = f / aspect;
    out[5] = f;
    out[10] = (zf + zn) / (zn - zf);
    out[11] = -1.0f;
    out[14] = (2.0f * zf * zn) / (zn - zf);
}

static void mat4_lookat(float out[16], const float eye[3], const float center[3], const float up[3]) {
    float f[3] = { center[0] - eye[0], center[1] - eye[1], center[2] - eye[2] };
    float fl = sqrtf(f[0]*f[0] + f[1]*f[1] + f[2]*f[2]);
    f[0] /= fl; f[1] /= fl; f[2] /= fl;

    float s[3] = {
        f[1]*up[2] - f[2]*up[1],
        f[2]*up[0] - f[0]*up[2],
        f[0]*up[1] - f[1]*up[0]
    };
    float sl = sqrtf(s[0]*s[0] + s[1]*s[1] + s[2]*s[2]);
    s[0] /= sl; s[1] /= sl; s[2] /= sl;

    float u[3] = {
        s[1]*f[2] - s[2]*f[1],
        s[2]*f[0] - s[0]*f[2],
        s[0]*f[1] - s[1]*f[0]
    };

    memset(out, 0, 16 * sizeof(float));
    out[0] = s[0];  out[4] = s[1];  out[8]  = s[2];  out[12] = -(s[0]*eye[0] + s[1]*eye[1] + s[2]*eye[2]);
    out[1] = u[0];  out[5] = u[1];  out[9]  = u[2];  out[13] = -(u[0]*eye[0] + u[1]*eye[1] + u[2]*eye[2]);
    out[2] = -f[0]; out[6] = -f[1]; out[10] = -f[2]; out[14] =  (f[0]*eye[0] + f[1]*eye[1] + f[2]*eye[2]);
    out[15] = 1.0f;
}

/* ==================== FRAMEBUFFERS ==================== */

static GLuint make_hdr_tex(int w, int h) {
    GLuint tex = 0;
    glGenTextures(1, &tex);
    glBindTexture(GL_TEXTURE_2D, tex);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA16F, w, h, 0, GL_RGBA, GL_HALF_FLOAT, NULL);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    return tex;
}

static void destroy_fbos(Renderer *r) {
    if (r->scene_fbo) { glDeleteFramebuffers(1, &r->scene_fbo); r->scene_fbo = 0; }
    if (r->scene_tex) { glDeleteTextures(1, &r->scene_tex); r->scene_tex = 0; }
    for (int i = 0; i < BLOOM_MIPS; i++) {
        if (r->bloom_fbo[i]) { glDeleteFramebuffers(1, &r->bloom_fbo[i]); r->bloom_fbo[i] = 0; }
        if (r->bloom_tex[i]) { glDeleteTextures(1, &r->bloom_tex[i]); r->bloom_tex[i] = 0; }
    }
}

static void create_fbos(Renderer *r, int w, int h) {
    destroy_fbos(r);
    r->width = w > 0 ? w : 1;
    r->height = h > 0 ? h : 1;

    glGenFramebuffers(1, &r->scene_fbo);
    glBindFramebuffer(GL_FRAMEBUFFER, r->scene_fbo);
    r->scene_tex = make_hdr_tex(r->width, r->height);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, r->scene_tex, 0);

    int bw = r->width / 2;
    int bh = r->height / 2;
    for (int i = 0; i < BLOOM_MIPS; i++) {
        if (bw < 2) bw = 2;
        if (bh < 2) bh = 2;
        r->bloom_w[i] = bw;
        r->bloom_h[i] = bh;
        glGenFramebuffers(1, &r->bloom_fbo[i]);
        glBindFramebuffer(GL_FRAMEBUFFER, r->bloom_fbo[i]);
        r->bloom_tex[i] = make_hdr_tex(bw, bh);
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, r->bloom_tex[i], 0);
        bw /= 2;
        bh /= 2;
    }
    glBindFramebuffer(GL_FRAMEBUFFER, 0);
}

/* ==================== PUBLIC API ==================== */

Renderer *renderer_create(int width, int height, int num_particles) {
    Renderer *r = calloc(1, sizeof(*r));
    if (!r) return NULL;
    r->num_particles = num_particles;

    GLuint cs = compile_shader(GL_COMPUTE_SHADER, CS_PARTICLES, "compute");
    if (!cs) { free(r); return NULL; }
    r->cs_prog = link_program(&cs, 1, "compute");

    GLuint ps[2] = {
        compile_shader(GL_VERTEX_SHADER, VS_PARTICLES, "vs_part"),
        compile_shader(GL_FRAGMENT_SHADER, FS_PARTICLES, "fs_part")
    };
    r->particle_prog = link_program(ps, 2, "particles");

    GLuint pre[2] = {
        compile_shader(GL_VERTEX_SHADER, VS_FULLSCREEN, "vs_fs"),
        compile_shader(GL_FRAGMENT_SHADER, FS_PREFILTER, "fs_pre")
    };
    r->prefilter_prog = link_program(pre, 2, "prefilter");

    GLuint dn[2] = {
        compile_shader(GL_VERTEX_SHADER, VS_FULLSCREEN, "vs_fs"),
        compile_shader(GL_FRAGMENT_SHADER, FS_DOWNSAMPLE, "fs_dn")
    };
    r->downsample_prog = link_program(dn, 2, "downsample");

    GLuint up[2] = {
        compile_shader(GL_VERTEX_SHADER, VS_FULLSCREEN, "vs_fs"),
        compile_shader(GL_FRAGMENT_SHADER, FS_UPSAMPLE, "fs_up")
    };
    r->upsample_prog = link_program(up, 2, "upsample");

    GLuint cmp[2] = {
        compile_shader(GL_VERTEX_SHADER, VS_FULLSCREEN, "vs_fs"),
        compile_shader(GL_FRAGMENT_SHADER, FS_COMPOSITE, "fs_cmp")
    };
    r->composite_prog = link_program(cmp, 2, "composite");

    if (!r->cs_prog || !r->particle_prog || !r->prefilter_prog ||
        !r->downsample_prog || !r->upsample_prog || !r->composite_prog) {
        renderer_destroy(r);
        return NULL;
    }

    /* Seed particles uniformly on a thick spherical shell */
    ParticleGPU *init = malloc((size_t)num_particles * sizeof(ParticleGPU));
    uint32_t rng = 0x9E3779B9u;
    for (int i = 0; i < num_particles; i++) {
        float u = randf(&rng) * 2.0f - 1.0f;
        float theta = randf(&rng) * 6.2831853f;
        float s = sqrtf(fmaxf(0.0f, 1.0f - u * u));
        /* Triangular/Gaussian-like radial seed in [-1, 1] */
        float rseed = (randf(&rng) + randf(&rng) + randf(&rng)) * (2.0f / 3.0f) - 1.0f;
        float rad = 4.0f + rseed * 1.6f;

        init[i].pos_seed[0] = s * cosf(theta) * rad;
        init[i].pos_seed[1] = u * rad;
        init[i].pos_seed[2] = s * sinf(theta) * rad;
        init[i].pos_seed[3] = rseed;

        init[i].vel_heat[0] = 0.0f;
        init[i].vel_heat[1] = 0.0f;
        init[i].vel_heat[2] = 0.0f;
        init[i].vel_heat[3] = randf(&rng) * 0.4f;

        init[i].extra[0] = 0.55f + powf(randf(&rng), 1.6f) * 1.15f; /* size variation */
        init[i].extra[1] = randf(&rng);                              /* color jitter */
        init[i].extra[2] = randf(&rng);                              /* phase */
        init[i].extra[3] = 0.0f;
    }

    glGenBuffers(1, &r->ssbo);
    glBindBuffer(GL_SHADER_STORAGE_BUFFER, r->ssbo);
    glBufferData(GL_SHADER_STORAGE_BUFFER, (GLsizeiptr)((size_t)num_particles * sizeof(ParticleGPU)),
                 init, GL_DYNAMIC_COPY);
    glBindBufferBase(GL_SHADER_STORAGE_BUFFER, 0, r->ssbo);
    free(init);

    glGenVertexArrays(1, &r->empty_vao);
    create_fbos(r, width, height);

    fprintf(stderr, "[renderer] OpenGL %s | %d particles | %dx%d HDR+Bloom\n",
            (const char *)glGetString(GL_VERSION), num_particles, width, height);
    return r;
}

void renderer_resize(Renderer *r, int width, int height) {
    if (!r || width <= 0 || height <= 0) return;
    if (width == r->width && height == r->height) return;
    create_fbos(r, width, height);
}

void renderer_step_and_draw(Renderer *r, const SwarmParams *p, const AudioSignals *sig, float dt) {
    if (dt > 0.033f) dt = 0.033f;
    if (dt < 0.0005f) dt = 0.0005f;

    r->time_sec += dt;
    r->flow_time += dt * p->flowSpeed;
    r->orbit_angle += dt * p->orbitSpeed;

    /* Detect rising pulse edge for crisp beat kick */
    float pulse = sig ? sig->values[SIG_DRIVE_PULSE] : 0.0f;
    float pulse_delta = fmaxf(0.0f, pulse - r->prev_pulse);
    r->prev_pulse = pulse;
    float pulse_burst = pulse_delta * (p->impulse * 0.14f);

    /* 1. Compute Shader particle physics step */
    glUseProgram(r->cs_prog);
    glBindBufferBase(GL_SHADER_STORAGE_BUFFER, 0, r->ssbo);
    glUniform1i(glGetUniformLocation(r->cs_prog, "uCount"), r->num_particles);
    glUniform1f(glGetUniformLocation(r->cs_prog, "uDt"), dt);
    glUniform1f(glGetUniformLocation(r->cs_prog, "uTime"), (float)r->time_sec);
    glUniform1f(glGetUniformLocation(r->cs_prog, "uFlowTime"), (float)r->flow_time);
    glUniform1f(glGetUniformLocation(r->cs_prog, "uShellRadius"), p->shellRadius);
    glUniform1f(glGetUniformLocation(r->cs_prog, "uShellSpread"), p->shellSpread);
    glUniform1f(glGetUniformLocation(r->cs_prog, "uSpring"), p->spring);
    glUniform1f(glGetUniformLocation(r->cs_prog, "uDamping"), p->damping);
    glUniform1f(glGetUniformLocation(r->cs_prog, "uSwirl"), p->swirl);
    glUniform1f(glGetUniformLocation(r->cs_prog, "uTurbulence"), p->turbulence);
    glUniform1f(glGetUniformLocation(r->cs_prog, "uNoiseScale"), p->noiseScale);
    glUniform1f(glGetUniformLocation(r->cs_prog, "uImpulse"), p->impulse);
    glUniform1f(glGetUniformLocation(r->cs_prog, "uPulseBurst"), pulse_burst);
    glUniform1f(glGetUniformLocation(r->cs_prog, "uVerticalBias"), p->verticalBias);

    GLuint groups = (GLuint)((r->num_particles + 255) / 256);
    glDispatchCompute(groups, 1, 1);
    glMemoryBarrier(GL_SHADER_STORAGE_BARRIER_BIT);

    /* 2. HDR Particle Pass */
    float aspect = (float)r->width / (float)r->height;
    float proj[16], view[16];
    /* 45 deg FOV + ~37 unit distance frames the orb at ~55% screen height centered in dark space */
    mat4_perspective(proj, 45.0f * (float)M_PI / 180.0f, aspect, 0.2f, 200.0f);
    float cam_dist = p->camDistance * 2.05f;
    float target_y = -p->centerY;
    float eye[3] = {
        sinf(r->orbit_angle) * cam_dist,
        p->camHeight * 1.25f + target_y + sinf((float)r->time_sec * 0.22f) * 0.55f,
        cosf(r->orbit_angle) * cam_dist
    };
    float center[3] = { 0.0f, target_y, 0.0f };
    float up[3] = { 0.0f, 1.0f, 0.0f };
    mat4_lookat(view, eye, center, up);

    glBindFramebuffer(GL_FRAMEBUFFER, r->scene_fbo);
    glViewport(0, 0, r->width, r->height);
    glClearColor(0.0f, 0.0f, 0.0f, 1.0f);
    glClear(GL_COLOR_BUFFER_BIT);

    glDisable(GL_DEPTH_TEST);
    glEnable(GL_BLEND);
    glBlendFunc(GL_ONE, GL_ONE);

    glUseProgram(r->particle_prog);
    glBindVertexArray(r->empty_vao);
    glUniformMatrix4fv(glGetUniformLocation(r->particle_prog, "uView"), 1, GL_FALSE, view);
    glUniformMatrix4fv(glGetUniformLocation(r->particle_prog, "uProj"), 1, GL_FALSE, proj);
    glUniform2f(glGetUniformLocation(r->particle_prog, "uResolution"), (float)r->width, (float)r->height);
    glUniform1f(glGetUniformLocation(r->particle_prog, "uParticleSize"), p->particleSize);
    glUniform1f(glGetUniformLocation(r->particle_prog, "uGlow"), p->glow);
    glUniform1f(glGetUniformLocation(r->particle_prog, "uColorShift"), p->colorShift);
    glUniform3fv(glGetUniformLocation(r->particle_prog, "uColorA"), 1, p->colorA);
    glUniform3fv(glGetUniformLocation(r->particle_prog, "uColorB"), 1, p->colorB);
    glUniform3fv(glGetUniformLocation(r->particle_prog, "uColorC"), 1, p->colorC);
    /* Calibrated so the interior stays delicate & airy while thin fiery veins flare gold */
    float density_scale = 0.80f * sqrtf(98304.0f / (float)r->num_particles);
    glUniform1f(glGetUniformLocation(r->particle_prog, "uDensityScale"), density_scale);
    glUniform1f(glGetUniformLocation(r->particle_prog, "uShellRadius"), p->shellRadius);
    glUniform1f(glGetUniformLocation(r->particle_prog, "uVerticalBias"), p->verticalBias);

    glDrawArraysInstanced(GL_TRIANGLE_STRIP, 0, 4, r->num_particles);

    /* 3. Bloom Prefilter -> Mip 0 */
    glDisable(GL_BLEND);
    glBindFramebuffer(GL_FRAMEBUFFER, r->bloom_fbo[0]);
    glViewport(0, 0, r->bloom_w[0], r->bloom_h[0]);
    glUseProgram(r->prefilter_prog);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, r->scene_tex);
    glUniform1i(glGetUniformLocation(r->prefilter_prog, "uSrc"), 0);
    glUniform2f(glGetUniformLocation(r->prefilter_prog, "uTexel"), 1.0f / r->width, 1.0f / r->height);
    glUniform1f(glGetUniformLocation(r->prefilter_prog, "uThreshold"), p->bloomThreshold * 0.74f);
    glDrawArrays(GL_TRIANGLES, 0, 3);

    /* 4. Bloom Downsample Pyramid */
    glUseProgram(r->downsample_prog);
    glUniform1i(glGetUniformLocation(r->downsample_prog, "uSrc"), 0);
    for (int i = 1; i < BLOOM_MIPS; i++) {
        glBindFramebuffer(GL_FRAMEBUFFER, r->bloom_fbo[i]);
        glViewport(0, 0, r->bloom_w[i], r->bloom_h[i]);
        glBindTexture(GL_TEXTURE_2D, r->bloom_tex[i - 1]);
        glUniform2f(glGetUniformLocation(r->downsample_prog, "uTexel"),
                    1.0f / r->bloom_w[i - 1], 1.0f / r->bloom_h[i - 1]);
        glDrawArrays(GL_TRIANGLES, 0, 3);
    }

    /* 5. Bloom Upsample Pyramid (additive accumulate) */
    glEnable(GL_BLEND);
    glBlendFunc(GL_ONE, GL_ONE);
    glUseProgram(r->upsample_prog);
    glUniform1i(glGetUniformLocation(r->upsample_prog, "uSrc"), 0);
    for (int i = BLOOM_MIPS - 1; i > 0; i--) {
        glBindFramebuffer(GL_FRAMEBUFFER, r->bloom_fbo[i - 1]);
        glViewport(0, 0, r->bloom_w[i - 1], r->bloom_h[i - 1]);
        glBindTexture(GL_TEXTURE_2D, r->bloom_tex[i]);
        glUniform2f(glGetUniformLocation(r->upsample_prog, "uTexel"),
                    1.0f / r->bloom_w[i], 1.0f / r->bloom_h[i]);
        glDrawArrays(GL_TRIANGLES, 0, 3);
    }

    /* 6. Final ACES Filmic Composite to Screen */
    glDisable(GL_BLEND);
    glBindFramebuffer(GL_FRAMEBUFFER, 0);
    glViewport(0, 0, r->width, r->height);
    glUseProgram(r->composite_prog);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, r->scene_tex);
    glUniform1i(glGetUniformLocation(r->composite_prog, "uScene"), 0);
    glActiveTexture(GL_TEXTURE1);
    glBindTexture(GL_TEXTURE_2D, r->bloom_tex[0]);
    glUniform1i(glGetUniformLocation(r->composite_prog, "uBloom"), 1);
    glUniform1f(glGetUniformLocation(r->composite_prog, "uBloomStrength"), p->bloomStrength);
    glDrawArrays(GL_TRIANGLES, 0, 3);
}

bool renderer_save_ppm(Renderer *r, const char *path) {
    if (!r || !path) return false;
    size_t sz = (size_t)r->width * (size_t)r->height * 3;
    unsigned char *pix = malloc(sz);
    if (!pix) return false;
    glFinish();
    glPixelStorei(GL_PACK_ALIGNMENT, 1);
    glReadPixels(0, 0, r->width, r->height, GL_RGB, GL_UNSIGNED_BYTE, pix);
    FILE *f = fopen(path, "wb");
    if (!f) { free(pix); return false; }
    fprintf(f, "P6\n%d %d\n255\n", r->width, r->height);
    for (int y = r->height - 1; y >= 0; y--) {
        fwrite(pix + (size_t)y * (size_t)r->width * 3, 1, (size_t)r->width * 3, f);
    }
    fclose(f);
    free(pix);
    return true;
}

void renderer_destroy(Renderer *r) {
    if (!r) return;
    destroy_fbos(r);
    if (r->ssbo) glDeleteBuffers(1, &r->ssbo);
    if (r->empty_vao) glDeleteVertexArrays(1, &r->empty_vao);
    if (r->cs_prog) glDeleteProgram(r->cs_prog);
    if (r->particle_prog) glDeleteProgram(r->particle_prog);
    if (r->prefilter_prog) glDeleteProgram(r->prefilter_prog);
    if (r->downsample_prog) glDeleteProgram(r->downsample_prog);
    if (r->upsample_prog) glDeleteProgram(r->upsample_prog);
    if (r->composite_prog) glDeleteProgram(r->composite_prog);
    free(r);
}
