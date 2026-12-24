# Innovative Hype • Visual identity

Edition 02 / December 2026

Innovative Hype publishes original work, builds software and brings people together in Texas. A reader should recognize the same people behind a research article, a Wild AI Austin poster and a Studio proposal. The common elements are the lowercase signature, horizontal circles, warm paper, heavy type and a single clear action.

## 01 / What makes this ours

The early studio work gave us a restrained grid. The publication added a reason to break it. A face, a solid ink field or a row of discs can occupy half the page while the words stay simple. Swiss editorial grids organize the information. Bauhaus geometry gives it rhythm. Screenprinted portraits connect the technology to the person using it. Fine concentric rings recall scientific illustrations and suggest a question under investigation.

For “Can AI remember a correction?” the discs pass across the eye and ear. On the audit page those same discs become a sequence of overlapping states. Start each new illustration by deciding what the circles express.

## 02 / Signature

Use the supplied web/assets/mark.webp on paper. It includes the exact lowercase lettering and three touching discs. Preserve the 370 × 44 proportions. At the 1,122 px reference width the lockup starts 31 px from the left, the discs measure about 24 px across and the clear space above and below is half a disc. Leave at least half a disc between the mark and the Studio suffix. Keep “/ studio” in lighter type outside the artwork. Link the signature to the publication and give it the accessible name “innovative hype”.

Keep the order red, yellow, blue. The three-disc icon in web/assets/dots.svg works at favicon scale. Use the complete wordmark on a first introduction. Never stretch it, retype it, rotate the discs vertically or enlarge the raster master for print. For large print commissions, redraw the lettering as vectors and compare it directly with the master.

## 03 / Color and surface

| Ink | Screen value | Job |
| --- | --- | --- |
| Paper | #FCF5E6 | Reading surface and negative space |
| Black | #070605 | Titles, rules, buttons, body |
| Vermilion | #ED1606 | First disc, event marker and overprint |
| Yellow | #FFCE00 | Second disc, cohort marker and portrait field |
| Cobalt | #001BD8 | Last disc, research links, Studio and audit strip |
| White | #FFFFFF | Type reversed out of cobalt or black |

Use the CSS variables in web/assets/identity.css as the screen master. The WebP artwork varies naturally around these values. The small red label uses the darker #CF1304 on paper. Keep text black over yellow. Pair color with a visible label. Use a quiet paper tile behind the page. Reserve visible grain for the artwork. Proof print inks on the actual paper stock before committing to a run.

## 04 / Type and grid

| Role | Specification at 1,122 px |
| --- | --- |
| Editorial headline | Inter 900, 85 px, 71 px leading, −0.048 em tracking |
| Studio headline | Inter 900, 97 px, 81 px leading, −0.048 em tracking |
| Navigation | Inter 700, 17 px |
| Section label | Courier New Bold or monospace, uppercase, 18–19 px, +0.055 em tracking |
| Long reading | Arial, 19 px with 1.75 line height, 760 px maximum column |
| Actions | Inter 700, 22–25 px, square black button or strong underline |

The supplied Inter Latin webfonts ship locally under the accompanying Open Font License. The headline sizes reproduce the visual weight of the reference using live text. Hand-break short display titles at natural pauses. The current headline has individual width adjustments for its three lines. Retune those when the words change. Never squeeze ordinary paragraphs. Keep visible gaps between words, especially at small sizes.

Use 22 px rule insets and 28–34 px text insets. The two desktop mastheads are about 70–74 px tall. Use single 1 px black rules, square corners and no floating shadows. Give the hero room to dominate. Retain the generous blank area under the article link.

## 05 / Repeatable artwork

**Portrait recipe.** Start with a permitted high-contrast side profile. Set it on flat yellow, facing the headline. Crop the top and neck deliberately. Convert the portrait to black grain with visible highlights. Overprint alternating red and cobalt discs at eye height. Let intersections darken. Add three to five offset hairline rings. Keep type out of the image. Export a 640 × 413 WebP or a 2× master with that aspect ratio.

**Studio recipe.** Use a 1,122 × 390 cobalt field. Reserve the left 48% for copy. Arrange four overlapping paper, red, yellow and black discs along one axis. Clip the last disc at the right edge. Center thin white rings behind them. On mobile, move the graphic below the text and recrop from a separate landscape master. Preserve circular geometry.

**Commissioning prompt.** “Independent Texas technology journal, two-color screenprinted halftone portrait of [subject] in profile facing left, yellow ground, horizontal red and cobalt translucent ink circles across [feature], visible ink overlap, fine offset concentric black rings, tightly cropped editorial print, no typography, no gradients, no mockup frame.” Replace the bracketed terms and select the image that best explains the story. Apply all lettering separately.

## 06 / Applications

- **Publication.** Pair a specific question with one image. At desktop widths use a 41/59 split. Place one full-width cobalt invitation immediately below the feature, then two ruled community notices and the filterable journal. Keep publication and commercial links clearly labeled.
- **Studio.** Lead with the offer and a short customer problem. Use three ruled columns for scope, turnaround and price. Follow with one black action and an underlined sample. Mark illustrative results as examples.
- **Research report.** Use an issue number, one question and one primary figure. State whether the work is a protocol, an illustration or measured evidence. Keep charts clean and label the units.
- **Event poster.** On a 1080 × 1350 canvas use 54 px margins, a single circle composition, large event name, date and place, and one registration link. Omit unconfirmed information. For a cohort, use yellow as the marker. Use red for a live meetup.
- **Social card.** Use a 1200 × 630 crop. Keep the signature and title within a 60 px inset. Limit the headline to three short lines. Check at thumbnail size.

## 07 / Review before release

Compare against the selected reference at 1,122 px. Check at 320, 390, 760, 761, 1,440 and 1,920 px. At 760 and below, move navigation under the signature, stack editorial art below the question, stack the notices and retain all three offer terms. Check visible focus, text selection, word spacing, dark reading mode, links and the smallest price row. Use CSS arrows to avoid emoji substitution.

The canonical sources are editorial/front.html, scripts/build_editorial_site.py, web/assets/identity.css and studio/index.html. Regenerate pages with the build scripts. Changes made only to generated HTML will disappear on the next build.
