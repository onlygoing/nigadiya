from pathlib import Path
from app.criteria import load_criteria
from app.documents import load_documents
from app.extraction import extract_facts

ROOT = Path('data/examples')
criteria = load_criteria(ROOT / 'criteria-demo-01.json')
docs = load_documents(ROOT / 'DEMO-SET-01')

for criterion in criteria.criteria:
    print(f'=== Criterion {criterion.id}: {criterion.title} ===')
    facts = extract_facts(criterion, docs)
    for role, role_facts in facts.items():
        values = sorted(fact.value for fact in role_facts)
        sources = [f'{f.source.document_id} p.{f.source.page}' for f in role_facts]
        print(f'  Role {role}: values={values}, sources={sources}')
    print()