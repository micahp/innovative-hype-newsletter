# Innovative Hype — Circular Editorialism
Version 1 · December 2026 (working name, not a new brand name)

## Where this came from

This is not a generic Bauhaus theme. It brings together several decisions made across the Innovative Hype redesign conversations:

- The earlier ezolabs reference was about restraint, confident composition and a sense of an experimental studio, not reproducing its site.
- The December 19 explorations moved away from the tiger-like shapes and toward circles only, arranged horizontally in the hero. That constraint is now a recognizable visual vocabulary.
- The solid, saturated backgrounds in the December editorial mockup made the geometric artwork stand out. The artwork became a field of color rather than little decorative icons on an otherwise plain website.
- The publication is evolving from a newsletter and studio into an editorial home for technology, culture, research and a community of builders. Essays, AI cohorts, Wild AI Austin announcements and experiments belong in one feed.
- The earlier site valued tasteful, uncluttered software. The new system keeps that restraint in the reading experience; the art is where the expression lives.

## Core visual grammar

**Circle as an idea.** A disk can be an individual, an orbit a system, a cluster a community, intersecting circles a relationship, and concentric rings a signal. The geometry is deliberately limited; variation comes from scale, positive/negative space, rhythm, alignment and overlap. The relationship to the subject matters more than novelty.

**Color as a field.** Use uninterrupted matte blocks, not gradients, shadows, simulated paper texture or noisy imagery. The palette is drawn directly from the approved mockup: cobalt #234a9c, signal red #c74733, warm gold #e9ad35, ink #202020, paper #f1eadb. Cream and ink provide contrast. The page itself stays neutral so the illustrations pop. Dark mode changes the reading surface, never the colors of a published artwork.

**Editorial hierarchy.** A horizontal row of four cut-out disks establishes the brand at the top. A large cover announces one lead story; compact covers support the archive. Use a generous reading column, decisive headline typography, thin rules, whitespace and clear date/type metadata. The existing condensed Oswald wordmark and DM Sans text are retained; use modern system fallbacks when fonts are unavailable. Avoid ornamental labels, badges and gratuitous ornament.

**Consistent, not identical.** Essays tend toward overlap, research toward networks and signals, announcements toward clusters and rings. Seed the composition from the stable post slug so art does not change on refresh. An editor should be able to override a motif for a meaningful story. Do not put titles into the art; the headline remains selectable, accessible HTML. Keep circles intact at mobile sizes.

## Publishing and community

The website is the primary reading destination; Substack remains the newsletter distribution channel and original archive. One ordered feed contains articles, research, podcasts and announcements. Community and Labs are directories, not parallel publishing systems. The existing automated News/Brief product remains accessible but is not confused with authored editorial work. Avoid implying the Stanford course is affiliated with Innovative Hype.

Use the same artwork grammar for website cards, article covers, newsletter editions and social posts. A future export tool can emit a square or landscape version of the same composition, rather than inventing a second identity.

## Launch acceptance criteria

- The four horizontal circles and solid-color covers are recognizable without the wordmark.
- At mobile and desktop widths, navigation, title, feed filters, artwork and reading pages are usable without overflow.
- Every archived article has a stable local URL, accurate original date and source link; no generated text is presented as original writing.
- A single feed can surface an announcement alongside an essay; an unconfirmed venue/date or signup URL is not represented as confirmed.
- Existing News, Brief, podcast and newsletter destinations still work; no new external CMS or community platform is required.

## Implementation and editorial controls

Run `python3 scripts/build_editorial_site.py` to render the static publication into `web/`. Existing `corpus/substack_posts.jsonl` is the source archive; refresh manually with `python3 scripts/pull_substack.py` before rebuilding. The corpus is plain text, so historical typography, embedded audio, images and inline links are not fully preserved; each article links back to Substack. It is not a live mirror. A future migration can import the original HTML with a reviewed sanitizer.

`editorial/announcements.json` contains editable local announcements. Each has a slug, title, date, type, summary and body; set published to false for drafts. `editorial/settings.json` contains the optional cohort signup and Discord invite URLs. Until configured, the community page describes the planned initiative honestly and offers newsletter updates, rather than showing a broken signup form. The stock/crypto experiments are deliberately not implemented in this release.

The repo's existing deployment entry point is `scripts/deploy_site.sh`; it builds then copies the publication, keeping the news pipeline intact. Root-level HTML is a historical duplicate; the documented production source is `web/`.
