bl_info = {
    "name": "inZOI Weight Profiles",
    "author": "Tresdtres + Codex",
    "version": (0, 1, 0),
    "blender": (4, 2, 0),
    "location": "3D View > N Panel > inZOI Profiles",
    "description": "Independent weight-profile cleaner for the inZOI Blender addon.",
    "category": "3D View",
}

import json
import os
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.kdtree import KDTree
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, FloatProperty, IntProperty, StringProperty


ADDON_DIR = Path(__file__).resolve().parent
PROFILES_DIR = ADDON_DIR / "profiles"
BUILTIN_PROFILES_PATH = PROFILES_DIR / "builtin_profiles.json"
USER_PROFILES_PATH = PROFILES_DIR / "user_profiles.json"

CHARACTER_ARMATURES = {"Male", "Female", "Child", "Baby"}
SOURCE_MESH_BY_CHARACTER = {
    "Male": "Male_Body_Onemesh",
    "Female": "Female_Body_Onemesh",
    "Child": "Child_Body_Onemesh",
    "Baby": "Baby_Body_Onemesh",
}

PROFILE_CACHE = []

STYLE_ITEMS = [
    ("ALL", "All Styles", "Show profiles from all styles"),
    ("Top", "Top", "Upper body garments"),
    ("Pants", "Pants", "Pants and long bottoms"),
    ("Skirt", "Skirt", "Skirts"),
    ("Full", "Full", "Full body outfits"),
    ("Outer", "Outer", "Jackets, coats and outer layers"),
    ("Shoes", "Shoes", "Shoes and boots"),
    ("Socks", "Socks", "Socks and stockings"),
    ("Scarf", "Scarf", "Scarves and neck accessories"),
    ("Acc", "Accessory", "Accessories"),
]

SAVE_STYLE_ITEMS = [item for item in STYLE_ITEMS if item[0] != "ALL"]

HELP_MESSAGES = {
    "target": {
        "title": "Target / Style / Profile",
        "lines": [
            "Target decides which meshes will be modified.",
            "Active Mesh uses only the active mesh.",
            "Selected Meshes uses all selected meshes.",
            "Clothes and Clothes_Sample process the whole collection.",
            "Style filters profiles by garment type.",
            "Profile is the profile that will be applied or used for cleanup.",
        ],
    },
    "actions": {
        "title": "Main Actions",
        "lines": [
            "Apply Saved Weights applies saved profile weights to a similar garment without using inZOI.",
            "Clean + Smooth cleans the garment with the selected profile, then normalizes and smooths existing weights.",
            "Transfer + Clean is a fallback option for creating the first profile when you do not have weights yet.",
            "Clear Weights removes all vertex groups and Armature modifiers from the target.",
            "Purge Unassigned removes groups created by name that have no vertices with real weight.",
            "Reload Profiles reloads profiles after editing or creating them.",
        ],
    },
    "cleaning": {
        "title": "Cleaning / Normalize / Smooth",
        "lines": [
            "Remove Empty Groups deletes groups with no real weight after cleanup.",
            "Normalize balances the remaining weights for better deformation.",
            "Smooth affects only the active groups that remain after cleanup.",
            "Iterations controls how many gentle smoothing passes are applied. Increase this before the factor.",
            "Smooth Factor controls the strength of each pass. Keeping it low avoids aggressive results.",
            "Threshold removes tiny weights. 0.001 is usually a good starting point.",
            "Groups created only by name are removed if they have no weights above the threshold.",
        ],
    },
    "create": {
        "title": "Create Profile",
        "lines": [
            "First select a garment that already has good weights.",
            "Choose Save Style to store the profile under that style.",
            "Type the exact visible name you want in New Profile.",
            "Create Profile From Active saves groups and weight samples from the active mesh.",
            "After that, you can reuse the profile with Apply Saved Weights on similar garments.",
        ],
    },
}


def _safe_id(text):
    cleaned = []
    for char in text.lower():
        if char.isalnum():
            cleaned.append(char)
        elif char in {" ", "-", "_"}:
            cleaned.append("_")
    value = "".join(cleaned).strip("_")
    while "__" in value:
        value = value.replace("__", "_")
    return value or "profile"


def _load_json_list(path):
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception as exc:
        print(f"[inZOI Profiles] Could not read {path}: {exc}")
        return []
    return data if isinstance(data, list) else []


def _write_json_list(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)


def detect_character_type():
    found = [obj.name for obj in bpy.data.objects if obj.type == "ARMATURE" and obj.name in CHARACTER_ARMATURES]
    if len(found) == 1:
        return found[0]
    active = bpy.context.view_layer.objects.active
    if active:
        arm_mod = next((mod for mod in active.modifiers if mod.type == "ARMATURE" and mod.object), None)
        if arm_mod and arm_mod.object.name in CHARACTER_ARMATURES:
            return arm_mod.object.name
    return ""


def get_source_mesh(character_type):
    source_name = SOURCE_MESH_BY_CHARACTER.get(character_type)
    source = bpy.data.objects.get(source_name) if source_name else None
    return source if source and source.type == "MESH" else None


def get_main_armature(character_type):
    armature = bpy.data.objects.get(character_type) if character_type else None
    return armature if armature and armature.type == "ARMATURE" else None


def _category_from_name(name):
    parts = name.lower().split("_")
    text = name.lower()
    if "scarf" in parts or "scarf" in text:
        return "Scarf"
    if "shoes" in parts or "boots" in parts or "heel" in parts or "snk" in parts:
        return "Shoes"
    if "socks" in parts:
        return "Socks"
    if "skirt" in parts:
        return "Skirt"
    if "pants" in parts:
        return "Pants"
    if "outer" in parts or "coat" in parts or "jk" in parts or "vest" in parts:
        return "Outer"
    if "full" in parts or "dress" in parts or "jump" in parts or "pajama" in parts or "swim" in parts:
        return "Full"
    if "top" in parts or "blouse" in parts or "shirt" in parts:
        return "Top"
    return "Full"


def _character_from_folder(parent_name):
    return {
        "Male": "Male",
        "Female": "Female",
        "Child": "Child",
    }.get(parent_name, "Any")


def _template_groups(category):
    templates = {profile.get("category"): profile.get("allowed_groups", []) for profile in _load_json_list(BUILTIN_PROFILES_PATH)}
    if category in templates:
        return list(templates[category])
    if category == "Pants":
        return list(templates.get("Pants", []))
    return list(templates.get("Full", []))


def discover_clothdata_profiles():
    clothdata_candidates = [
        ADDON_DIR.parent / "ClothData",
        ADDON_DIR.parent / "Blender" / "ClothData",
    ]
    clothdata = next((path for path in clothdata_candidates if path.exists()), None)
    profiles = []
    if clothdata is None:
        return profiles
    for character_dir in sorted(path for path in clothdata.iterdir() if path.is_dir()):
        character_type = _character_from_folder(character_dir.name)
        for outfit_dir in sorted(path for path in character_dir.iterdir() if path.is_dir()):
            category = _category_from_name(outfit_dir.name)
            profiles.append({
                "id": f"clothdata_{_safe_id(character_dir.name)}_{_safe_id(outfit_dir.name)}",
                "label": f"{character_type} - {outfit_dir.name}",
                "character_type": character_type,
                "category": category,
                "allowed_groups": _template_groups(category),
                "source": "clothdata",
            })
    return profiles


def load_profiles():
    global PROFILE_CACHE
    profiles = []
    seen = set()
    for profile in _load_json_list(BUILTIN_PROFILES_PATH) + discover_clothdata_profiles() + _load_json_list(USER_PROFILES_PATH):
        profile_id = profile.get("id")
        allowed = profile.get("allowed_groups")
        if not profile_id or not isinstance(allowed, list) or profile_id in seen:
            continue
        seen.add(profile_id)
        profiles.append(profile)
    PROFILE_CACHE = profiles
    return PROFILE_CACHE


def profile_enum_items(self, context):
    profiles = PROFILE_CACHE or load_profiles()
    style_filter = "ALL"
    if context and getattr(context.scene, "inzoi_profiles_settings", None):
        style_filter = context.scene.inzoi_profiles_settings.profile_style
    items = []
    for profile in profiles:
        if style_filter != "ALL" and profile.get("category") != style_filter:
            continue
        label = profile.get("label", profile["id"])
        source = profile.get("source", "profile")
        category = profile.get("category", "")
        has_weights = "weight_samples" in profile
        suffix = "weights" if has_weights else "groups"
        items.append((profile["id"], label, f"{source} / {category} / {suffix}"))
    if not items:
        items.append(("NONE", "No profiles found", "No profiles found"))
    return items


def find_profile(profile_id):
    for profile in PROFILE_CACHE or load_profiles():
        if profile.get("id") == profile_id:
            return profile
    return None


def iter_weighted_group_names(mesh_obj, threshold=0.0):
    names = set()
    for vertex in mesh_obj.data.vertices:
        for item in vertex.groups:
            if item.weight > threshold and item.group < len(mesh_obj.vertex_groups):
                names.add(mesh_obj.vertex_groups[item.group].name)
    return names


def weighted_group_stats(mesh_obj, threshold=0.001):
    stats = {}
    for group in mesh_obj.vertex_groups:
        stats[group.name] = {"vertices": 0, "total": 0.0, "max": 0.0}
    for vertex in mesh_obj.data.vertices:
        for item in vertex.groups:
            if item.group >= len(mesh_obj.vertex_groups) or item.weight <= threshold:
                continue
            group_name = mesh_obj.vertex_groups[item.group].name
            data = stats.setdefault(group_name, {"vertices": 0, "total": 0.0, "max": 0.0})
            data["vertices"] += 1
            data["total"] += float(item.weight)
            data["max"] = max(data["max"], float(item.weight))
    return {name: data for name, data in stats.items() if data["vertices"] > 0}


def remove_unassigned_vertex_groups(mesh_obj, threshold=0.001, allowed_names=None):
    allowed = set(allowed_names) if allowed_names is not None else None
    weighted = set(weighted_group_stats(mesh_obj, threshold=threshold).keys())
    removed = []
    for group in list(mesh_obj.vertex_groups):
        should_remove = group.name not in weighted
        if allowed is not None and group.name not in allowed:
            should_remove = True
        if should_remove:
            group_name = group.name
            mesh_obj.vertex_groups.remove(group)
            removed.append(group_name)
    return removed


def selected_calculated_group_names(settings):
    return [item.name for item in settings.calculated_groups if item.use_group]


def capture_weight_samples(mesh_obj, allowed_groups, threshold=0.001):
    allowed = set(allowed_groups)
    samples = []
    for vertex in mesh_obj.data.vertices:
        weights = {}
        for item in vertex.groups:
            if item.group >= len(mesh_obj.vertex_groups) or item.weight <= threshold:
                continue
            group_name = mesh_obj.vertex_groups[item.group].name
            if group_name in allowed:
                weights[group_name] = round(float(item.weight), 6)
        if weights:
            samples.append({
                "co": [round(float(value), 6) for value in vertex.co],
                "weights": weights,
            })
    return samples


def apply_profile_weight_samples(mesh_obj, profile, threshold=0.001):
    samples = profile.get("weight_samples") or []
    allowed_groups = profile.get("allowed_groups") or []
    if not samples:
        raise ValueError("This profile has no saved weights. Use a weighted garment to create or update this profile first.")
    if not allowed_groups:
        raise ValueError("This profile has no allowed groups.")

    try:
        bpy.ops.object.mode_set(mode="OBJECT")
    except Exception:
        pass

    for group in list(mesh_obj.vertex_groups):
        mesh_obj.vertex_groups.remove(group)

    group_map = {name: mesh_obj.vertex_groups.new(name=name) for name in allowed_groups}

    kd_tree = KDTree(len(samples))
    for index, sample in enumerate(samples):
        kd_tree.insert(Vector(sample["co"]), index)
    kd_tree.balance()

    for vertex in mesh_obj.data.vertices:
        _co, sample_index, _distance = kd_tree.find(vertex.co)
        weights = samples[sample_index].get("weights", {})
        for group_name, weight in weights.items():
            if weight <= threshold:
                continue
            group = group_map.get(group_name)
            if group:
                group.add([vertex.index], float(weight), "REPLACE")


def remove_group_weights_below(mesh_obj, group_name, threshold):
    if threshold <= 0:
        return
    group = mesh_obj.vertex_groups.get(group_name)
    if not group:
        return
    vertices_to_clear = []
    group_index = group.index
    for vertex in mesh_obj.data.vertices:
        for item in vertex.groups:
            if item.group == group_index and item.weight < threshold:
                vertices_to_clear.append(vertex.index)
                break
    if vertices_to_clear:
        group.remove(vertices_to_clear)


def normalize_vertex_groups(mesh_obj):
    previous_active = bpy.context.view_layer.objects.active
    try:
        bpy.ops.object.mode_set(mode="OBJECT")
    except Exception:
        pass
    bpy.ops.object.select_all(action="DESELECT")
    mesh_obj.select_set(True)
    bpy.context.view_layer.objects.active = mesh_obj
    try:
        bpy.ops.object.vertex_group_normalize_all(lock_active=False)
    except Exception as exc:
        print(f"[inZOI Profiles] Normalize failed on {mesh_obj.name}: {exc}")
    if previous_active:
        bpy.context.view_layer.objects.active = previous_active


def _mesh_adjacency(mesh_obj):
    adjacency = {vertex.index: set() for vertex in mesh_obj.data.vertices}
    for edge in mesh_obj.data.edges:
        a, b = edge.vertices
        adjacency[a].add(b)
        adjacency[b].add(a)
    if not any(adjacency.values()):
        for polygon in mesh_obj.data.polygons:
            indices = list(polygon.vertices)
            count = len(indices)
            for index, vertex_index in enumerate(indices):
                next_index = indices[(index + 1) % count]
                adjacency[vertex_index].add(next_index)
                adjacency[next_index].add(vertex_index)
    return adjacency


def _group_weights(mesh_obj, group_index):
    weights = {}
    for vertex in mesh_obj.data.vertices:
        for item in vertex.groups:
            if item.group == group_index:
                weights[vertex.index] = item.weight
                break
    return weights


def smooth_active_vertex_groups(mesh_obj, iterations=3, factor=0.05, threshold=0.001):
    iterations = max(0, min(int(iterations), 30))
    factor = max(0.0, min(float(factor), 0.2))
    if iterations == 0 or factor <= 0.0 or not mesh_obj.vertex_groups:
        return

    adjacency = _mesh_adjacency(mesh_obj)
    if not any(adjacency.values()):
        return

    group_names = [group.name for group in mesh_obj.vertex_groups]
    for group_name in group_names:
        group = mesh_obj.vertex_groups.get(group_name)
        if not group:
            continue

        weights = _group_weights(mesh_obj, group.index)
        if not weights:
            continue

        for _ in range(iterations):
            next_weights = {}
            for vertex in mesh_obj.data.vertices:
                current = weights.get(vertex.index, 0.0)
                neighbors = adjacency.get(vertex.index, ())
                if not neighbors:
                    continue
                neighbor_values = [weights.get(neighbor_index, 0.0) for neighbor_index in neighbors]
                neighbor_avg = sum(neighbor_values) / len(neighbor_values)
                if current <= 0.0 and neighbor_avg <= 0.0:
                    continue
                next_weights[vertex.index] = (current * (1.0 - factor)) + (neighbor_avg * factor)
            weights = next_weights

        clear_indices = []
        add_indices = []
        add_values = []
        for vertex in mesh_obj.data.vertices:
            value = weights.get(vertex.index, 0.0)
            if value <= threshold:
                clear_indices.append(vertex.index)
            else:
                add_indices.append(vertex.index)
                add_values.append(value)

        if clear_indices:
            group.remove(clear_indices)
        for vertex_index, value in zip(add_indices, add_values):
            group.add([vertex_index], value, "REPLACE")


def clean_mesh_by_profile(mesh_obj, profile, threshold=0.001, remove_zero=True, normalize=False):
    allowed = set(profile.get("allowed_groups", []))
    if not allowed:
        raise ValueError("The selected profile has no allowed vertex groups.")

    removed = []
    removed.extend(remove_unassigned_vertex_groups(mesh_obj, threshold=threshold, allowed_names=allowed))

    for group in list(mesh_obj.vertex_groups):
        if group.name not in allowed:
            group_name = group.name
            mesh_obj.vertex_groups.remove(group)
            removed.append(group_name)

    for group in list(mesh_obj.vertex_groups):
        remove_group_weights_below(mesh_obj, group.name, threshold)

    if remove_zero:
        weighted = set(weighted_group_stats(mesh_obj, threshold=threshold).keys())
        for group in list(mesh_obj.vertex_groups):
            if group.name not in weighted:
                group_name = group.name
                mesh_obj.vertex_groups.remove(group)
                removed.append(group_name)

    if normalize:
        normalize_vertex_groups(mesh_obj)

    return removed


def process_mesh_by_profile(mesh_obj, profile, settings):
    removed = clean_mesh_by_profile(
        mesh_obj,
        profile,
        threshold=settings.weight_threshold,
        remove_zero=settings.remove_zero_groups,
        normalize=False,
    )
    if settings.normalize_after_clean:
        normalize_vertex_groups(mesh_obj)
    if settings.smooth_after_clean:
        smooth_active_vertex_groups(
            mesh_obj,
            iterations=settings.smooth_iterations,
            factor=settings.smooth_factor,
            threshold=settings.weight_threshold,
        )
    if settings.normalize_after_clean:
        normalize_vertex_groups(mesh_obj)
    removed.extend(remove_unassigned_vertex_groups(
        mesh_obj,
        threshold=settings.weight_threshold,
        allowed_names=profile.get("allowed_groups", []),
    ))
    return removed


def ensure_armature_modifier(mesh_obj, armature):
    arm_mod = next((mod for mod in mesh_obj.modifiers if mod.type == "ARMATURE"), None)
    if arm_mod is None:
        arm_mod = mesh_obj.modifiers.new(name="Armature", type="ARMATURE")
    arm_mod.object = armature
    mesh_obj.parent = armature
    mesh_obj.matrix_parent_inverse = armature.matrix_world.inverted()


def view3d_override(active_obj):
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                region = next((item for item in area.regions if item.type == "WINDOW"), None)
                if region:
                    return {
                        "window": window,
                        "screen": window.screen,
                        "area": area,
                        "region": region,
                        "scene": bpy.context.scene,
                        "view_layer": bpy.context.view_layer,
                        "active_object": active_obj,
                    }
    return None


def transfer_weights(source, target):
    if source == target:
        raise ValueError("Source and target are the same mesh. Select a clothing mesh, not the body Onemesh.")

    try:
        bpy.ops.object.mode_set(mode="OBJECT")
    except Exception:
        pass
    bpy.ops.object.select_all(action="DESELECT")
    target.select_set(True)
    bpy.context.view_layer.objects.active = target

    for group in list(target.vertex_groups):
        target.vertex_groups.remove(group)

    modifier = target.modifiers.new(name="INZOI_PROFILE_DataTransfer", type="DATA_TRANSFER")
    modifier_name = modifier.name
    modifier.object = source
    modifier.data_types_verts = {"VGROUP_WEIGHTS"}
    modifier.vert_mapping = "NEAREST"
    modifier.mix_mode = "REPLACE"
    modifier.mix_factor = 1.0
    modifier.use_object_transform = True

    override = view3d_override(target)
    try:
        if override:
            with bpy.context.temp_override(**override):
                if hasattr(bpy.ops.object, "datalayout_transfer"):
                    bpy.ops.object.datalayout_transfer(modifier=modifier_name)
                bpy.ops.object.modifier_apply(modifier=modifier_name)
        else:
            if hasattr(bpy.ops.object, "datalayout_transfer"):
                bpy.ops.object.datalayout_transfer(modifier=modifier_name)
            bpy.ops.object.modifier_apply(modifier=modifier_name)
    finally:
        modifier = target.modifiers.get(modifier_name)
        if modifier:
            target.modifiers.remove(modifier)


def target_meshes_from_settings(settings):
    active = bpy.context.view_layer.objects.active
    if settings.target_scope == "ACTIVE":
        return [active] if active and active.type == "MESH" else []
    if settings.target_scope == "SELECTED":
        return [obj for obj in bpy.context.selected_objects if obj.type == "MESH"]
    collection = bpy.data.collections.get(settings.target_scope)
    if not collection:
        return []
    return [obj for obj in collection.objects if obj.type == "MESH"]


class INZOIProfileGroupItem(bpy.types.PropertyGroup):
    name: StringProperty(name="Group")
    use_group: BoolProperty(name="Use", default=True)
    vertex_count: IntProperty(name="Vertices", default=0, min=0)
    max_weight: FloatProperty(name="Max", default=0.0, min=0.0, max=1.0, precision=3)


class INZOIProfilesSettings(bpy.types.PropertyGroup):
    profile_style: EnumProperty(
        name="Style",
        description="Style menu used to filter profiles",
        items=STYLE_ITEMS,
        default="ALL",
    )
    save_profile_style: EnumProperty(
        name="Save Style",
        description="Style where the created profile will be stored",
        items=SAVE_STYLE_ITEMS,
        default="Top",
    )
    profile_id: EnumProperty(
        name="Profile",
        description="Weight profile to apply",
        items=profile_enum_items,
    )
    target_scope: EnumProperty(
        name="Target",
        description="Meshes affected by the operation",
        items=[
            ("ACTIVE", "Active Mesh", "Use only the active mesh"),
            ("SELECTED", "Selected Meshes", "Use selected mesh objects"),
            ("Clothes", "Clothes", "Use all meshes in Clothes"),
            ("Clothes_Sample", "Clothes Sample", "Use all meshes in Clothes_Sample"),
        ],
        default="ACTIVE",
    )
    remove_zero_groups: BoolProperty(
        name="Remove Empty Groups",
        description="Remove vertex groups that have no real weights after cleaning",
        default=True,
    )
    normalize_after_clean: BoolProperty(
        name="Normalize",
        description="Normalize remaining groups after cleaning",
        default=True,
    )
    smooth_after_clean: BoolProperty(
        name="Smooth",
        description="Smooth remaining active vertex groups after cleaning",
        default=True,
    )
    smooth_iterations: IntProperty(
        name="Iterations",
        description="How many soft smoothing passes to apply",
        default=3,
        min=0,
        max=30,
    )
    smooth_factor: FloatProperty(
        name="Smooth Factor",
        description="Very soft per-iteration smoothing factor",
        default=0.05,
        min=0.0,
        max=0.2,
        precision=3,
    )
    enter_weight_paint: BoolProperty(
        name="Weight Paint",
        description="Enter Weight Paint mode after Transfer + Clean when one mesh is affected",
        default=True,
    )
    weight_threshold: FloatProperty(
        name="Threshold",
        description="Remove individual weights below this value",
        default=0.001,
        min=0.0,
        max=1.0,
        precision=4,
    )
    new_profile_name: StringProperty(
        name="New Profile",
        description="Name used when creating a profile from the active mesh",
        default="",
    )
    calculated_groups: CollectionProperty(type=INZOIProfileGroupItem)


class INZOI_PROFILES_OT_reload(bpy.types.Operator):
    bl_idname = "inzoi_profiles.reload"
    bl_label = "Reload Profiles"
    bl_description = "Reload builtin, ClothData and user profiles"

    def execute(self, context):
        load_profiles()
        self.report({"INFO"}, f"Loaded {len(PROFILE_CACHE)} profile(s).")
        return {"FINISHED"}


class INZOI_PROFILES_OT_help(bpy.types.Operator):
    bl_idname = "inzoi_profiles.help"
    bl_label = "?"
    bl_description = "Show help for this part of the inZOI Profiles addon"

    topic: StringProperty(default="target")

    def execute(self, context):
        data = HELP_MESSAGES.get(self.topic, HELP_MESSAGES["target"])

        def draw_popup(self, _context):
            layout = self.layout
            for line in data["lines"]:
                layout.label(text=line)

        context.window_manager.popup_menu(draw_popup, title=data["title"], icon="QUESTION")
        return {"FINISHED"}


class INZOI_PROFILES_OT_transfer_clean(bpy.types.Operator):
    bl_idname = "inzoi_profiles.transfer_clean"
    bl_label = "Transfer + Clean"
    bl_description = "Optional fallback: transfer weights from the body Onemesh, then clean, normalize and smooth"

    def execute(self, context):
        settings = context.scene.inzoi_profiles_settings
        profile = find_profile(settings.profile_id)
        if not profile:
            self.report({"ERROR"}, "Select a valid profile.")
            return {"CANCELLED"}

        character_type = detect_character_type()
        source = get_source_mesh(character_type)
        armature = get_main_armature(character_type)
        if not source or not armature:
            self.report({"ERROR"}, "Load one inZOI body first. Source Onemesh or armature was not found.")
            return {"CANCELLED"}

        targets = target_meshes_from_settings(settings)
        if not targets:
            self.report({"ERROR"}, "No target mesh found.")
            return {"CANCELLED"}

        for target in targets:
            if target == source:
                self.report({"WARNING"}, "Target is the body Onemesh. Select a clothing mesh before Transfer + Clean.")
                return {"CANCELLED"}
            try:
                transfer_weights(source, target)
            except ValueError as exc:
                self.report({"WARNING"}, str(exc))
                return {"CANCELLED"}
            process_mesh_by_profile(target, profile, settings)
            ensure_armature_modifier(target, armature)

        if len(targets) == 1 and settings.enter_weight_paint:
            override = view3d_override(targets[0])
            try:
                if override:
                    with bpy.context.temp_override(**override):
                        bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
                else:
                    bpy.context.view_layer.objects.active = targets[0]
                    bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
            except Exception as exc:
                print(f"[inZOI Profiles] Could not enter Weight Paint: {exc}")

        self.report({"INFO"}, f"Transfer + clean finished on {len(targets)} mesh(es).")
        return {"FINISHED"}


class INZOI_PROFILES_OT_clean_only(bpy.types.Operator):
    bl_idname = "inzoi_profiles.clean_only"
    bl_label = "Clean + Smooth"
    bl_description = "Clean existing weights by profile, then normalize and softly smooth active groups"

    def execute(self, context):
        settings = context.scene.inzoi_profiles_settings
        profile = find_profile(settings.profile_id)
        if not profile:
            self.report({"ERROR"}, "Select a valid profile.")
            return {"CANCELLED"}
        targets = target_meshes_from_settings(settings)
        if not targets:
            self.report({"ERROR"}, "No target mesh found.")
            return {"CANCELLED"}
        for target in targets:
            process_mesh_by_profile(target, profile, settings)
        self.report({"INFO"}, f"Cleaned, normalized and smoothed {len(targets)} mesh(es).")
        return {"FINISHED"}


class INZOI_PROFILES_OT_apply_saved_weights(bpy.types.Operator):
    bl_idname = "inzoi_profiles.apply_saved_weights"
    bl_label = "Apply Saved Weights"
    bl_description = "Apply the selected saved weight profile to similar garments without using inZOI"

    def execute(self, context):
        settings = context.scene.inzoi_profiles_settings
        profile = find_profile(settings.profile_id)
        if not profile:
            self.report({"ERROR"}, "Select a valid profile.")
            return {"CANCELLED"}
        if not profile.get("weight_samples"):
            self.report({"ERROR"}, "This profile has no saved weights. Create it from a weighted garment first.")
            return {"CANCELLED"}

        targets = target_meshes_from_settings(settings)
        if not targets:
            self.report({"ERROR"}, "No target mesh found.")
            return {"CANCELLED"}

        character_type = detect_character_type()
        armature = get_main_armature(character_type)
        for target in targets:
            apply_profile_weight_samples(target, profile, threshold=settings.weight_threshold)
            process_mesh_by_profile(target, profile, settings)
            if armature:
                ensure_armature_modifier(target, armature)

        self.report({"INFO"}, f"Applied saved profile weights to {len(targets)} mesh(es).")
        return {"FINISHED"}


class INZOI_PROFILES_OT_clear_weights(bpy.types.Operator):
    bl_idname = "inzoi_profiles.clear_weights"
    bl_label = "Clear Weights"
    bl_description = "Remove all vertex groups and Armature modifiers from target meshes"

    def execute(self, context):
        settings = context.scene.inzoi_profiles_settings
        targets = target_meshes_from_settings(settings)
        if not targets:
            self.report({"ERROR"}, "No target mesh found.")
            return {"CANCELLED"}
        for target in targets:
            for group in list(target.vertex_groups):
                target.vertex_groups.remove(group)
            for modifier in list(target.modifiers):
                if modifier.type == "ARMATURE":
                    target.modifiers.remove(modifier)
        self.report({"INFO"}, f"Cleared {len(targets)} mesh(es).")
        return {"FINISHED"}


class INZOI_PROFILES_OT_calculate_groups(bpy.types.Operator):
    bl_idname = "inzoi_profiles.calculate_groups"
    bl_label = "Calculate Groups"
    bl_description = "Scan the active mesh and list only vertex groups with real assigned weights"

    def execute(self, context):
        settings = context.scene.inzoi_profiles_settings
        active = context.view_layer.objects.active
        if not active or active.type != "MESH":
            self.report({"ERROR"}, "Active object must be a mesh.")
            return {"CANCELLED"}

        stats = weighted_group_stats(active, threshold=settings.weight_threshold)
        settings.calculated_groups.clear()
        for name in sorted(stats):
            item = settings.calculated_groups.add()
            item.name = name
            item.use_group = True
            item.vertex_count = stats[name]["vertices"]
            item.max_weight = stats[name]["max"]

        self.report({"INFO"}, f"Calculated {len(settings.calculated_groups)} assigned group(s).")
        return {"FINISHED"}


class INZOI_PROFILES_OT_select_all_groups(bpy.types.Operator):
    bl_idname = "inzoi_profiles.select_all_groups"
    bl_label = "All"
    bl_description = "Enable all calculated groups"

    use_group: BoolProperty(default=True)

    def execute(self, context):
        settings = context.scene.inzoi_profiles_settings
        for item in settings.calculated_groups:
            item.use_group = self.use_group
        return {"FINISHED"}


class INZOI_PROFILES_OT_remove_unchecked_groups(bpy.types.Operator):
    bl_idname = "inzoi_profiles.remove_unchecked_groups"
    bl_label = "Remove Unchecked"
    bl_description = "Remove unchecked and unassigned vertex groups from the active mesh"

    def execute(self, context):
        settings = context.scene.inzoi_profiles_settings
        active = context.view_layer.objects.active
        if not active or active.type != "MESH":
            self.report({"ERROR"}, "Active object must be a mesh.")
            return {"CANCELLED"}
        selected = selected_calculated_group_names(settings)
        if not selected:
            self.report({"ERROR"}, "No calculated groups are checked.")
            return {"CANCELLED"}
        removed = remove_unassigned_vertex_groups(active, threshold=settings.weight_threshold, allowed_names=selected)
        bpy.ops.inzoi_profiles.calculate_groups()
        self.report({"INFO"}, f"Removed {len(removed)} group(s) from '{active.name}'.")
        return {"FINISHED"}


class INZOI_PROFILES_OT_purge_unassigned_groups(bpy.types.Operator):
    bl_idname = "inzoi_profiles.purge_unassigned_groups"
    bl_label = "Purge Unassigned"
    bl_description = "Remove vertex groups created by name that have no vertices with real weight"

    def execute(self, context):
        settings = context.scene.inzoi_profiles_settings
        targets = target_meshes_from_settings(settings)
        if not targets:
            self.report({"ERROR"}, "No target mesh found.")
            return {"CANCELLED"}

        total_removed = 0
        for target in targets:
            removed = remove_unassigned_vertex_groups(target, threshold=settings.weight_threshold)
            total_removed += len(removed)

        bpy.ops.inzoi_profiles.calculate_groups()
        self.report({"INFO"}, f"Purged {total_removed} unassigned group(s) from {len(targets)} mesh(es).")
        return {"FINISHED"}


class INZOI_PROFILES_OT_create_from_active(bpy.types.Operator):
    bl_idname = "inzoi_profiles.create_from_active"
    bl_label = "Create Profile From Active"
    bl_description = "Save a named reusable profile with weighted samples from the active mesh"

    def execute(self, context):
        settings = context.scene.inzoi_profiles_settings
        active = context.view_layer.objects.active
        if not active or active.type != "MESH":
            self.report({"ERROR"}, "Active object must be a mesh.")
            return {"CANCELLED"}

        manual_groups = selected_calculated_group_names(settings)
        if settings.calculated_groups and not manual_groups:
            self.report({"ERROR"}, "All calculated groups are unchecked. Select at least one group.")
            return {"CANCELLED"}
        if settings.calculated_groups:
            groups = sorted(manual_groups)
        else:
            groups = sorted(weighted_group_stats(active, threshold=settings.weight_threshold).keys())
        if not groups:
            self.report({"ERROR"}, "Active mesh has no weighted vertex groups.")
            return {"CANCELLED"}

        remove_unassigned_vertex_groups(active, threshold=settings.weight_threshold, allowed_names=groups)

        label = settings.new_profile_name.strip()
        if not label:
            self.report({"ERROR"}, "Write a profile name before saving.")
            return {"CANCELLED"}

        profile_id = f"{_safe_id(settings.save_profile_style)}_{_safe_id(label)}"
        existing = _load_json_list(USER_PROFILES_PATH)
        existing = [profile for profile in existing if profile.get("id") != profile_id]
        samples = capture_weight_samples(active, groups, threshold=settings.weight_threshold)
        if not samples:
            self.report({"ERROR"}, "Active mesh has groups but no usable weighted samples.")
            return {"CANCELLED"}

        existing.append({
            "id": profile_id,
            "label": label,
            "character_type": detect_character_type() or "Any",
            "category": settings.save_profile_style,
            "allowed_groups": groups,
            "weight_samples": samples,
            "sample_count": len(samples),
            "source_mesh": active.name,
            "source": "user",
        })
        _write_json_list(USER_PROFILES_PATH, existing)
        load_profiles()
        settings.profile_style = settings.save_profile_style
        settings.profile_id = profile_id
        self.report({"INFO"}, f"Saved profile '{label}' in {settings.save_profile_style} with {len(groups)} group(s) and {len(samples)} sample(s).")
        return {"FINISHED"}


class INZOI_PROFILES_PT_panel(bpy.types.Panel):
    bl_label = "inZOI Weight Profiles"
    bl_idname = "INZOI_PROFILES_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "inZOI Profiles"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.inzoi_profiles_settings
        character_type = detect_character_type() or "Not detected"

        layout.label(text=f"Character: {character_type}")
        row = layout.row(align=True)
        row.label(text="Selection")
        row.operator("inzoi_profiles.help", text="?", icon="QUESTION").topic = "target"
        layout.prop(settings, "target_scope")
        layout.prop(settings, "profile_style")
        layout.prop(settings, "profile_id")

        row = layout.row(align=True)
        row.label(text="Actions")
        row.operator("inzoi_profiles.help", text="?", icon="QUESTION").topic = "actions"
        row = layout.row(align=True)
        row.operator("inzoi_profiles.apply_saved_weights", icon="MOD_VERTEX_WEIGHT")
        row.operator("inzoi_profiles.clean_only", icon="BRUSH_DATA")

        row = layout.row(align=True)
        row.operator("inzoi_profiles.transfer_clean", icon="MOD_DATA_TRANSFER")
        row.operator("inzoi_profiles.clear_weights", icon="TRASH")

        row = layout.row(align=True)
        row.operator("inzoi_profiles.reload", icon="FILE_REFRESH")

        box = layout.box()
        row = box.row(align=True)
        row.label(text="Vertex Groups")
        row.operator("inzoi_profiles.calculate_groups", text="", icon="VIEWZOOM")
        row.operator("inzoi_profiles.purge_unassigned_groups", text="", icon="FILTER")
        row.operator("inzoi_profiles.select_all_groups", text="", icon="CHECKBOX_HLT").use_group = True
        row.operator("inzoi_profiles.select_all_groups", text="", icon="CHECKBOX_DEHLT").use_group = False
        if settings.calculated_groups:
            header = box.row(align=True)
            header.label(text="Use")
            header.label(text="Group")
            header.label(text="Verts")
            header.label(text="Max")
            for item in settings.calculated_groups:
                group_row = box.row(align=True)
                group_row.prop(item, "use_group", text="")
                group_row.label(text=item.name)
                group_row.label(text=str(item.vertex_count))
                group_row.label(text=f"{item.max_weight:.3f}")
            box.operator("inzoi_profiles.remove_unchecked_groups", icon="TRASH")
        else:
            box.label(text="Calculate groups from the active mesh.")

        box = layout.box()
        row = box.row(align=True)
        row.label(text="Cleaning")
        row.operator("inzoi_profiles.help", text="?", icon="QUESTION").topic = "cleaning"
        box.prop(settings, "remove_zero_groups")
        box.prop(settings, "normalize_after_clean")
        box.prop(settings, "smooth_after_clean")
        box.prop(settings, "smooth_iterations")
        box.prop(settings, "smooth_factor")
        box.prop(settings, "enter_weight_paint")
        box.prop(settings, "weight_threshold")

        box = layout.box()
        row = box.row(align=True)
        row.label(text="Create Profile")
        row.operator("inzoi_profiles.help", text="?", icon="QUESTION").topic = "create"
        box.prop(settings, "save_profile_style")
        box.prop(settings, "new_profile_name")
        box.operator("inzoi_profiles.create_from_active", icon="ADD")


CLASSES = (
    INZOIProfileGroupItem,
    INZOIProfilesSettings,
    INZOI_PROFILES_OT_reload,
    INZOI_PROFILES_OT_help,
    INZOI_PROFILES_OT_transfer_clean,
    INZOI_PROFILES_OT_clean_only,
    INZOI_PROFILES_OT_apply_saved_weights,
    INZOI_PROFILES_OT_clear_weights,
    INZOI_PROFILES_OT_calculate_groups,
    INZOI_PROFILES_OT_select_all_groups,
    INZOI_PROFILES_OT_remove_unchecked_groups,
    INZOI_PROFILES_OT_purge_unassigned_groups,
    INZOI_PROFILES_OT_create_from_active,
    INZOI_PROFILES_PT_panel,
)


def register():
    PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    if not USER_PROFILES_PATH.exists():
        _write_json_list(USER_PROFILES_PATH, [])
    load_profiles()
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.inzoi_profiles_settings = bpy.props.PointerProperty(type=INZOIProfilesSettings)


def unregister():
    if hasattr(bpy.types.Scene, "inzoi_profiles_settings"):
        del bpy.types.Scene.inzoi_profiles_settings
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
