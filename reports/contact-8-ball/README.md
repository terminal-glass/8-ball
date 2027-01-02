# Contact 8-Ball community report

**No reviewed community results have been published yet.** The existing [hardware ratings](../../docs/ratings.md) are estimates with a separate field for verified runtime evidence. This page tracks voluntarily reported outcomes.

[Get the five terminal installers](../../README.md#pick-your-download) · [How to run a check](../../install/contact-8-ball/)

The terminal tool estimates a tier before a local test unless you supply the original rating. The optional export contains grouped counts. Nothing is uploaded automatically.

## How to read the results

| Prediction | What a reply tells us | What to check |
|---|---|---|
| Jets | The model ran | Did it reply quickly? |
| Compatible | The model ran | Investigate confirmed failures first |
| Overnight | A slow reply can match the prediction | Measure speed before changing the rating |
| Heartbeat | The model ran despite uncertainty | Check available memory and the test conditions |

For the binary question “Did it run and reply?”, the analysis groups Jets and Compatible as positive predictions. Sample precision is the share of these attempts that worked. Sample recall is the share of successful attempts that had a positive prediction. Overnight and Heartbeat remain distinct ratings. People choose what to try and report. These sample metrics cannot establish population accuracy. A missing or suppressed group means there is too little information to publish.

## Prepare a public summary

Work privately outside your checkout with disjoint, reviewed inputs. Neither command publishes anything. Use a new output path. Keep app and terminal observations separate.

```sh
tool=install/contact-8-ball/contact8.py
python3 "$tool" summary "$HOME/contact-review.csv" profiles/ratings.jsonl "$HOME/app-summary.md"
python3 "$tool" combine profiles/ratings.jsonl "$HOME/terminal-summary.md" "$HOME/8ball-counts.csv"
```

- **App** accepts an aggregated CSV with the columns `version,model,ram,basis,tier,reports,worked,failed,reported_success_pct`. It uses only ratings saved at selection. It combines RAM ranges and leaves Chromebook architecture unspecified when the app did not capture it.
- **Terminal** accepts one or more private grouped exports. Add each file once after the output path. Avoid overlapping exports from the same machine. The two Chromebook architectures remain separate. The automatic short check records only confirmed replies, so its results are excluded from precision and recall.
- **Public** output includes only catalog tags and groups of at least ten reports per source, platform, model and rating. Ten reports may come from fewer than ten people. Check for repeat attempts, unusual tags, and changes that reveal small counts between releases. Use non-overlapping reporting periods. Commit only reviewed Markdown summaries alongside this page with their reporting period and a link here. Never commit raw reports, customer details, local databases or private CSVs.

Community feedback does not automatically change the catalog, existing rating rules or validated hardware evidence.
