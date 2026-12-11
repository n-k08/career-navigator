"""Optional local model verification with synthetic content and no mandatory downloads."""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
parser = argparse.ArgumentParser()
parser.add_argument('--embeddings', action='store_true')
parser.add_argument('--ollama', action='store_true')
args = parser.parse_args()
if args.embeddings:
    os.environ['EMBEDDING_MODEL'] = 'sentence-transformers/all-MiniLM-L6-v2'
    os.environ['ALLOW_MODEL_DOWNLOAD'] = 'false'
    os.environ['USE_TF'] = '0'
    os.environ['USE_FLAX'] = '0'
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    from app.matching import embed, similarity
    vector = embed('Python API development')
    result = {'dimensions': len(vector) if vector else None, 'comparison': similarity('Docker containerization', 'Docker containers')}
    print(result)
    assert vector and len(vector) == 384, 'Optional cached embedding model is unavailable; ontology/TF-IDF fallback remains active.'
if args.ollama:
    os.environ['LLM_PROVIDER'] = 'ollama'
    os.environ['LLM_MODEL'] = 'qwen2.5:0.5b'
    from app.llm import structured
    from app.schemas import ExtractedProfile
    result, metadata = structured('Extract only directly stated resume fields.', {'resume': 'Test Candidate. Education: BSc Computer Science.'}, ExtractedProfile)
    print({'structured_output': result.model_dump() if result else None, 'inference': metadata})
    assert result is not None
