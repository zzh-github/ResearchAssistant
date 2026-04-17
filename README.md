# AI Research Assistant

A local Streamlit app for batch paper ingestion, PDF text extraction, OCR fallback integration, structured LLM summarization, and tabular review workflows.

## Features

- Batch upload PDF papers
- Text extraction first, OCR adapter fallback
- OpenAI-compatible summarization pipeline
- SQLite-backed history and artifact storage
- Central table view with one row per paper
- Markdown and CSV/Excel export

## Run

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

## Notes

- OCR is implemented as an adapter interface. The default adapter returns a clear fallback message unless you replace it with a real OCR backend.
- The app stores data under `data/` by default.
