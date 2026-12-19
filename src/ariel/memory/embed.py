"""Local embeddings through Ollama (embeddinggemma, chosen by bench/embeddings.py). Nothing leaves Uranus."""

import json
import urllib.request

DIMENSIONS = 768

# embeddinggemma's documented prompt formats, one per use.
DOCUMENT = "title: none | text: {}"
QUERY = "task: search result | query: {}"
CLASSIFY = "task: classification | query: {}"


class Embedder:
    def __init__(self, url: str = "http://127.0.0.1:11434", model: str = "embeddinggemma"):
        self.url, self.model = url, model

    def embed(self, texts: list[str]) -> list[list[float]]:
        body = json.dumps({"model": self.model, "input": texts, "keep_alive": "30m"}).encode()
        req = urllib.request.Request(self.url + "/api/embed", body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)["embeddings"]

    def document(self, text: str) -> list[float]:
        return self.embed([DOCUMENT.format(text)])[0]

    def query(self, text: str) -> list[float]:
        return self.embed([QUERY.format(text)])[0]

    def classify(self, texts: list[str]) -> list[list[float]]:
        return self.embed([CLASSIFY.format(t) for t in texts])
