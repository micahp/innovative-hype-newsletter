# The Innovative Hype collection

One collection feeds every section of the site and the newsletter. There is no
separate store per section.

| Route | Section key | What it shows |
|---|---|---|
| `/feed/` | `feed` | Posts, reposts, replies and quotes from X |
| `/watch/` | `watch` | The Screening Room: films, documentaries, channels |
| `/archive/` | `archive-books` + `archive-maps` | Both archive shelves |
| `/archive/books/` | `archive-books` | Old books and primary sources |
| `/archive/maps/` | `archive-maps` | Old maps |
| `/labs/` | `labs` | The Lab: experiments and software |
| `/goypedia/` | `goypedia` | Placeholder. Empty until its scope is defined |
| `/inbox.html` | all | **Dev only.** The editorial inbox, never deployed |

## Where items come from

- **X posts**: read straight from the corpus this repo already keeps, so there
  is nothing to import:
  `corpus/x_archive_all_tweets.json` (the official archive, to May 2026),
  `corpus/geoppls.jsonl`, `corpus/innovativehype.jsonl`, and every
  `corpus/desktop/<date>/<account>.jsonl` the home PC pushes.
- **Everything else**: `content/entries.yaml`, by hand. Its header documents
  every field.

## Nothing is public until approved

`content/decisions.jsonl` is an append-only log. The latest row per id wins,
and an item is public only when that row says `approved`. Three ways to write it:

```bash
python3 scripts/editorial.py approve x:2131837785489244442 --note "Your take, shown with the post"
python3 scripts/editorial.py approve watch:channel-5
python3 scripts/editorial.py reject  x:2131841244422979680
```

or the Approve / Reject / Reset buttons on `/inbox.html` under
`scripts/serve.py` (localhost only, so reach it over an SSH tunnel). Both
rebuild `web/collection.json` at once.

Two more guards:

- An entry whose `why` or `notes` is still placeholder copy (`why_draft: true`
  or `notes_draft: true`) does not publish even when approved. The build says so.
- An approved id that stops resolving to an item fails the build, because that
  would be published content silently disappearing.

## Build

```bash
python3 scripts/build_collection.py      # web/collection.json, web/inbox.json, newsletter picks
python3 scripts/test_collection.py       # 8 tests
```

Every run prints rows loaded per source, every drop reason with a count, and
how many feed rows had their kind decided by the archive, by a text heuristic,
or not at all.

## The newsletter

`build_collection.py` also writes `web/newsletter-picks.html` (email-safe table
HTML) and `web/newsletter-picks.md` (for Substack) from items approved in the
last 7 days (`--days N` to change). Email can't run embeds, so each item is a
preview card (YouTube thumbnail, post text, or title) that links back to the
item on the site, where the real embed lives.

## What the feed knows about reposts, replies and quotes

| Source | Reposts | Replies | Quotes |
|---|---|---|---|
| X archive (to May 2026) | yes, `is_rt` | yes, `is_reply` | no flag; show as posts |
| desktop drops, current spec | rarely: the pull drops other authors' rows | only a leading `@` | no flag |
| desktop drops, with `kind` | yes, embeds the original | yes | yes |

An archive repost carries the retweet's own id, not the original's, so the
feed shows its text with a link out rather than an embed.
`docs/TASK-desktop-pull.md` ("Kinds") now asks the home-PC pull to tag every
row with `kind`, keep reposts, and record `quoted_id`. Until that runs, recent
reposts and quotes can't reach the feed as such.

## Embeds

`embed:` on an entry takes a YouTube video, an X post or an Instagram post or
reel URL. Anything else fails the build. On the site: YouTube loads only when
the reader clicks play (from youtube-nocookie.com); X and Instagram use their
official embed scripts, loaded only on pages that have such an item.
