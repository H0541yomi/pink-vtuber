"""Raise the hairline of the VRoid base hair (the "HairBack" cap on the Body mesh), keeping VRoid's own zigzag hair
tips: the cap texture's front edge is moved toward the crown, by the full amount at the forehead and less toward the
ears, so the forehead and temples show as high as on the approved head drawing (refs/final/H1_head.png).

Two steps:
  Blender -b MODEL.blend -P v3/tools/hairline_texture.py -- dump OUT.json
      writes the cap's triangles (UV and world position in mm) and the head landmarks (eye, chin, hairline heights).
  python3 v3/tools/hairline_texture.py paint DUMP.json CAP_TEXTURE.png OUT.png RAISE [CHECK.png]
      RAISE is how far to lift the hairline at the forehead, in units of the eye-to-chin distance (the face grid's D).
      CAP_TEXTURE.png is the cap's base colour texture saved from the same export; OUT.png goes into VRoid's Base Hair
      texture editor as a new layer, with the old layer hidden.
"""
import json
import sys


def dump(out_path):
    """Blender step: write the cap triangles and the landmarks to JSON."""
    import bpy

    body, face = bpy.data.objects["Body"], bpy.data.objects["Face"]

    def points(obj, word):
        """World positions (mm) of the vertices of the polygons whose material name contains word."""
        slots = {index for index, material in enumerate(obj.data.materials) if material and word in material.name}
        indices = {vertex for polygon in obj.data.polygons if polygon.material_index in slots
                   for vertex in polygon.vertices}
        return [tuple(1000 * value for value in obj.matrix_world @ obj.data.vertices[index].co) for index in indices]

    uv = body.data.uv_layers.active.data
    slot = next(index for index, material in enumerate(body.data.materials) if material and "HairBack" in material.name)
    triangles = []
    for polygon in body.data.polygons:
        if polygon.material_index != slot:
            continue
        loops = list(polygon.loop_indices)
        for corner in range(1, len(loops) - 1):
            triangle = []
            for loop in (loops[0], loops[corner], loops[corner + 1]):
                position = body.matrix_world @ body.data.vertices[body.data.loops[loop].vertex_index].co
                triangle.append([uv[loop].uv[0], uv[loop].uv[1], *(1000 * value for value in position)])
            triangles.append(triangle)
    iris = points(face, "EyeIris")
    skin = points(face, "Face_00_SKIN")
    front_skin = [point for point in skin if abs(point[0]) < 4]
    cap = points(body, "HairBack")
    front_cap = [point for point in cap if abs(point[0]) < 6 and point[1] < min(p[1] for p in cap) + 25]
    landmarks = {"eye z": sum(point[2] for point in iris) / len(iris),
                 "chin z": min(point[2] for point in front_skin if point[1] < min(p[1] for p in front_skin) + 30),
                 "hairline z": min(point[2] for point in front_cap),
                 "head centre": [sum(point[axis] for point in cap) / len(cap) for axis in range(3)]}
    with open(out_path, "w") as handle:
        json.dump({"triangles": triangles, "landmarks": landmarks}, handle)
    print("HAIRLINE DUMP", len(triangles), "triangles", {key: value for key, value in landmarks.items()})


def paint(dump_path, texture_path, out_path, raise_amount, check_path=None):
    """Python step: move the cap texture's front edge toward the crown and write the new texture."""
    import cv2
    import numpy as np

    data = json.load(open(dump_path))
    landmarks = data["landmarks"]
    texture = cv2.imread(texture_path, cv2.IMREAD_UNCHANGED)
    height, width = texture.shape[:2]
    world = np.full((height, width, 3), np.nan, np.float32)
    for triangle in data["triangles"]:  # rasterise each UV triangle with its world positions
        corners = np.array([[u * width, (1 - v) * height] for u, v, _, _, _ in triangle])
        positions = np.array([corner[2:] for corner in triangle])
        low = np.clip(np.floor(corners.min(axis=0)).astype(int), 0, [width - 1, height - 1])
        high = np.clip(np.ceil(corners.max(axis=0)).astype(int), 0, [width - 1, height - 1])
        xs, ys = np.meshgrid(np.arange(low[0], high[0] + 1) + 0.5, np.arange(low[1], high[1] + 1) + 0.5)
        a, b, c = corners
        denominator = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(denominator) < 1e-9:
            continue
        first = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / denominator
        second = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / denominator
        third = 1 - first - second
        inside = (first >= -0.02) & (second >= -0.02) & (third >= -0.02)
        point = first[..., None] * positions[0] + second[..., None] * positions[1] + third[..., None] * positions[2]
        world[(ys[inside] - 0.5).astype(int), (xs[inside] - 0.5).astype(int)] = point[inside]
    # Which way is "toward the crown" in the texture: the cap's front edge is the image edge nearest the face.
    centre = np.array(landmarks["head centre"], np.float32)
    direction = world - centre
    direction /= np.linalg.norm(direction, axis=2, keepdims=True) + 1e-6
    forward = np.nan_to_num(-direction[..., 1], nan=-1.0)  # the character faces -Y
    rows = np.arange(height)[:, None] * np.ones((1, width))
    front_rows = rows[forward > 0.8]
    front_at_top = front_rows.mean() < height / 2
    # Millimetres per texel along the image's vertical axis at the forehead, from neighbouring texels' positions.
    step = np.linalg.norm(np.diff(world, axis=0), axis=2)
    millimetres_per_texel = float(np.nanmedian(step[(forward[1:] > 0.8) & np.isfinite(step)]))
    distance = landmarks["eye z"] - landmarks["chin z"]
    shift_full = raise_amount * distance / millimetres_per_texel  # texels at the forehead
    # Full shift on the forehead, fading out toward the ears (forward component 0.95 -> 0.2), only on the front half.
    weight = np.clip((forward - 0.2) / (0.75), 0.0, 1.0)
    weight = weight * weight * (3 - 2 * weight)
    weight = cv2.GaussianBlur(np.where(np.isfinite(world[..., 0]), weight, 0).astype(np.float32), (0, 0), 12)
    shift = shift_full * weight * (1 if front_at_top else -1)
    map_x = np.tile(np.arange(width, dtype=np.float32), (height, 1))
    map_y = (rows - shift).astype(np.float32)  # sample from nearer the edge, so the edge moves inward
    moved = cv2.remap(texture, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    half = (rows < height / 2) if front_at_top else (rows >= height / 2)
    result = np.where(half[..., None], moved, texture)
    cv2.imwrite(out_path, result)
    print(f"HAIRLINE raised {raise_amount} D = {raise_amount * distance:.1f} mm = {shift_full:.1f} texels at the "
          f"forehead ({millimetres_per_texel:.3f} mm per texel; front edge at the {'top' if front_at_top else 'bottom'})")
    if check_path:
        view = np.full((height, width, 3), 60, np.uint8)
        for image, colour in ((texture, (0, 0, 255)), (result, (0, 200, 0))):
            view[image[..., 3] > 127] = (0.5 * view[image[..., 3] > 127] + 0.5 * np.array(colour)).astype(np.uint8)
        cv2.imwrite(check_path, view)


if __name__ == "__main__":
    arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    if arguments[0] == "dump":
        dump(arguments[1])
    else:
        paint(arguments[1], arguments[2], arguments[3], float(arguments[4]), arguments[5] if len(arguments) > 5 else None)
