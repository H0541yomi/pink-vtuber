"""Drive VRoid Studio through the two GUI-only steps of the slider loop: open a project file and export it as VRM 1.0
with the full body kept (HANDOFF section 8). Coordinates are for the window fixed at (0,33) 1512x949 points.

Each step takes a screenshot into v3/vroid/screens/ and checks pixels before acting, so a wrong screen stops the run
instead of clicking blindly. Run:
    python3 v3/vroid/cycle.py open PROJECT.vroid
    python3 v3/vroid/cycle.py export NAME            (writes v3/vroid/NAME.vrm)
    python3 v3/vroid/cycle.py regen PROJECT.vroid    (Back hair: Auto-generate Bone Group, Overwrite, save; the open
                                                      project must be PROJECT)
"""
import os
import subprocess
import sys
import time

import numpy
from PIL import Image

FOLDER = os.path.dirname(os.path.abspath(__file__))
SCREENS = os.path.join(FOLDER, "screens")
TOP = 30  # screen y of the screenshot's first row; half-size screenshot pixel (x, y) = screen point (x, y + TOP)


def shot(name):
    """Capture the VRoid window region; return the image at half size (one pixel per screen point)."""
    subprocess.run(["osascript", "-e", 'tell application "VRoid Studio" to activate'], check=True)
    path = os.path.join(SCREENS, f"{name}.png")
    subprocess.run(["screencapture", "-x", "-R", f"0,{TOP},1512,952", path], check=True)
    image = Image.open(path).convert("RGB")
    return image.resize((image.width // 2, image.height // 2))


def require_front():
    """Bring VRoid Studio to the front and stop unless it really is there, so a click or keystroke never lands in
    another app the owner is using (2026-12-12: a run clicked into the owner's T3 Code window)."""
    subprocess.run(["osascript", "-e", 'tell application "VRoid Studio" to activate'], check=True)
    time.sleep(0.3)
    front = subprocess.run(["osascript", "-e", 'tell application "System Events" to get name of first process '
                            'whose frontmost is true'], capture_output=True, text=True).stdout.strip()
    require("VRoid" in front, f"{front!r} is in front, not VRoid Studio; nothing was clicked or typed")


def click(x, y, pause=1.0):
    """Click at a half-size screenshot pixel, then wait. Hover first and hold the button briefly: VRoid (Unity)
    drops many instant clicks."""
    require_front()
    point = f"{x},{y + TOP}"
    subprocess.run(["cliclick", f"m:{point}"], check=True)
    time.sleep(0.35)
    subprocess.run(["cliclick", f"dd:{point}"], check=True)
    time.sleep(0.12)
    subprocess.run(["cliclick", f"du:{point}"], check=True)
    time.sleep(pause)


def drag(x1, y1, x2, y2):
    """Drag between two half-size screenshot pixels."""
    require_front()
    subprocess.run(["cliclick", f"dd:{x1},{y1 + TOP}", f"dm:{x2},{(y1 + y2) // 2 + TOP}", f"dm:{x2},{y2 + TOP}",
                    f"du:{x2},{y2 + TOP}"], check=True)
    time.sleep(1.0)


def keystroke(text):
    """Type text with System Events (cliclick cannot type on this keyboard layout)."""
    require_front()
    subprocess.run(["osascript", "-e", f'tell application "System Events" to keystroke "{text}"'], check=True)
    time.sleep(0.5)


def key_combo(key, modifiers):
    """Press a key with modifiers, for example ("g", "command down, shift down")."""
    require_front()
    subprocess.run(["osascript", "-e", f'tell application "System Events" to keystroke "{key}" using {{{modifiers}}}'],
                   check=True)
    time.sleep(0.8)


def press_return():
    """Press Return."""
    require_front()
    subprocess.run(["osascript", "-e", 'tell application "System Events" to key code 36'], check=True)
    time.sleep(1.0)


def is_blue(pixel):
    """True for VRoid's accent blue (buttons, checked boxes)."""
    red, green, blue = pixel
    return red < 110 and green > 110 and blue > 200


def save_panel_showing():
    """True when the system save panel covers the dialog (its dark body at a point that is white in the dialog)."""
    return max(shot("cycle_save_panel").getpixel((620, 470))) < 90


def require(condition, message):
    """Stop the run with a message when a screen check fails."""
    if not condition:
        raise SystemExit(f"STOP: {message}")


def open_project(path):
    """Go back to the model list and open a .vroid file through the system open panel."""
    click(27, 147)
    click(88, 387, 2.5)
    image = shot("cycle_models")
    require(image.getpixel((1447, 222)) != image.getpixel((1447, 150)), "model list not showing")
    click(1447, 222, 2.0)
    key_combo("g", "command down, shift down")
    keystroke(os.path.abspath(path))
    press_return()
    click(1138, 669, 8.0)
    image = shot("cycle_opened")
    require(not is_blue(image.getpixel((1138, 669))), "open panel still showing")
    title = subprocess.run(["osascript", "-e", 'tell application "System Events" to get name of front window of '
                            '(first process whose name contains "VRoid")'], capture_output=True, text=True).stdout.strip()
    require(title.endswith(os.path.basename(path)), f"VRoid shows {title!r}, not {path}")
    print(f"OPENED {path}")


def export_panel_state(image):
    """Tell whether the export screen's "Reduce Polygons" panel is expanded or collapsed, from where its blue Export
    button sits; None while the screen is still drawing."""
    for low, high, state in ((680, 715, "expanded"), (210, 245, "collapsed")):
        if any(is_blue(image.getpixel((1363, row))) for row in range(low, high)):
            return state
    return None


HAIR_SLIDER = (1247, 1501, 340)  # half-size pixels: Hair reduction slider's 0 and 100 ends, and its row


def export_vrm(name, hair_reduction=0):
    """Export the open project as VRM 1.0 into v3/vroid/NAME.vrm with "Delete Transparent Meshes" off and the
    Hair reduction slider dragged to hair_reduction (0-100; 0 leaves it untouched). The screen keeps the slider
    between exports, so a reduced export is followed by a reset to 0 (screenshot cycle_reduction_reset)."""
    target = os.path.join(FOLDER, f"{name}.vrm")
    require(not os.path.exists(target), f"{target} exists; pick a new name")
    shot("cycle_before_export")  # brings VRoid to the front so the first click is not spent focusing the window
    click(1416, 147)
    click(1391, 182, 5.0)
    state = None
    for _ in range(10):  # the screen can take a few seconds to draw
        image = shot("cycle_export")
        state = export_panel_state(image)
        if state:
            break
        time.sleep(1.0)
    require(state, "export screen layout not found")
    for _ in range(3):  # expand "Reduce Polygons"; a click right after a focus change is sometimes lost
        if state == "expanded":
            break
        click(1316, 106, 2.0)
        image = shot("cycle_export")
        state = export_panel_state(image)
    require(state == "expanded", "Reduce Polygons did not expand")
    if is_blue(image.getpixel((1245, 182))):
        click(1245, 182, 2.0)  # untick "Delete Transparent Meshes"
        image = shot("cycle_export")
    require(not is_blue(image.getpixel((1245, 182))), "Delete Transparent Meshes still ticked")
    left, right, row = HAIR_SLIDER
    if hair_reduction:
        drag(left, row, left + round((right - left) * hair_reduction / 100.0), row)
        time.sleep(3.0)  # the polygon count recomputes
        shot("cycle_reduction")  # check the Hair value and Polygons count in this screenshot
    for _ in range(3):  # the first click on Export after the screen opens is sometimes lost: click again
        click(1363, 698, 3.0)
        for _ in range(8):  # a large model can take several seconds before the settings dialog draws
            image = shot("cycle_settings")
            if is_blue(image.getpixel((529, 274))):
                break
            time.sleep(1.0)
        if is_blue(image.getpixel((529, 274))):
            break
    require(is_blue(image.getpixel((529, 274))), "VRM settings dialog not showing VRM 1.0 selected")
    for x, y, text in ((749, 537, name), (749, 725, "Owner")):
        click(x, y, 0.5)
        key_combo("a", "command down")
        keystroke(text)
    # Scroll the dialog to its end with the wheel (a scrollbar drag overshoots and bounces back after the
    # screenshot), find the Export button by colour, and retry until the save panel shows.
    for _ in range(3):
        subprocess.run(["cliclick", f"m:749,{500 + TOP}"], check=True)
        subprocess.run([sys.executable, os.path.join(FOLDER, "scroll.py"), "-20"], check=True)
        time.sleep(2.0)
        image = shot("cycle_settings_bottom")
        button_rows = [row for row in range(560, 845) if is_blue(image.getpixel((580, row)))]  # left of the label
        require(button_rows, "dialog Export button not found")
        click(749, (button_rows[0] + button_rows[-1]) // 2, 1.0)
        for _ in range(15):  # VRoid processes the model for several seconds before the save panel appears
            if save_panel_showing():
                break
            time.sleep(1.0)
        if save_panel_showing():
            break
    require(save_panel_showing(), "save panel not showing")
    key_combo("a", "command down")
    keystroke(name)
    # The panel remembers the last folder used by any file dialog, so go to v3/vroid/ explicitly.
    key_combo("g", "command down, shift down")
    keystroke(FOLDER)
    press_return()
    time.sleep(1.0)
    click(883, 536, 2.0)
    for _ in range(30):
        if os.path.exists(target):
            break
        time.sleep(1.0)
    require(os.path.exists(target), "no VRM written")
    time.sleep(3.0)
    if hair_reduction:  # back to 0 so later exports are full resolution (still on the export screen)
        drag(left + round((right - left) * hair_reduction / 100.0), row, left - 20, row)
        shot("cycle_reduction_reset")
    click(24, 55, 2.0)  # leave the export screen
    print(f"EXPORTED {target} ({os.path.getsize(target)} bytes)")


def saturation(image, box):
    """Mean HSV saturation (0-255) of a box (left, top, right, bottom) of a screenshot."""
    return float(numpy.asarray(image.crop(box).convert("HSV"))[..., 1].mean())


def bones_editor_showing(image):
    """True in the Edit Bones screen: its plain title bar replaces the colourful ad banner of the main screen."""
    return saturation(image, (400, 35, 1100, 120)) < 20


def back_panel_showing(image):
    """True when the Hairstyle > Back panel shows: its grey Edit Hair Bounce button (white space in Hairstyle Sets)."""
    return 230 < min(image.getpixel((1300, 262))[:3]) and max(image.getpixel((1300, 262))[:3]) < 250


def close_dialog_showing(image):
    """True when the Close Bounce Editor dialog is up: its white body over the dimmed viewport."""
    return min(image.getpixel((600, 250))[:3]) > 240 and max(image.getpixel((1000, 250))[:3]) < 210


BONE_GROUP_ROW = 216  # half-size pixel row of the Edit Bones "Bone Groups" slider (track x 65-268)
BONE_GROUP_END = 268


def slider_knob(image, row):
    """Centre x of a slider's blue-rimmed knob on a half-size screenshot row (None if not found)."""
    blue = [x for x in range(40, 300) if image.getpixel((x, row))[2] > 200 and image.getpixel((x, row))[0] < 120]
    return (blue[0] + blue[-1]) // 2 if blue else None


def regenerate_bones(path, most_groups=False):
    """Regenerate the Back hair's bones after strand edits (VRoid keeps the old bones otherwise) and save the project:
    Hairstyle > Back > Edit Hair Bounce > Auto-generate Bone Group, close with Overwrite, then menu > Save (Cmd+S
    stopped saving on 2026-12-12). Clicks Auto-generate only once the Edit Bones screen shows: on 2026-12-12 a Back
    click landed while the tab was loading and the next click picked the bald hairstyle preset, which was saved.
    With most_groups the Bone Groups slider is first dragged to its end (screenshot regen_groups shows the count):
    finer chains, so the spring colliders hold each lock (Step 5)."""
    before = os.path.getmtime(path)
    click(200, 146, 4.0)  # Hairstyle tab
    for _ in range(4):  # VRoid drops some clicks, and ignores them while a tab is loading
        if back_panel_showing(shot("regen_back")):
            break
        click(24, 295, 3.0)  # Back
    require(back_panel_showing(shot("regen_back")), "Back panel not showing")
    for _ in range(3):
        click(1363, 270, 6.0)  # Edit Hair Bounce
        if bones_editor_showing(shot("regen_bounce")):
            break
    image = shot("regen_bounce")
    require(bones_editor_showing(image), "Edit Bones did not open")
    if most_groups:
        knob = slider_knob(image, BONE_GROUP_ROW)
        require(knob is not None, "Bone Groups slider knob not found")
        drag(knob, BONE_GROUP_ROW, BONE_GROUP_END + 12, BONE_GROUP_ROW)
        knob = slider_knob(shot("regen_groups"), BONE_GROUP_ROW)
        require(knob is not None and knob >= BONE_GROUP_END - 14, f"Bone Groups slider stopped at x={knob}")
    click(165, 258, 6.0)  # Auto-generate Bone Group
    click(24, 55, 2.5)  # close the editor
    require(close_dialog_showing(shot("regen_close")), "Close Bounce Editor dialog not showing")
    click(749, 656, 4.0)  # Overwrite
    require(not bones_editor_showing(shot("regen_overwritten")), "still in Edit Bones after Overwrite")
    click(28, 147, 1.5)  # menu
    click(40, 183, 8.0)  # Save
    shot("regen_saved")
    require(os.path.getmtime(path) > before, f"{path} was not saved")
    print(f"REGENERATED {path}")


if __name__ == "__main__":
    if sys.argv[1] == "export" and len(sys.argv) > 3:
        export_vrm(sys.argv[2], int(sys.argv[3]))  # cycle.py export NAME HAIR_REDUCTION
    elif sys.argv[1] == "regen" and len(sys.argv) > 3:
        regenerate_bones(sys.argv[2], sys.argv[3] == "most")  # cycle.py regen PATH most
    else:
        {"open": open_project, "export": export_vrm, "regen": regenerate_bones}[sys.argv[1]](sys.argv[2])
