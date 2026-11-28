# AI-Based Emergency Response and Resource Allocation System for Dhaka City

A modular Python 3.11+ university AI Lab project implementing **Constraint Satisfaction Problems (CSP)** and **Graph Search Algorithms** from scratch for emergency dispatch, hospital routing, and dynamic resource reallocation in Dhaka City.

## Implemented Scope (Current Phase: Phase 1 — Project Foundation)
- Configuration management (`config/settings.py`, `config/weights.py`) with configurable experimental assumptions (`100/150/250` requests, `10/5/15` vehicle counts, `120 min` deadline).
- Validated domain data models (`core/models/`).
- Isolated logging, custom exceptions, input validators, and deterministic seed management (`utils/`).
- Modular package boundaries for `core/data`, `core/graph`, `core/csp`, `core/allocation`, `core/simulation`, `core/evaluation`, and `ui/`.
- Unit tests verifying configuration, schemas, seed reproducibility, and imports.

> **Important Note on Data Assumptions**: All synthetic Dhaka road networks, emergency counts (`100`, `150`, `250`), fleet counts (`10`, `5`, `15`), and `120`-minute deadlines are configurable experimental parameters rather than verified municipal telemetry.

## Windows PowerShell Setup

```powershell
# 1. Navigate to project root
cd "d:\Study Materials DU\4th Year 1st Semester - CSEDU\CSE - 4101 & 4111 (AI)\Lab\Task_2\emergency-response-system"

# 2. Create virtual environment
python -m venv .venv

# 3. Activate virtual environment
.\.venv\Scripts\Activate.ps1

# 4. Install dependencies
python -m pip install --upgrade pip
pip install -r requirements.txt

# 5. Run unit tests
pytest

# 6. Run the Streamlit dashboard shell
streamlit run app.py
```
