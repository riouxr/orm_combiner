# BB_ORM_Combiner

A simple drag-and-drop application to combine three texture maps into a single ORM (Occlusion-Roughness-Metallic) texture.

## What it does

Combines three texture files into a single ORM (Occlusion-Roughness-Metallic) texture:
- AO/Occlusion map → Red channel
- Roughness map → Green channel  
- Metallic map → Blue channel

**Now with Batch Processing!** Process hundreds of texture sets at once!

Maps are recognised by the end of the file name, such as `_AmbientOcclusion`, `_Rough`, `_Metalness`, `_Color`, `_NormalDX` or `_Displacement`. Upper and lower case are the same.

It also recognises albedo, normal and height maps, and copies them under matching names.

Everything is saved in a `Converted` subfolder next to the source files. Your source files are never changed.

## Output names

Names are built as **prefix + name + suffix**, and the list previews them as you type.

| Field | Default | Notes |
|---|---|---|
| Prefix | `T_` | Not doubled if the source name already starts with it |
| Name | `*` | `*` is the detected name. `hero_*` adds to it, `hero` replaces it. Applies to the sets selected in the list |
| Suffixes | `_ORM` `_BC` `_N` `_D` | One each for ORM, albedo, normal and height |

**Naming several sets:** select a set in the list and type its name. Each set keeps its own. With nothing selected (press Escape or click an empty part of the list), the name applies to every set you haven't named yourself. Empty the field to undo a set's own name. Prefix and suffixes always apply to all sets.

Separators such as `_` are part of what you type. If two files would end up with the same name, they turn red and the Combine button is disabled.

## Filters

Click **Edit Filters** to see or change the endings for each map. Your changes are remembered the next time you open the app, and **Reset to defaults** brings back the originals.

They are saved in `%APPDATA%\BB_ORM_Combiner\filters.json`.

## DX and GL normal maps

If a texture has both, the DX one is used. Switch **Preferred normal** to GL to use the other. If there is only one, it is used whichever format it is. Normal maps are copied, not converted, and the list shows which format was picked.

## UDIM tiles

The tile number can come after or before the map suffix, with a dot or an underscore:
`Grid_M.1001.png`, `Grid_M_1001.png`, `Grid.1001_M.png`, `Grid_1001_M.png`

Tiles are listed together under their texture set and each tile gets its own ORM. Outputs always use the standard form: `T_Grid_ORM.1001.png`.

With an underscore, only 1001 to 1999 count as tiles, so resolutions such as `_2048` stay in the name. `_1024` counts as a tile only when the same texture has other tiles.

## Installation

1. Make sure you have Python 3.7 or later installed
2. Install the required packages:

```bash
pip install -r requirements.txt
```

## Usage

1. Run the application:
```bash
python orm_combiner.py
```

2. Drag and drop texture files or entire folders into the window
   - Files can have any ending listed under Edit Filters
   - Files are automatically grouped by base name
   - You can drop multiple files or entire folders at once!

3. Review the detected texture sets in the list
   - ✓ = Complete set (all three maps found)
   - ✗ = Missing maps
   - Green text = Ready to process
   - Yellow text = Incomplete set (skipped unless "Process incomplete sets" is ticked)
   - Red text = Output name conflict

4. Adjust the prefix, name and suffixes if needed

5. Click "Combine All Textures" to process all complete sets

6. Results are saved in a `Converted` subfolder next to the source files

## Examples

**Single texture set:**
- Drop: `wood_ao.png`, `wood_rough.png`, `wood_metal.png`
- Creates: `Converted/T_wood_ORM.png`

**Batch processing:**
- Drop an entire folder containing 200+ textures
- All matching sets are automatically detected and grouped
- Click once to process all sets at once!

## Requirements

- Python 3.7+
- Pillow (PIL)
- tkinterdnd2

## Notes

- All three images must have the same dimensions
- The application extracts the **red channel** from each input image and combines them into RGB channels
- Output is saved as PNG format

## License

GNU General Public License v3.0: see [LICENSE](LICENSE).
