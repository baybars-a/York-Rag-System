# Current client and service design

The supported web client uses the Next.js 16.2.12 App Router, React 19, Tailwind and local system fonts. Its server connects to a private FastAPI process. Only the browser origin is public to the client. Run the loopback demo using the [quickstart](../README.md).

## From a question to a saved response

1. The web proxy checks configured origin, session ownership and capacity. Missing or invalid indexes fail before streaming. The Python service pins a BM25 and Chroma pair when retrieval starts.
2. A public policy question is independent of previous turns. Unresolved references and uncertain procedures elicit a clarification. The model sees opaque passage handles and selects a structured result. It cannot author the displayed policy text.
3. The server resolves selected passages by anchor and snapshot. It joins overlapping windows on the same page, retaining adjacent conditions. An anchor identifies the selection. Half-open character offsets identify the displayed extract, which can be longer than the embedding window. Readable long tokens wrap on mobile.
4. Status updates may arrive while the model works. Only a validated final event can set answer text and sources. An answer says “Sources retrieved”. Clarifications, refusals, stopped requests and service errors have separate presentations. No displayed retrieval percentage represents confidence.
5. For an authenticated owner, both messages and the validated result are written atomically before the web proxy emits completion. A lost connection after commit may still leave a saved turn. Reopen history before retrying. Guest state is browser-only.

The remaining design review is the original proposal retained for visual context. Its framework versions, mock data, font choices, copy and screen states are superseded.

<details>
<summary>Historical design proposal</summary>

# UniQ — Product Design Review

A design review for the UniQ frontend redesign. Direction locked with the client:
**warm-editorial aesthetic**, **Next.js 15 rewrite over a thin FastAPI layer**, York
red used as a scalpel — not a highlighter. No implementation until this is approved.

> Design principle for the whole thing: **the retrieval is the product, so the
> evidence is the hero.** Every screen exists to get a grounded, cited answer in
> front of a student calmly and quickly — or to say, honestly, that the corpus
> can't answer. The UI's job is trust, not decoration.

Honest scope note: I can't render photographic imagery or image mockups in this
environment. "High-fidelity mockups" below are delivered as **precise visual specs
+ ASCII wireframes**, and become real in code during implementation. The campus
hero photo is supplied by you.

---

## 1. UX Audit — current state

| Area | Today (Streamlit) | Problem | Redesign response |
|------|-------------------|---------|-------------------|
| First impression | Dashboard-y two-panel app | Reads "internal tool," not "official York product" | Full-screen editorial landing with a calm hero |
| Language | "Debug mode", "RAG", "query rewriting" | Developer vocabulary leaks to users | Plain language; power controls behind **Advanced** |
| Empty state | Static paragraph | Blank-page anxiety, no scope teaching | Hero + 4 starter cards mapped to real policy areas |
| Trust surface | Sources in an expander | The single biggest advantage is buried | Citations become first-class **policy-record cards** |
| Confidence | Implicit | The honest-refusal behavior is invisible | Explicit calm **grounding badge** (grounded / low / no-evidence) |
| Activity | One spinner | Dead-screen feel | 3-stage retrieval choreography |
| Motion | None | Static, inert | Restrained, purposeful entrance + streaming motion |
| Identity | York-red bar | Brand present but unrefined | York red as accent; warmth + typography carry premium feel |

**Keep (do not lose in the rewrite):** the actual substance — grounded citations,
confidence gating, explainable retrieval, honest refusal. The redesign *surfaces*
these; it must not hide them behind polish.

---

## 2. Design System — foundations

**Voice:** calm, precise, institutional-but-human. Never salesy, never cutesy.
**Surface philosophy:** warm paper, thin hairlines, almost no shadow. Depth comes
from *spacing and type*, not boxes and elevation.

- **Spacing scale (4px base):** 4, 8, 12, 16, 24, 32, 48, 64, 96. Generous — the
  reading column breathes.
- **Radius:** `sm 8`, `md 12`, `lg 16`, `pill 999`. Soft, never bubbly.
- **Borders:** 1px hairline `--line`. This is the primary separator, not shadow.
- **Elevation:** one whisper shadow only, reserved for the composer and popovers:
  `0 1px 2px rgba(43,42,39,.04), 0 8px 24px rgba(43,42,39,.06)`.
- **Reading measure:** body/answer column caps at **68ch** (~720px). Non-negotiable
  for legibility of policy prose.

---

## 3. Color Palette

Warm, paper-like, low-chroma. York red is a **1–3% ink budget** — active states,
the logo, tiny highlights, and the grounded indicator. Never fills.

### Light (default)
| Token | Hex | Use |
|-------|-----|-----|
| `--bg` | `#FAF8F5` | app background (warm off-white) |
| `--surface` | `#FFFFFF` | composer, cards, drawer |
| `--surface-sunk` | `#F1EEE8` | cream — user bubble, hover fills |
| `--line` | `#E7E2D9` | hairlines |
| `--ink` | `#26241F` | primary text (warm near-black) |
| `--ink-soft` | `#6B655C` | secondary text, metadata |
| `--ink-faint` | `#9A9488` | captions, disabled |
| `--york-red` | `#E31837` | accent — active/selected/logo/highlight |
| `--york-red-ink` | `#B01228` | red text/hover on light |
| `--terracotta` | `#C0603F` | secondary warm accent, used rarely (links) |
| `--grounded` | `#4C7A54` | calm green — grounded indicator dot |
| `--caution` | `#B4832A` | amber — low-confidence / no-evidence |

### Dark
| Token | Hex | Use |
|-------|-----|-----|
| `--bg` | `#211F1B` | warm charcoal, not black |
| `--surface` | `#2A2823` | cards/composer |
| `--surface-sunk` | `#332F28` | user bubble |
| `--line` | `#3D392F` | hairlines |
| `--ink` | `#EDE8DE` | primary text |
| `--ink-soft` | `#A69F92` | secondary |
| `--york-red` | `#F0506A` | accent (lifted for contrast on dark) |
| `--grounded` | `#7FB588` | grounded dot |
| `--caution` | `#D8A84E` | caution |

**Contrast:** all text pairs meet WCAG AA (`--ink` on `--bg` ≈ 12:1; `--ink-soft`
on `--bg` ≈ 4.7:1). Red is never the only signal — states pair it with a label or
icon (colorblind-safe).

---

## 4. Typography System

Editorial pairing; the display serif is what makes it feel like a *publication*,
not an app.

- **Display — Newsreader** (serif). Hero heading, section titles, the answer's
  first line optional drop treatment. Weights 400/500/600. Tight tracking on large
  sizes (`-0.01em`).
- **Body/UI — Geist Sans**. All UI, answer prose, labels. 400/500/600.
- **Mono — JetBrains Mono**. Chunk IDs, scores, the debug panel, policy section
  numbers. 400/500.

**Type scale (px / line-height):**
| Role | Size | LH | Face/weight |
|------|------|----|-------------|
| Hero display | 44–56 (fluid) | 1.05 | Newsreader 600 |
| H1 | 32 | 1.15 | Newsreader 600 |
| H2 | 24 | 1.2 | Newsreader 600 |
| Answer body | 17 | 1.7 | Geist 400 |
| UI base | 15 | 1.5 | Geist 400/500 |
| Caption | 13 | 1.45 | Geist 400 |
| Mono/meta | 12.5 | 1.4 | JetBrains 400 |

Answer prose at **17px / 1.7** in a 68ch column is the core reading experience —
tuned for policy text, not chat one-liners.

---

## 5. Component Library (mapped to shadcn/ui)

Each is a typed React component; shadcn primitive in parentheses.

| Component | Purpose | Notes |
|-----------|---------|-------|
| `AppShell` | layout, theme provider, drawer host | server component + client islands |
| `Hero` | landing hero (photo, heading, subhead) | `next/image` for the campus photo |
| `PromptCard` (Card) | starter prompt | staggered entrance; keyboard-activable |
| `Composer` (Textarea + Button) | input | auto-grow, ⌘↵ to send, sticky bottom |
| `MessageUser` | user turn | cream bubble, right-aligned inset |
| `MessageAssistant` | answer | **no bubble**, prose on canvas, `react-markdown` |
| `RetrievalStatus` | 3-stage activity | drives off streamed events |
| `GroundingBadge` (Badge) | grounded / low / none | dot + label, calm |
| `CitationCard` (Collapsible) | one source | the signature component (see §11) |
| `CitationList` | grouped sources | slide-in stagger |
| `ConfidenceMeter` | retrieval confidence | thin bar, optional (advanced) |
| `HistoryDrawer` (Sheet) | past questions | slide-over, not a fixed sidebar |
| `SettingsSheet` (Sheet) | rewrite / details toggles | behind gear |
| `DebugPanel` (Collapsible) | explainable retrieval table | under Advanced only |
| `FeedbackControl` (Toggle group) | 👍/👎 | per answer |
| `ThemeToggle` | light/dark | respects system default |

**No duplication rule:** one `Badge`, one `Card`, one `Collapsible` primitive
themed via tokens — variants by prop, never copy-paste.

---

## 6. Motion Guidelines (Framer Motion / Motion One)

Motion is *orchestration*, not confetti. One idea: **content arrives, settling
upward into place.**

- **Easing:** `cubic-bezier(0.2, 0.8, 0.2, 1)` (Linear-esque ease-out) for entrances;
  `0.4, 0, 0.2, 1` for exits.
- **Durations:** micro 120ms (hover), standard 220ms (cards, badges), page 320ms.
- **Landing entrance:** heading fades+rises (16px, 320ms); subhead +80ms; prompt
  cards stagger 70ms each, fade + 12px rise.
- **Retrieval choreography:** the 3 stages cross-fade with a 2px indeterminate
  underline sweep — reads as "thinking," not a spinner.
- **Streaming:** tokens append; a soft caret pulse at the tail. No layout jump —
  reserve line height.
- **Citation cards:** slide in from +10px/opacity on answer completion, 70ms stagger.
- **Drawer/sheets:** 260ms slide with a backdrop fade.
- **Reduced motion:** `prefers-reduced-motion` → all transforms become instant
  opacity-only; nothing depends on motion for meaning.

---

## 7. Information Architecture

```
/                     Landing (hero + starters) → becomes the chat surface on first send
/c/[id]  (optional)   A saved conversation (if persistence is added)
—— overlays ——
HistoryDrawer         past questions (Sheet, right)
SettingsSheet         rewrite · retrieval details · theme (gear)
DebugPanel            per-answer, inline, collapsed (Advanced)
```

Single-surface model (like Claude): the landing *is* the chat once you send. No
route change required for the core loop; history and settings are overlays, never
a permanent sidebar competing with the reading column.

State: conversation in React state (`useChat` from the AI SDK); optional
`localStorage` persistence for history; theme in a cookie for no-flash SSR.

---

## 8. User Journey

**Primary — grounded answer**
1. Land → warm hero, "How can I help you navigate York University's policies?"
2. Click a starter *or* type → composer.
3. Retrieval choreography: *Searching policies → Ranking sections → Writing answer.*
4. Answer streams as prose; **Grounded · N sources** badge appears.
5. Citation cards slide in; expand one → excerpt + metadata + link.
6. Follow-up in the same thread; history quietly captured in the drawer.

**Refusal — honest boundary**
1. Ask something outside the corpus.
2. Same choreography, but the answer is a calm one-liner + **"Not covered in the
   policy corpus"** amber badge. No red alarm, no apology theatre — a clear boundary
   the user learns to trust.

---

## 9. Landing Page Design

Full-viewport, vertically centered, single column. The campus photo is atmosphere,
never a competitor.

**Hero photo treatment:** Keele campus, desaturated ~60%, gaussian blur ~6px,
darkened with a warm overlay — `linear-gradient(180deg, rgba(33,31,27,.35),
rgba(33,31,27,.55))` over a `#FAF8F5` base so text sits on ≥4.5:1 contrast. Photo
never exceeds ~35% perceived contrast; type is always legible.

```
┌────────────────────────────────────────────────────────────┐
│  ◐ York University                                    [☾]  [History] [⚙] │  ← slim, transparent top bar
│                                                              │
│                                                              │
│               (softly blurred campus photo)                  │
│                                                              │
│         How can I help you navigate York                     │  ← Newsreader, 52px
│              University's policies?                          │
│                                                              │
│      Grounded answers from official university               │  ← Geist, ink-soft
│         documentation. Always cited.                         │
│                                                              │
│   ┌──────────────┐ ┌──────────────┐                          │
│   │ Academic     │ │ Grade        │                          │  ← 4 PromptCards
│   │ accommodations│ │ appeals      │                          │     stagger in
│   └──────────────┘ └──────────────┘                          │
│   ┌──────────────┐ ┌──────────────┐                          │
│   │ Research     │ │ Employment   │                          │
│   │ ethics       │ │ policies     │                          │
│   └──────────────┘ └──────────────┘                          │
│                                                              │
│   ┌────────────────────────────────────────────────────┐    │
│   │  Ask about York's policies…                     ⌘↵ │    │  ← composer, whisper shadow
│   └────────────────────────────────────────────────────┘    │
└────────────────────────────────────────────────────────────┘
```

---

## 10. Chat Experience

```
  ┌───────────────────────────────────┐
  │ How do I appeal a grade?          │   ← MessageUser: cream bubble, inset right, max ~80%
  └───────────────────────────────────┘

  Searching policies · Ranking sections · Writing…   ← RetrievalStatus (collapses on done)

  To appeal a grade at York, you begin with an          ← MessageAssistant: NO bubble,
  informal request to the course director within         prose on canvas, 68ch,
  twenty-one days of the grade being released. If…        17px/1.7, streaming

  ● Grounded · 2 sources                                 ← GroundingBadge (green dot)

  ┌ Grade Reappraisal Principles ──────────── 94% ┐      ← CitationCard (collapsed)
  └───────────────────────────────────────────────┘
  ┌ Academic Consideration Policy ─────────── 71% ┐
  └───────────────────────────────────────────────┘

  👍  👎                                                  ← FeedbackControl
```

Assistant text uses `react-markdown` with typographic defaults (lists, bold,
inline `code` for policy IDs). Wide measure, generous paragraph spacing — it reads
like a briefing, not a chat log.

---

## 11. Citation Experience (the signature)

The one component that makes UniQ *better than a general chatbot*. Collapsed, it's
a scannable record; expanded, it's the evidence.

**Collapsed**
```
┌──────────────────────────────────────────────────────────┐
│ ● Grade Reappraisal Principles                      94%  ▸ │
│   Senate Policy · Effective 2019            grounded      │
└──────────────────────────────────────────────────────────┘
```
**Expanded**
```
┌──────────────────────────────────────────────────────────┐
│ ● Grade Reappraisal Principles                      94%  ▾ │
│   Senate Policy · Effective 2019 · §3                     │
│ ──────────────────────────────────────────────────────── │
│ "A student may request reappraisal of a final grade       │
│  within twenty-one (21) days…"                            │  ← excerpt, serif, quoted
│                                                            │
│  chunk_412 · BM25 #2 · vector #1 · cross-encoder 0.94      │  ← provenance (mono, from explain_retrieval)
│  Open source document ↗                                    │
└──────────────────────────────────────────────────────────┘
```

Anatomy: confidence chip (red ≥ threshold, slate below), document title
(Newsreader), metadata line (type · effective date · section), the grounding
excerpt (quoted serif), and — reusing your existing `explain_retrieval()` — the
per-stage provenance. This is the debug panel's substance, made beautiful and
user-facing.

---

## 12. Mobile Experience

- Single column, 16px gutters; reading measure becomes full width minus gutters.
- Composer sticky to bottom, safe-area aware; ⌘↵ becomes the send button.
- Starter cards stack 1-up, full-width.
- History + Settings are the same `Sheet`s, full-height from the right.
- Citation cards full-width; tap to expand.
- Touch targets ≥ 44px; the top bar collapses to logo + overflow.

---

## 13. Accessibility Review (WCAG 2.2 AA target)

- **Contrast:** all text ≥ 4.5:1 (large ≥ 3:1); verified for both themes; red never
  the sole state signal (dot + label).
- **Keyboard:** full loop — starters are `<button>`s, composer ⌘↵, cards expand on
  Enter/Space, drawer/sheet trap focus and restore on close, visible York-red focus
  ring (`:focus-visible`, 2px, 2px offset).
- **Screen reader:** answers in an `aria-live="polite"` region so streamed text is
  announced; badge has an `aria-label` ("Answer grounded in 2 sources"); citation
  toggles report expanded state.
- **Motion:** `prefers-reduced-motion` honored everywhere; no meaning conveyed by
  motion alone.
- **Structure:** one `<h1>` per view, ordered headings, landmark regions
  (`<main>`, `<nav>`, `<aside>` for drawer).
- **Targets & zoom:** 44px targets; layout reflows to 320px and 200% zoom.

---

## 14. Logo Concepts

Delivered as SVG in `docs/brand/` — flat, charcoal + York red, no gradients,
favicon-safe.

1. **Q-as-magnifier (chosen, built):** a charcoal lens-ring with a single red
   handle stroke. The Q's body *is* the search lens; the tail *is* the handle.
   One idea, two meanings (identity + retrieval). `uniq-icon.svg`,
   `uniq-wordmark.svg`, `uniq-favicon.svg`.
2. **Q-as-page:** the Q's counter holds a folded page corner — "policy document."
   Quieter; less distinctive at favicon size.
3. **Q-as-speech-mark:** the counter as a small speech tail — "answer." Reads more
   "chatbot," which we're deliberately *not*.
4. **Compass-Q:** a compass needle across the counter — "navigate policies." Pretty
   but busy; fails the favicon test.

Recommendation: **#1** — it survives to 16px, encodes retrieval, and the red handle
is the entire brand's red budget in a single confident stroke. Wordmark sets "UniQ"
in Newsreader beside the mark (outline glyphs to paths for production).

---

## 15. Wireframes

See the ASCII wireframes inline in §9 (landing), §10 (chat), §11 (citation),
and the mobile rules in §12. These are the layout contracts implementation follows.

---

## 16. High-fidelity mockups

Delivered as **exact visual specs** (tokens in §3–§6 + component specs in §5, §11)
rather than rendered images — I have no image rendering in this environment. In
implementation these specs become the actual coded screens, which *are* the
hi-fi artifact (and are pixel-inspectable in the browser). The one produced visual
asset is the logo set in `docs/brand/`.

---

## 17. Implementation Roadmap

Phased, each phase a safe commit, nothing user-facing broken between phases. The
existing Streamlit app stays runnable until the Next.js app reaches parity.

| Phase | Deliverable | Notes |
|------:|-------------|-------|
| **0. API** | FastAPI over the existing pipeline: `POST /chat` (SSE stream), `POST /search`, `GET /health`, plus `/evaluate` `/calibrate` for the bench UI later | reuses `RetrievalPipeline` + `generate_answer`; add token streaming to the generator |
| **1. Scaffold** | Next.js 15 App Router + TS + Tailwind + shadcn init; design tokens as CSS vars; `AppShell`, theme provider, fonts (Newsreader/Geist/JetBrains via `next/font`) | dark mode wired from day one |
| **2. Landing** | `Hero`, `PromptCard`, `Composer`; entrance motion; campus photo slot | photo supplied by you |
| **3. Chat + streaming** | `useChat` against `/chat` SSE; `MessageUser/Assistant`, `RetrievalStatus`, markdown | the core loop |
| **4. Evidence** | `CitationCard`/`List`, `GroundingBadge`, wire `explain_retrieval` provenance | the signature |
| **5. Shell & controls** | `HistoryDrawer`, `SettingsSheet`, `DebugPanel`, `FeedbackControl`, `ThemeToggle` | progressive disclosure |
| **6. Polish** | motion pass, full a11y audit (axe + keyboard), responsive/mobile, reduced-motion, favicon/OG | ship-ready |

**Proposed structure**
```
web/                      # Next.js app (new)
  app/                    # routes, layout, providers
  components/             # AppShell, Hero, Composer, message/, citation/, chrome/
  lib/                    # api client, useChat wiring, types, tokens
  public/                 # logo, campus photo, favicon
  styles/                 # globals.css (token definitions)
api/                      # FastAPI service (new)
  main.py                 # routes → src/ pipeline
src/                      # unchanged Python retrieval/eval core
```

---

### What I need from you before code
1. **Approve this direction** (or redline any section).
2. **The campus photo** (or say "placeholder" and I'll use a warm gradient block).
3. Whether to keep the Streamlit app as a `/legacy` reference or retire it once the
   Next.js app hits parity.

On approval I start at **Phase 0** (FastAPI + streaming), committing each phase.

</details>
