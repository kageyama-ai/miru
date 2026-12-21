# Third-party software

## three.js r181

- Source: https://github.com/mrdoob/three.js (release r181)
- License: MIT — the full text is in [web/lib/three/LICENSE](web/lib/three/LICENSE)
- Copyright © 2010-2025 three.js authors

Bundled files (unmodified copies from the r181 release):

- `web/lib/three/build/three.module.js`
- `web/lib/three/build/three.core.js`
- `web/lib/three/examples/jsm/controls/OrbitControls.js`
- `web/lib/three/examples/jsm/loaders/GLTFLoader.js`
- `web/lib/three/examples/jsm/utils/BufferGeometryUtils.js`

They are bundled so the viewer works offline and without npm. To use a CDN instead,
point the `importmap` in `web/index.html` at the same r181 files.

## Blender and Python

Blender and Python are not bundled. miru3D runs your own Blender (GPL) as a separate
process; it does not link to it. The exporter uses NumPy, which ships with Blender.
