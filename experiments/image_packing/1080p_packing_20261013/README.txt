1080p-source resolution and packing benchmark

Source: existing FC06 video zsDQ1FKTFqk, freshly downloaded YouTube format 137 (1920x1080, video-only).
Conditions: 1080p individual; 720p/480p/360p each individual, 2x2 packing, 3x3 packing.
All conditions observe the same 36 frames in one call, two repeats. Each reduced image is directly resized from 1080p with Lanczos. PNG packing preserves every tile pixel. Hard scene cuts are declared.

Run: python experiments/archive/legacy/scripts/benchmark_1080p_packing.py run --repeats 2
Summarize: python experiments/archive/legacy/scripts/benchmark_1080p_packing.py summarize
Valid cached calls are reused only if their input hashes and results validate.

summary.json/report.html: token usage, frame-action/state agreement, event recall and boundary difference to repeated 1080p model outputs.
Model agreement is NOT measured accuracy. No independent human ground truth or training exports are created. Four short windows from one video are a pilot, not a full-recipe coverage evaluation. Event recall is NOT recipe-stage recall.
Image preprocessing in the CLI, transport, and model is unmeasured; saved PNG pixel equality does not verify transmitted resolution. Token totals include prompts and CLI context. WebSocket retries are recorded; network retry time is not inference speed. Reported usage is retained exactly; potentially unreported retry usage cannot be quantified.

Additional control: 480_pack4_aligned uses the same 36 frames but keeps each nine-frame scene on its own 4+4+1 sheets. It uses 12 images rather than nine, with blank unused cells. This controls cross-scene tile placement while changing image count and padding.

Final audit verifies both event start/end scenes and evidence scenes. One 360p pack4 output passed the initial span-only validator but failed the stricter evidence audit; its original receipt is retained as receipt_before_evidence_audit.json. Failed outputs remain in token totals and are excluded from semantic agreement averages.
