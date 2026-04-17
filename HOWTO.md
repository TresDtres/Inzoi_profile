# How To Use inZOI Weight Profiles

This guide explains the intended workflow for using `inZOI Weight Profiles` with Blender and the official inZOI add-on.

## Main Idea

The official inZOI add-on remains the base workflow for importing bodies, importing clothing, and creating the first weight transfer.

`inZOI Weight Profiles` adds a reusable profile layer on top of that workflow:

1. Create or load a garment with weights.
2. Clean unnecessary vertex groups.
3. Normalize and gently smooth the useful groups.
4. Save the result as a reusable profile.
5. Apply that profile to similar garments later.

## First-Time Workflow

Use this when you do not have a saved profile for this garment type yet.

1. Import the character body with the official inZOI add-on.
2. Import the garment with the official inZOI add-on.
3. Use the official inZOI workflow to create the first weight transfer.
4. Select the garment mesh in Blender.
5. Open `3D View > N Panel > inZOI Profiles`.
6. Choose the target mode, usually `Active Mesh`.
7. Choose the closest style, such as `Top`, `Outer`, `Pants`, or `Shoes`.
8. Pick a matching profile if one exists, or use a generic profile as a starting point.
9. Run `Clean + Smooth`.
10. Inspect the result in Weight Paint.
11. Fix any areas manually if needed.
12. Set `Save Style`.
13. Enter a clear name in `New Profile`.
14. Run `Create Profile From Active`.

After this, the profile is stored in `profiles/user_profiles.json`.

## Reusing a Saved Profile

Use this when you already have a profile from a similar garment.

1. Import the body and the new garment.
2. Select the new garment mesh.
3. Open `3D View > N Panel > inZOI Profiles`.
4. Choose the garment style.
5. Select the saved profile.
6. Run `Apply Saved Weights`.
7. Inspect the result in Weight Paint.
8. Run `Clean + Smooth` if the result needs cleanup or gentle smoothing.

This is the fastest path once you have built a small profile library.

## Main Buttons

### Apply Saved Weights

Applies stored profile weights to the selected garment. This is the main action for reusing a profile on similar clothing.

### Clean + Smooth

Cleans the garment using the selected profile, removes unnecessary groups, normalizes the remaining weights, and applies gentle smoothing.

Use a low `Smooth Factor` and increase `Iterations` first. This keeps the result controlled and avoids overly soft weights.

### Transfer + Clean

Fallback option for creating an initial weighted garment from the detected body mesh, then cleaning it. Use this when you need a starting point and do not already have a useful saved profile.

### Clear Weights

Removes all vertex groups and Armature modifiers from the target garment. Use this carefully, usually before testing a clean profile application.

### Calculate Groups

Scans the active mesh and lists only vertex groups that have real assigned weight.

### Purge Unassigned

Removes vertex groups that exist by name but do not contain useful vertex weights.

### Remove Unchecked

Removes manually unchecked groups from the active mesh. This is useful before saving a clean profile.

### Create Profile From Active

Creates a new reusable profile from the active mesh. It saves the useful vertex groups and weight samples needed to apply the profile later.

### Reload Profiles

Reloads profile data from the JSON files. Use this after creating, editing, or replacing profile files.

## Recommended Smoothing Values

Start gently:

- `Iterations`: 3
- `Smooth Factor`: 0.05
- `Threshold`: 0.001

If the garment needs more cleanup, increase `Iterations` before increasing `Smooth Factor`.

Good test values:

- `Iterations`: 4 to 6
- `Smooth Factor`: 0.03 to 0.08

Avoid high smoothing values unless you intentionally want a very soft result.

## Profile Styles

Profiles are organized by garment style:

- `Top`: shirts, blouses, upper-body garments.
- `Pants`: pants and long bottoms.
- `Skirt`: skirts.
- `Full`: dresses, full-body outfits, jumpsuits.
- `Outer`: jackets, coats, vests, outer layers.
- `Shoes`: shoes and boots.
- `Socks`: socks and stockings.
- `Scarf`: scarves and neck accessories.
- `Accessory`: accessories.

Choose the closest style before saving a profile so it is easy to find later.

## Practical Example

Example: reusing a jacket profile.

1. Import a jacket that already has good weights.
2. Select the jacket mesh.
3. Run `Calculate Groups`.
4. Remove unwanted or empty groups if needed.
5. Run `Clean + Smooth`.
6. Save it as `female_pink_jacket` or another clear name.
7. Import another similar jacket.
8. Select the new jacket.
9. Choose the saved jacket profile.
10. Run `Apply Saved Weights`.

The second jacket receives the saved profile weights without repeating the whole official transfer workflow from scratch.

## Notes

- This add-on works best with similar garments. A jacket profile will usually work better on another jacket than on a skirt or shoes.
- Always inspect the result in Weight Paint before exporting or finalizing clothing.
- Keep a backup of `profiles/user_profiles.json` if you build a valuable profile library.
- This add-on does not replace manual cleanup. It reduces repeated work, but final artistic checks still matter.
