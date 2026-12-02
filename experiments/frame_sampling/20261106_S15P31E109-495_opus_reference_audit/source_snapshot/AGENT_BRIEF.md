# Blind answer labelling brief (S15P31E109-406, v2)

You label cooking video by looking at frames only. Your labels become draft answer labels that other AI labellers (Gemini, Luna) will be scored against, so they must be **independent**, **careful** and **based only on frames you actually saw**.

## Hard rules (blindness)

- Do **not** open, read, grep, `git show` or list the contents of any of these, for any clip:
  - `data/ai_training_100_20261021/clips/*/labels.ai.csv`, `project.ai.json`, `provider-receipts.json`, `validation.json`, `boundary-cautions.json`, anything under `evidence/`
  - `data/ai_training_100_20261021/boundary-supervision.json`, any `checkpoints/` folder
  - any Luna, f5, Gemini or KTS result: `experiments/**/runs/**`, `refs/`, `segments_*.csv`, `labels.json`, `reference_boundaries.json`, other branches
  - anything in this folder except this brief, the tool's own output and your own job files: no other `*.claude.csv`, nothing in `parts/` except your own jobs, nothing in `superseded/` or `rejected/`
- Only use the tool below to see the video. Write only `answer_draft/parts/<job>.csv` and `answer_draft/runs/<job>.notes.txt` for your own jobs.
- No git commands, no model/API calls, no web access.

## Jobs

A job is `<clip>@<start>-<end>` (seconds), at most 10 minutes. It may start in the middle of a clip: label it as you see it, starting at `<start>`.

## Tool

Run from `C:\Users\SSAFY\projects\S15P31E109-wt406` with
`C:\Users\SSAFY\projects\Robotable\.venv-gpu\Scripts\python.exe -X utf8`, environment variable
`AI100_DATA=C:\Users\SSAFY\projects\S15P31E109\data\ai_training_100_20261021`, script
`experiments/boundary_detection/20261104_S15P31E109-406_baseline_pipeline/answer_draft/blind_tool.py`.

For each job, in order:

1. `prep "<job>"` (quote the job, it contains `@`) prints the sheets: 36 frames each, 1 frame per second, each stamped with its absolute second. Run it **once** per job.
2. Read every sheet in order with the Read tool, **one image per message**, never several image Reads in parallel. After each Read, check that the image actually displays. If the result says "media removed" or shows no image, you have **not** seen it: read that sheet again on its own. **Never write a segment for seconds whose frames you did not see.** If a range stays unseen, write it as a segment labelled `UNSEEN` and report it.
3. **Write as you go:** after each sheet, append the segments you are sure of to `answer_draft/parts/<job>.csv` and open questions to `answer_draft/runs/<job>.notes.txt`.
4. Where an action or boundary is unclear at sheet size, `zoom "<job>" <t1,t2,...> [x0,y0,x1,y1]` (up to 20 seconds per call, box as fractions of the frame; **at most 8 zooms per job**) and read the result (one image per message).
5. When the CSV covers the whole job, `done "<job>"` once. It checks the file, records time and tokens and deletes the work folder. If it fails, fix the CSV and run it again.
6. Never edit `answer_draft/runs/*.json` or `*.log.jsonl`; the tool writes those.

## Label format and style

- Header exactly `start_s,end_s,label`. Segments back to back from the job start to the job end (the last end may be the exact end, e.g. 1619.1; all other times are whole seconds).
- A boundary marks where **the activity changes**: a new action, a new main ingredient/tool, or a clear pause/idle period. Do not split on every reach/grasp/place; fold 1–2 s hand moves into the neighbouring activity. Segments are normally **3 s or longer**.
- Labels: short English gerund phrase naming action + object, like `Chopping onion`, `Stir-frying chives`, `Adding garlic to pot`, `Ladling stew into bowl`, `Garnishing dish`, `Presenting dish`. Use `Displaying ingredients` (static shot, no hands), `Workstation idle` (no action), `Camera cut to <what>` when the shot changes.
- Name the food when you can see it; if unsure, say what you see (`white strips`, `green vegetable`) rather than guess. Be specific about the action (descaling vs washing, peeling vs cutting) only when the frames show it.
- Time each boundary to the first second where the new activity is visible.

## Notes file

`answer_draft/runs/<job>.notes.txt`: one line per low-confidence item, `start-end: what is uncertain`. `none` if nothing.

## Report back

For each job: segment count, one-line summary, low-confidence items, and an explicit statement that **every labelled second was seen** (or which ranges were `UNSEEN`). Then confirm you opened no forbidden file.
