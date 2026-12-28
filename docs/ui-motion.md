# Background animation (interview notes)

| File (`frontend/src/components/visual/`) | Job |
|---|---|
| `mesh.ts` | Pure maths: surface points, turning, easing. Unit tested. |
| `drawMesh.ts` | Draws one frame on a 2D canvas |
| `MeshBackground.tsx` | Input, placement, animation loop, clean-up |

**Why one canvas outside the routes?** React never remounts it, so rotation and momentum
carry across pages.

**How does it react to the cursor without blocking clicks?** The canvas has
`pointer-events: none`; one `pointermove` listener on `window` records the position.

**Why is the easing `1 - (1 - 0.065) ^ (seconds * 60)`?** A fixed step per frame would move
twice as fast on a 120 Hz screen. This covers the same distance per second at any rate.

**Why a 2D canvas and not WebGL?** The scene is a few thousand line segments, so it needs no
3D library. Move to WebGL if it grows much larger or is slow on weak laptops.

**How does a page choose where the mesh rests?** It marks an element with `data-mesh-anchor`
(the value is the opacity). Pages without one get a faint mesh to one side.

**Accessibility:** with reduced motion the picture is still. Touch devices get the ambient
loop only. The canvas is hidden from screen readers.
