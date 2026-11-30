"""Native functions and an explicitly selected resolver for the workflow example."""
from function_sequence import NativeResolver


def normalize(text: str) -> str:
    return " ".join(text.lower().split())


def report(text: str) -> dict[str, str]:
    return {"text": text}


resolver = NativeResolver({"text.normalize": normalize, "text.report": report}, version="text-v1")
