# DocPreflight

**Local-first document privacy and formatting preflight.**  |  [Русский](README.ru.md)  |  MIT license


Local document preflight for Word and PDF. Check for possible unintended disclosure and basic template differences before sharing a file, without uploading it to an external service.

## Preview

![DocPreflight in a local browser, auditing synthetic sample and reference documents](docs/demo.png)

The preview shows actual deterministic results for the included synthetic files (six privacy and two format candidates).

## Quick start (Windows)

1. Install Python 3.11 or newer from https://www.python.org/downloads/ if necessary. Enable the Python launcher.
2. Extract the project ZIP. Double-click `setup-windows.bat` once; this creates a virtual environment and downloads the pinned PDF reader dependency. No administrator access needed.
3. Double-click `start-windows.bat`. The app opens in your browser on a random loopback port (127.0.0.1). Keep its terminal open. Ctrl+C stops it.
4. Select `examples/sample.docx` and `examples/reference.docx`; click Run local check. The fixtures are synthetic and intentionally contain review candidates. Also try `examples/sample.pdf`.
5. Select English or Русский. Download the JSON report if needed.

Linux/macOS:
```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m docpreflight
```

CLI (machine-readable JSON):
```sh
python -m docpreflight inspect examples/sample.docx --template examples/reference.docx
python -m docpreflight inspect examples/sample.pdf
```

## Optional AI (actual local model, not required for deterministic checks)

Install [Ollama](https://ollama.com/download) and follow its [local-only guidance](https://docs.ollama.com/faq) to disable cloud features. Restart Ollama after changing its configuration, verify cloud disabled in its logs. For example, on Windows use Ollama's settings or set `OLLAMA_NO_CLOUD=1` for the process that runs Ollama. On first setup, an internet connection is required to download the runtime and model.

```powershell
ollama pull qwen3:4b
ollama list
```

In DocPreflight, after scanning, enter an installed model tag (e.g. `qwen3:4b`), opt in to the local excerpt review, then click Review text with local AI. The app talks only to 127.0.0.1:11434 and rejects recognizable cloud tags and remote-model records. Ollama must itself be configured for local-only inference; the app cannot attest to every custom model or runtime. The first 4,000 extracted characters are reviewed, not the whole document. No model tools, shell commands, or autonomous actions. The request asks the runtime to unload immediately after it finishes (`keep_alive: 0`). No wake word or background GPU use.

A 4B model is a reasonable starting point on modest hardware. See [model sizes](https://ollama.com/library/qwen3) and [GPU compatibility](https://docs.ollama.com/gpu). Python-only inspection works without a discrete GPU.

## What is checked

- DOCX: candidate emails, telephone numbers and IBAN-like patterns; comments, tracked changes, explicit hidden text, selected metadata fields, external relationships, embedded objects. Text can span Word runs. Direct font/size and paragraph-property differences; declared paragraph style, some section differences and missing TOC field compared with a reference DOCX.
- PDF: extractable-text candidates, selected metadata, annotations and links, detectable attachments/active-action structures. Encrypted PDFs are refused, blank/scanned pages are flagged. No OCR.
- The report lists counts/locations rather than matched personal values. AI suggestions are advisory and may still quote sensitive information; review any exported report before sharing. Neither original nor reference is modified.

## Security / limitations

The server binds only to 127.0.0.1, rejects nonlocal Host, requires same-origin POST and a per-launch token, uses restrictive CSP, and does not persist uploads. It is not a network service, and must not be exposed via port forwarding. It serves only a fixed set of application files. The browser and local model runtime are independently managed software. Only use trusted documents. Parser limits: 16 MiB per file, 100 PDF pages, bounded Word XML; a compressed complex PDF can still consume resources; do not treat this prototype as a sandbox.

There is no OCR, full Word layout renderer, complete inherited styling resolver, complete personal-data recognizer, automatic redaction, or guarantee a document is safe to share. Links/annotations and metadata are flagged rather than fully examined. Compare explicitly declared properties with a human-approved template; a mismatch can be intentional. The program does not use company-specific rules or real company documents.

## Verification

Run the standard-library tests:
```sh
python -m unittest discover -s tests -v
```
For the optional browser smoke test, install Playwright separately and supply a Chromium executable via CHROMIUM. It exercises two file formats, reference comparison, language selection, report export, no external browser requests, unchanged originals, and the explicit AI flow against a simulated local Ollama endpoint.
Actual model inference and the Windows start scripts need a real Windows/Ollama installation for final acceptance. The prototype was tested on Linux.

## Project status

Version 0.1 is an early prototype. Windows launch and Linux browser flow have been checked; real Ollama inference remains to be verified. No established adoption metrics yet. Feedback and synthetic/non-confidential reproducible examples are welcome. See [roadmap](ROADMAP.md), [contributing](CONTRIBUTING.md) and [security](SECURITY.md).
