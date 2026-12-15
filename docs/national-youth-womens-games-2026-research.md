# Match Signal research dossier — National Youth Women's Football Games 2026 (U18)

**State:** in progress; tournament not ended. **Dates:** 15–19 December 2026. **Research version:** 0.1.0. **Production eligible:** no.

## Executive summary
This is a short 16-team national U18 cup, split into four groups of four. It is not a mature league with years of stable results. Only four current-cup results are safely verified by two current scoreboards. Four later Round 1 fixtures had status inconsistencies between score providers and remain unresolved in this import. They must not be treated as completed or unplayed without refreshing sources.

The strongest recent baseline is the 2026 CFA U18 Women’s Championship, which served as the qualification pathway. Shanghai won the final against Shandong on penalties after a 1–1 score through extra time. Guangdong scored 19 and conceded two in its qualifying group, then beat Hunan 5–2 and Shaanxi 4–2. Hubei finished seventh and recorded wins over Chongqing and Beijing, plus losses to Shandong and Shaanxi and a regulation draw with Sichuan. These same-year results are more relevant than 2024 tournament history, but U18 squads change quickly.

## Verified current-cup results
| Group | Match | HT | FT | Total |
|---|---|---:|---:|---:|
| A | Chongqing – Tianjin | 1–0 | 4–0 | 4 |
| A | Hubei – Beijing | 0–0 | 1–0 | 1 |
| B | Shandong – Liaoning | 1–0 | 2–0 | 2 |
| B | Jiangsu – Jiangxi | 1–0 | 3–0 | 3 |

Opening sample: 10 goals in four matches (2.50/match). This sample is far too small to infer a dependable tournament goal rate. Scores are cross-checked from [ScoreTV](https://www.scorestv.com/en/matches/2026-12-15) and [AiScore](https://www.aiscore.com/tournament--national-youth-women%27s-football-games/2jr7owirr4a1q0e). The captured [Henduoqiu schedule](https://www.henduoqiu.com/liansai/17218) displayed inconsistent scores in several rows and is not used as the score authority.

## Historical and H2H evidence
| Pair / evidence | Result | Use |
|---|---|---|
| Hubei–Chongqing, 2026 CFA qualifier | Hubei 3–1 Chongqing | Current-cohort result; one-game signal. |
| Hubei–Beijing, 2026 qualifier and this cup | Hubei 4–0 Beijing; then 1–0 | Direct evidence across two events. |
| Hubei–Shandong, 2026 qualifier | Shandong 1–0 Hubei | Supports Shandong's prior, not a reliable totals inference. |
| Hubei–Shaanxi, 2026 qualifier | Shaanxi 4–1 Hubei | Supports Shaanxi relative to Hubei. |
| Hubei–Sichuan, 2026 qualifier | 1–1 after 90 minutes; Hubei won penalties 3–2 | Goals record is 1–1; penalty shoot-out is not part of O/U. |
| Guangdong–Hunan, 2024–2026 | Hunan 3–0 in 2024; Guangdong 4–0 in 2025; Guangdong 5–2 on 29 Jun 2026 | Recent result receives more weight; older cohorts receive less. |
| Guangdong–Shaanxi, 2026 qualifier | Guangdong 4–2 | Relevant same-year meeting. |
| Shanghai–Shandong, 2026 final | 1–1 after extra time; Shanghai won shoot-out 9–8 | Shanghai champion, Shandong runner-up; penalties excluded from goals. |
| Henan–Liaoning, 2026 qualifier placement | Henan 1–0 Liaoning | Recent but single match. |
| Shanghai–Fujian, 2024 tracker H2H | Shanghai 3–0 | One old-cohort entry; very low weight. |

The first National Youth Three-ball Games women’s tournament was in 2024. Liaoning won that edition, beating Shandong 2–0 after extra time in the final. It is context only because players/cohorts are not unchanged. Sources: [Hubei government sports department](https://www.sport.gov.cn/n14471/n14488/n14525/c29754102/content.html), [Shenzhen Football Association group report](https://szfa.org.cn/h-nd-437.html), [Shenzhen Football Association quarter-final report](https://www.szfa.org.cn/h-nd-455.html), [Shanghai Observer final report](https://www.shobserver.com/sgh/detail?id=4016712), [Henan qualifier report on the State General Administration of Sport](https://www.sport.gov.cn/n14471/n14487/n14524/c29805438/content.html), and [Liaoning Sports Bureau on the 2024 final](https://tyj.ln.gov.cn/tyj/jjty/jsxx/2024112918512525764/index.shtml).

## Older league-table stats (context only; not merged into the cup)

A secondary historical China Youth Football League Women's U18 table reports the following 5-match group records. Its season label is not explicit on the provider page, so these are background only and were **not used to calculate the ratings**.

| Team | P | W-D-L | Goals for-against | Pts |
|---|---:|---:|---:|---:|
| Shanghai U18 Women | 5 | 5-0-0 | 22-2 | 15 |
| Guangdong U18 Women | 5 | 3-1-1 | 12-9 | 10 |
| Jiangsu U18 Women | 5 | 3-0-2 | 11-9 | 9 |
| Zhejiang U18 Women | 5 | 2-0-3 | 8-5 | 6 |
| Beijing U18 Women | 5 | 1-1-3 | 6-9 | 4 |
| Liaoning U18 Women | 5 | 0-0-5 | 2-27 | 0 |
| Henan U18 Women | 5 | 3-1-1 | 6-3 | 10 |
| Chongqing U18 Women | 5 | 1-1-3 | 9-12 | 4 |
| Tianjin U18 Women | 5 | 1-0-4 | 4-16 | 3 |

Source: [historical China Youth Football League U18 group table](https://data.chuqi.com/football/comp-integral/94462/?sid=54586). Do not treat this as the current cup standings or merge its goals with the verified 2026 cup sample.

## Provisional predictions
Forecasts for Rounds 2 and 3 are included in `data/national_youth_womens_games_2026_research.json` and will be reproducibly generated by `scripts/national_youth_womens_games_2026.py`. The prototype uses a hand-curated rating prior, modest first-round result updates, and independent Poisson score probabilities. It is not calibrated or tested out-of-sample.

Current strongest prototype leans:
- **17 Dec:** Shanghai over Henan (away-win probability around 64%); O2.5 probability around 57%.
- **17 Dec:** Hubei over Tianjin (away-win probability around 66%); O2.5 probability around 59%.
- **17 Dec:** Shandong over Jiangxi (away-win probability around 70%); O2.5 probability around 61%.
- **19 Dec:** Shanghai over Zhejiang (home-win probability around 57%); totals remain a pass.
- Most other winner and O/U calls remain **PASS** under the model’s thresholds.

These are LOW-confidence research projections, not verified betting recommendations. No odds are imported; market probability, price edge and value cannot be computed. Every projection has `publish_as_match_signal: false`.

## Data and release safeguards
- This branch adds an isolated research dataset only. It does not change production prediction feeds or frontend behavior.
- Do not append youth results directly to `data/football_team_history.json` before competition/cohort identity checks, source reconciliation, and validation.
- Exclude penalty shoot-outs from match goals.
- Refresh four unresolved Round 1 fixture statuses before updating Round 2.
- Before any promotion to production: validate team mapping and source history, run chronological walk-forward tests on results that pre-date the prediction cutoff, calibrate probabilities, benchmark against available market odds, and verify live behavior on Cloudflare Pages.
- Current outcome: **research only, no published signals**.

## Sources
See the `sources` array in the dataset for each URL, provenance tier and exactly which facts it supports.
