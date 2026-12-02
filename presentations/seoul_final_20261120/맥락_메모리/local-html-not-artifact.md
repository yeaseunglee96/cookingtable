---
name: local-html-not-artifact
description: "User wants design/review pages saved as local HTML files on this PC, not published as claude.ai artifact links"
metadata:
  node_type: memory
  type: feedback
  originSessionId: fc06db32-38b5-4ae7-9891-61ad13c28490
  modified: 2026-10-31T23:54:10.562Z
---

Save HTML pages (design proposals, review boards) as local files on this computer. Do not publish them as claude.ai artifact links.

**Why:** On 2026-11-01, after I published the Recipick refactor as a claude.ai artifact, the user said: "claude.ai에 링크 만들지말고 이 컴퓨터에 html로 만들어줘".

**How to apply:**
- Write the page to `C:\Users\rlead\Desktop\git\robotable_hj_workspace\design_proposals\`. This is outside the team repo, so no axMap claim is needed.
- Open it in the browser and give the user the path.
- Use the Artifact tool only if the user asks for a link.
- Related: [[recipick-design-baseline]]
