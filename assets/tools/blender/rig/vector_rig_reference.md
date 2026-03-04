# VectorRig — Blender Armature Reference

**File:** `assets/tools/blender/rig/vector_rig.blend`
**Build script:** `assets/tools/blender/scripts/build_vector_rig.py`
**Blender version:** 4.4+
**Units:** metric millimetres — 1 Blender Unit = 1 mm
**Frame rate:** 30 fps

---

## 1. Coordinate Convention

```
        +Z (up)
         │
         │      -Y (front / face screen direction)
         │     ╱
         └────── +X  (character's RIGHT — viewer's left)
              (NOTE: OBJ "L" token = character's LEFT = +X in Blender world space)
```

| Axis | Direction        | Notes                                      |
|------|------------------|--------------------------------------------|
| +X   | Character right  | wheel_R_ctrl, right eye at −X              |
| −X   | Character left   | wheel_L_ctrl, left eye at +X               |
| +Y   | Rear / back      | backpack, lift pivot                       |
| −Y   | Front / face     | face screen at Y = −24 mm                  |
| +Z   | Up               | ground = Z 0; head top ≈ Z 75 mm          |

All bone pivot positions and mesh bounding-box measurements are in these units.

---

## 2. Bone Hierarchy

```
VectorRig (armature object)
│
└─ moac_ctrl                      [root — body motion]
   ├─ wheel_L_ctrl                [left front drive sprocket]
   ├─ wheel_R_ctrl                [right front drive sprocket]
   ├─ lift_ctrl                   [lift arm pivot]
   ├─ backpack_ctrl               [backpack LED screen]
   ├─ event_ctrl                  [event trigger marker]
   └─ mech_head_ctrl              [head tilt]
      └─ face_ctrl                [face screen / ProceduralFace]
         ├─ mech_eye_L_ctrl       [left eye (character's left = +X)]
         │  ├─ mech_L_pupil_ctrl
         │  ├─ mech_upperLid_L_ctrl
         │  ├─ mech_lwrLid_L_ctrl
         │  ├─ eyeCorner_L_Inner_Lower
         │  ├─ eyeCorner_L_Inner_Upper
         │  ├─ eyeCorner_L_Outer_Upper
         │  └─ eyeCorner_L_Outer_Lower
         └─ mech_eye_R_ctrl       [right eye (character's right = −X)]
            ├─ mech_R_pupil_ctrl
            ├─ mech_upperLid_R_ctrl
            ├─ mech_lwrLid_R_ctrl
            ├─ eyeCorner_R_Inner_Lower
            ├─ eyeCorner_R_Inner_Upper
            ├─ eyeCorner_R_Outer_Upper
            └─ eyeCorner_R_Outer_Lower
```

> **Hierarchy note:** All mechanical sub-controls are children of `moac_ctrl`.
> Posing `moac_ctrl` (body translation / yaw) carries the entire robot in
> world space. The sub-control rotations are therefore expressed in
> *local space relative to the body*, which matches the Maya rig convention
> and the JSON keyframe channel semantics.

---

## 3. Bone Positions, DOF and Motion Ranges

All coordinates in mm. "Head" = pivot point; "Tail" = display endpoint only.
Locks: ✓ = free (can animate), ✗ = locked.

### 3.1 Body motion group

#### `moac_ctrl` — body position & yaw
| Property       | Value                          |
|----------------|-------------------------------|
| Head (pivot)   | (0, 0, 0)                     |
| Tail           | (0, 0, 20)                    |
| Parent         | *none* (world root)           |
| Colour         | Red                           |

| Channel            | Lock | Range       | JSON export channel           |
|--------------------|------|-------------|-------------------------------|
| location.X         | ✓    | unlimited   | `BodyMotionKeyFrame.speed_mmps` (via Forward mm) |
| location.Y         | ✗    | —           | not exported                  |
| location.Z         | ✗    | —           | not exported                  |
| rotation_euler.X   | ✗    | —           | not exported                  |
| rotation_euler.Y   | ✗    | —           | not exported                  |
| rotation_euler.Z   | ✓    | unlimited   | `BodyMotionKeyFrame` Turn (deg) |

**Custom properties:**

| Property | Type | Default | Range          | Description                                           |
|----------|------|---------|----------------|-------------------------------------------------------|
| Radius   | int  | 0       | −32768 … 32767 | Arc radius mm (0=straight, −=left, +=right); maps to `BodyMotionKeyFrame.radius_mm` |

> **Body motion architecture note:** In the Maya source rig, `wheel_L_ctrl.rotateX`
> and `wheel_R_ctrl.rotateX` drove body position via the `movement_exp` MEL
> expression (frame-delta differential-drive kinematics). The Blender rig does
> **not** replicate this expression; instead, `moac_ctrl` translation/rotation
> are keyframed directly (populated from FBX baked data during Phase 3
> retargeting). See §6 for details.

---

#### `wheel_L_ctrl` — left front drive sprocket
| Property     | Value                               |
|--------------|-------------------------------------|
| Head (pivot) | (+24, −25, 13.5)                    |
| Tail         | (+24, −25, 23.5)                    |
| Parent       | `moac_ctrl`                         |
| Colour       | Red                                 |

Pivot is at the centre of the **LP_Large_** front drive sprocket (LP_Large_ bounding-box centre measured: +24.1, −25.0, 13.8 mm).

| Channel           | Lock | Range     | JSON export channel                 |
|-------------------|------|-----------|-------------------------------------|
| location.X/Y/Z    | ✗    | —         | not exported                        |
| rotation_euler.X  | ✓    | unlimited | `WheelController` / visual only     |
| rotation_euler.Y  | ✗    | —         | not exported                        |
| rotation_euler.Z  | ✗    | —         | not exported                        |

Spin axis: `rotation_euler.X` rotates around world +X (the axle running
left↔right through the robot body). The bone points straight up (+Z), so
its local X ≈ world X.

---

#### `wheel_R_ctrl` — right front drive sprocket
| Property     | Value                               |
|--------------|-------------------------------------|
| Head (pivot) | (−24, −25, 13.5)                    |
| Tail         | (−24, −25, 23.5)                    |
| Parent       | `moac_ctrl`                         |
| Colour       | Red                                 |

Identical DOF to `wheel_L_ctrl`; mirror image on −X side.

---

#### `lift_ctrl` — lift arm pivot
| Property     | Value                               |
|--------------|-------------------------------------|
| Head (pivot) | (0, +20, 28)                        |
| Tail         | (0, +20, 50)                        |
| Parent       | `moac_ctrl`                         |
| Colour       | Red                                 |

Pivot is at the rear-body arm attachment point (measured from LP_Arms_GRP
bounding boxes: arm members run Y ≈ −50 → +21 mm; body attachment ≈ Y +20 mm,
Z 28 mm).

| Channel           | Lock | Range               | JSON export channel              |
|-------------------|------|---------------------|----------------------------------|
| location.X/Y/Z    | ✗    | —                   | not exported                     |
| rotation_euler.X  | ✓    | **−55.5° … 0°**     | `LiftHeightKeyFrame` (deg → mm)  |
| rotation_euler.Y  | ✗    | —                   | not exported                     |
| rotation_euler.Z  | ✗    | —                   | not exported                     |

Mechanical stops (LIMIT_ROTATION constraint, local space):

| Stop               | Angle  | Lift height  | Source constant              |
|--------------------|--------|--------------|------------------------------|
| Lowered (resting)  |   0°   | 32 mm        | `LIFT_ANGLE_MIN_RIG_DEG = 0` |
| Raised (max)       | −55.5° | 92 mm        | `LIFT_ANGLE_MAX_RIG_DEG = −55.5` |

---

#### `mech_head_ctrl` — head tilt
| Property     | Value                               |
|--------------|-------------------------------------|
| Head (pivot) | (0, 0, 58)                          |
| Tail         | (0, 0, 75)                          |
| Parent       | `moac_ctrl`                         |
| Colour       | Red                                 |

Pivot Z = 58 mm matches the bottom of the LP_Top head-shell mesh
(measured bounding box Z-min = 58 mm). Bone points straight up so
rotation.X tilts the head fore/aft about the neck joint.

| Channel           | Lock | Range           | JSON export channel           |
|-------------------|------|-----------------|-------------------------------|
| location.X/Y/Z    | ✗    | —               | not exported                  |
| rotation_euler.X  | ✓    | **−22° … +45°** | `HeadAngleKeyFrame` (degrees) |
| rotation_euler.Y  | ✗    | —               | not exported                  |
| rotation_euler.Z  | ✗    | —               | not exported                  |

Mechanical stops (LIMIT_ROTATION constraint, local space):

| Stop        | Angle  | Description       | Source                         |
|-------------|--------|-------------------|--------------------------------|
| Down        | −22°   | Head looking down | `MIN_HEAD_ANGLE_DEG = −22`     |
| Up          | +45°   | Head looking up   | `MAX_HEAD_ANGLE_DEG = +45`     |

---

#### `backpack_ctrl` — backpack LED array
| Property     | Value                               |
|--------------|-------------------------------------|
| Head (pivot) | (0, +20, 30)                        |
| Tail         | (0, +20, 50)                        |
| Parent       | `moac_ctrl`                         |
| Colour       | Blue                                |

All location and rotation axes locked. Animated exclusively via custom
properties (20 RGBA backpack light channels).

**Custom properties** (20 props, all float 0–1):

| Group   | Channels            | Description                        |
|---------|---------------------|------------------------------------|
| Back    | Back_R/G/B/A        | Rear zone RGB + brightness         |
| Front   | Front_R/G/B/A       | Front zone RGB + brightness        |
| Middle  | Middle_R/G/B/A      | Centre zone RGB + brightness       |
| Left    | Left_R/G/B/A        | Left zone RGB + brightness         |
| Right   | Right_R/G/B/A       | Right zone RGB + brightness        |

JSON export: `BackpackLightsKeyFrame` (5 zones × 4 channels).

---

#### `event_ctrl` — event trigger marker
| Property     | Value                               |
|--------------|-------------------------------------|
| Head (pivot) | (0, 0, 79)                          |
| Tail         | (0, 0, 89)                          |
| Parent       | `moac_ctrl`                         |
| Colour       | Blue                                |

All location and rotation axes locked. Animated via custom property only.

**Custom property:**

| Property      | Type | Default | Range    | Description                                              |
|---------------|------|---------|----------|----------------------------------------------------------|
| event_trigger | int  | 0       | 0 … 9999 | `EventKeyFrame` event_id (0 = no event; matches Wwise IDs) |

---

### 3.2 Head / face group

#### `face_ctrl` — ProceduralFace layer
| Property     | Value                               |
|--------------|-------------------------------------|
| Head (pivot) | (0, −24, 66.5)                      |
| Tail         | (0, −24, 74.5)                      |
| Parent       | `mech_head_ctrl`                    |
| Colour       | Green                               |

FACE_Z = HEAD_Z + HEAD_H × 0.5 = 58 + 8.5 = 66.5 mm (vertical centre of
face screen). FACE_Y = −24 mm (front surface of head shell, measured).

All location and rotation axes locked. Animated exclusively via custom
properties.

**Custom properties (6):**

| Property       | Default | Range           | Description                        |
|----------------|---------|-----------------|-------------------------------------|
| FaceCenterX    | 0.0     | −184 … 184 px   | Procedural face centre X (pixels)  |
| FaceCenterY    | 0.0     | −96 … 96 px     | Procedural face centre Y (pixels)  |
| FaceScaleX     | 1.0     | 0 … 10          | Procedural face scale X            |
| FaceScaleY     | 1.0     | 0 … 10          | Procedural face scale Y            |
| FaceAngle      | 0.0     | −180 … 180°     | Procedural face rotation           |
| ScanlineOpacity| 1.0     | 0 … 1           | Face scanline opacity              |

JSON export: `ProceduralFaceKeyFrame`.

---

#### `mech_eye_L_ctrl` — left eye (character's left = +X)
| Property     | Value                               |
|--------------|-------------------------------------|
| Head (pivot) | (+13, −26, 66.5)                    |
| Tail         | (+13, −26, 72.5)                    |
| Parent       | `face_ctrl`                         |
| Colour       | Green                               |

| Channel           | Lock | Notes                                 |
|-------------------|------|---------------------------------------|
| location.X/Y/Z    | ✗    | locked                                |
| rotation_euler.X  | ✓    | gaze up/down                          |
| rotation_euler.Y  | ✓    | gaze left/right                       |
| rotation_euler.Z  | ✗    | locked                                |

**Custom properties (25) — default resting values from Maya rig:**

| Property                 | Default  | Range          | JSON array index    |
|--------------------------|----------|----------------|---------------------|
| LeftEyeCenterX           | −7.316   | −184 … 184 px  | rightEye[0]         |
| LeftEyeCenterY           | 0.0      | −96 … 96 px    | rightEye[1]         |
| LeftEyeScaleX            | 1.517    | 0 … 10         | rightEye[2]         |
| LeftEyeScaleY            | 1.145    | 0 … 10         | rightEye[3]         |
| LeftEyeAngle             | 0.0      | −180 … 180°    | rightEye[4]         |
| Eye_Corner_L_Inner_Lower_X | 0.6    | 0 … 1          | rightEye[5]         |
| Eye_Corner_L_Inner_Lower_Y | 0.6    | 0 … 1          | rightEye[6]         |
| Eye_Corner_L_Inner_Upper_X | 0.6    | 0 … 1          | rightEye[7]         |
| Eye_Corner_L_Inner_Upper_Y | 0.6    | 0 … 1          | rightEye[8]         |
| Eye_Corner_L_Outer_Upper_X | 0.6    | 0 … 1          | rightEye[9]         |
| Eye_Corner_L_Outer_Upper_Y | 0.6    | 0 … 1          | rightEye[10]        |
| Eye_Corner_L_Outer_Lower_X | 0.6    | 0 … 1          | rightEye[11]        |
| Eye_Corner_L_Outer_Lower_Y | 0.6    | 0 … 1          | rightEye[12]        |
| LeftEyeUpperLidY         | 0.0      | −1 … 1         | rightEye[13]        |
| LeftEyeUpperLidAngle     | 0.0      | −180 … 180°    | rightEye[14]        |
| Left_Eye_Upper_Lid_Bend  | 0.0      | −1 … 1         | rightEye[15]        |
| LeftEyeLowerLidY         | 0.0      | −1 … 1         | rightEye[16]        |
| LeftEyeLowerLidAngle     | 0.0      | −180 … 180°    | rightEye[17]        |
| Left_Eye_Lower_Lid_Bend  | 0.0      | −1 … 1         | rightEye[18]        |
| LeftEyeSaturation        | 1.0      | 0 … 2          | rightEye[19]        |
| LeftEyeLightness         | 1.0      | 0 … 2          | rightEye[20]        |
| LeftEyeGlowSize          | 0.0      | 0 … 10         | rightEye[21]        |
| LeftHotSpotCenterX       | 0.0      | −184 … 184 px  | rightEye[22]        |
| LeftHotSpotCenterY       | 0.0      | −96 … 96 px    | rightEye[23]        |
| LeftGlowLightness        | 0.0      | 0 … 2          | rightEye[24]        |

> **L/R JSON swap note:** Maya stored left-eye data in the `rightEye[]` JSON
> array and vice versa (robot's coordinate convention differs from Maya's).
> The Blender rig preserves this convention; `mech_eye_L_ctrl` maps to
> `rightEye[]` in the exported JSON.

---

#### `mech_eye_R_ctrl` — right eye (character's right = −X)
| Property     | Value                               |
|--------------|-------------------------------------|
| Head (pivot) | (−13, −26, 66.5)                    |
| Tail         | (−13, −26, 72.5)                    |
| Parent       | `face_ctrl`                         |
| Colour       | Green                               |

Same DOF as `mech_eye_L_ctrl`. 25 custom properties mirroring the left eye
(prefix `Right*`), mapping to `leftEye[]` JSON array (indices 0–24).
Default resting values: `RightEyeCenterX = 8.107`, `RightEyeScaleX = 1.517`,
`RightEyeScaleY = 1.145`; all others 0.0 / 0.6 / 1.0 as noted above.

---

#### Pupil bones
| Bone              | Head (pivot)     | Tail          | Parent           | Colour |
|-------------------|------------------|---------------|------------------|--------|
| mech_L_pupil_ctrl | (+13, −29, 68.5) | (+13,−29,71.5)| mech_eye_L_ctrl  | Green  |
| mech_R_pupil_ctrl | (−13, −29, 68.5) | (−13,−29,71.5)| mech_eye_R_ctrl  | Green  |

DOF: rotation X+Y free (gaze tracking), rotation Z and all location locked.
No custom properties. Carried by eye bone for visual only.

---

#### Lid bones
| Bone                  | Head (pivot)     | Tail           | Parent           |
|-----------------------|------------------|----------------|------------------|
| mech_upperLid_L_ctrl  | (+13, −26, 72.5) | (+13, −26, 75.5)| mech_eye_L_ctrl  |
| mech_lwrLid_L_ctrl    | (+13, −26, 63.5) | (+13, −26, 66.5)| mech_eye_L_ctrl  |
| mech_upperLid_R_ctrl  | (−13, −26, 72.5) | (−13, −26, 75.5)| mech_eye_R_ctrl  |
| mech_lwrLid_R_ctrl    | (−13, −26, 63.5) | (−13, −26, 66.5)| mech_eye_R_ctrl  |

All green. DOF: rotation X+Y free, rotation Z and all location locked.
No custom properties.

---

#### Eye corner bones
All locked (all DOF = 0). Visual markers only; no animation channels.
Colour: Green.

| Bone                      | Head           | Tail            | Parent          |
|---------------------------|----------------|-----------------|-----------------|
| eyeCorner_L_Inner_Lower   | (+8, −26, 63.5)| (+8, −29, 63.5) | mech_eye_L_ctrl |
| eyeCorner_L_Inner_Upper   | (+8, −26, 72.5)| (+8, −29, 72.5) | mech_eye_L_ctrl |
| eyeCorner_L_Outer_Upper   | (+18,−26, 72.5)| (+18,−29, 72.5) | mech_eye_L_ctrl |
| eyeCorner_L_Outer_Lower   | (+18,−26, 63.5)| (+18,−29, 63.5) | mech_eye_L_ctrl |
| eyeCorner_R_Inner_Lower   | (−8, −26, 63.5)| (−8, −29, 63.5) | mech_eye_R_ctrl |
| eyeCorner_R_Inner_Upper   | (−8, −26, 72.5)| (−8, −29, 72.5) | mech_eye_R_ctrl |
| eyeCorner_R_Outer_Upper   | (−18,−26, 72.5)| (−18,−29, 72.5) | mech_eye_R_ctrl |
| eyeCorner_R_Outer_Lower   | (−18,−26, 63.5)| (−18,−29, 63.5) | mech_eye_R_ctrl |

---

## 4. DOF Summary Table

| Bone                    | Free translation | Free rotation      | LIMIT_ROTATION       |
|-------------------------|------------------|--------------------|----------------------|
| moac_ctrl               | loc.X            | rot.Z              | none                 |
| wheel_L_ctrl            | —                | rot.X              | none                 |
| wheel_R_ctrl            | —                | rot.X              | none                 |
| lift_ctrl               | —                | rot.X              | X: −55.5° … 0°      |
| mech_head_ctrl          | —                | rot.X              | X: −22° … +45°      |
| backpack_ctrl           | —                | —                  | —                    |
| event_ctrl              | —                | —                  | —                    |
| face_ctrl               | —                | —                  | —                    |
| mech_eye_L/R_ctrl       | —                | rot.X, rot.Y       | none                 |
| mech_L/R_pupil_ctrl     | —                | rot.X, rot.Y       | none                 |
| mech_upperLid_L/R_ctrl  | —                | rot.X, rot.Y       | none                 |
| mech_lwrLid_L/R_ctrl    | —                | rot.X, rot.Y       | none                 |
| eyeCorner_* (8 bones)   | —                | —                  | —                    |

---

## 5. Mesh Mappings (OBJ Groups → Bones)

The OBJ file is imported with `use_split_groups=True`; each OBJ `g` group
becomes a separate Blender mesh object. Objects are parented to bones using
Blender **BONE parenting** (`parent_type = "BONE"`), so each mesh rotates
around its parent bone's HEAD (pivot point) in world space.

**OBJ naming convention:** In the source file `Victor_rig_01_low_res_test.obj`,
`"L"` in a group name = character's **left** = **+X** side in Blender world
space.

### Bone → Mesh objects

| Bone                  | OBJ Group tokens matched       | Blender object (truncated)               |
|-----------------------|--------------------------------|------------------------------------------|
| `moac_ctrl`           | LP_Body, LP_pCube1/3, LP_L_Whee, LP_R_Whe, LP_Large_ (unmatched), LP_Small_, LP_Treads | Body chassis, track housings, rear idler, track links |
| `wheel_L_ctrl`        | LP_Large_ (left side — no "side1") | geo_grp…LP_L_Side LP_Wheels_GRP LP_Large_ |
| `wheel_R_ctrl`        | LP_Large_ (right side — "side1") | geo_grp…LP_Wheels_GRP LP_L_Side1 LP_Large |
| `lift_ctrl`           | LP_L_Lower_Hand, LP_R_Lower_Hand, LP_L_Upper_Hand, LP_R_Upper_Hand, LP_Arms_GRP | Lift arm members (7 objects)             |
| `mech_head_ctrl`      | LP_Top, LP_Sides / LP_Head_GRP | Head shell top + side panels (2 objects) |
| `backpack_ctrl`       | backScreen / back_screen       | Backpack LED screen mesh                 |
| `face_ctrl`           | LP_Face, screenEdge, overscan  | Face plate + screen bezel + render plane (3 objects) |
| `mech_eye_L_ctrl`     | eye_L_geo                      | Left eyeball geometry                    |
| `mech_eye_R_ctrl`     | eye_R_geo                      | Right eyeball geometry                   |
| `mech_upperLid_L_ctrl`| eyelid_l_top, upperlid_l       | Left upper eyelid                        |
| `mech_lwrLid_L_ctrl`  | eyelid_l_bttm, lwrlid_l        | Left lower eyelid                        |
| `mech_upperLid_R_ctrl`| eyelid_r_top, upperlid_r       | Right upper eyelid                       |
| `mech_lwrLid_R_ctrl`  | eyelid_r_bttm, lwrlid_r        | Right lower eyelid                       |

**Meshes that stay with body (moac_ctrl, body-fixed):**
- LP_L_Whee, LP_R_Whe — outer track housings (rectangular block shapes)
- LP_Large_ (rear idler on unmatched pass) — rear idler wheels
- LP_Small_ (left/right) — rear idler small wheels
- LP_Treads (LP_L_Treads, LP_R_Treads) — individual track link blocks
- LP_pCube1, LP_pCube3 — body structural cubes

**Wheel pivot detail:** `wheel_L/R_ctrl` drives only the **LP_Large_ front
drive sprocket**. Rotation about bone local X (= world X = axle direction)
spins the sprocket gear visually. The outer track housing (LP_L_Whee) and
tread links remain body-fixed; they do not individually animate.

### OBJ bone-matching rule precedence

Rules are tested in order; first match wins. Falls back to `moac_ctrl`.

```
Priority  Token(s)               → Bone
────────  ─────────────────────────────────────────────────────────────────
 1        eyelid_l_bttm          → mech_lwrLid_L_ctrl
 2        eyelid_l_top           → mech_upperLid_L_ctrl
 3        eyelid_r_bttm          → mech_lwrLid_R_ctrl
 4        eyelid_r_top           → mech_upperLid_R_ctrl
 5        eye_l_geo              → mech_eye_L_ctrl
 6        eye_r_geo              → mech_eye_R_ctrl
 7        pupil_l                → mech_L_pupil_ctrl
 8        pupil_r                → mech_R_pupil_ctrl
 9        upperlid_l             → mech_upperLid_L_ctrl
10        upperlid_r             → mech_upperLid_R_ctrl
11        lwrlid_l               → mech_lwrLid_L_ctrl
12        lwrlid_r               → mech_lwrLid_R_ctrl
13        backscreen/back_screen → backpack_ctrl
14        screenedge             → face_ctrl
15        overscan               → face_ctrl
16        lp_face                → face_ctrl
17        lp_top                 → mech_head_ctrl
18        lp_head                → mech_head_ctrl
19        lp_sides               → mech_head_ctrl
20        lp_l_lower_hand        → lift_ctrl
21        lp_r_lower_hand        → lift_ctrl
22        lp_l_upper_hand        → lift_ctrl
23        lp_r_upper_hand        → lift_ctrl
24        lp_l_lower             → lift_ctrl
25        lp_arms                → lift_ctrl
26        lp_arm                 → lift_ctrl
27        lp_hand                → lift_ctrl
28        lp_large + side1 (AND) → wheel_R_ctrl   ← compound AND rule
29        lp_large               → wheel_L_ctrl
30        lp_body                → moac_ctrl
31        lp_pcube               → moac_ctrl
──        (no match)             → moac_ctrl       ← default fallback
```

> **Compound AND rule (rule 28):** Blender renames duplicate OBJ group names
> by appending `.001`; when concatenated into the object name this becomes
> `LP_L_Side1`. Right-side LP_Large_ assemblies contain this token while
> left-side ones do not. The tuple key `("lp_large","side1")` matches only
> right-side sprockets, disambiguating the otherwise identical `LP_Large_`
> token.

---

## 6. Body Motion Architecture

### Maya source behaviour
In `Victor_rig_01.ma` the `movement_exp` MEL expression implements
**differential-drive kinematics**:

```
wheel_L_ctrl.rotateX   ─┐
                         ├─→  movement_exp  ─→  movement_grp.tz / .tx / .ry
wheel_R_ctrl.rotateX   ─┘     (frame-delta       (body world position)
                               accumulator)
```

Constants used by the expression (from `wheel_movement.py`):

| Constant               | Value       | Description                            |
|------------------------|-------------|----------------------------------------|
| REAL_CIRCUMFERENCE     | 91.106 mm   | Physical wheel circumference           |
| REAL_WHEEL_DIST_MM     | 46.0 mm     | Track separation (L axle to R axle)    |
| CIRCUMFERENCE_ADJUSTMENT | 0.49      | Visual rig scaling factor              |
| WHEEL_DIST_ADJUSTMENT  | 0.92        | Visual rig distance scaling factor     |

`movement_grp` is the **parent** of both `moac_ctrl` and the
`virtual_all_sub_ctrl` node that contains `wheel_L/R_ctrl`. When the
expression moves `movement_grp`, both the body and the wheel controls
travel together.

### Why this is not replicated in Blender
The expression accumulates **frame deltas** (Δ rotation per frame step) —
it integrates arc-turn kinematics over the full path. Blender drivers
compute `output = f(current_input_value)`, not `Δoutput = f(Δinput)`. Curved
paths make the relationship non-linear (final XY position cannot be computed
from only final wheel angles without knowing the full path history).

### How the Blender rig compensates in Phase 3
`FBXExportBakeComplexAnimation -step 1` evaluates the Maya expression at
every frame and bakes the result to keyframes on every node. The FBX files
therefore contain:
- `moac_ctrl` baked **world-position** keyframes (= expression-driven
  `movement_grp` output; `moac_ctrl.localPos ≈ 0` in Maya so world = parent)
- `wheel_L/R_ctrl.rotateX` baked visual-spin keyframes

During Phase 3 retargeting (`batch_fbx_to_blend.py`), `moac_ctrl.location`
and `moac_ctrl.rotation_euler.Z` are set from the FBX baked data, giving the
correct body trajectory. `wheel_L/R_ctrl.rotation_euler.X` is set from the
FBX wheel-spin data. Since `wheel_L/R_ctrl` are children of `moac_ctrl` in
the Blender armature, the sprockets travel with the body automatically.

**In the live rig** (no FBX keyframes loaded), rotating `wheel_ctrl` spins
the drive sprocket only; the body does not move. This is expected behaviour.

---

## 7. JSON Export Channel Map

Mapping of Blender pose-bone channels to Vector robot keyframe types (from
`bl_vector_anim/bone_manager.py`):

| Blender channel                      | Robot keyframe type       | Field / units              |
|--------------------------------------|---------------------------|----------------------------|
| `moac_ctrl.location.X`               | BodyMotionKeyFrame        | speed_mmps / Forward mm    |
| `moac_ctrl.rotation_euler.Z`         | BodyMotionKeyFrame        | Turn degrees               |
| `moac_ctrl["Radius"]`                | BodyMotionKeyFrame        | radius_mm                  |
| `mech_head_ctrl.rotation_euler.X`    | HeadAngleKeyFrame         | angle_deg (−22 … +45)      |
| `lift_ctrl.rotation_euler.X`         | LiftHeightKeyFrame        | height_mm (32 … 92)        |
| `wheel_L_ctrl.rotation_euler.X`      | WheelController (visual)  | left wheel spin (radians)  |
| `wheel_R_ctrl.rotation_euler.X`      | WheelController (visual)  | right wheel spin (radians) |
| `backpack_ctrl["Back_R"]` … `["Right_A"]` | BackpackLightsKeyFrame | 5 zones × RGBA           |
| `event_ctrl["event_trigger"]`        | EventKeyFrame             | event_id (int)             |
| `face_ctrl["FaceCenterX"]` … `["ScanlineOpacity"]` | ProceduralFaceKeyFrame | 6 params          |
| `mech_eye_L_ctrl["LeftEyeCenterX"]` … `[24]` | FaceAnimationKeyFrame | rightEye[0..24]    |
| `mech_eye_R_ctrl["RightEyeCenterX"]` … `[24]` | FaceAnimationKeyFrame | leftEye[0..24]    |

---

## 8. Armature Object Metadata

Robot physical constants stored as custom properties on the armature object
itself (for use by export scripts):

| Property                  | Value       | Description                         |
|---------------------------|-------------|-------------------------------------|
| ROBOT_CIRCUMFERENCE_MM    | 91.106      | Physical wheel circumference (mm)   |
| ROBOT_WHEEL_DIST_MM       | 46.0        | Track separation L–R (mm)           |
| ROBOT_WHEEL_DIA_MM        | 29.0        | Physical wheel diameter (mm)        |
| ROBOT_HEAD_ANGLE_MIN_DEG  | −22.0       | Head mechanical stop down           |
| ROBOT_HEAD_ANGLE_MAX_DEG  | +45.0       | Head mechanical stop up             |
| ROBOT_LIFT_ANGLE_MIN_DEG  | 0.0         | Lift at lowest position             |
| ROBOT_LIFT_ANGLE_MAX_DEG  | −55.5       | Lift at highest position            |

---

## 9. Face Camera

**Object name:** `face_cam`
**Type:** Orthographic camera
**Position:** (0, −84, 66.5) — centred on face screen, 60 mm in front
**Pointing:** −Y (toward face screen)
**Render resolution:** 184 × 96 px (matching Vector OLED display)
**Ortho scale:** 32.0 mm (= FACE_SCREEN_W)

---

## 10. Scene Settings

| Setting       | Value                     |
|---------------|---------------------------|
| Units         | Metric millimetres        |
| Unit scale    | 0.001 (1 BU = 1 mm)       |
| Length unit   | MILLIMETERS               |
| Frame rate    | 30 fps                    |
| Frame range   | 1 – 30 (default; overwritten on FBX import) |

---

## 11. Rebuilding

```bash
# Rebuild from scratch (overwrites vector_rig.blend):
/Applications/Blender.app/Contents/MacOS/Blender \
    --background \
    --python assets/tools/blender/scripts/build_vector_rig.py

# Rebuild to a custom path:
/Applications/Blender.app/Contents/MacOS/Blender \
    --background \
    --python assets/tools/blender/scripts/build_vector_rig.py \
    -- --output /path/to/output.blend
```

The build script is fully deterministic. All bone positions, constraints, mesh
parenting, custom properties, and camera settings are derived from the
constants at the top of the file; no manual edits to the `.blend` are
required or expected.

---

## 12. Key Source Files

| File | Purpose |
|------|---------|
| `assets/tools/blender/scripts/build_vector_rig.py` | Single source of truth — generates `vector_rig.blend` |
| `assets/tools/blender/rig/vector_rig.blend` | Built rig (do not edit manually) |
| `assets/tools/blender/bl_vector_anim/bone_manager.py` | Blender→JSON channel map for export add-on |
| `assets/tools/pylibs/ankimaya/wheel_movement.py` | Maya differential-drive expression (reference) |
| `assets/tools/pylibs/ankimaya/export_for_robot.py` | Maya JSON exporter (lift/head limits source) |
| `assets/tools/pylibs/ankiutils/head_angle_config.py` | `MIN/MAX_HEAD_ANGLE_DEG` constants |
| `assets/tools/pylibs/robot_config.py` | Wheel geometry, lift height limits |
| `assets/rigs/Base/obj/Victor_rig_01_low_res_test.obj` | Low-res mesh geometry (used by build script) |
| `assets/rigs/Victor_rig_01.ma` | Maya source rig (reference; contains `movement_exp`) |
