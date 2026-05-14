# Canvas vs Whiteboard Decision Memo

Date: 2026-04-17
Status: research-backed decision memo
Scope: distinguish an Obsidian-style knowledge canvas from a whiteboard, then choose the right implementation direction

## 1. Clarification

The product we are discussing is **not primarily a whiteboard**.

The primary product shape is closer to:

- a markdown or document-centric knowledge workspace
- with a built-in spatial canvas for arranging notes, embeds, queries, search results, media, and agent artifacts
- plus an optional richer whiteboard mode because the product is multimodal

That distinction matters because the best tool for a **whiteboard** is not automatically the best tool for an **Obsidian-style canvas/editor**.

## 2. The two products are different

### A. Whiteboard

Core behaviors:

- freehand drawing
- shapes, arrows, lasso, eraser
- smooth pan/zoom
- visual annotation
- stylus-feel interaction
- image markup and loose visual composition

Primary unit:

- shape or drawing object

Best mental model:

- Miro, FigJam, Excalidraw, tldraw

### B. Obsidian-style canvas / knowledge canvas

Core behaviors:

- cards represent notes or documents
- cards can embed or preview real content
- links matter semantically, not just visually
- the canvas is connected to the vault
- opening a card should open the real note
- backlinks, search, references, and agent context should all feed the canvas

Primary unit:

- note, document, embed, agent artifact, saved query, media object

Best mental model:

- Obsidian Canvas first
- Excalidraw second as a richer freeform supplement

## 3. What this means for architecture

If we optimize for whiteboard first:

- we get great drawing feel
- but we still have to build note/document semantics on top

If we optimize for knowledge canvas first:

- we get better vault integration
- but freehand whiteboard behavior may not be best-in-class at first

The product described by the user should optimize for:

- **knowledge canvas first**
- **whiteboard second**

## 4. The BlockSuite repo question

The repo you linked:

- `https://github.com/domartisan/artisan-block-editor`

is **not** the current official BlockSuite project I would use as the source of truth.

What it appears to be:

- a fork of `toeverything/blocksuite`
- created on 2023-05-22
- last pushed on 2023-05-22

Current official BlockSuite project:

- `https://github.com/toeverything/blocksuite`
- docs at `https://blocksuite.io`

So for real evaluation and implementation work:

- use `toeverything/blocksuite`
- do not anchor decisions on `domartisan/artisan-block-editor`

## 5. Are both tldraw and BlockSuite whiteboards?

### tldraw

Yes, but more specifically:

- tldraw is a **canvas-first / whiteboard-first SDK**
- whiteboard interaction is the center of gravity
- the docs explicitly position it as a high-performance infinite canvas / whiteboard platform

### BlockSuite Edgeless

Also yes, but with a different center of gravity:

- BlockSuite `EdgelessEditor` is a **canvas/editor hybrid**
- it supports whiteboard and graphic editing
- but it is also tied to a document model and can share the same doc object with `PageEditor`

So both can do whiteboard-like work, but they are not the same kind of product:

- `tldraw` = whiteboard SDK with extensibility
- `BlockSuite Edgeless` = document-capable editor stack with an edgeless canvas mode

## 6. Head-to-head memo

### tldraw

Best at:

- smoothness and interaction feel
- freehand drawing and whiteboard behaviors
- polished pan/zoom/select/transform interactions
- shipping a dedicated canvas experience quickly

Tradeoffs:

- canvas is the core primitive, not the note/document model
- you will need to design your own knowledge-canvas semantics on top
- production licensing is a real factor

Interpretation:

- best if your product is a **multimodal whiteboard with notes**
- not automatically best if your product is a **notes workspace with canvas**

### BlockSuite

Best at:

- document + canvas fusion
- treating page mode and edgeless mode as two views over the same doc model
- multimodal editing inside one editor stack
- future fit for note cards that are real editable content, not just visual boxes

Tradeoffs:

- likely more work to reach tldraw-level whiteboard feel
- less obviously the strongest choice if freehand interaction quality is the highest priority
- editor stack is broader and heavier than using a dedicated canvas SDK

Interpretation:

- best if your product is a **knowledge workspace with a native canvas mode**

### React Flow

Best at:

- node-based knowledge graphs
- workflow builders
- semantic card/edge canvases
- React-native integration

Tradeoffs:

- even React Flow's own docs say it is **not made for creating whiteboard applications**
- more of the smoothness/performance burden falls on implementation discipline
- weaker fit once the user expects real whiteboard feel

Interpretation:

- strong for a graph canvas
- weak as the primary foundation for a multimodal canvas workspace if whiteboard quality matters

## 7. Decision framing

### Option 1: choose tldraw as the core platform

Choose this if:

- the canvas feel is the product differentiator
- users will spend long sessions drawing, annotating, clustering, and arranging
- notes are important but secondary to the canvas

Result:

- best whiteboard
- more custom work to make it feel Obsidian-like

### Option 2: choose BlockSuite as the core platform

Choose this if:

- the note/document model is the product center
- canvas is a first-class view of the same content model
- you want embedded editing, multimodal documents, and stronger fusion between note and canvas

Result:

- best match for "Obsidian-style canvas/editor, plus multimodal"
- likely not as immediately slick as tldraw for pure whiteboard feel

### Option 3: hybrid path

Use:

- BlockSuite for the core note/document/canvas workspace
- tldraw as a dedicated whiteboard asset or embedded whiteboard block later

Result:

- strongest product fit
- also the most complex implementation path
- should be staged, not attempted all at once

## 8. My revised recommendation

For this product, I would now recommend:

### Primary recommendation

- **BlockSuite as the core direction**

Why:

- your product sounds closer to an Obsidian-style knowledge workspace than a whiteboard app
- the key requirement is not just "infinite canvas"
- it is "notes/documents and canvas belong together"
- BlockSuite is the only option here that is structurally built around that idea

### Secondary recommendation

- plan for **tldraw as a later dedicated whiteboard mode**

Why:

- you already felt the interaction quality advantage
- that likely matters for multimodal annotation, sketching, and ideation
- but it should complement the workspace, not define the workspace architecture up front

### What I would not choose now

- I would not use React Flow as the core foundation anymore for this product shape

## 9. Practical build sequence

### Phase 1

Build the knowledge workspace around:

- vault/doc model
- note editor
- knowledge canvas
- embedded real content cards
- agent artifacts as first-class canvas objects

Best-fit foundation:

- BlockSuite

### Phase 2

Add richer multimodal freeform creation:

- drawing
- sketching
- whiteboard canvases
- image annotation

Best-fit foundation:

- dedicated tldraw-powered whiteboard surface

This mirrors the product intuition behind:

- Obsidian Canvas as built-in spatial knowledge canvas
- Excalidraw as richer freeform supplement

## 10. Final call

If the question is:

- "Which one feels more like a great whiteboard?"

Answer:

- `tldraw`

If the question is:

- "Which one is the better foundation for an Obsidian-style multimodal knowledge workspace with a built-in canvas?"

Answer:

- `BlockSuite`

If the question is:

- "What should this repo build first?"

Answer:

- build the **knowledge canvas/editor** first
- add the **whiteboard** as a specialized mode or asset second

## 11. Sources

- Official current BlockSuite repo:
  - `https://github.com/toeverything/blocksuite`
- Official BlockSuite Edgeless docs:
  - `https://blocksuite.io/components/editors/edgeless-editor.html`
- `domartisan/artisan-block-editor` repo snapshot:
  - `https://github.com/domartisan/artisan-block-editor`
- Official tldraw site:
  - `https://tldraw.dev/`
- Official tldraw performance docs:
  - `https://tldraw.dev/sdk-features/performance`
- Official React Flow whiteboard page:
  - `https://reactflow.dev/learn/advanced-use/whiteboard`
- Official React Flow performance page:
  - `https://reactflow.dev/learn/advanced-use/performance`
