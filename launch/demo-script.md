# 45-second demo recording

Record a real terminal and a real browser. No edits to output, no sped-up typing of results
(speeding up waiting is fine; say so in the caption). Terminal 100×30, dark theme.

| time | on screen | caption |
|---|---|---|
| 0–4 s | `algoflight stress buggy --seeds 1000` | "A solution that passes the samples." |
| 4–11 s | the WA verdict, "shrunk 11 → 8 bytes", the 2-line input | "Five random inputs later: the smallest input that breaks it." |
| 11–15 s | `algoflight vault promote cx-001` | "Now it is a regression test, permanently." |
| 15–22 s | `algoflight benchmark naive main --seeds 1-3`, the verdict line | "Faster? By how much, and how sure?" |
| 22–32 s | `algoflight experiment evaluate v4 -m "..."` ending in "rejected" | "Every idea is an experiment. This one made things 2% worse, so it did not get in." |
| 32–41 s | browser: dashboard overview, hover the trajectory, open Compare | "The whole history, case by case." |
| 41–45 s | `algoflight context` | "And the state, small enough to hand to a colleague or an agent." |

End card: "AlgoFlight. Engineer algorithms. Measure everything." and the repository URL.

A silent dashboard walkthrough already exists at `assets/demo.gif` (recorded with
`tests/browser/record.mjs`). The terminal half still needs recording by a person.
