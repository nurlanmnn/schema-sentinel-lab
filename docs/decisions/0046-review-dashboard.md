# 0046: Review dashboard with a decision per language

Date: 2026-12-25. Status: accepted by Nurlan.

The exported review page (0008) shows one whole patch and downloads one decision file. The
proposal asks for a web dashboard with approve and reject per runtime, and for human review time.

## Decision

- Add `dashboard/`: a FastAPI server and a React page built with Vite.
- Record approve or reject for each language. All three approvals are needed. One rejection rejects.
- Reuse `patchgen/review.py verify` as the integrity check instead of writing a second one. Keep the
  exported page, because it works without Node.js or extra packages.
- Listen on 127.0.0.1 only. Refuse other host names and writes sent by other sites.
- Never apply or merge a patch.

## Consequences

- Reviewers need the packages in `dashboard/requirements.txt` and Node.js to build the page.
- Decisions are still self-reported. This is not an approval system with accounts.
- Review time is measured from page activity. A real human timing study has not been run.
