"""Calibrates M2 on the real embedding model (Uranus):

1. The effort classifier's accuracy on labelled messages it has never seen (not its examples).
2. The vector-distance cutoff for memory search: distances of right vs wrong answers from
   bench/embeddings.py's cross-lingual set.

Free to run:  uv run python bench/effort.py
"""

from collections import Counter

from embeddings import MEMORIES, QUERIES  # same directory

from ariel.memory.embed import Embedder
from ariel.router.effort import EffortClassifier, cosine

LABELLED = [
    ("yo", "low"), ("coucou toi", "low"), ("ha, goed zo", "low"), ("I'm so tired today", "low"),
    ("merci, t'es top", "low"), ("je rentre du sport", "low"), ("wat een dag zeg", "low"),
    ("lol okay", "low"), ("good night Ariel", "low"), ("j'ai faim", "low"),
    ("can you help me write a message to my landlord about the heating?", "medium"),
    ("c'est quoi mes priorités cette semaine ?", "medium"), ("vat dit artikel voor me samen", "medium"),
    ("what's a good recipe with leftover rice?", "medium"), ("comment je configure un VPN sur mon NAS ?", "medium"),
    ("plan my Saturday, I want to see friends and rest", "medium"), ("help me reply to this email politely", "medium"),
    ("wat is het verschil tussen sparen en beleggen?", "medium"), ("remember that my sister's birthday is in March", "medium"),
    ("give me three ideas for a gift for my mother", "medium"),
    ("I got an offer from another company with 20% more pay but less interesting work, what should I do?", "high"),
    ("je réfléchis à acheter une maison avec ma copine, on n'est ensemble que depuis un an", "high"),
    ("moet ik mijn job opzeggen om voltijds aan mijn eigen project te werken?", "high"),
    ("I keep procrastinating on everything important and I don't know why", "high"),
    ("est-ce que je devrais déménager à Bruxelles pour le travail ?", "high"),
    ("help me think through whether to sell my car and go car-free", "high"),
    ("ik voel me de laatste tijd echt niet goed in mijn vel", "high"),
    ("review my plan for migrating the whole homelab to new hardware", "high"),
]


def main() -> None:
    embedder = Embedder()
    clf = EffortClassifier(embedder)
    confusion, misses = Counter(), []
    for text, want in LABELLED:
        got, reason = clf.classify(text)
        confusion[(want, got)] += 1
        if got != want:
            misses.append(f"  want {want:6} got {got:6} ({reason})  {text}")
    right = sum(n for (w, g), n in confusion.items() if w == g)
    print(f"Effort classifier: {right}/{len(LABELLED)} right")
    for want in ("low", "medium", "high"):
        print(f"  {want:6} →", {g: confusion[(want, g)] for g in ("low", "medium", "high")})
    print("\n".join(misses))

    ids = list(MEMORIES)
    docs = embedder.embed([f"title: none | text: {MEMORIES[i]}" for i in ids])
    right_d, wrong_d = [], []
    for q, target in QUERIES:
        qv = embedder.query(q)
        for i, d in zip(ids, docs):
            (right_d if i == target else wrong_d).append(1 - cosine(qv, d))
    right_d.sort()
    wrong_d.sort()
    print(f"\nCosine distance, right answer: median {right_d[len(right_d) // 2]:.3f}, worst {right_d[-1]:.3f}")
    print(f"Cosine distance, wrong answers: closest {wrong_d[0]:.3f}, 5th percentile {wrong_d[len(wrong_d) // 20]:.3f}")


if __name__ == "__main__":
    main()
