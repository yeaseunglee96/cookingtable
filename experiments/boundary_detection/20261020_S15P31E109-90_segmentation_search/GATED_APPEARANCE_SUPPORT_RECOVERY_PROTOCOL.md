# W59 support diagnostic UTF-8 recovery

The first actual diagnostic at sourceaf6df1a3 failed before constructing the query archive or writing any diagnostic output. query_score_archive.py uses the process default text encoding;the caller did not set PYTHONUTF8,so Windows cp949 rejected an existing UTF-8 protocol. Preserve pipeline_receipts/20261021_w59_support_v1.json and both closed logs. This was a diagnostic launch environment failure,not a detector failure or an adverse accuracy result.

Use an explicitly separate v2 output and source. Invoke Python with-Xutf8 and inherited PYTHONUTF8=1. The published data and frozen dependencies used by the live W60 detector remain unchanged. All scientific calculations and expected1676/384scope remain those of the original support protocol. No overwritten/restarted detector or v1 diagnostic,no new model/head/API. Bind the preserved failure receipt in v2 evidence.
