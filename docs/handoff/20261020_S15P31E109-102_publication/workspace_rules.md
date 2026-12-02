# Workspace instructions

## User presentation preferences

- Use Pretendard as the default font for images, websites, visualizations, documents, presentations, spreadsheets, and other visual deliverables unless the user explicitly asks for another font or an existing template requires otherwise. Apply it to Korean and Latin text, charts, annotations, and controls. Embed or bundle the font when practical so exported files retain the intended typography.

## Jira tracking and axMap coordination

- For substantive work in this workspace, assess Jira traceability at the start and record work that warrants a durable history: implementation, fixes, experiments, data preparation, research deliverables, documents, presentations, and workspace rule changes. The user has authorized creating and updating the relevant Jira work items while proceeding; do not repeatedly ask for the same authorization.
- Before starting changes, search for an unfinished issue with the same purpose, target, and iteration. Reuse that issue; create a separate Task for a genuinely new purpose or independently reviewable deliverable. Do not create one ticket per command, file read, minor checkpoint, or brief explanatory answer.
- Treat Jira identification as the work counterpart of axMap path claims: record the task key, purpose, affected paths, intended validation, and coordination dependencies at the start; claim team paths before editing, using the Jira key in the claim. Neither a Jira issue nor an axMap claim replaces the other.
- Update the same task at meaningful checkpoints and completion with actual changes, measured results, failed or interrupted attempts, scope changes, validation, limitations, artifact locations, and remaining work. Preserve previous evidence and other contributors' updates. Do not mark unfinished work complete.
- Follow the target repository's Jira conventions for issue types, hierarchy, assignee, points, and links. In S15P31E109, read [the repository instructions](S15P31E109/AGENTS.md) and [team conventions](S15P31E109/docs/team-convention.md): use ordinary Tasks under the relevant Epic and Relates links to Stories; verify the actual project metadata and user account.
- Use verified remote artifact links when available. Explicitly identify local, uncommitted, or unshared artifacts; never invent remote URLs, execution evidence, human review, or model identity. Recording work in Jira does not itself authorize Git push, merge, external messages, or paid calls outside the user's existing scope.
- If Jira or axMap is unavailable, preserve a local pending record with the purpose, intended issue, paths, and blocker; continue independent authorized work and reconcile the record when access returns. Do not override another session's claims.
- These workspace rules supplement more specific repository instructions. Preserve the user's current scope and authorization, and report what was actually recorded.

## Human-reviewed labeling inputs

- In the current cooking-video S1 work, use only existing segments whose individual human-review checkbox is explicitly set (`reviewed: true` in the exported review JSON). Read and preserve that state; do not infer it from an author's name, an overall completion flag, AI provenance, or a general answer in chat. Do not modify checkboxes to enlarge the training set.
- Keep historical AI processing metadata and current review flags distinct. Keep different authors' references separate, and avoid counting a superseded same-author export as an independent annotation. Report unchecked or ambiguous material with the exact video OID and label path so the user can inspect it.
