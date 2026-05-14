# Research Findings: xiaoiver/infinite-canvas-tutorial

> **Date:** 2026-05-08  
> **Source:** https://github.com/xiaoiver/infinite-canvas-tutorial  
> **Target:** Adaptation to our React DOM-based infinite canvas (`WorkspaceInfiniteCanvas.tsx`)  

---

## Executive Summary

The tutorial is a comprehensive WebGL/WebGPU-based infinite canvas implementation (using `@antv/g-device-api` + Becsy ECS). Despite our architecture being DOM-based (React + `<article>` cards + SVG connectors), **~70% of the interaction patterns translate directly** — especially selection, snapping, camera math, and event handling. The core difference is that the tutorial renders everything via GPU (SDF text, SDF shapes, instanced brushes), whereas we already have a "free" DOM text/layout engine in our note cards.

**Key insight:** The tutorial's most valuable contribution for us is its **coordinate-system discipline** (Viewport ↔ Canvas ↔ Local transforms) and its **interaction state machines** (SelectionMode, snapping pipeline, transformer OBB math). We can skip the WebGL rendering lessons entirely and port the interaction logic to our React/CSS context.

---

## 1. Drawing Tools (Lesson 25)

### How the tutorial implements brush/pencil/eraser

| Tool | Implementation | Storage |
|------|---------------|---------|
| **Pencil** | `simplify-js` to reduce polyline vertices; `perfect-freehand` for variable-width hand-drawn strokes | `points` array + `type: 'path'` with generated `d` attribute |
| **Brush** | WebGL instanced rendering: each segment = 2 triangles, 4 vertices; vertex shader extrudes by radius; supports pressure-mapped radius and stamp textures | `BrushPoint[]` `{x, y, radius}` serialized to `points` string |
| **Eraser** | "Atomic" mode: fades shapes on hover, deletes on pointerup. "Non-atomic" mode uses stencil buffer masking (WebGL-only) | N/A (destructive) |
| **Laser pointer** | `@excalidraw/laser-pointer` package (viewport-space, auto-fades) | ephemeral |

### Layer architecture
The tutorial is **purely WebGL/WebGPU** — there is no DOM overlay for drawing. Brush strokes are GPU-rendered meshes. For our DOM-based canvas, the equivalent is a **`<canvas>` overlay layer** positioned absolutely above our card container, sharing the same camera transform.

### Adaptation for our React context

```tsx
// Suggested: Add a Canvas 2D sketching layer as a sibling to our card container
interface SketchLayerProps {
  camera: { x: number; y: number; zoom: number };
}

function SketchLayer({ camera }: SketchLayerProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  // Sync camera to canvas CSS transform (same math as our cards)
  useEffect(() => {
    const el = canvasRef.current;
    if (!el) return;
    // The tutorial uses: scale(zoom) translate(-cameraX, -cameraY)
    // We use the inverse: our cards do translate3d(...) scale(...)
    // Match whichever convention we use for cards.
    el.style.transform = `translate(${-camera.x}px, ${-camera.y}px) scale(${camera.zoom})`;
  }, [camera]);

  return (
    <canvas
      ref={canvasRef}
      style={{
        position: "absolute",
        top: 0,
        left: 0,
        width: "100%",
        height: "100%",
        pointerEvents: "none", // let clicks pass through to cards when not drawing
      }}
    />
  );
}
```

### Pencil stroke storage (simplified)
```ts
import simplify from "simplify-js";
import { getStroke, getSvgPathFromStroke } from "perfect-freehand";

interface PencilStroke {
  id: string;
  type: "pencil";
  points: { x: number; y: number; pressure?: number }[];
  color: string;
  // Store as SVG path string for our SVG layer
  pathD: string;
}

function createStroke(rawPoints: PencilStroke["points"]): string {
  // Tolerance adapts to zoom to avoid over-simplification at high zoom
  const tolerance = 1 / zoomLevel; // from tutorial
  const simplified = simplify(rawPoints, tolerance, true);

  const outline = getStroke(simplified, {
    simulatePressure: !rawPoints[0]?.pressure,
  });
  return getSvgPathFromStroke(outline);
}
```

### Verdict
- **Applicable:** Yes, with a Canvas 2D or SVG sketch overlay.
- **Skip:** WebGL instanced brush rendering (overkill for our use case).
- **Use `perfect-freehand`:** It's the same library Excalidraw uses. Lightweight, excellent hand-drawn feel.

---

## 2. Selection Tools (Lesson 26)

### Multi-select with Shift
```ts
// From tutorial (ECS-style, but logic is identical)
if (selection.mode === SelectionMode.SELECT) {
  if (layersSelected.length > 1 && layersSelected.includes(selected.id)) {
    api.deselectNodes([selected]); // toggle off if already in group
  } else {
    api.selectNodes([selected], input.shiftKey); // append if shift
  }
}
```

### Marquee/box selection
- Uses a **brush rectangle** drawn in an SVG overlay during drag.
- On `pointerup`, queries spatial index (`rbush`) for elements inside brush bounds.
- **Critical detail:** width/height may be negative depending on drag direction. Normalize:
  ```ts
  const minX = Math.min(x, x + width);
  const minY = Math.min(y, y + height);
  const maxX = Math.max(x, x + width);
  const maxY = Math.max(y, y + height);
  ```
- Uses `api.elementsFromBBox(minX, minY, maxX, maxY)` with spatial indexing.

### Real-time highlighting during brush
During `pointermove` in brush mode, the tutorial calls `api.highlightNodes(selecteds)` to show a preview of what *will* be selected before `pointerup`.

### Lasso selection
- Draws a freehand dashed line ("ant line") in SVG overlay.
- Simplifies path with `simplify-js` (tolerance = `5 / zoom`).
- Two-stage hit-test:
  1. Bounding box query via rbush.
  2. Polygon intersection test: if any point of shape is inside lasso polygon, OR lasso is inside shape.

### Adaptation for our DOM cards
```tsx
// Marquee selection in React
function useMarqueeSelection(
  cards: Card[],
  camera: Camera,
  onSelectionChange: (ids: string[]) => void
) {
  const [brush, setBrush] = useState<{ x: number; y: number; w: number; h: number } | null>(null);

  const handlePointerMove = (e: PointerEvent) => {
    if (!isBrushing) return;
    const canvasPos = viewportToCanvas({ x: e.clientX, y: e.clientY }, camera);
    // ...update brush rect
    const hits = cards.filter((card) => rectIntersects(brushBounds, card.bounds));
    onSelectionChange(hits.map((c) => c.id));
  };

  return { brush, handlePointerMove };
}
```

### Verdict
- **Highly applicable.** Our DOM cards make hit-testing *easier* (we can use `getBoundingClientRect` or simple AABB math).
- **Spatial indexing:** For >200 cards, add a simple `rbush` spatial index. For <200, linear scan is fine.
- **Lasso:** Adapt polygon intersection logic directly. No changes needed.

---

## 3. Snap & Alignment (Lesson 27)

### Snap-to-pixel grid
```ts
function snapToGrid(value: number, gridSize = 10): number {
  return Math.round(value / gridSize) * gridSize;
}
// Applied in Select, DrawRect, and Transformer systems
```

### Snap-to-objects (the sophisticated part)
The tutorial follows **Excalidraw's snapping pipeline** closely:

1. **`isSnappingEnabled`** — check app preference + modifier keys.
2. **`getPointSnaps`** — collect snap points from selected shapes (4 corners + center) and from reference shapes (all other visible shapes).
3. **`getGapSnaps`** — detect equal gaps between shapes (Figma-style "smart spacing").
4. **`snapDraggedElements`** — compute minimal snap offset in X and Y.
5. **`renderSnaps`** — draw snap lines and gap indicators in SVG overlay.

**Two-round calculation** (critical for correctness):
```ts
// 1st round: compute snap offset
getPointSnaps();
const snapOffset = [nearestSnapsX[0]?.offset ?? 0, nearestSnapsY[0]?.offset ?? 0];

// Clear and recompute assuming the snap offset was applied
minOffset = [0, 0];
const newDragOffset = [dragOffset[0] + snapOffset[0], dragOffset[1] + snapOffset[1]];
getPointSnaps(newDragOffset); // 2nd round

// Render snap lines with final positions
```

**Snap line rendering:**
- Snap points rendered as small crosses (`+`).
- Connecting lines use SVG `<polyline>`.
- Gap lines show distance labels (e.g., `|---- 24px ----|`).

### Data structures needed
```ts
interface SnapLine {
  type: "point" | "gap";
  points: [number, number][]; // in canvas coordinates
  offset: number; // snap distance applied
}

interface SnapConfig {
  snapToPixelGridEnabled: boolean;
  snapToPixelGridSize: number;
  snapToObjectsEnabled: boolean;
  snapThreshold: number; // e.g., 5px
}
```

### Adaptation
```ts
// For our DOM cards during drag
function snapDrag(
  card: Card,
  proposedX: number,
  proposedY: number,
  otherCards: Card[]
): { x: number; y: number; snapLines: SnapLine[] } {
  // Collect candidate snap points from all other cards
  const candidates = otherCards.flatMap((c) => [
    { x: c.x, y: c.y }, // top-left
    { x: c.x + c.width, y: c.y }, // top-right
    { x: c.x, y: c.y + c.height }, // bottom-left
    { x: c.x + c.width, y: c.y + c.height }, // bottom-right
    { x: c.x + c.width / 2, y: c.y + c.height / 2 }, // center
  ]);

  // Find nearest edge/center alignments within threshold
  // ... (standard proximity search)
  return { x: snappedX, y: snappedY, snapLines };
}
```

### Verdict
- **Highly applicable.** Snap-to-grid is trivial. Snap-to-objects requires building the candidate-point pipeline, but the math is straightforward AABB proximity.
- **Effort:** Medium. The two-round snap calculation and gap-detection are the trickiest parts, but well-documented in the tutorial.

---

## 4. Text Rendering (Lessons 15-16)

### Tutorial approach
The tutorial uses **SDF (Signed Distance Field) text rendering** via `tiny-sdf`:
- Generates glyph atlas at runtime using Canvas 2D `getImageData` + Euclidean Distance Transform (EDT).
- Supports BiDi, Arabic reshaping, emoji via `Intl.Segmenter` for grapheme clusters.
- MSDF (Multi-channel SDF) for sharper corners at low resolution.

### Relevance to our DOM-based cards
**Minimal.** Our note cards are already DOM `<article>` elements with native browser text rendering. We get the following "for free":
- BiDi / RTL
- Emoji
- Word wrap / `text-overflow`
- Font kerning
- `Ctrl+F` searchability

### What we *can* borrow
1. **`Intl.Segmenter` for grapheme splitting** if we ever need to measure text character-by-character:
   ```ts
   const segmenter = new Intl.Segmenter();
   const graphemes = [...segmenter.segment(text)].map((s) => s.segment);
   ```
2. **Text metrics measurement** for auto-sizing cards:
   ```ts
   // The tutorial uses Canvas 2D measureText as a fallback
   const ctx = document.createElement("canvas").getContext("2d")!;
   ctx.font = "16px sans-serif";
   const metrics = ctx.measureText("Hello");
   // metrics.width, actualBoundingBoxAscent, etc.
   ```
3. **Text editing overlay pattern** (Lesson 16): When double-clicking text, the tutorial creates a temporary `contenteditable` `<div>` positioned over the shape, synced to viewport coordinates + camera zoom:
   ```ts
   editable.style.left = `${viewportX}px`;
   editable.style.top = `${viewportY}px`;
   editable.style.transform = `scale(${zoom})`;
   editable.style.transformOrigin = `left top`;
   ```

### Verdict
- **Skip SDF/MSDF entirely** — irrelevant for DOM cards.
- **Borrow:** The `contenteditable` overlay technique for in-canvas text editing.

---

## 5. Transformers (Lesson 21)

### How resize/rotate with handles works
The tutorial uses an **OBB (Oriented Bounding Box)** approach:

1. **Transformer mask:** A `Rect` (or `Group`) positioned at the selection's OBB.
2. **Four corner anchors:** `Circle` entities as child nodes at `(0,0)`, `(w,0)`, `(0,h)`, `(w,h)` in the mask's **local coordinate system**.
3. **Edge handles:** Dragging edges resizes; hovering just outside corners triggers rotate.

### Coordinate system conversions
```ts
// Transformer-local ↔ Canvas-world
function transformer2Canvas(mask: Entity, point: Point): Point {
  const matrix = mask.read(GlobalTransform).matrix;
  return vec2.transformMat3([point.x, point.y], matrix);
}

function canvas2Transformer(mask: Entity, point: Point): Point {
  const inv = mat3.invert(matrix);
  return vec2.transformMat3([point.x, point.y], inv);
}
```

### Resize math (top-left anchor example)
```ts
// Bottom-right is fixed when dragging top-left
const { cx: brCx, cy: brCy } = brAnchor.read(Circle);
const width = brCx - tlCx;
const height = brCy - tlCy;
const { x, y } = api.transformer2Canvas({ x: tlCx, y: tlCy });

// Apply to selected shape
api.updateNodeOBB(node, { x, y, width, height, rotation });
```

### Lock aspect ratio
```ts
// Record sin/cos of original diagonal at pointerdown
const hypotenuse = Math.sqrt(width ** 2 + height ** 2);
const sin = Math.abs(height / hypotenuse);
const cos = Math.abs(width / hypotenuse);

// During drag: recalculate TL anchor along the same diagonal slope
newHypotenuse = Math.sqrt((compareX - x) ** 2 + (compareY - y) ** 2);
tlAnchor.x = compareX - newHypotenuse * cos * reverseX;
tlAnchor.y = compareY - newHypotenuse * sin * reverseY;
```

### Custom cursors for rotated handles
The tutorial dynamically generates **rotated SVG cursors** because CSS cursors don't support arbitrary rotation:
```ts
const cursorSvg = `url("data:image/svg+xml,...")`;
// Rotate the SVG icon based on anchor angle + shape rotation
element.style.cursor = cursorSvg;
```

### Hit-testing approach
- **Hit area expansion:** Small graphics get an enlarged invisible hit zone.
- **`hitStrokeWidth`:** For lines/polylines, the interactive stroke width can be wider than the visible one (Konva pattern).
- **Point-in-polygon / SDF distance test:** For shapes, transform pointer to local coordinates and use geometric tests.

### Adaptation for our DOM cards
Our cards are already DOM rectangles, so we can implement transformers with **absolute-positioned div overlays**:

```tsx
function CardTransformer({ card, camera }: { card: Card; camera: Camera }) {
  const style = useMemo(() => {
    // Convert card's canvas position to viewport pixels
    const vp = canvasToViewport(card, camera);
    return {
      position: "absolute",
      left: vp.x,
      top: vp.y,
      width: card.width * camera.zoom,
      height: card.height * camera.zoom,
      transform: `rotate(${card.rotation}deg)`,
      pointerEvents: "none",
    };
  }, [card, camera]);

  return (
    <div style={style}>
      <ResizeHandle position="nw" />
      <ResizeHandle position="ne" />
      <ResizeHandle position="sw" />
      <ResizeHandle position="se" />
      <RotateHandle />
    </div>
  );
}
```

### Verdict
- **Highly applicable.** The OBB math and anchor-coordinate conversions are directly reusable.
- **Simplification:** Since our cards are axis-aligned (no rotation yet?), we can skip the OBB complexity and use simple AABB resizing.
- **Custom cursors:** Useful if we add rotation support.

---

## 6. Event System (Lesson 6)

### Picking / hit-testing
The tutorial implements a full **Federated Event System** inspired by PIXI.js:

```ts
// Core idea: transform world point to local model space, then geometric test
function hitTest(shape: Shape, wx: number, wy: number): boolean {
  if (shape.pointerEvents === "none") return false;

  // worldTransform.applyInverse converts world → local
  shape.worldTransform.applyInverse({ x: wx, y: wy }, tempLocal);
  return shape.containsPoint(tempLocal.x, tempLocal.y);
}

// For circles: SDF distance test
class Circle {
  containsPoint(x: number, y: number) {
    const dist = vec2.length([this.cx - x, this.cy - y]);
    if (hasFill) return dist <= this.r;
    if (hasStroke) return dist >= this.r - halfLineWidth && dist <= this.r + halfLineWidth;
    return false;
  }
}
```

### Event propagation
- Capturing → Target → Bubbling, identical to DOM.
- `stopPropagation()` and `preventDefault()` supported.
- `event.target` is the shape entity under the pointer.

### Pinch-zoom gestures
```ts
// Track active touches by pointerId
this.touches[event.pointerId] = { last: null };

// On pointermove: compare distance between two touches
zoomByPoint(point.x, point.y, (lastDist / currentDist - 1) * PINCH_FACTOR);
```

### Drag-and-drop plugin
- Uses distance threshold (`dragstartDistanceThreshold`) and time threshold (`dragstartTimeThreshold`) to distinguish click from drag.
- **Important:** Click event is suppressed after a dragend (matches HTML DnD behavior).

### Better than our current pointer event approach?
**Not necessarily better, but more structured.** Our ref-based pointer events are fine. What the tutorial adds:
1. **Unified coordinate conversion utilities** (`client2Viewport`, `viewport2Canvas`, `canvas2Viewport`).
2. **Event propagation through scene graph** (bubbling from nested groups).
3. **Standardized gesture recognition** (pinch with `pointerId` tracking).

### Adaptation
```ts
// Coordinate conversion utilities we should add
interface Point { x: number; y: number; }

function clientToViewport(client: Point, canvasEl: HTMLElement): Point {
  const rect = canvasEl.getBoundingClientRect();
  return { x: client.x - rect.left, y: client.y - rect.top };
}

function viewportToCanvas(viewport: Point, camera: Camera): Point {
  return {
    x: viewport.x / camera.zoom + camera.x,
    y: viewport.y / camera.zoom + camera.y,
  };
}

function canvasToViewport(canvas: Point, camera: Camera): Point {
  return {
    x: (canvas.x - camera.x) * camera.zoom,
    y: (canvas.y - camera.y) * camera.zoom,
  };
}
```

### Verdict
- **Borrow the coordinate conversion utilities.** Essential for consistency.
- **Our pointer-event + refs approach is fine.** No need to replace with a full FederatedEvent system.
- **Add pinch support:** Track `pointerId`s and calculate distance delta.

---

## 7. HTML Embedding (Lesson 29)

### "Create HTML container and sync camera with CSS transform"
This is the **most directly applicable lesson** for our architecture since we already use DOM elements.

### Two-layer DOM structure
```html
<!-- tldraw-style architecture -->
<div class="canvas-root">
  <canvas class="webgl-layer"></canvas>
  <div class="html-layer">
    <!-- HTML shapes (iframes, embeds, our note cards) -->
  </div>
</div>
```

### Camera synchronization
```ts
// The HTML layer gets the INVERSE camera transform
// (same math the tutorial uses for its HTML embedding)
$htmlLayer.style.transform = `
  scale(${toDomPrecision(cameraZoom)})
  translate(${toDomPrecision(-cameraX)}px, ${toDomPrecision(-cameraY)}px)
`;
```

**Note:** Our current card transform is likely `translate3d(x, y, 0) scale(zoom)` per card. The tutorial's HTML layer approach applies the camera to a **single parent container**, and child shapes get their **individual local transform**:
```ts
// Per-shape transform within the synced HTML layer
$child.style.transform = `matrix(${m00}, ${m01}, ${m10}, ${m11}, ${m20}, ${m21})`;
$child.style.width = `${width}px`;
$child.style.height = `${height}px`;
```

### Culling / performance
```ts
// Hide HTML elements entirely outside viewport
entity.read(HTMLContainer).element.style.display = entity.has(Culled)
  ? "none"
  : "block";
```

### tldraw CSS container properties
```css
.tl-canvas {
  overflow: clip;           /* No scroll offset corruption */
  content-visibility: auto; /* Skip off-screen DOM layout */
  touch-action: none;       /* Full gesture control */
  contain: strict;          /* Independent rendering island */
}
```

### Adaptation for our cards
Our architecture is already very close to this! Key improvements:

1. **Consider a unified camera container:** Instead of applying `translate3d` + `scale` to *each* card individually, apply the camera to a single wrapper `<div>` and give each card only its **local canvas position**:
   ```tsx
   <div className="camera-layer" style={{
     transform: `translate(${-camera.x}px, ${-camera.y}px) scale(${camera.zoom})`,
     transformOrigin: "0 0",
   }}>
     {cards.map(card => (
       <article key={card.id} style={{
         position: "absolute",
         left: card.x,
         top: card.y,
         width: card.width,
         height: card.height,
         // NO camera transform here — handled by parent!
       }} />
     ))}
   </div>
   ```
   **Benefit:** Browser composites the camera layer as one transform, reducing per-element compositing cost.

2. **Add `content-visibility: auto`** to off-screen cards for performance at scale.

3. **Use `contain: strict`** on the canvas root to isolate reflows.

### Verdict
- **Highly applicable.** We're already doing DOM embedding; the tutorial validates our architecture and suggests the unified-parent-transform optimization.

---

## 8. Scene Graph & Camera (Lesson 3)

### Camera system
The tutorial's camera is an entity with:
- `Transform` (translation, rotation, scale)
- `ComputedCamera` (view matrix, projection matrix, viewProjection inverse)

Camera control supports:
- Pan (drag)
- Zoom (wheel, pinch)
- Rotate (Shift + drag)
- Wheel pan vs. zoom: `metaKey || ctrlKey` for zoom, plain wheel for pan.

### Landmark transitions
A **Landmark** is a named camera state `{ x, y, zoom, rotation }`. Animating between landmarks:
```ts
const landmark = canvas.camera.createLandmark({ x: 0, y: 0, zoom: 1, rotation: 0 });
canvas.camera.gotoLandmark(landmark, { duration: 1000, easing: "ease" });
```

The `gotoLandmark` implementation interpolates x, y, zoom, and rotation over time (similar to CSS transitions but manually ticked).

### Dirty flag transform optimization
```ts
// From @pixi/math — only recalculate matrix when local transform changes
updateTransform(parentTransform) {
  if (this._localID !== this._currentLocalID) {
    // ...compute local matrix...
    this._currentLocalID = this._localID;
    this._parentID = -1; // Force world matrix recalc
  }
  if (this._parentID !== parentTransform._worldID) {
    // ...compute world matrix...
    this._parentID = parentTransform._worldID;
  }
}
```

### Drawing the grid
The tutorial draws an infinite dot/grid using shaders. For our DOM approach, we can use a **CSS background pattern** on the camera layer:
```css
.canvas-grid {
  background-image: radial-gradient(circle, #ccc 1px, transparent 1px);
  background-size: 20px 20px;
}
```

### Adaptation
```ts
// Landmark / animated camera transitions for React
interface Landmark {
  x: number;
  y: number;
  zoom: number;
}

function animateCamera(
  from: Landmark,
  to: Landmark,
  duration: number,
  onUpdate: (cam: Landmark) => void
) {
  const start = performance.now();
  const tick = (now: number) => {
    const t = Math.min((now - start) / duration, 1);
    const eased = 1 - Math.pow(1 - t, 3); // ease-out cubic
    onUpdate({
      x: from.x + (to.x - from.x) * eased,
      y: from.y + (to.y - from.y) * eased,
      zoom: from.zoom + (to.zoom - from.zoom) * eased,
    });
    if (t < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}
```

### Verdict
- **Borrow Landmark transitions.** Excellent UX for "fit to content" or "return to origin".
- **Dirty flag pattern:** Not needed for React (React's diffing is our dirty flag).
- **Grid:** CSS background is simpler and sufficient.

---

## Implementation Priority Ranking

| Rank | Feature | Effort | Impact | Notes |
|------|---------|--------|--------|-------|
| **P1** | **Unified camera parent transform** (Lesson 29) | 2-3 days | High | Performance + architectural clarity |
| **P1** | **Coordinate conversion utilities** (Lesson 6) | 1 day | High | Foundation for all other features |
| **P1** | **Marquee + multi-select** (Lesson 26) | 2-3 days | High | Core Obsidian-like interaction |
| **P2** | **Snap-to-grid + snap-to-objects** (Lesson 27) | 3-4 days | High | Polishes the UX significantly |
| **P2** | **Landmark camera animations** (Lesson 3) | 1-2 days | Medium | "Fit to view", "Go to origin" |
| **P2** | **Resize transformer with handles** (Lesson 21) | 2-3 days | Medium | Requires OBB math if rotated |
| **P3** | **Pencil/brush drawing layer** (Lesson 25) | 3-5 days | Medium | New layer + perfect-freehand integration |
| **P3** | **Lasso selection** (Lesson 26) | 1-2 days | Low | Nice-to-have after marquee works |
| **P3** | **Pinch-zoom gesture** (Lesson 6) | 1 day | Low | Trackpad/mobile improvement |
| **P4** | **Text contenteditable overlay** (Lesson 16) | 2-3 days | Medium | Only if we want in-canvas text editing |
| **P4** | **Custom rotated cursors** (Lesson 21) | 1 day | Low | Polish for rotated transforms |
| **Skip** | SDF text rendering | — | — | DOM handles this natively |
| **Skip** | WebGL brush instancing | — | — | Canvas 2D is sufficient |
| **Skip** | Stencil-buffer eraser | — | — | Canvas 2D/SVG can't do this; use path subtraction |

---

## Recommended Next Steps

1. **Refactor card transforms** to use a single camera-layer parent (Lesson 29 technique). This unblocks everything else.
2. **Add `viewportToCanvas` / `canvasToViewport` helpers** and use them everywhere.
3. **Implement marquee selection** with an SVG overlay and AABB intersection against card bounds.
4. **Add snap-to-grid** (1-liner) and then **snap-to-objects** with snap-line visualization.
5. **Add `perfect-freehand` sketch layer** as a Canvas 2D overlay for drawing mode.

---

## Key External Libraries Referenced

| Library | Used For | Our Relevance |
|---------|----------|---------------|
| [`perfect-freehand`](https://github.com/steveruizok/perfect-freehand) | Hand-drawn variable-width strokes | **Use directly** for pencil/brush |
| [`simplify-js`](https://github.com/mourner/simplify-js) | Polyline vertex reduction | **Use directly** for pencil optimization |
| [`rbush`](https://github.com/mourner/rbush) | Spatial indexing for hit-testing | **Use directly** for >200 cards |
| [`@pixi/math`](https://www.npmjs.com/package/@pixi/math) | Transform matrices, OBB math | **Reference** — or use `gl-matrix` |
| [`tiny-sdf`](https://github.com/mapbox/tiny-sdf) | SDF glyph generation | **Skip** — DOM text is native |
| [`@excalidraw/laser-pointer`](https://www.npmjs.com/package/@excalidraw/laser-pointer) | Laser pointer effect | Optional for presentations |

---

*Report compiled from lessons 003, 006, 014, 015, 016, 021, 025, 026, 027, 029 and ECS source code (`CameraControl.ts`, `Select.ts`, `RenderTransformer.ts`).*
