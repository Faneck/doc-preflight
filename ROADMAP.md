# Roadmap

The project begins with a narrow, read-only preflight workflow that can be assessed independently of any AI model.

## v0.1 (prototype)
- [x] Local DOCX/PDF candidate checks and reference DOCX structural comparison.
- [x] English and Russian UI, JSON report, CLI, synthetic examples.
- [x] Unit/integration tests and Linux browser smoke test.
- [x] Windows launch observed.
- [ ] Verify actual local Ollama inference on Windows and measure latency/memory.
- [ ] Gather feedback from initial users and track reproducible issues.

## Planned, subject to feedback
- Improve extraction and style matching; add explicit check coverage per document part.
- Expand test corpus with wholly synthetic or properly licensed fixtures, including split runs and multilingual data.
- Support optional local OCR and more privacy detectors, with manual review.
- Make the document report easier to export, understand and reproduce.
- Evaluate packaging for Windows without requiring a manual Python environment.
- Where safe, consider suggested redaction workflow with verification; no authorization-free changes to original files.

No promised dates or claim of adoption.
