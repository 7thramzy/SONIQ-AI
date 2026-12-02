from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
def test_core_services_exist():
    assert (ROOT / 'services/api/app/main.py').exists()
    assert (ROOT / 'services/mcp/server.py').exists()
    assert (ROOT / 'services/api/app/tasks.py').exists()
def test_arabic_audio_invariants_documented():
    text = (ROOT / 'docs/ARCHITECTURE.md').read_text()
    assert 'Original uploads are immutable' in text
    assert 'quarter-tone' in text
