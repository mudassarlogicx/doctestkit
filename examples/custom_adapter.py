"""Example pipeline adapter. Replace the extractor logic with your own system."""
from __future__ import annotations
import re
from doctestkit import CaseInput

def extract(case: CaseInput) -> dict:
    """Read labeled fields, prefer latest Record date when present."""
    documents = list(case.documents)
    if "latest Record date" in case.instruction:
        def recorded(doc):
            for page in doc.pages:
                match = re.search(r"^Record date:\s*(\d{4}-\d{2}-\d{2})\s*$",page,re.M)
                if match:
                    return match.group(1)
            return ""
        documents = sorted(documents,key=recorded)[-1:]
    result = {}
    for key, hint in case.fields.items():
        candidate = {"value":None,"citation":None}
        pattern = re.compile(r"^"+re.escape(hint)+r":\s*([^\n]+)",re.I|re.M)
        for doc in documents:
            for i,page in enumerate(doc.pages,1):
                match=pattern.search(page)
                if match:
                    candidate={"value":match.group(1).strip(),
                               "citation":{"document_id":doc.id,"page":i,"quote":match.group(0).strip()}}
        result[key]=candidate
    return {"fields":result}
