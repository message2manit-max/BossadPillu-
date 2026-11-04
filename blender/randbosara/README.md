# RandBosara Presidential House (est. MDCCCXLVII)

An original 19th-century Neoclassical presidential palace with its front garden. The entire scene
is generated procedurally by `randbosara_presidential_house.py`. It has no imported models or
image textures.

## Design

- **Palace:** a raised podium; a rusticated ground floor; a *piano nobile* (main upper storey)
  with pedimented windows and pilasters; an attic storey with a balustrade and urns.
- **Portico:** a hexastyle (six-column) portico with fluted columns, a coffered ceiling, and a
  pediment with a gilded sunburst emblem. The frieze carries gilded letters reading
  **RANDBOSARA PRESIDENTIAL HOUSE**.
- **Dome:** a drum with a 16-column colonnade and a circular balustrade, then a **royal-blue tiled
  dome** with gilded ribs and dormers, a lantern, and a flag.
- **Wings and pavilions:** two wings with slate hip roofs and chimneys. They end in pavilions with
  square **"imperial" blue domes** and round *œil-de-bœuf* dormers.
- **Garden:** a gravel forecourt and avenue; a three-tier fountain with cascading water; four
  box-hedge parterres with flower beds and topiary cones; gas lamps; avenues of trees.
- **Gates:** wrought-iron railings, and a main gate whose arched overthrow carries the name plate.
- **Realism:** weathered ivory limestone (ashlar blocks, ambient-occlusion grime, rain streaks,
  rising damp, lichen), glazed blue tiles with a clear coat, Georgian sash windows (some lit from
  within), a low golden-hour sun, and level "architectural photography" cameras.

## Run it

**In Blender (4.2 or later, including 5.x):** open the *Scripting* workspace, open the script,
then click **Run Script**. The build takes about 10 s. Press **F12** to render the active
camera. The cameras are `CAM_Hero`, `CAM_Gate`, `CAM_Fountain`, `CAM_Portico` and `CAM_Aerial`.

**Headless:**

```bash
blender -b -P randbosara_presidential_house.py -- \
    --save randbosara_presidential_house.blend \
    --render renders --samples 128 --res 1920x1080 \
    --cams hero,gate,fountain,portico,aerial
```

**Tweaks:** set `SUN_ELEVATION` and `SUN_ROTATION` at the top of the script to change the time
of day. Set `NAME` and `YEAR` to change the inscriptions.
