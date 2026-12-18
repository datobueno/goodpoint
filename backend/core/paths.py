from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
GENERATED_DIR = PROJECT_ROOT / "generated"
LOGS_DIR = GENERATED_DIR / "logs"
SEMANTIC_SEARCH_DIR = GENERATED_DIR / "semantic_search"
SEMANTIC_SEARCH_FOLDERS_DIR = SEMANTIC_SEARCH_DIR / "folders"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
TEMP_PDFS_DIR = PROJECT_ROOT / "temp_pdfs"
