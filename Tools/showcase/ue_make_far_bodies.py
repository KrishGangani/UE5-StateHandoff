"""Make the cheap far version of the Showcase's walkers: eight poses of the walk per body, as low-polygon static meshes.

Runs inside the editor (UE 5.8.4 Python) through the queue, after copy_mannequins.py:
    Tools/showcase/ue_python.bat Tools/showcase/ue_make_far_bodies.py GeometryScripting
A large crowd draws its far agents as instances of a simple mesh. This script makes that mesh from the near one: it poses
the mannequin at the middle of each eighth of the walk (ASHShowcaseWalker::PoseNow), copies the posed mesh, turns its
overlapping shells into one closed surface, reduces that to TRIANGLES triangles with flat faces (so the viewer sees at once which version is on screen) and saves it as
/Game/Showcase/Far/SM_Far_<Body>_<phase>. It also measures what the scene script needs to know:
Saved/showcase_far.json holds, per body, where the upper spine and the head are in each pose (the walker's frame, X forward) and the
ground speed of the walk clip from its own root motion.
The meshes are made from Epic's mannequins (Unreal Engine EULA) and stay git-ignored like them.
"""
import json
import os

import unreal

MANNY = "/Game/Characters/Mannequins"
WALK = f"{MANNY}/Anims/Unarmed/Walk/MF_Unarmed_Walk_Fwd"
DEST = "/Game/Showcase/Far"
BODIES = ("Manny", "Quinn")
PHASES = 8
TRIANGLES = 900
BACK_BONE, HEAD_BONE = "spine_05", "head"
PROJECT = os.path.normpath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
assets = unreal.EditorAssetLibrary
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)


def log(msg):
    unreal.log("SHOWCASE_FAR " + msg)


def clip_speed(walk):
    """cm/s along the ground: the root's way over the clip."""
    options = unreal.AnimPoseEvaluationOptions()
    options.set_editor_property("extract_root_motion", False)
    pose = unreal.AnimPoseExtensions
    length = walk.get_play_length()
    a = pose.get_bone_pose(pose.get_anim_pose_at_time(walk, 0.0, options), "root", unreal.AnimPoseSpaces.LOCAL).translation
    b = pose.get_bone_pose(pose.get_anim_pose_at_time(walk, length, options), "root", unreal.AnimPoseSpaces.LOCAL).translation
    return ((b.x - a.x) ** 2 + (b.y - a.y) ** 2) ** 0.5 / length


def main():
    unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(["/Game"], True)
    walk = unreal.load_asset(WALK)
    length = walk.get_play_length()
    report = {"clip_speed": clip_speed(walk), "clip_seconds": length, "phases": PHASES, "bodies": {}}
    log(f"walk clip: {length:.3f} s, {report['clip_speed']:.1f} cm/s")
    options = unreal.GeometryScriptCopyMeshFromComponentOptions()
    lod = unreal.GeometryScriptMeshReadLOD()
    lod.set_editor_property("lod_type", unreal.GeometryScriptLODType.SOURCE_MODEL)
    options.set_editor_property("requested_lod", lod)
    solid = unreal.GeometryScriptSolidifyOptions()
    grid = unreal.GeometryScript3DGridParameters()
    grid.set_editor_property("grid_resolution", 160)           # about 1.2 cm: arms and fingers stay connected
    solid.set_editor_property("grid_parameters", grid)
    simplify = unreal.GeometryScriptSimplifyMeshOptions()
    simplify.set_editor_property("method", unreal.GeometryScriptRemoveMeshSimplificationType.STANDARD_QEM)
    create = unreal.GeometryScriptCreateNewStaticMeshAssetOptions()
    create.set_editor_property("enable_collision", False)
    create.set_editor_property("enable_nanite", False)       # a few hundred triangles: instancing alone is the cheap way
    for body in BODIES:
        actor = actors.spawn_actor_from_class(unreal.SkeletalMeshActor, unreal.Vector(0, 0, 0))
        component = actor.skeletal_mesh_component
        component.set_skeletal_mesh_asset(unreal.load_asset(f"{MANNY}/Meshes/SKM_{body}_Simple"))
        backs, heads = [], []
        for phase in range(PHASES):
            unreal.SHShowcaseWalker.pose_now(component, walk, (phase + 0.5) / PHASES * length)
            back = component.get_socket_location(BACK_BONE)
            backs.append([back.y, -back.x, back.z])          # the mesh's front is +Y, the walker's +X
            head = component.get_socket_location(HEAD_BONE)
            heads.append([head.y, -head.x, head.z])
            mesh = unreal.DynamicMesh()
            result = unreal.GeometryScript_SceneUtils.copy_mesh_from_component(component, mesh, options, False)
            before = mesh.get_triangle_count()
            unreal.GeometryScript_MeshRepair.weld_mesh_edges(mesh, unreal.GeometryScriptWeldEdgesOptions())
            # The body is made of open, overlapping pieces: reduced as they are, they tear apart.
            unreal.GeometryScript_MeshVoxelProcessing.apply_mesh_solidify(mesh, solid)
            unreal.GeometryScript_MeshSimplification.apply_simplify_to_triangle_count(mesh, TRIANGLES, simplify)
            unreal.GeometryScript_Normals.set_per_face_normals(mesh)
            path = f"{DEST}/SM_Far_{body}_{phase}"
            if assets.does_asset_exist(path):
                assets.delete_asset(path)
            made = unreal.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(mesh, path, create)
            if before == 0 or not assets.does_asset_exist(path):
                raise RuntimeError(f"{path}: copy {result}, {before} triangles, asset {made}")
            asset = unreal.load_asset(path)
            assets.save_loaded_asset(asset)
            box = asset.get_bounding_box()
            log(f"{path}: {before} -> {mesh.get_triangle_count()} triangles, height {box.max.z:.0f}, depth {box.min.y:.0f}..{box.max.y:.0f}, "
                f"back {backs[-1]}, head {heads[-1]}, slots {len(asset.get_editor_property('static_materials'))}")
        report["bodies"][body] = {"backs": backs, "heads": heads}
        actors.destroy_actor(actor)
    out = os.path.join(PROJECT, "Saved", "showcase_far.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    log(f"report -> {out}")


main()
