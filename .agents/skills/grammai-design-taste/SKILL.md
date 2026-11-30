---
name: grammai-design-taste
description: Designs and reviews GrammAI desktop UI. Use for mockups, color and typography changes, Qt layouts, navigation, and visual checks before packaging.
---

# GrammAI design taste

1. Capture the current Windows screen and identify the learner's next action. Judge the hierarchy before changing the palette. Use the latest approved mock as the reference for existing work.
2. Make that action easy to find. Use typography, spacing, alignment, and grouping. Reuse the compact sidebar, outline icons, and shared theme tokens. Keep panels, badges, and illustrations only where they help someone understand or act.
3. Keep mint as the app's recognizable accent. Start with neutral reading surfaces and spend stronger color on the primary action and meaningful states. Pair color with a label or shape. Check text and control contrast in both themes.
4. For substantial visual changes, show current and proposed screens with the same content, state, and window size. Show both themes for a color change. Follow the user's preview approval before implementing the chosen direction.
5. Inspect the actual Qt window beside the approved mock before packaging. Check 125% Windows display scaling, narrow layouts, long study text, and relevant empty, focus, selected, and disabled states. Fix visible mismatches and report deliberate differences.

For Practice, check whether Start speaking is the first action you notice and whether the progress summary is close enough to be useful. Avoid using different decorative colors for Today, Speak, and Review cards as a shortcut for hierarchy.

Design critique reference: https://github.com/Leonxlnx/taste-skill/blob/main/skills/taste-skill/references/app-screens.md

## Design system references

Use VoltAgent's awesome-design-md as a reference library for design decisions. Start with Notion for warm reading surfaces and Linear for compact navigation and clear control hierarchy. For Practice, apply those ideas to one visible next action and a consistent location for progress and review controls. Keep GrammAI's mint accent and native Qt behavior.

- Catalog: https://github.com/voltagent/awesome-design-md
- Notion analysis: https://getdesign.md/notion/design-md
- Linear analysis: https://getdesign.md/linear.app/design-md
