# OportunIA

**A local-first tool for independent suppliers deciding which Chilean public contracts to pursue.**

[Guía en español](README.es.md) · [Windows setup](#windows-setup) · [Architecture](#architecture) · [Tests](#tests)

I built OportunIA to answer a practical question as an independent IT professional in Chile. Which opportunities can I deliver with my skills, equipment, and available cash?

A listing for computer support might require a few hours of remote work or the purchase of replacement hardware before the buyer pays. Both match the same keywords. OportunIA brings the technical requirements, upfront costs, eligibility checks, and deadlines into one review workflow.

![Opportunity radar showing ranked tenders, eligibility flags, budget and closing dates](docs/images/radar.png)

*The Spanish-language interface uses the terminology suppliers see on Mercado Público. “Por verificar” marks an item that still needs review.*

## From search to a bid decision

1. **Find work.** Sync public tenders and Compra Ágil, Chile’s streamlined purchasing process. Filter by category, region, delivery mode, and closing date.
2. **Check feasibility.** Compare technical fit with cash requirements. Inspect the tender documents for missing conditions and use the calculator to model costs and payment delays.
3. **Research the buyer.** Explore historical purchase orders, buyers, and suppliers to put the opportunity in context.
4. **Track the decision.** Save candidates, move bids through a Kanban board, export calendar deadlines, and prepare proposal drafts for manual review.

OportunIA does not submit bids. Verify requirements, deadlines, and financial assumptions against the original procurement documents before making a decision.

## How ranking works

The [scoring module](backend/app/services/intelligence/scoring.py) combines seven weighted factors. These defaults describe the supplier’s priorities. The result is a ranking aid, not a probability of winning.

| Factor | Default weight |
| --- | ---: |
| Technical fit | 25% |
| Financial feasibility | 25% |
| Administrative and tax compatibility | 20% |
| Ability to deliver independently | 10% |
| Estimated profitability | 10% |
| Location and delivery mode | 5% |
| Time remaining | 5% |

**A high score alone cannot establish that a job requires zero upfront cash.** The [financial engine](backend/app/services/finance/engine.py) uses decimal arithmetic and tracks cash requirements separately. If a repair contract mentions parts but leaves responsibility for purchasing them unclear, the supplier needs to verify that condition before relying on a zero-cost estimate.

![Financial calculator showing example fees, direct costs, payment terms and estimated net income in Chilean pesos](docs/images/calculadora.png)

*Example scenario in CLP. The calculator separates the quoted amount from estimated take-home income and working capital.*

## Architecture

```mermaid
flowchart TD
    MP["Mercado Público APIs v1 and v2"] --> Sync["API clients and normalization"]
    Jobs["APScheduler"] --> Sync
    Sync --> DB[("SQLite · WAL · FTS5")]
    DB <--> Rules["Classification, eligibility and scoring"]
    Files["Tender documents"] --> Extract["Text extraction and optional OCR"]
    Extract --> Review["Document analysis"]
    Review <--> AI["Optional local Ollama model"]
    Review --> DB
    DB <--> API["FastAPI · SQLAlchemy"]
    API <--> UI["React · TypeScript · TanStack Query"]
```

### Engineering decisions

- **Different upstream formats.** Separate [API clients and normalizers](backend/app/services/mercado_publico) handle tenders, purchase orders, and Compra Ágil. Local storage lets users revisit synchronized records without spending an API request on every search.
- **Single-user deployment.** SQLite keeps setup small. WAL supports concurrent reads during writes, FTS5 provides full-text search, and Alembic manages schema changes. The Windows launcher binds the app to loopback.
- **Untrusted attachments.** The [document pipeline](backend/app/services/documents) validates uploads and extracts text from PDF, DOCX, XLSX, CSV, and TXT files. [Regression tests](backend/tests/test_hito4_documents_and_case_m.py) cover malicious instructions embedded in documents. Review generated drafts before use.
- **Optional inference.** Classification and financial checks run without a language model. Ollama adds local text processing, while Tesseract provides OCR for scanned PDFs.

The bundled supplier profile and screenshots are illustrative. Replace the example settings with your own information locally.

## Windows setup

Install Python 3.12+ and Node.js 20+ with npm. Request a [Mercado Público API ticket](https://www.chilecompra.gob.cl/api/) for live synchronization.

From PowerShell, with access to the repository:

```powershell
git clone https://github.com/sazzanm/OportunIA-Public.git
cd OportunIA-Public
.\instalar.bat
```

The installer creates the Python environment, applies migrations, installs frontend dependencies, builds the UI, and creates a root `.env` if needed.

Set `MERCADO_PUBLICO_TICKET` in **`.env`**. Keep the ticket out of `.env.example`, screenshots, and commits. Then run:

```powershell
.\iniciar.bat
```

Open [the application](http://127.0.0.1:5173) and select **Sincronizar** to fetch records. The backend listens on `127.0.0.1:8000`. Run `.\detener.bat` from the repository root to stop the app.

For optional AI support, install [Ollama](https://ollama.com/), run `ollama pull qwen2.5:7b`, and select the model under **Configuración → IA Local y Respaldos**. For OCR, add Tesseract to your Windows `PATH`.

## Tests

After installation, run these checks from the repository root:

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q
Pop-Location

Push-Location frontend
npm.cmd run test -- --run
npm.cmd run build
Pop-Location
```

The [backend suite](backend/tests) includes API fixtures, temporary SQLite databases, financial scenarios, and credential redaction checks. The frontend uses Vitest. To run the browser tests with both services running:

```powershell
cd frontend
npx.cmd playwright install chromium
npm.cmd run test:e2e
```

## Further reading

The detailed project notes are in Spanish.

- [Architecture and design decisions](docs/arquitectura.md)
- [API integration and data sources](docs/mercado-publico-api.md)
- [Business rules and financial assumptions](docs/reglas-comerciales.md)
- [Project specification](docs/SPEC.md)

Procurement data comes from **Dirección de Compras y Contratación Pública (ChileCompra)** through Mercado Público. OportunIA is an independent project.
