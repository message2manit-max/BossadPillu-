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

## Inside: the Presidential Office

The Presidential Office is a real room carved out of the main floor at the west end of the main
block. Its three front windows and the west window are glazed right through, so the low sun and
the garden are visible from inside. It is furnished as a head of state's office of the 1840s.

- **Room:**
  - royal-blue silk damask walls framed by ivory and gilt panelling, with fluted pilasters
  - a gilded coffered ceiling, and a three-tier crystal chandelier
  - Versailles-pattern parquet floor and two Persian carpets
  - velvet drapes with gold fringe and swagged pelmets
- **Fireplace wall:** a grand marble fireplace with a fire, a gilt overmantel mirror, a mantel
  clock and candelabra, flanked by oil landscapes and urns on pedestals.
- **Behind the desk:** the gilded **Great Seal of RandBosara** with its name ribbon, between the
  national flag and the presidential standard.
- **The President's desk:**
  - a mahogany partners' desk with gilt-bronze mounts and a tooled-leather top
  - a leather blotter holding a letter on official letterhead: the handwritten Punjab-floods
    answer, with a fountain pen beside it
  - an open briefing dossier titled "Punjab Floods 2025: A Case Study"
  - a crystal inkstand with a quill, a green banker's lamp, and a bronze clock
  - bound volumes, a medal case, a seal paperweight, and a nameplate reading "THE PRESIDENT"
- **Seating and furniture:**
  - a button-tufted leather chair for the President, and gilt visitor chairs
  - a sofa group by the fire
  - a mahogany library, grand double doors, and a floor globe
- **Interior cameras:** `CAM_Study` (the whole room), `CAM_Desk` (the desk from the visitors'
  side) and `CAM_Desktop` (the letter, seen from the President's seat, in 4:3).

## Run it

**In Blender (4.2 or later, including 5.x):** open the *Scripting* workspace, open the script,
then click **Run Script**. The build takes about 10 s. Press **F12** to render the active
camera. The cameras are `CAM_Hero`, `CAM_Gate`, `CAM_Fountain`, `CAM_Portico`, `CAM_Aerial`,
`CAM_Study`, `CAM_Desk` and `CAM_Desktop`.

**Headless:**

```bash
blender -b -P randbosara_presidential_house.py -- \
    --save randbosara_presidential_house.blend \
    --render renders --samples 128 --res 1920x1080 \
    --cams hero,gate,fountain,portico,aerial,study,desk,desktop
```

**Tweaks:** set `SUN_ELEVATION` and `SUN_ROTATION` at the top of the script to change the time
of day. Set `NAME` and `YEAR` to change the inscriptions.
