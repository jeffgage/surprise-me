# Practices

Which project-skeleton practices this project has adopted, declined, or
couldn't enable, and why. The adopt skill appends a row for each change;
`.copier-answers.yml` holds the switches themselves.

| Date | Practice | Action | Reason |
|---|---|---|---|
| — | Level 0 | rendered from project-skeleton | every project starts here |
| 2026-12-05 | Dependabot alerts and security fixes | enabled | available on every plan |
| 2026-12-05 | secret scanning and push protection | unavailable | private personal repo. Closes when the repo goes public: scan the full history first (for example with gitleaks), then turn both on |
| 2026-12-17 | secret scanning and push protection | history scanned | gitleaks 8.30.1 over every commit on every ref, pull request heads included: no leaks. Still to do once the repo is public: turn both on |
| 2026-12-17 | secret scanning and push protection | enabled | the repo went public today, which made both available; GitHub reported no alerts after the first scan |
