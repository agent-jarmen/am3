# Google Stitch Prompt: Agentic Memory Workspace -- Dark Graphite Edition

## Overview

Design a single high-fidelity dark-mode UI mockup for the main view of "Agentic Memory," a developer tool that gives AI agents persistent memory.

**The vision: A black Moleskine notebook meets Obsidian's graph view -- with an AI agent whispering in the margins.**

Think an architect's black sketchbook. Charcoal paper. Graphite pencil on dark paper. Silver ink. The textures are tactile but the palette is cool and dark -- NOT brown, NOT warm earth tones. This is a midnight studio, not a coffee shop.

---

## COLOR RULES -- IMPORTANT

**NO BROWNS. NO TANS. NO BEIGE. NO KRAFT PAPER. NO LEATHER. NO WOOD. NO COFFEE TONES.**

The palette is strictly:
- Dark charcoal and graphite
- Cool near-blacks with blue or slate undertones
- Silver, platinum, and cool white ink
- Deep cool purple and deep cool teal accents

If it looks warm, earthy, or brownish, it is wrong.

---

## Texture and Material Language

### Background Texture
- **Base**: Deep charcoal with cool undertones -- `#0c0c10` or `#0d0d12` (slate-black, not brown-black)
- **Texture**: Fine grain like black watercolor paper, black sketchbook stock, or matte carbon fiber
- The texture adds depth but the color stays cool and dark
- **No warm paper tones anywhere**

### Panel / Card Surfaces
- **Material**: Dark graphite cardstock -- `#16161c` to `#1e1e24`
- **Texture**: Fine crosshatch or linen texture at very low opacity -- like black drawing paper or dark slate
- **Edges**: Sharp but with a slight paper edge feel -- like thick black cardstock
- **Depth**: Very subtle shadow, like one sheet of black paper on top of another

### Typography (Silver Ink)
- **Primary text**: Cool platinum white -- `#e2e4ea` (has a hint of blue/silver, not warm cream)
- **Secondary**: Cool gray -- `#8a8d99` (slate gray, not warm gray)
- **Muted**: Deep slate -- `#4a4d5c`
- **Font**: Clean geometric sans -- Inter, SF Pro, or similar
- **Weight**: Normal UI weights, but text should feel like silver ink on dark paper

### Accent Colors (Cool Pigments)
- **Primary accent**: Cool silver-white -- `#c0c5d1` (like silver gel pen on black paper)
- **Purple accent**: Deep cool violet -- `#7b82d8` (like violet gel pen)
- **Teal accent**: Deep cool cyan -- `#4ecdc4` (like metallic teal ink)
- **Amber accent**: ONLY for the agent -- warm amber `#e8a838` but used very sparingly, just the agent avatar/dot
- All accents should feel like metallic or gel ink on dark paper

### Borders and Lines
- **Dividers**: 1px lines in `#2a2d38` -- like light pencil on black paper
- **Active indicators**: 2px solid in silver-white or cool violet
- **Guides**: Faint dot grid or crosshair in `#22242c` at 30% opacity

---

## Layout

### Full Screen Composition (1440x900)

```
+--[TOP BAR -- black sketchbook binding]-----------------------+
|  =  Agentic Memory    [Graph] [Notes] [Boards] ...   agent  |
+--+---------------+--------------------------------+----------+
|  |               |                                |          |
|  |  LEFT SIDEBAR |       GRAPH VIEWPORT           |  AGENT   |
|  |  (collapsible)|                                |  PANEL   |
|  |               |    [nodes and connections      |          |
|  |  Graph        |     drawn in silver/violet     |  +----+  |
|  |  Notes        |     ink on black paper]        |  | Hi |  |
|  |  Boards       |                                |  |How |  |
|  |  Canvas       |                                |  +----+  |
|  |  Settings     |                                |          |
|  |  Stats        |        |  [___]  |             |          | 
|  |               |                                |          |
+--+---------------+--------------------------------+----------+
|  [CYPHER SHELL -- silver mono query on dark paper]           |
+--------------------------------------------------------------+
```

### Top Bar (44px tall)
- **Background**: `#0a0a0e` with fine black paper texture
- **Left**: Toggle icon + "Agentic Memory" in 14px silver-white text
- **Center**: Tabs -- "Graph" (active, silver underline), "Notes", "Boards", "Canvas"
- **Right**: Small amber dot (agent status) + "Agent" label
- **Divider**: 1px `#22242c` pencil line

### Collapsible Left Sidebar (260px)
- **Background**: `#13131a` with subtle dark linen texture
- **Nav items**:
  - 32px tall, silver-white text, small minimal icons
  - Active: silver-white left border 3px + slightly lighter bg
  - Hover: bg `#1c1c24`
  - Text: 14px, clean sans
- **Collapsed**: slides to a thin silver edge line

### Main Area -- Graph Viewport (fluid center)
- **Background**: `#0c0c10` with fine black paper grain
- **Grid**: Faint dot grid in `#1e1e26` at 25% opacity -- like lightly drawn guide lines in silver pencil
- **Graph nodes**:
  - Small dots/blobs of varying sizes (8-20px)
  - Silver-white nodes `#c0c5d1`
  - Violet nodes `#7b82d8`
  - Teal nodes `#4ecdc4`
  - Each node has a soft glow like gel pen on dark paper -- subtle, not neon
  - Labels: 11px cool gray, below nodes
- **Connections**: 1px lines in `#2a2d38`, slightly curved
- **Selected node**: Silver ring + brighter glow
- **Floating toolbar** (top-right): Small dark panel, icon buttons in silver

### Agent Panel (280px, docked right)
- **Background**: `#13131a` -- same dark graphite paper as sidebar
- **NOT cream or off-white** -- the agent lives in the dark notebook too
- **Header**: "AGENT" in 11px slate gray + close button
- **Chat bubbles**:
  - User: bg `#1c1c24`, border `#2a2d38`
  - Agent: bg `#16161c`, left border 2px violet `#7b82d8`
  - Text: 13px silver-white
- **Suggested prompts**: Small pills, bg `#1c1c24`, border `#2a2d38`, silver text
- **Input**: bg `#1c1c24`, border `#2a2d38`, placeholder in slate gray
- **Send button**: Amber `#e8a838` on dark bg -- the ONE warm element, representing the agent's presence

### Collapsible Cypher Shell (bottom)
- **Background**: `#111118` with dark paper texture
- **Collapsed bar**: "CYPHER" in 11px mono slate gray + chevron
- **Expanded**:
  - Query input: mono font, bg `#1c1c24`, silver text
  - Syntax highlighting: keywords in violet, strings in teal, numbers in silver
  - Results: small table in mono, slate gray text
  - Run button: silver-white bg with dark text, or violet bg

---

## Tactile Details (Cool/Dark Edition)

### Paper Stacking
- Every panel is a sheet of black/graphite paper
- Subtle shadow where sheets overlap -- like a stack of black construction paper
- No warm tones in the shadows

### Ink and Pigment
- Silver gel pen, violet gel pen, teal metallic ink
- Text has the slight softness of ink on textured paper
- Accents glow softly like reflective ink under low light

### The Graph Should Feel Like...
- A constellation map drawn in silver and violet ink on black paper
- An architect's sketch of a network
- A technical drawing with metallic gel pens

### The Agent Should Feel Like...
- A voice in the margin of your notebook
- The amber is the one warm thing in a cool dark room -- a candle, a presence

---

## Anti-Patterns (DO NOT)

- **NO BROWN** -- no brown, tan, beige, kraft, camel, taupe, sepia, coffee, or wood tones
- **NO WARM GRAYS** -- grays must have cool/blue undertones
- **NO CREAM or OFF-WHITE panels** -- everything stays in the dark graphite family
- **NO leather textures** -- no brown leather, no suede, no corduroy
- **NO wood grain** -- no desk surfaces, no wooden panels
- **NO parchment or aged paper** -- no yellowing, no foxing, no vintage book pages
- **NO glassmorphism or digital glow**
- **NO neon colors** -- accents are metallic/ink, not LED

---

## Output

Generate **one** high-fidelity mockup at **1440x900**.

Show the main workspace view with:
1. **Deep charcoal/black paper background** with cool undertones and fine grain texture
2. **Graph viewport** with ~15-20 silver, violet, and teal nodes on dark paper
3. **Left sidebar** expanded with dark graphite nav items and silver active indicators
4. **Right agent panel** in dark graphite -- NOT cream -- with violet-accented chat
5. **Bottom Cypher shell** with silver mono query on dark paper

The overall feeling: **"I'm sketching a network map in a black sketchbook at midnight, using silver and violet gel pens, and there's a warm amber presence whispering suggestions from the margin."**

Cool. Dark. Graphite. Metallic ink. No brown anywhere.
