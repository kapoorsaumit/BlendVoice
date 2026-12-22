---
name: save-open-export
summary: Save .blend files, confirm overwrite, open files and export (FBX/OBJ/STL) in Blender 2.79.
when: save, save as, export, fbx, obj, stl, blend file, open, load, store, filename, overwrite, output, deliverables, collada, gltf
---

# Save, open, export (Blender 2.79)

## Save
- `hotkey ["control", "s"]` saves. For a new unsaved scene it opens the File
  Browser in Save As mode; otherwise it overwrites the current file.
- Overwrite confirmation: if the current file already exists on disk, BlendVoice
  asks you before pressing Ctrl+S. Answer yes only when overwriting is intended.
- File Browser (Save As): at the top there is a directory path field and a
  filename field at the bottom. Click the filename field, Ctrl+A, type the name
  (e.g. `star.blend`), Return. Click the **Save As Blender File** button (top
  right or bottom left depending on layout; look for the big button).
  Note the directory shown; by default Blender opens the last used folder.
- To choose a directory quickly, click the directory path field at the top,
  Ctrl+A, type the full path (e.g. `E:\blendVoice\out\`), Return.
- Verify with helper `file=<path>` and `unsaved=False`, plus the window title.

## Open
- `hotkey ["control", "o"]` opens the File Browser. With unsaved changes,
  BlendVoice asks first; in 2.79 Blender shows its own "Save changes?" prompt
  (Save / Don't Save / Cancel) — clicking Don't Save discards work, so only do
  that after the user confirms.
- Double-click a `.blend` in the list, or click it then the Open button.

## Export
- FBX: `space` operator search "Export FBX" (File → Export → FBX in the menus).
  Choose directory + filename, then click **Export FBX**.
- OBJ: search "Export Wavefront OBJ"; STL: search "Export STL".
- PLY: search "Export PLY". Collada: "Export Collada".
- Exports export the **selection** by default in 2.79 for some formats (OBJ has
  "Selection Only" unchecked by default; FBX has a "Selected Objects" checkbox).
  If the export should contain everything, make sure nothing is hidden and
  leave "Selection Only"/"Selected Objects" unchecked.
- After export the helper's `unsaved` state stays as it was; saving the .blend
  afterwards is optional.

## Never
- Never type paths or commands into anything other than Blender's own file
  browser. Never delete files. Never confirm overwriting a file unless the user
  asked for exactly that filename.
