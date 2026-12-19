"""Cross-lingual retrieval benchmark for Ariel's embedding model (FR / NL / EN, code-switching).

Each query has exactly one correct memory, usually in a different language. Distractors share topics
with real targets (mother vs sister, old vs new billing system, tea vs coffee, Portugal vs Japan).
Stdlib only, talks to the local Ollama API.
"""
import json, math, sys, time, urllib.request

OLLAMA = "http://127.0.0.1:11434"

MEMORIES = {
    1: "Mon projet principal au travail est la migration de la plateforme de facturation vers le cloud.",
    2: "I'm saving money for a trip to Japan next autumn.",
    3: "Mijn zus woont in Gent en is jarig op 14 maart.",
    4: "Je déteste les réunions avant 9 heures du matin.",
    5: "The home server is called Sol and runs Proxmox.",
    6: "Ik probeer drie keer per week te gaan lopen.",
    7: "Mon médecin m'a conseillé de réduire le café.",
    8: "My manager is called Claire and she prefers short written updates.",
    9: "Het budget voor de nieuwe laptop is maximaal 1500 euro.",
    10: "J'apprends le néerlandais pour mieux parler avec ma belle-famille.",
    11: "I want to finish the wordclock project before Christmas.",
    12: "Op vrijdagavond speel ik meestal videogames met vrienden.",
    13: "Ma voiture doit passer au contrôle technique en février.",
    14: "I don't like spicy food.",
    15: "Mijn favoriete muziek om te werken is lo-fi hiphop.",
    17: "My lease on the apartment ends in June and I might move to Brussels.",
    18: "Ik wil dit jaar mijn rijbewijs voor de motor halen.",
    19: "Je suis allergique aux arachides.",
    20: "The backup disk on the server died and needs replacing.",
    21: "Ma mère habite à Liège.",
    22: "The old billing system was written in PHP.",
    23: "Vorig jaar ging ik op reis naar Portugal.",
    24: "I usually drink tea in the evening.",
}

QUERIES = [
    ("What's my main work project right now?", 1),
    ("Pour quel voyage est-ce que j'économise ?", 2),
    ("When is my sister's birthday?", 3),
    ("Hoe laat mag ik vergaderingen inplannen?", 4),
    ("Quel système tourne sur mon serveur à la maison ?", 5),
    ("How often do I want to go running?", 6),
    ("Wat zei de dokter over koffie?", 7),
    ("Comment ma cheffe préfère-t-elle recevoir les nouvelles ?", 8),
    ("How much can I spend on a new laptop?", 9),
    ("Why am I learning Dutch?", 10),
    ("Quand est-ce que je veux terminer l'horloge à mots ?", 11),
    ("What do I usually do on Friday nights?", 12),
    ("Wanneer moet mijn auto naar de keuring?", 13),
    ("Est-ce que j'aime la nourriture épicée ?", 14),
    ("Quelle musique j'écoute pour me concentrer ?", 15),
    ("Wanneer loopt mijn huurcontract af?", 17),
    ("Quel permis je veux passer cette année ?", 18),
    ("Do I have any food allergies?", 19),
    ("Qu'est-ce qui est cassé sur le serveur ?", 20),
    ("Où habite ma mère, tu sais, in welke stad?", 21),
    ("What language was the old billing system in?", 22),
    ("Où suis-je parti en vacances l'an dernier ?", 23),
    ("Wat drink ik 's avonds?", 24),
    ("c'est quand le birthday de ma sœur again?", 3),
]

# Each model's documented query/document prompt format, so every model is tested as intended.
PROMPTS = {
    "bge-m3": ("{}", "{}"),
    "qwen3-embedding:0.6b": ("Instruct: Given a question, retrieve the personal memory that answers it\nQuery: {}", "{}"),
    "embeddinggemma": ("task: search result | query: {}", "title: none | text: {}"),
}


def embed(model, texts):
    body = json.dumps({"model": model, "input": texts, "keep_alive": "5m"}).encode()
    req = urllib.request.Request(OLLAMA + "/api/embed", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)["embeddings"]


def cos(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def loaded_size(model):
    with urllib.request.urlopen(OLLAMA + "/api/ps", timeout=10) as r:
        for m in json.load(r).get("models", []):
            if m["name"].startswith(model.split(":")[0]):
                return m.get("size", 0) / 1e9
    return 0.0


def run(model):
    qfmt, dfmt = PROMPTS[model]
    ids = list(MEMORIES)
    embed(model, ["warm up"])
    t = time.perf_counter()
    docs = embed(model, [dfmt.format(MEMORIES[i]) for i in ids])
    doc_ms = (time.perf_counter() - t) * 1000 / len(ids)
    hits, rr, lat, misses, margins = 0, 0.0, [], [], []
    for q, target in QUERIES:
        t = time.perf_counter()
        qv = embed(model, [qfmt.format(q)])[0]
        lat.append((time.perf_counter() - t) * 1000)
        ranked = sorted(ids, key=lambda i: cos(qv, docs[ids.index(i)]), reverse=True)
        rank = ranked.index(target) + 1
        others = [cos(qv, docs[ids.index(i)]) for i in ids if i != target]
        margins.append(cos(qv, docs[ids.index(target)]) - max(others))
        hits += rank == 1
        rr += 1 / rank
        if rank > 1:
            misses.append(f"    rank {rank}: {q!r} -> got {MEMORIES[ranked[0]]!r}")
    n = len(QUERIES)
    print(f"{model:24} top1 {hits}/{n} ({hits / n:.0%})  MRR {rr / n:.3f}  "
          f"query {sorted(lat)[n // 2]:.0f} ms  doc {doc_ms:.0f} ms  dim {len(docs[0])}  RAM {loaded_size(model):.2f} GB  "
          f"margin avg {sum(margins) / n:.3f} min {min(margins):.3f}")
    for m in misses:
        print(m)


if __name__ == "__main__":
    for model in sys.argv[1:] or PROMPTS:
        run(model)
