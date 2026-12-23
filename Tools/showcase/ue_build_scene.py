"""Build the Showcase map /Game/Showcase/Maps/Showcase: "The Moonlit Headland", a rocky bay under a full moon. A
procession of lantern bearers walks along the shore. Inside a ring on the ground each of them is a full actor, outside it a
cheap low-polygon instance, and ASHShowcaseDirector moves their state across that line with the project's own code (or,
for the "before" shots, does not). Media only: the benchmark map (/Engine/Maps/Templates/Template_Default) is never opened
or changed here.

Runs inside the editor (UE 5.8.4 Python) through the queue, after ue_import_assets.py, copy_mannequins.py and
ue_make_far_bodies.py:
    Tools/showcase/ue_python.bat Tools/showcase/ue_build_scene.py GeometryScripting
The map, the ground mesh and every material are rebuilt from scratch on each run, so the scene is reproducible from this file.
Material and placement helpers copied from UE5-SquadQuery's Showcase pipeline.

Units are centimetres. The path runs along Y (the walkers go towards +Y) through the origin, where the ring is; the sea is
on the +X side, the cliffs on the -X side. The moon stands low over the sea at MOON_AZIMUTH, so a camera inland of the path
that looks south-east sees the crowd come towards it with the moon behind.
"""
import json
import math
import os
import random

import unreal

ART = "/Game/Showcase/Art"
MAT = "/Game/Showcase/Materials"
FAR = "/Game/Showcase/Far"
GROUND = "/Game/Showcase/Meshes/SM_Ground"
MAP = "/Game/Showcase/Maps/Showcase"
MANNY = "/Game/Characters/Mannequins"
MEL = unreal.MaterialEditingLibrary
assets = unreal.EditorAssetLibrary
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
PROJECT = os.path.normpath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
COUNTS = {}


def log(msg):
    unreal.log("SHOWCASE_SCENE " + msg)


def mesh(asset_id):
    """The imported mesh of a single object. Models with glass were imported from their "_mask" copy."""
    for suffix in ("_2k", "_2k_mask"):
        path = f"{ART}/{asset_id}/{asset_id}{suffix}/StaticMeshes/{asset_id}{suffix}"
        if assets.does_asset_exist(path):
            return unreal.load_asset(path)
    raise RuntimeError(f"no mesh for {asset_id}")


def part(asset_id, name, suffix="_2k"):
    """One part of a kit, by its asset name (the glTF mesh name)."""
    path = f"{ART}/{asset_id}/{asset_id}{suffix}/StaticMeshes/{name}"
    if not assets.does_asset_exist(path):
        raise RuntimeError(f"no part {path}")
    return unreal.load_asset(path)


def tex(path):
    return unreal.load_asset(f"{ART}/{path}")



# --- Materials ------------------------------------------------------------------------------------------------------------------
def new_material(name):
    path = f"{MAT}/{name}"
    if assets.does_asset_exist(path):
        assets.delete_asset(path)
    return unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, MAT, unreal.Material, unreal.MaterialFactoryNew())


def expr(mat, cls, x, y, **props):
    e = MEL.create_material_expression(mat, cls, x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def scalar(mat, name, value, x, y):
    return expr(mat, unreal.MaterialExpressionScalarParameter, x, y, parameter_name=name, default_value=value)


def vector(mat, name, rgb, x, y):
    return expr(mat, unreal.MaterialExpressionVectorParameter, x, y, parameter_name=name,
                default_value=unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0))


def custom_input(name):
    """A Custom node input (the struct has no keyword constructor in Python, so its field is set by name)."""
    ci = unreal.CustomInput()
    ci.set_editor_property("input_name", name)
    return ci


def link(a, b, b_input, a_output=""):
    if not MEL.connect_material_expressions(a, a_output, b, b_input):
        raise RuntimeError(f"connect failed: {a.get_name()}.{a_output} -> {b.get_name()}.{b_input}")


def to_prop(a, prop, a_output=""):
    if not MEL.connect_material_property(a, a_output, prop):
        raise RuntimeError(f"property connect failed: {a.get_name()} -> {prop}")


def world_uv(mat, plane, tile_cm, x, y):
    """World position projected on one plane ("xy", "xz" or "yz") / tile size: UVs that don't depend on a mesh's own UVs,
    so a stretched cube shows its texture at true scale (no stretching)."""
    wp = expr(mat, unreal.MaterialExpressionWorldPosition, x, y)
    mask = {"xy": dict(r=True, g=True, b=False), "xz": dict(r=True, g=False, b=True), "yz": dict(r=False, g=True, b=True)}[plane]
    m = expr(mat, unreal.MaterialExpressionComponentMask, x + 150, y, a=False, **mask)
    link(wp, m, "")
    div = expr(mat, unreal.MaterialExpressionDivide, x + 300, y, const_b=tile_cm)
    link(m, div, "A")
    return div


def texture_sample(mat, texture, uv, x, y, normal=False):
    t = expr(mat, unreal.MaterialExpressionTextureSample, x, y, texture=texture)
    if normal:
        t.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    elif texture.get_editor_property("compression_settings") == unreal.TextureCompressionSettings.TC_MASKS:
        t.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    elif not texture.get_editor_property("srgb"):
        t.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    link(uv, t, "UVs")
    return t


def finish(mat, usages=()):
    MEL.layout_material_expressions(mat)
    for usage in usages:
        MEL.set_base_material_usage(mat, usage, True)
    MEL.recompile_material(mat)
    assets.save_loaded_asset(mat)
    return mat



NANITE = unreal.MaterialUsage.MATUSAGE_NANITE
INSTANCED = unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES


NOISE = """
float2 P = Pos.xy / Scale;
float total = 0.0; float amp = 0.55;
for (int k = 0; k < 4; k++)
{
    float2 i = floor(P); float2 f = frac(P); f = f * f * (3.0 - 2.0 * f);
    float4 h = frac(sin(float4(dot(i, float2(127.1, 311.7)), dot(i + float2(1, 0), float2(127.1, 311.7)),
                               dot(i + float2(0, 1), float2(127.1, 311.7)), dot(i + float2(1, 1), float2(127.1, 311.7)))) * 43758.5453);
    total += amp * lerp(lerp(h.x, h.y, f.x), lerp(h.z, h.w, f.x), f.y);
    amp *= 0.5; P = P * 2.03 + 17.3;
}
"""


def custom(m, code, out, inputs, x=-600, y=0):
    """A Custom node; inputs: name -> (expression, output pin)."""
    kind = {1: unreal.CustomMaterialOutputType.CMOT_FLOAT1, 2: unreal.CustomMaterialOutputType.CMOT_FLOAT2,
            3: unreal.CustomMaterialOutputType.CMOT_FLOAT3, 4: unreal.CustomMaterialOutputType.CMOT_FLOAT4}[out]
    node = expr(m, unreal.MaterialExpressionCustom, x, y, output_type=kind, code=code, inputs=[custom_input(k) for k in inputs])
    for name, (source, pin) in inputs.items():
        link(source, node, name, pin)
    return node


def make_sky():
    """Unlit sky dome: the HDRI seen along the view direction, turned so that its moon stands at MOON_AZIMUTH, with a sharp
    moon disc drawn over the photograph's blown-out one (made in this shader: a grey disc with soft darker seas)."""
    m = new_material("M_SC_Sky")
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)
    m.set_editor_property("is_sky", True)
    cam = expr(m, unreal.MaterialExpressionCameraVectorWS, -1200, 0)
    rot = custom(m, "float s = sin(radians(Yaw)); float c = cos(radians(Yaw)); float3 d = -Dir;\n"
                    "return float3(c * d.x - s * d.y, s * d.x + c * d.y, d.z * Lift);", 3,
                 {"Dir": (cam, ""), "Yaw": (scalar(m, "YawDegrees", HDRI_MOON_AZIMUTH - MOON_AZIMUTH, -1200, 150), ""),
                  # The sky is stretched upwards from the horizon, so the photograph's moonlight sits behind the lower moon.
                  "Lift": (scalar(m, "Lift", math.tan(math.radians(HDRI_MOON_ELEVATION)) / math.tan(math.radians(MOON_ELEVATION)), -1200, 300), "")}, -900, 0)
    cube = expr(m, unreal.MaterialExpressionTextureSampleParameterCube, -600, 0, parameter_name="Sky", texture=tex(HDRI))
    link(rot, cube, "UVs")
    az, el = math.radians(MOON_AZIMUTH), math.radians(MOON_ELEVATION)
    moon = (math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))
    sky = custom(m, "float3 d = -Dir; float3 M = normalize(float3(%.6f, %.6f, %.6f));\n" % moon +
                 "float3 R = normalize(cross(float3(0, 0, 1), M)); float3 U = cross(M, R);\n"
                 "float2 p = float2(dot(d, R), dot(d, U)) / sin(radians(Size)); float r = length(p) + (dot(d, M) < 0.0 ? 99.0 : 0.0);\n"
                 "float3 q = float3(p * 1.7 + 5.1, 0.0); float n = 0.0; float a = 0.5;\n"
                 "for (int k = 0; k < 4; k++) { float2 i = floor(q.xy); float2 f = frac(q.xy); f = f * f * (3.0 - 2.0 * f);\n"
                 "  float4 h = frac(sin(float4(dot(i, float2(127.1, 311.7)), dot(i + float2(1, 0), float2(127.1, 311.7)), dot(i + float2(0, 1), float2(127.1, 311.7)), dot(i + float2(1, 1), float2(127.1, 311.7)))) * 43758.5453);\n"
                 "  n += a * lerp(lerp(h.x, h.y, f.x), lerp(h.z, h.w, f.x), f.y); a *= 0.5; q.xy = q.xy * 2.1 + 3.7; }\n"
                 "float face = lerp(1.0, 0.42, smoothstep(0.42, 0.62, n)) * lerp(1.0, 0.78, r * r);\n"
                 "float disc = 1.0 - smoothstep(0.97, 1.0, r);\n"
                 "float halo = 0.55 * exp(-max(r - 1.0, 0.0) / 1.3) + 0.10 * exp(-max(r - 1.0, 0.0) / 7.0);\n"
                 # The photograph's own moon is thousands of times brighter than its sky; the directional light already gives that light.
                 "float3 photo = C / (1.0 + 2.4 * dot(C, float3(0.3, 0.59, 0.11))) * float3(0.74, 0.92, 1.24);\n"
                 "return lerp(photo * Gain + halo * float3(0.62, 0.76, 1.0), Bright * face * float3(1.0, 0.97, 0.90), disc);", 3,
                 {"Dir": (cam, ""), "C": (cube, "RGB"), "Gain": (scalar(m, "Intensity", SKY_INTENSITY, -600, 300), ""),
                  "Size": (scalar(m, "MoonRadiusDegrees", MOON_RADIUS, -600, 400), ""), "Bright": (scalar(m, "MoonBrightness", MOON_BRIGHTNESS, -600, 500), "")}, -200, 0)
    to_prop(sky, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return finish(m)


SHORE_HLSL = "(%.1f + %.1f * sin(W.y / %.1f) + %.1f * sin(W.y / %.1f + %.2f))"


def make_water():
    """The night sea: dark, 2 % reflectance, three panned ripple normals that flatten with distance, and thin lines of foam
    that run up to the water's edge (the same shoreline formula as the ground mesh, shore_x)."""
    m = new_material("M_SC_Water")
    n_tex = tex("generated/T_WaterRipples_N")
    wp = expr(m, unreal.MaterialExpressionWorldPosition, -1900, 0)
    time = expr(m, unreal.MaterialExpressionTime, -1900, 200)

    def ripple(tile, speed, y):
        uv = custom(m, "return P.xy / %.1f + T * float2(%.5f, %.5f);" % (tile, *speed), 2, {"P": (wp, ""), "T": (time, "")}, -1500, y)
        return texture_sample(m, n_tex, uv, -1100, y, normal=True)

    a, b, c = ripple(900.0, (-0.020, 0.006), -400), ripple(2700.0, (-0.011, -0.004), -100), ripple(7900.0, (-0.004, 0.003), 200)
    depth = expr(m, unreal.MaterialExpressionPixelDepth, -1100, 500)
    normal = custom(m, "float s = S * lerp(1.0, 0.35, saturate(D / 30000.0)); float2 n = A.xy * 0.8 + B.xy + C.xy;\n"
                       "return normalize(float3(n * s, 1.0));", 3,
                    {"A": (a, "RGB"), "B": (b, "RGB"), "C": (c, "RGB"), "D": (depth, ""), "S": (scalar(m, "RippleStrength", RIPPLES, -1100, 650), "")}, -600, 0)
    to_prop(normal, unreal.MaterialProperty.MP_NORMAL)
    foam = custom(m, NOISE.replace("Pos.xy", "(W.xy + float2(T * 9.0, 0.0))") +
                  "float d = W.x - " + SHORE_HLSL % SHORE + "; float wob = (total - 0.5) * 160.0;\n"
                  "float w = frac((d + wob) / 420.0 + T * 0.10); float line1 = smoothstep(0.0, 0.03, w) * (1.0 - smoothstep(0.05, 0.42, w));\n"
                  "float lace = saturate(total * 2.6 - 0.95); float edge = exp(-max(d, 0.0) / 60.0);\n"
                  "return saturate((line1 * exp(-max(d, 0.0) / 520.0) * lace + edge * lace * 0.8) * 0.9);", 1,
                  {"W": (wp, ""), "T": (time, ""), "Scale": (scalar(m, "FoamScale", 130.0, -1100, 850), "")}, -600, 500)
    color = custom(m, "return lerp(float3(0.004, 0.010, 0.016), float3(0.62, 0.70, 0.78), F);", 3, {"F": (foam, "")}, -250, 300)
    to_prop(color, unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(custom(m, "return lerp(0.10, 0.85, F);", 1, {"F": (foam, "")}, -250, 500), unreal.MaterialProperty.MP_ROUGHNESS)
    to_prop(scalar(m, "Specular", 0.25, -250, 650), unreal.MaterialProperty.MP_SPECULAR)
    return finish(m)


def make_ground():
    """The shore: Poly Haven's dark coarse sand on world UVs, a second larger copy mixed in so the repeat doesn't show, a
    trodden lighter strip along the path, and a wet dark band above the water with the last thin foam of the waves."""
    m = new_material("M_SC_Ground")
    base = "coast_sand_05/coast_sand_05"
    uv_a, uv_b = world_uv(m, "xy", GROUND_TILE, -2300, -400), world_uv(m, "xy", GROUND_TILE * 3.7, -2300, 0)
    col_a, col_b = texture_sample(m, tex(f"{base}_diff_4k"), uv_a, -1500, -700), texture_sample(m, tex(f"{base}_diff_4k"), uv_b, -1500, -450)
    nor = texture_sample(m, tex(f"{base}_nor_gl_4k"), uv_a, -1500, -200, normal=True)
    rough = texture_sample(m, tex(f"{base}_rough_4k"), uv_a, -1500, 50)
    wp = expr(m, unreal.MaterialExpressionWorldPosition, -1500, 300)
    time = expr(m, unreal.MaterialExpressionTime, -1500, 450)
    scale = scalar(m, "NoiseScale", 460.0, -1500, 600)
    wet_code = ("float reach = %.1f + 10.0 * sin(T * 0.63) + (total - 0.5) * 26.0;\n" % (SEA_LEVEL + 14.0) +
                "float wet = 1.0 - smoothstep(reach, reach + 30.0, Pos.z);\n")
    shade = custom(m, NOISE + wet_code +
                   "float lum = lerp(dot(A, 0.333), dot(B, 0.333), 0.4);\n"
                   "float3 c = lerp(A, lum.xxx, 0.55) * lerp(0.75, 1.25, lum / 0.16 * 0.5) * Tint * lerp(0.78, 1.18, total);\n"
                   "float centre = %.1f * sin(Pos.y / %.1f); float trod = 1.0 - smoothstep(180.0, 470.0, abs(Pos.x - centre) + (total - 0.5) * 260.0);\n" % (PATH_SWAY, PATH_BEND) +
                   "c = lerp(c, c * 1.35 + 0.012, trod * 0.6);\n"
                   "float foam = wet * smoothstep(0.52, 0.64, total) * saturate(1.0 - abs(Pos.z - reach) / 9.0);\n"
                   "return lerp(c * lerp(1.0, 0.34, wet), float3(0.5, 0.57, 0.64), foam * 0.7);", 3,
                   {"A": (col_a, "RGB"), "B": (col_b, "RGB"), "Pos": (wp, ""), "T": (time, ""), "Scale": (scale, ""),
                    "Tint": (vector(m, "Tint", GROUND_TINT, -1500, 750), "")}, -800, -300)
    to_prop(shade, unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(custom(m, NOISE + wet_code + "return lerp(max(R, 0.72), 0.13, wet);", 1,
                   {"R": (rough, "R"), "Pos": (wp, ""), "T": (time, ""), "Scale": (scale, "")}, -800, 200), unreal.MaterialProperty.MP_ROUGHNESS)
    to_prop(nor, unreal.MaterialProperty.MP_NORMAL, "RGB")
    return finish(m, (NANITE,))


def instance_data(m, y=0):
    """The colour an instance gets from C++ (custom data 0..2)."""
    return expr(m, unreal.MaterialExpressionPerInstanceCustomData3Vector, -1100, y, data_index=0,
                const_default_value=unreal.LinearColor(0, 0, 0, 0))


def instance_value(m, index, y):
    return expr(m, unreal.MaterialExpressionPerInstanceCustomData, -1100, y, data_index=index, const_default_value=0.0)


def light_material(name, two_sided=False):
    """Added light: unlit and additive, for the markings on the ground."""
    m = new_material(name)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", two_sided)
    return m


def make_foot():
    """Under every walker: the health ring (an arc of 30 marks, bright up to the health it stands for, all red while the
    state is wrong) and, for the cheap far version, the pool of light a real lantern would throw (the actors have one)."""
    m = light_material("M_SC_Foot")
    uv = expr(m, unreal.MaterialExpressionTextureCoordinate, -1100, -200)
    code = ("float2 p = (UV - 0.5) * 420.0; float r = length(p); float turn = frac(atan2(p.y, p.x) / 6.28318 + 1.0);\n"
            "float aa = max(fwidth(r), 0.6);\n"
            "float band = smoothstep(47.0 - aa, 47.0, r) * (1.0 - smoothstep(55.0, 55.0 + aa, r));\n"
            "float mark = smoothstep(0.0, 0.08, frac(turn * 30.0)) * (1.0 - smoothstep(0.74, 0.82, frac(turn * 30.0)));\n"
            "float on = step((floor(turn * 30.0) + 0.5) / 30.0, Health);\n"
            "float3 ice = float3(0.42, 0.72, 1.0); float3 red = float3(1.0, 0.045, 0.02);\n"
            "float3 ring = lerp(ice * lerp(0.07, 1.0, on), red * lerp(0.35, 1.0, on) * 1.5, Wrong) * band * mark * (1.0 + 1.4 * Glow);\n"
            "float halo = exp(-pow((r - 51.0) / 13.0, 2.0)) * lerp(0.05, 0.16, Wrong) * (1.0 + 2.5 * Glow);\n"
            "ring += lerp(ice, red, Wrong) * halo;\n"
            "float pool = exp(-pow(r / 78.0, 2.0)) * smoothstep(210.0, 120.0, r);\n"
            "return ring * Strength * %.3f + Color * pool * Far * %.3f;" % (RING_GLOW, POOL_GLOW))
    node = custom(m, code, 3, {"UV": (uv, ""), "Color": (instance_data(m, 0), ""), "Health": (instance_value(m, 3, 150), ""),
                               "Strength": (instance_value(m, 4, 250), ""), "Wrong": (instance_value(m, 5, 350), ""),
                               "Glow": (instance_value(m, 6, 450), ""), "Far": (instance_value(m, 7, 550), "")})
    to_prop(node, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return finish(m, (INSTANCED,))


def make_ring():
    """The line where the crowd changes between mesh and actor: a thin cold line with short marks inside and soft light on both sides."""
    m = light_material("M_SC_Ring")
    uv = expr(m, unreal.MaterialExpressionTextureCoordinate, -1100, -200)
    code = ("float2 p = (UV - 0.5) * 2.0 * 1.1; float r = length(p); float turn = atan2(p.y, p.x) / 6.28318 + 0.5;\n"
            "float aa = max(fwidth(r), 0.0006);\n"
            "float core = 1.0 - smoothstep(0.0032, 0.0032 + aa, abs(r - 1.0));\n"
            "float tick = (1.0 - smoothstep(0.045, 0.045 + aa, abs(r - 0.962) * 2.0)) * smoothstep(0.44, 0.47, abs(frac(turn * 90.0) - 0.5)) * 0.35;\n"
            "float soft = exp(-abs(r - 1.0) / 0.012) * 0.16 + exp(-abs(r - 1.0) / 0.05) * 0.045;\n"
            "return float3(0.30, 0.68, 1.0) * (core + tick + soft) * Strength * %.3f;" % LINE_GLOW)
    to_prop(custom(m, code, 3, {"UV": (uv, ""), "Strength": (scalar(m, "Strength", 1.0, -1100, 100), "")}), unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return finish(m)


def make_curtain():
    """A faint curtain of light above the line, so the ring also reads from low cameras."""
    m = light_material("M_SC_Curtain", two_sided=True)
    wp = expr(m, unreal.MaterialExpressionWorldPosition, -1100, 0)
    normal = expr(m, unreal.MaterialExpressionVertexNormalWS, -1100, 150)
    eye = expr(m, unreal.MaterialExpressionCameraVectorWS, -1100, 450)
    code = ("float h = saturate(P.z / 260.0); float side = step(abs(N.z), 0.5);\n"
            "float2 n = normalize(N.xy + 1e-5); float2 v = normalize(V.xy + 1e-5); float edge = smoothstep(0.0, 0.7, abs(dot(n, v)));   // no hard outline\n"
            "return float3(0.26, 0.62, 1.0) * pow(1.0 - h, 3.0) * side * edge * Strength * %.4f;" % CURTAIN_GLOW)
    to_prop(custom(m, code, 3, {"P": (wp, ""), "N": (normal, ""), "V": (eye, ""), "Strength": (scalar(m, "Strength", 1.0, -1100, 300), "")}), unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return finish(m)


def make_lantern_glass():
    """The lantern's panes: glowing in the colour the walker's game sees now, cold dark glass when there is none."""
    m = new_material("M_SC_LanternGlass")
    color = instance_data(m, 0)
    to_prop(custom(m, "return C * %.2f;" % LANTERN_GLOW, 3, {"C": (color, "")}, -600, 100), unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    to_prop(custom(m, "float on = saturate(dot(C, 1.0) * 4.0); return lerp(float3(0.045, 0.055, 0.07), C * 0.6 + 0.1, on);", 3, {"C": (color, "")}, -600, -200), unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(scalar(m, "Roughness", 0.18, -600, 300), unreal.MaterialProperty.MP_ROUGHNESS)
    return finish(m, (INSTANCED, NANITE))


def make_plain(name, rgb, roughness, metallic=0.0, usages=()):
    m = new_material(name)
    to_prop(vector(m, "Color", rgb, -500, -200), unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(scalar(m, "Roughness", roughness, -500, 0), unreal.MaterialProperty.MP_ROUGHNESS)
    to_prop(scalar(m, "Metallic", metallic, -500, 150), unreal.MaterialProperty.MP_METALLIC)
    return finish(m, usages)


def make_hat():
    """A straw hat: plaited rings and ribs drawn from the cone's own shape, with a darker brim."""
    m = new_material("M_SC_Hat")
    local = expr(m, unreal.MaterialExpressionLocalPosition, -1100, 0)
    code = ("float r = length(P.xy) / 50.0; float turn = frac(atan2(P.y, P.x) / 6.28318 + 1.0);\n"
            "float weave = 0.5 + 0.5 * sin(r * 95.0 + floor(turn * 44.0) * 3.14159); float rib = abs(frac(turn * 44.0) - 0.5) * 2.0;\n"
            "float3 straw = float3(0.33, 0.235, 0.115) * lerp(0.55, 1.1, weave) * lerp(0.7, 1.0, smoothstep(0.0, 0.25, rib));\n"
            "return straw * lerp(1.0, 0.45, smoothstep(0.90, 0.94, r));")
    to_prop(custom(m, code, 3, {"P": (local, "")}), unreal.MaterialProperty.MP_BASE_COLOR)
    to_prop(scalar(m, "Roughness", 0.85, -600, 300), unreal.MaterialProperty.MP_ROUGHNESS)
    return finish(m, (INSTANCED,))


def make_coats():
    """The walkers' coats: the mannequin's own maps, its light panels dyed in a quiet cloth colour, its dark joints left
    dark. Returns {body: [one material list (per mesh slot) per coat colour]}."""
    out = {}
    for body in ("Manny", "Quinn"):
        slots = unreal.load_asset(f"{MANNY}/Meshes/SKM_{body}_Simple").get_editor_property("materials")
        parents = []
        for slot in slots:
            number = "01" if "_01" in slot.material_interface.get_name() else "02"
            stem = f"{MANNY}/Textures/{body}/T_{body}_{number}"
            normal_map = f"{stem}_BN" if assets.does_asset_exist(f"{stem}_BN") else f"{stem}_N"
            m = new_material(f"M_SC_Coat_{body}_{number}")
            uv = expr(m, unreal.MaterialExpressionTextureCoordinate, -1500, 0)
            dye = custom(m, "float lum = dot(C, float3(0.3, 0.59, 0.11));\n"
                            "return lerp(C, T * clamp(lum / 0.42, 0.35, 1.45), smoothstep(0.10, 0.26, lum) * 0.94);", 3,
                         {"C": (texture_sample(m, unreal.load_asset(f"{stem}_D"), uv, -1100, -300), "RGB"),
                          "T": (vector(m, "CoatColor", (0.5, 0.5, 0.5), -1100, -600), "")}, -600, -300)
            to_prop(dye, unreal.MaterialProperty.MP_BASE_COLOR)
            packed = texture_sample(m, unreal.load_asset(f"{stem}_MRA"), uv, -1100, 300)      # metal, roughness, occlusion
            to_prop(custom(m, "return M * 0.15;", 1, {"M": (packed, "R")}, -600, 250), unreal.MaterialProperty.MP_METALLIC)      # cloth, not steel
            to_prop(custom(m, "return lerp(0.62, 0.95, R);", 1, {"R": (packed, "G")}, -600, 400), unreal.MaterialProperty.MP_ROUGHNESS)
            to_prop(packed, unreal.MaterialProperty.MP_AMBIENT_OCCLUSION, "B")
            to_prop(texture_sample(m, unreal.load_asset(normal_map), uv, -1100, 0, normal=True), unreal.MaterialProperty.MP_NORMAL, "RGB")
            parents.append(finish(m, (unreal.MaterialUsage.MATUSAGE_SKELETAL_MESH,)))
        out[body] = []
        for i, rgb in enumerate(COATS):
            coat = []
            for k, parent in enumerate(parents):
                name = f"MI_SC_Coat_{body}_{k}_{i}"
                if assets.does_asset_exist(f"{MAT}/{name}"):
                    assets.delete_asset(f"{MAT}/{name}")
                mi = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, MAT, unreal.MaterialInstanceConstant,
                                                                            unreal.MaterialInstanceConstantFactoryNew())
                MEL.set_material_instance_parent(mi, parent)
                MEL.set_material_instance_vector_parameter_value(mi, "CoatColor", unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0))
                assets.save_loaded_asset(mi)
                coat.append(mi)
            out[body].append(coat)
    return out


# --- The ground --------------------------------------------------------------------------------------------------------------
def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def shore_x(y):
    """The water's edge."""
    a, b, c, d, e, f = SHORE
    return a + b * math.sin(y / c) + d * math.sin(y / e + f)


def path_x(y):
    return PATH_SWAY * math.sin(y / PATH_BEND)


def value_noise(x, y):
    def h(i, j):
        v = math.sin(i * 127.1 + j * 311.7) * 43758.5453
        return v - math.floor(v)
    i, j = math.floor(x), math.floor(y)
    fx, fy = x - i, y - j
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    return (h(i, j) * (1 - fx) + h(i + 1, j) * fx) * (1 - fy) + (h(i, j + 1) * (1 - fx) + h(i + 1, j + 1) * fx) * fy


def ground_z(x, y):
    """Exactly 0 on the path and in the ring (the markings lie on it), a beach that dips under the sea, dunes towards the cliffs."""
    sea = x - (shore_x(y) - BEACH)
    if sea > 0.0:
        z = SEA_LEVEL * smooth(sea / BEACH) if sea < BEACH else SEA_LEVEL - 0.17 * (sea - BEACH)
    else:
        z = 0.0
    inland = max(0.0, (path_x(y) - 1150.0 + 120.0 * math.sin(y / 900.0)) - x)
    z += 520.0 * smooth(inland / 3600.0) ** 1.1 + 0.03 * max(0.0, inland - 2600.0)
    free = smooth((max(abs(x - path_x(y)) - 620.0, 0.0)) / 700.0) * smooth((math.hypot(x, y) - 1120.0) / 500.0)
    rough = value_noise(x / 620.0, y / 620.0) * 46.0 + value_noise(x / 210.0 + 9.1, y / 210.0) * 15.0 - 30.0
    return z + free * rough * (0.35 if sea > 0 else 1.0)


def make_ground_mesh(material):
    """One static mesh from ground_z on a regular grid (Geometry Script; Nanite)."""
    xs = [X0 + i * STEP for i in range(int((X1 - X0) / STEP) + 1)]
    ys = [Y0 + j * STEP for j in range(int((Y1 - Y0) / STEP) + 1)]
    buffers = unreal.GeometryScriptSimpleMeshBuffers()
    vertices, uvs, triangles = [], [], []
    for y in ys:
        for x in xs:
            vertices.append(unreal.Vector(x, y, ground_z(x, y)))
            uvs.append(unreal.Vector2D(x / 1000.0, y / 1000.0))
    n = len(xs)
    for j in range(len(ys) - 1):
        for i in range(n - 1):
            a, b, c, d = j * n + i, j * n + i + 1, (j + 1) * n + i, (j + 1) * n + i + 1
            triangles.append(unreal.IntVector(a, c, b))
            triangles.append(unreal.IntVector(b, c, d))
    buffers.set_editor_property("vertices", vertices)
    buffers.set_editor_property("uv0", uvs)
    buffers.set_editor_property("triangles", triangles)
    mesh = unreal.DynamicMesh()
    unreal.GeometryScript_MeshEdits.append_buffers_to_mesh(mesh, buffers)
    unreal.GeometryScript_Normals.recompute_normals(mesh, unreal.GeometryScriptCalculateNormalsOptions())
    options = unreal.GeometryScriptCreateNewStaticMeshAssetOptions()
    options.set_editor_property("enable_collision", False)
    options.set_editor_property("enable_nanite", True)
    options.set_editor_property("enable_recompute_tangents", True)
    if assets.does_asset_exist(GROUND):
        assets.delete_asset(GROUND)
    unreal.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(mesh, GROUND, options)
    asset = unreal.load_asset(GROUND)
    asset.set_material(0, material)
    assets.save_loaded_asset(asset)
    up = mesh.get_triangle_count()
    log(f"ground: {len(vertices)} vertices, {up} triangles")
    return asset


# --- Actors ---------------------------------------------------------------------------------------------------------------------
def spawn(cls, loc, rot=(0.0, 0.0, 0.0), label=None, folder=None):
    a = actors.spawn_actor_from_class(cls, unreal.Vector(*loc), unreal.Rotator(roll=rot[0], pitch=rot[1], yaw=rot[2]))
    if label:
        a.set_actor_label(label)
    if folder:
        a.set_folder_path(folder)
    return a


def place(static_mesh, loc, yaw=0.0, scale=1.0, label=None, folder="Dressing", materials=None, shadows=True, pitch=0.0, roll=0.0):
    a = spawn(unreal.StaticMeshActor, loc, (roll, pitch, yaw), label, folder)
    c = a.static_mesh_component
    c.set_mobility(unreal.ComponentMobility.STATIC)
    c.set_static_mesh(static_mesh)
    c.set_world_scale3d(unreal.Vector(scale, scale, scale) if not isinstance(scale, tuple) else unreal.Vector(*scale))
    # By profile name: that also switches off the mesh's own default collision (UStaticMeshComponent::SetCollisionProfileName),
    # which would otherwise win, block the project's visibility traces and hole the navmesh.
    c.set_collision_profile_name("NoCollision")
    c.set_editor_property("cast_shadow", shadows)
    # Lumen's global distance field holds the large shapes only: the scattered pieces cost more there than they add.
    c.set_editor_property("affect_distance_field_lighting", folder not in ("Boulders", "Driftwood", "Lighting"))
    for i, mat in (materials or {}).items():
        c.set_material(i, mat)
    COUNTS[folder] = COUNTS.get(folder, 0) + 1
    return a


def rotate(v, roll, pitch, yaw):
    """A vector turned by an Unreal rotator (degrees): the rows of FRotationMatrix (RotationTranslationMatrix.h:72-85), as a row vector."""
    sp, cp = math.sin(math.radians(pitch)), math.cos(math.radians(pitch))
    sy, cy = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
    sr, cr = math.sin(math.radians(roll)), math.cos(math.radians(roll))
    rows = ((cp * cy, cp * sy, sp), (sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, -sr * cp),
            (-(cr * sp * cy + sr * sy), cy * sr - cr * sp * sy, cr * cp))
    return tuple(v[0] * rows[0][i] + v[1] * rows[1][i] + v[2] * rows[2][i] for i in range(3))



BOUNDS = {}


def bounds(asset_id):
    if asset_id not in BOUNDS:
        b = mesh(asset_id).get_bounding_box()
        BOUNDS[asset_id] = ((b.min.x, b.min.y, b.min.z), (b.max.x, b.max.y, b.max.z))
    return BOUNDS[asset_id]


def place_centred(asset_id, centre_xy, base_z, yaw=0.0, scale=1.0, folder="Dressing", pitch=0.0, roll=0.0, shadows=True):
    """Places a mesh by the centre of its turned bounds (XY) and their lowest point (Z), so a scan's arbitrary pivot and a
    prop laid on its side don't matter: the eight corners of the bounds are turned and scaled, then measured."""
    lo, hi = bounds(asset_id)
    s = scale if isinstance(scale, tuple) else (scale, scale, scale)
    corners = [rotate((x * s[0], y * s[1], z * s[2]), roll, pitch, yaw)
               for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    cx = 0.5 * (min(c[0] for c in corners) + max(c[0] for c in corners))
    cy = 0.5 * (min(c[1] for c in corners) + max(c[1] for c in corners))
    loc = (centre_xy[0] - cx, centre_xy[1] - cy, base_z - min(c[2] for c in corners))
    return place(mesh(asset_id), loc, yaw, scale, folder=folder, pitch=pitch, roll=roll, shadows=shadows)



# --- The bay -----------------------------------------------------------------------------------------------------------------
def coast():
    """Cliffs, sea stacks and boulders: placed by the centre of their bounds, sunk into the ground a little."""
    for folder, items in COAST.items():
        for asset_id, centre, sink, yaw, scale, pitch in items:
            base = (ground_z(*centre) if folder == "Cliffs" else SEA_LEVEL) - sink
            # The rocks in the sea stand between the low moon and the shore: their shadows would lie across the cliffs.
            place_centred(asset_id, centre, base, yaw, scale, folder=folder, pitch=pitch, shadows=folder != "Sea" or scale < 2.0)
    for x, y, yaw in DRIFTWOOD:
        place_centred("dead_tree_trunk_02", (x, y), ground_z(x, y) - 14.0, yaw, 1.0, folder="Driftwood")
    # Boulders in loose groups on both sides of the path, never on it and never in the ring.
    rnd = random.Random(41)
    kinds = ("coast_land_rocks_02", "coast_land_rocks_03", "coast_rocks_05", "coast_land_rocks_04")
    placed = []
    while len(placed) < BOULDERS:
        y = rnd.uniform(-8800.0, 8800.0)
        side = rnd.choice((-1, -1, 1))
        x = path_x(y) + side * rnd.uniform(1150.0, 2900.0 if side < 0 else 2200.0)
        scale = rnd.uniform(0.28, 0.75)
        if math.hypot(x, y) < 1650.0 or any(math.hypot(x - a, y - b) < 260.0 for a, b in placed) or any(math.hypot(x - a, y - b) < r for a, b, r in CLEAR):
            continue
        placed.append((x, y))
        # A slab of up to 12 m: it lies on the lowest ground under it, not on the ground under its middle.
        low = min(ground_z(x + a * 420.0 * scale, y + b * 420.0 * scale) for a in (-1, 0, 1) for b in (-1, 0, 1))
        place_centred(rnd.choice(kinds), (x, y), low - 22.0 * scale, rnd.uniform(0, 360), scale, folder="Boulders")


# --- The procession ------------------------------------------------------------------------------------------------------------
def director(mats):
    far = json.load(open(os.path.join(PROJECT, "Saved", "showcase_far.json"), encoding="utf-8"))
    looks, bodies = [], []
    for body in ("Manny", "Quinn"):
        for coat in mats["coats"][body]:
            look = unreal.SHShowcaseLook()
            look.set_editor_property("mesh", unreal.load_asset(f"{MANNY}/Meshes/SKM_{body}_Simple"))
            look.set_editor_property("materials", coat)
            looks.append(look)
            entry = unreal.SHShowcaseFarBody()
            entry.set_editor_property("phases", [unreal.load_asset(f"{FAR}/SM_Far_{body}_{k}") for k in range(far["phases"])])
            entry.set_editor_property("backs", [unreal.Vector(*b) for b in far["bodies"][body]["backs"]])
            entry.set_editor_property("heads", [unreal.Vector(*h) for h in far["bodies"][body]["heads"]])
            bodies.append(entry)
    d = spawn(unreal.SHShowcaseDirector, (0, 0, 300.0), label="Director", folder="Showcase")
    values = {
        "looks": looks, "far_bodies": bodies, "clip_speed": far["clip_speed"], "walk_speed": WALK_SPEED,
        "walk_anim": unreal.load_asset(f"{MANNY}/Anims/Unarmed/Walk/MF_Unarmed_Walk_Fwd"),
        "num_walkers": WALKERS, "path_length": PATH_LENGTH, "path_sway": PATH_SWAY, "path_bend": PATH_BEND, "actor_radius": ACTOR_RADIUS,
        "far_material": mats["far"], "lantern_mesh": mesh("wooden_lantern_01"), "lantern_materials": [None, mats["lantern_glass"]],
        "basket_mesh": part("wicker_basket_02", "mesh"),
        "basket_offset": unreal.Transform(location=unreal.Vector(*BASKET_OFFSET), rotation=unreal.Rotator(0, 0, 0), scale=unreal.Vector(*BASKET_SCALE)),
        "pole_material": mats["pole"], "hat_material": mats["hat"], "foot_material": mats["foot"], "ring_material": mats["ring"], "curtain_material": mats["curtain"],
        "alert_colors": [unreal.LinearColor(*c, 1.0) for c in ALERT_COLORS], "lantern_candelas": LANTERN_CANDELAS,
        "lantern_radius": LANTERN_RADIUS, "shadow_lanterns": SHADOW_LANTERNS, **LIVE}
    for prop, value in values.items():
        if value is None:
            raise RuntimeError(f"missing {prop}")
        d.set_editor_property(prop, value)


def build_map(mats):
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if assets.does_asset_exist(MAP):
        assets.delete_asset(MAP)
    if not les.new_level(MAP):
        raise RuntimeError("new_level failed")

    sky = place(unreal.load_asset("/Engine/BasicShapes/Sphere"), (0, 0, 0), scale=200000.0, label="SkyDome", folder="Lighting",
                materials={0: mats["sky"]}, shadows=False)
    sky.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)
    skylight = spawn(unreal.SkyLight, (0, 0, 2000), label="SkyLight", folder="Lighting")
    slc = skylight.light_component
    slc.set_mobility(unreal.ComponentMobility.MOVABLE)
    slc.set_editor_property("source_type", unreal.SkyLightSourceType.SLS_CAPTURED_SCENE)
    slc.set_editor_property("real_time_capture", True)
    slc.set_editor_property("intensity", SKYLIGHT_INTENSITY)
    moon = spawn(unreal.DirectionalLight, (0, 0, 1500), (0.0, -MOONLIGHT_ELEVATION, MOON_AZIMUTH + 180.0), label="Moonlight", folder="Lighting")
    mc = moon.light_component
    mc.set_mobility(unreal.ComponentMobility.MOVABLE)
    mc.set_editor_property("intensity", MOON_LUX)
    mc.set_editor_property("light_color", unreal.Color(r=MOON_COLOR[0], g=MOON_COLOR[1], b=MOON_COLOR[2], a=255))
    mc.set_editor_property("light_source_angle", 0.8)
    mc.set_editor_property("volumetric_scattering_intensity", MOON_FOG)
    fog = spawn(unreal.ExponentialHeightFog, (0, 0, SEA_LEVEL), label="HeightFog", folder="Lighting")
    fc = fog.component
    fc.set_editor_property("fog_density", FOG_DENSITY)
    fc.set_editor_property("fog_height_falloff", 0.12)
    fc.set_editor_property("fog_inscattering_luminance", unreal.LinearColor(*FOG_COLOR, 1.0))
    fc.set_editor_property("fog_cutoff_distance", 3000000.0)      # the sky dome keeps the photograph's own haze
    fc.set_editor_property("enable_volumetric_fog", True)
    fc.set_editor_property("volumetric_fog_scattering_distribution", 0.55)
    fc.set_editor_property("volumetric_fog_extinction_scale", VOL_EXTINCTION)
    ppv = spawn(unreal.PostProcessVolume, (0, 0, 0), label="PostProcess", folder="Lighting")
    ppv.set_editor_property("unbound", True)
    s = ppv.settings
    for prop, value in POST.items():
        s.set_editor_property("override_" + prop, True)
        s.set_editor_property(prop, value)
    ppv.set_editor_property("settings", s)

    place(mats["ground_mesh"], (0, 0, 0), label="Ground", folder="Terrain")
    place(unreal.load_asset("/Engine/BasicShapes/Plane"), (0, 0, SEA_LEVEL), scale=(60000.0, 60000.0, 1.0), label="Sea", folder="Terrain",
          materials={0: mats["water"]}, shadows=False)
    coast()
    director(mats)
    # The game mode gives the player no pawn worth seeing; the start only has to exist, out of every shot.
    spawn(unreal.PlayerStart, (-150000, 0, -20000), label="PlayerStart_OutOfView", folder="Gameplay")
    log(f"actors per folder {COUNTS}")
    if not les.save_current_level():
        raise RuntimeError("save_current_level failed")
    log(f"map saved: {MAP}")


# --- Scene data (tuned by looking at preview renders) -----------------------------------------------------------------------
HDRI = "kloppenheim_02_puresky/kloppenheim_02_puresky_8k"
HDRI_MOON_AZIMUTH = -54.4      # where the photograph's moon lands in the imported cube map (its column in the picture, TextureCompressorModule.cpp:2188)
MOON_AZIMUTH = -35.0           # where it stands here, from +X towards +Y
HDRI_MOON_ELEVATION = 17.05    # its row in the picture
MOON_ELEVATION = 11.5          # lower here, so that it is in the frame with the crowd
MOONLIGHT_ELEVATION = 21.0
MOON_RADIUS = 1.35             # degrees; five times the real one, as a long lens would show it
MOON_BRIGHTNESS = 5.0
MOON_LUX = 2.0
MOON_COLOR = (176, 204, 255)
MOON_FOG = 1.0
SKY_INTENSITY = 0.26
SKYLIGHT_INTENSITY = 3.0
FOG_DENSITY = 0.006
FOG_COLOR = (0.030, 0.045, 0.070)
VOL_EXTINCTION = 1.0
SEA_LEVEL = -55.0
BEACH = 750.0
SHORE = (2300.0, 260.0, 1900.0, 140.0, 830.0, 1.3)
RIPPLES = 0.16
X0, X1, Y0, Y1, STEP = -9000.0, 6000.0, -14000.0, 14000.0, 75.0
GROUND_TILE = 520.0
GROUND_TINT = (0.92, 0.97, 1.06)
PATH_LENGTH, PATH_SWAY, PATH_BEND = 18000.0, 480.0, 2300.0
ACTOR_RADIUS = 1000.0
WALKERS = 320
WALK_SPEED = 190.0
ALERT_COLORS = [(1.0, 0.74, 0.36), (1.0, 0.40, 0.07), (1.0, 0.13, 0.025)]       # candle, amber, ember red
LANTERN_GLOW = 26.0
LANTERN_CANDELAS = 2.2
LANTERN_RADIUS = 560.0
SHADOW_LANTERNS = 8
RING_GLOW = 0.85
POOL_GLOW = 0.16
LINE_GLOW = 1.7
CURTAIN_GLOW = 0.10
BASKET_OFFSET, BASKET_SCALE = (-24.0, 0.0, -32.0), (1.45, 1.45, 1.75)
COATS = [(0.10, 0.15, 0.24), (0.20, 0.17, 0.13), (0.09, 0.17, 0.15), (0.23, 0.10, 0.09)]      # slate, hemp, moss, madder
BOULDERS = 70
CLEAR = []                     # (x, y, radius): kept free of boulders for cameras
COAST = {
    # folder: [(asset id, bounds centre (x, y), sink, yaw, scale, pitch)]; "Sea" and "Headlands" stand on the sea level, the
    # rest on the ground. A headland is tipped so that its far end dives under the sea: the scans end in a straight cut.
    "Cliffs": [
        ("coastal_cliff_04", (-5200, -1500), 260, -90.0, 2.0, 0.0),
        ("coastal_cliff_01", (-5000, 9500), 260, -90.0, 2.0, 0.0),
        ("coastal_cliff_01", (-4700, -13000), 260, -80.0, 2.4, 0.0),
    ],
    "Headlands": [
        ("coastal_cliff_02", (700, -11600), 2430, 0.0, 2.6, -12.0),
        ("coastal_cliff_02", (3200, -21000), 3150, 6.0, 3.4, -11.0),
    ],
    "Sea": [
        ("coast_rocks_05", (7000, -9900), 260, 40.0, 8.0, 0.0),
        ("coast_rocks_05", (5900, -8300), 170, 150.0, 4.2, 0.0),
        ("coast_rocks_05", (12500, -1700), 330, 200.0, 7.5, 0.0),
        ("coast_rocks_01", (3500, -4300), 60, 0.0, 1.0, 0.0),
        ("coast_rocks_02", (3300, 3200), 60, 0.0, 1.0, 0.0),
        ("coast_rocks_03", (3300, -500), 60, 0.0, 1.0, 0.0),
    ],
}
DRIFTWOOD = [(-1480, 420, 35.0), (-1330, -980, 110.0), (1420, 1250, 160.0)]      # x, y, yaw
LIVE = {"live_from": unreal.Vector(-1500.0, 1500.0, 620.0), "live_to": unreal.Vector(-1750.0, 700.0, 820.0),
        "live_look": unreal.Vector(80.0, -250.0, 60.0), "live_seconds": 24.0}
POST = {
    "dynamic_global_illumination_method": unreal.DynamicGlobalIlluminationMethod.LUMEN,
    "reflection_method": unreal.ReflectionMethod.LUMEN,
    "auto_exposure_method": unreal.AutoExposureMethod.AEM_MANUAL,
    "auto_exposure_apply_physical_camera_exposure": False,
    "auto_exposure_bias": 0.6,
    "color_saturation": unreal.Vector4(1.04, 1.04, 1.04, 1.0),
    "color_contrast": unreal.Vector4(1.04, 1.04, 1.04, 1.0),
    "bloom_intensity": 0.75,
    "bloom_threshold": -1.0,
    "vignette_intensity": 0.32,
    "film_grain_intensity": 0.05,
    "scene_fringe_intensity": 0.1,
    "lumen_final_gather_quality": 2.0,
    "lumen_reflection_quality": 2.0,
}


def set_usages_on_imported_materials():
    """Interchange's glTF material instances carry neither the Nanite nor the instancing usage flag; without them a cooked or
    -game run draws the default material. An instance-level usage override fixes that."""
    for path in assets.list_assets(ART, recursive=True, include_folder=False):
        mi = unreal.load_asset(path)
        if isinstance(mi, unreal.MaterialInstanceConstant):
            for usage in (NANITE, INSTANCED):
                if not MEL.has_material_usage(mi, usage):
                    MEL.set_material_usage_override(mi, usage, True, True)
            assets.save_loaded_asset(mi)


def main():
    unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(["/Game"], True)
    set_usages_on_imported_materials()
    ground = make_ground()
    mats = {
        "sky": make_sky(),
        "water": make_water(),
        "ground_mesh": make_ground_mesh(ground),
        "foot": make_foot(),
        "ring": make_ring(),
        "curtain": make_curtain(),
        "lantern_glass": make_lantern_glass(),
        "pole": make_plain("M_SC_Pole", (0.10, 0.065, 0.04), 0.7, usages=(INSTANCED,)),
        "hat": make_hat(),
        "far": make_plain("M_SC_Far", (0.30, 0.35, 0.42), 0.75, usages=(INSTANCED,)),
        "coats": make_coats(),
    }
    build_map(mats)


main()
