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

## Inside: the President's Study

The study is a real room carved out of the main floor at the west end of the main block. Its three
front windows and the west window are glazed right through, so the low sun and the garden are
visible from inside.

- **The room:** a 6.2 m high study.
  - parquet floor, walnut wainscoting, and yellow Regency-stripe walls
  - a plaster cornice, a beamed ceiling and a brass chandelier
  - royal-blue velvet drapes, and a marble fireplace with a fire and a gilt mirror
  - a bookcase, portraits, a globe, the RandBosara flag and a medallion rug
- **The desk:** recreated from the reference photo of the student's desk.
  - a white desk, a tiled strip and a periodic-table poster
  - a black LED desk lamp, the mug with photo strips, and a souvenir tower
  - a pocket dictionary with coins, an orange bottle, a highlighter, a pencil, glue, a blue
    cloth, a ruler and a tape roll
  - a stack of notebooks, a glasses case, an eraser and a green tin
  - the open textbook ("Causes", "Punjab Floods 2025: A Case Study"), and the ruled notebook
    with the handwritten answer in blue ink
- **Interior cameras:** `CAM_Study` (the whole room), `CAM_Office` (the desk wall with the
  windows) and `CAM_Desk` (a 4:3 seated view, like the photo).

## Run it

**In Blender (4.2 or later, including 5.x):** open the *Scripting* workspace, open the script,
then click **Run Script**. The build takes about 10 s. Press **F12** to render the active
camera. The cameras are `CAM_Hero`, `CAM_Gate`, `CAM_Fountain`, `CAM_Portico`, `CAM_Aerial`,
`CAM_Study`, `CAM_Office` and `CAM_Desk`.

**Headless:**

```bash
blender -b -P randbosara_presidential_house.py -- \
    --save randbosara_presidential_house.blend \
    --render renders --samples 128 --res 1920x1080 \
    --cams hero,gate,fountain,portico,aerial,study,office,desk
```

**Tweaks:** set `SUN_ELEVATION` and `SUN_ROTATION` at the top of the script to change the time
of day. Set `NAME` and `YEAR` to change the inscriptions.
