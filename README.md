# inZOI Weight Profiles

A companion Blender add-on for cleaning, saving, and reusing garment weight profiles in an inZOI clothing workflow.

This add-on is designed to work alongside the official inZOI Blender add-on. It does not replace it, modify it, or depend on its internal classes. The official add-on remains the main tool for importing bodies, importing garments, and creating the first weight transfer when no reusable profile exists yet.

## What It Does

- Cleans vertex groups that do not belong to a garment.
- Normalizes weights after cleanup.
- Applies gentle smoothing to stabilize deformations.
- Saves reusable weight profiles by garment style.
- Applies saved profile weights to similar garments.
- Detects base profiles from `ClothData` folders when available.

## Typical Workflow

1. Import the body and garment with the official inZOI add-on.
2. If you do not have a profile yet, create the first weights with the official workflow.
3. Open `3D View > N Panel > inZOI Profiles`.
4. Select the target mesh, style, and profile.
5. Use `Clean + Smooth` to clean, normalize, and smooth the garment.
6. Adjust manually in Weight Paint if needed.
7. Save the corrected result with `Create Profile From Active`.
8. For similar future garments, use `Apply Saved Weights` to reuse the profile.

For detailed usage instructions, see [HOWTO.md](HOWTO.md).

## Included Styles

- Top
- Pants
- Skirt
- Full
- Outer
- Shoes
- Socks
- Scarf
- Accessory

## Installation

1. Download or clone this repository.
2. Install the folder as a Blender add-on, or package it as a `.zip` and install it from Blender.
3. In Blender, open `Edit > Preferences > Add-ons`.
4. Enable `inZOI Weight Profiles`.
5. Open the 3D View sidebar with `N` and go to the `inZOI Profiles` tab.

## Project Structure

```text
perfiles_inzoi/
├── __init__.py
├── profiles/
│   ├── builtin_profiles.json
│   └── user_profiles.json
├── HOWTO.md
├── LICENSE
└── README.md
```

## Profiles

`profiles/builtin_profiles.json` contains generic starter profiles.

`profiles/user_profiles.json` stores profiles created from real weighted garments. This file can become large because it stores weight samples. If you build your own profile library, keep a backup of this file.

## Compatibility

- Blender 4.2 or newer.
- Panel location: `3D View > N Panel > inZOI Profiles`.
- Built as a companion tool for the inZOI clothing workflow.

## Disclaimer

This is not an official inZOI add-on. It does not modify the official inZOI add-on files and does not import its internal classes. Its purpose is to complement the workflow, especially when working with similar garments or reusable weight profiles.

## Authors

- Tresdtres
- Codex

## License

Released under the Apache License 2.0. See [LICENSE](LICENSE) for the full license text.
# Inzoi_profile
