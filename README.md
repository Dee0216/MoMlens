# MoMLens – Semantic Search for Minutes of Meetings

**MoMLens** is a Django-based application that makes meeting documentation easier to manage and search. Upload PDF Minutes of Meetings (MoM), organise them by meeting, and retrieve relevant information using natural-language queries.

Instead of manually browsing through multiple meeting documents, MoMLens uses semantic search to find relevant passages across all uploaded meetings or within a selected meeting.

## Features

- **Meeting Management:** Create and organise meetings, with automatic reuse of existing meeting names.
- **PDF Upload:** Upload multiple meeting documents with file validation and duplicate detection.
- **Text Extraction:** Extract text from PDFs using PyMuPDF, with OCR support for scanned pages.
- **OCR Support:** Uses Tesseract when available, with RapidOCR as a fallback.
- **Semantic Search:** Find relevant meeting information using natural-language queries.
- **Meeting-Specific Search:** Search across all meetings or filter results to a particular meeting.
- **Page-Level Results:** Retrieve relevant passages with their corresponding document and page numbers.
- **Offline Model Support:** Run embeddings using a locally stored model without requiring internet access after setup.

## Tech Stack

| Component | Technology |
|---|---|
| Backend | Python, Django |
| PDF Processing | PyMuPDF |
| OCR | Tesseract, RapidOCR |
| Embeddings | Sentence Transformers |
| Embedding Model | all-MiniLM-L6-v2 |
| Vector Database | ChromaDB |
| Similarity Search | Cosine Similarity |
| Database | Django-supported database |

## Getting Started

### Prerequisites

- Python 3.10–3.12
- pip
- Internet connection for the initial embedding model download

### Installation

**1. Clone the repository**

```bash
git clone <your-repository-url>
cd MoMLens
```

**2. Create and activate a virtual environment**

```bash
python -m venv .venv
```

Windows:
```bash
.venv\Scripts\activate
```

Linux/macOS:
```bash
source .venv/bin/activate
```

**3. Install dependencies**

```bash
pip install -r requirements.txt
```

**4. Apply database migrations**

```bash
python manage.py migrate
```

**5. Start the development server**

```bash
python manage.py runserver
```

Open the application at:

http://127.0.0.1:8000/

> **Note:** The embedding model is downloaded during the first upload or search. For offline environments, copy the model folder to the machine and configure `MOMLENS_MODEL` to point to its local path.

## How It Works

MoMLens follows a five-step document processing and retrieval pipeline.

### 1. Upload Documents
- Select an existing meeting or create a new one.
- Meeting names are matched case-insensitively.
- Validate PDF headers, file sizes and duplicate uploads within a meeting.

### 2. Extract Text
- PyMuPDF extracts text from individual PDF pages.
- Pages containing insufficient text are processed using OCR.
- Tesseract is used when installed; otherwise, RapidOCR is used.

### 3. Split into Chunks
- Extracted text is divided into passages of approximately 900 characters.
- A small overlap between passages helps preserve context.
- Chunks never cross page boundaries, ensuring accurate page references.

### 4. Generate Embeddings and Index
- The `all-MiniLM-L6-v2` model converts text passages into vector embeddings.
- ChromaDB stores the embeddings along with metadata:
  - `document_id`
  - `meeting_id`
  - `page`

### 5. Semantic Search
- User queries are converted into embeddings using the same model.
- ChromaDB retrieves relevant passages based on cosine similarity.
- Meeting-specific searches apply a `meeting_id` filter.
- Only the best matching passage per page is returned.
- Results below the configured similarity threshold are discarded.

**Meeting identification:** Search filters use unique meeting IDs rather than meeting names. Renaming a meeting therefore does not affect its indexed documents.

## Configuration

MoMLens supports environment-based configuration.

| Environment Variable | Default | Description |
|---|---|---|
| `MOMLENS_DEBUG` | `1` | Set to `0` for deployment |
| `MOMLENS_SECRET_KEY` | None | Required when debug is disabled |
| `MOMLENS_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated allowed hosts |
| `MOMLENS_DATA_DIR` | `./data` | Stores the database, PDFs and ChromaDB index |
| `MOMLENS_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Embedding model name or local path |
| `MOMLENS_MAX_UPLOAD_MB` | `50` | Maximum upload size per file |
| `MOMLENS_MIN_SIMILARITY` | `0.25` | Minimum similarity score for search results |

## Running Tests

Execute the Django test suite using:

```bash
python manage.py test
```

The test suite covers:

- Text chunking and excerpt highlighting.
- Meeting creation and reuse.
- Duplicate and invalid PDF uploads.
- OCR processing paths.
- Cleanup after upload failures.
- Meeting-scoped semantic search.
- Meeting deletion.

The vector index is mocked during testing, so tests can run without downloading the embedding model.

## Known Limitations

- **Synchronous Processing:** PDF uploads are processed within the request. Large scanned documents may take a minute or longer.
- **No Authentication:** The application currently does not include user login or access control. It is intended for internal networks or deployment behind organisational authentication.
- **Semantic Search Only:** Exact identifiers, such as part numbers, may not always rank highly. A hybrid keyword and semantic search approach could improve these results.

## Future Improvements

- Background PDF processing for large documents.
- Keyword and semantic hybrid search.
- User authentication and role-based access.
- Improved search ranking and filtering.
- Support for additional document formats.