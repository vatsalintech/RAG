# ENG-01: Engineering Best Practices, Code Standards, and Git Workflow
**Classification:** Internal / Engineering Staff
**Maintained By:** Architecture Review Board (ARB)
**Last Revised:** January 2024

---

## 1. Git & Branching Strategy
* **Main Branch:** Protected branch `main`. Direct pushes and force pushes are blocked.
* **Feature Branches:** Use standard naming conventions:
  * `feature/<ticket-id>-brief-description`
  * `fix/<ticket-id>-bug-summary`
  * `chore/<ticket-id>-task`
* **Pull Request Requirements:**
  * Minimum of 2 approving reviews from code owners before merge.
  * CI automated test suite, linting (Ruff/Black for Python, ESLint for TypeScript), and SonarQube quality gate must be green.
  * Squash and merge is the standard merge method to maintain a clean linear commit history.

## 2. Testing Guidelines
* Unit test coverage must exceed 80% for new code paths.
* Mock external HTTP APIs using `pytest-mock` or `responses`; never hit external network endpoints in CI pipeline unit tests.
* Integration tests must run against ephemeral Docker test containers.
