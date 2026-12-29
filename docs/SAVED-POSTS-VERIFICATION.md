# Server verification for the December 29 saved posts

Branch `feat/saved-posts-source-ranking` starts at main `3655ac46`. No deploy, merge or cron changes until the evidence below is reviewed. Use isolated copies of state. Do not run the production wrapper in a worktree if it hardcodes live paths.

## 1. Establish the control

From the repository root, check local instructions and the current cron wrapper. Confirm which checkout feeds the site and which interpreter runs the jobs. Check for local changes, unpublished server fixes and drift from main. Stop on conflicts and report them. Keep all run logs outside the repo.

```bash
git fetch origin main feat/saved-posts-source-ranking
git diff --stat origin/main...origin/feat/saved-posts-source-ranking
work=$(mktemp -d)
git worktree add --detach "$work/control" origin/main
git worktree add --detach "$work/candidate" origin/feat/saved-posts-source-ranking
py=/usr/local/lib/hermes-agent/venv/bin/python3
"$py" -c 'import feedparser, numpy, trafilatura'
cp web/articles.json "$work/before.json"
cp web/brief-cards.json "$work/before-brief.json"
```

Check that both JSON files are the same edition. Seed both worktrees with identical copies of the current pool, brief, ignored desk state, corpus and embedding caches. Inspect symlinks first. No shared writable targets, public web root, external publishing or notifications. Record both git SHAs, file checksums, baseline feed failures and headline order. Read NEWS-ENGINE-SPEC.md, README.md and the newest context and gate reports. Run existing checks on the control too.

## 2. Separate scoring changes from collection

```bash
cd "$work/candidate"
"$py" scripts/test_saved_posts.py
"$py" scripts/saved_posts.py "$work/before.json" --brief "$work/before-brief.json" > "$work/replay.json"
```

The report compares the stored ranks with candidate scoring at the same UTC instant. It never refetches articles. Only the observed column measures actual Brief paragraphs. The 34 cases use recording number and approximate seconds, in chronological recording order. An anchor is a search lead. The second pattern has to occur in the same article including publisher metadata. Read the linked report before crediting it. In particular check for stale claims, satire, source-only matches and unrelated articles. Counts are not accuracy or recall. Exclude ambiguous flashes, including H-E-B and the unidentifiable highway project. Keep the benchmark out of production scoring.

If the Dec 29 12:21:51 UTC 2,737-row pool is archived, replay that too. Expected Kings raw score order 909 to 7, selected slot 5. Sheppard's ACC record should not earn a commitment bonus without the decision. Check the five Austin personal-name false positives and five real Austin headlines. Compare the actual first five separately from all seven. Reject a gain that comes only from displaying two more items.

## 3. Rehearse the entire job

Run each stage independently in both isolated roots. Keep stdout, stderr, elapsed time and exit status for each. Run the second refresh with the first refresh's candidate state. Confirm the real cron timeout and cost budget for the desk first.

```bash
for variant in control candidate; do
  (
    cd "$work/$variant" || exit 1
    for stage in feed_aggregator brief narrative_desk acceptance_fixture gates test_type_gate; do
      log="$work/$variant-$stage.log"
      /usr/bin/time -p "$py" "scripts/$stage.py" >"$log" 2>&1
      printf '%s %s %s\n' "$variant" "$stage" "$?" >>"$work/status"
    done
  )
done
cd "$work/candidate"
"$py" scripts/saved_posts.py web/articles.json --brief web/brief-cards.json > "$work/after.json"
```

Stop downstream evaluation if an upstream stage used stale artifacts. Check run IDs, actual input/output timestamps, latest symlink, angle filtering, surviving cards and source citations. Inspect the real cron wrapper in an isolated environment with all paths redirected. Confirm it propagates errors and does not publish a partial edition. Never waive G7. Separate pre-existing reds from regressions.

## 4. Verify sources and user-visible output

- Expect 91 configurations and health records, with 25 new sources. Compare successful routes, failure strings, latest publication times, retained versus fresh articles, unique links and duplicates per outlet. A discovery route provides a headline and link. It does not restore full RSS text. Open a sample of redirects for every recovered outlet and check publisher, section, date and final article. Meta's recovery uses its corporate newsroom. HN specialty searches are partial. Check duplicate source attribution across beats.
- Confirm all 18 original failures independently against the baseline metadata. Require two consecutive clean runs, zero missing named feeds, and no regression on previously working sources. Test timeout, invalid XML, stale entries, future dates, empty response, 429 and failed fallback. Require logged failures, no false successes, no publishing over the last good edition on total outage, and successful recovery next run.
- Investigate the Comptroller bond request, Heisman grants, Kodiak I-45 delivery and proposed TSMC development. Confirm details with primary records. Check nonprofit filings in ProPublica Nonprofit Explorer manually. Do not describe a request as a sale, a proposal as completed or a charity grant as a direct military payment. Check publication cutoff. Verify that cards are supported by the underlying articles, especially headline-only sources.
- Run the browser check with a separate Playwright environment if necessary. It intercepts requests and serves local files. Then open the staged site on desktop and phone. Check all categories, top links, timestamps, no hidden first card, no duplicates in Top News, wrapping, safe text, no clipped content and correct Brief source links.

```bash
python3 scripts/check_news_page.py web/articles.json --brief web/brief-cards.json
```

Return logs, before/after tables, displaced headlines, all unresolved source failures, two browser screenshots and a merge recommendation. Keep the next 20 saves out of tuning. Measure event capture, specific angle, first five, first seven and Brief separately. Do not merge with unverified gates, unsupported promotions or a runtime regression. After any later authorized deployment, verify the public JSON, page and next two scheduled editions. If it regresses, restore the prior release and matched web/state snapshot together.

## Local rehearsal and limits

The Dec 29 morning edition produced one paired candidate. On the afternoon refresh with 3,350 rows, 1,931 carried over, five cases had paired candidates. The strongest matching headlines involved the Kings, Texas bonds, Heisman grants, College Station TSMC news and Kodiak. A match is only a lead. The city source label supplies the location for some TSMC hits.

With a two-point boost the Kings were #90 in the original pool and #183 in the expanded pool. At 3.5 points the Kings reached slot 6 in the expanded pool but the bond story was excluded by the two-business cap. The candidate instead assigns these paired signals the existing maximum pillar fit of 4.5, without stacking on top of other pillars. The expanded replay put the bond story in slot 2 and Kings in slot 5. This displaced Nvidia investment and Texas privacy settlement coverage from the seven. Check the tradeoff. The same cases informed tuning. They cannot prove generalization.

One full refresh succeeded for 90 of 91 configured feeds, including the original 18 failures. The NYT Business alternate was added subsequently. The final ranking was replayed from the collected rows. The local environment lacked trafilatura, the deployed desk, the private scheduler and its run history. Browser checks used local HTML and JSON. Do not infer a production pass.
