import importlib

packages = ["langchain", "langchain_groq", "chromadb",
            "sentence_transformers", "pytest", "dotenv"]

for p in packages:
    try:
        importlib.import_module(p)
        print(f"OK      {p}")
    except Exception as e:
        print(f"FAILED  {p}: {e}")