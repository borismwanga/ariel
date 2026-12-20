"""Oberon's effort classifier: how hard should Ariel think about this message? Local, ~30 ms, free.

Rules catch the clear cases; otherwise the message is compared with example messages for each level
(embeddinggemma, FR / NL / EN) and takes the level of its nearest examples. When the embedder is down,
the rules decide alone. After the hardware upgrade a "local" lane is added here (D8).
"""

import logging
import math
import re

from ariel.memory.embed import Embedder

log = logging.getLogger(__name__)

LEVELS = ("low", "medium", "high")

EXAMPLES = {
    "low": [
        "hey", "salut, ça va ?", "hoi, alles goed?", "haha nice", "bonne nuit", "thanks!",
        "merci beaucoup", "lol t'es drôle", "ik ben moe vandaag", "good morning", "je m'ennuie",
        "what's up", "ok cool", "tu fais quoi ?", "slaap lekker", "I'm home", "trop bien",
        "that's funny", "pfff longue journée", "goedemorgen!",
    ],
    "medium": [
        "help me plan my day tomorrow", "peux-tu m'aider à écrire un mail à mon propriétaire ?",
        "kun je dit voor me samenvatten?", "what should I cook tonight with what I have?",
        "explique-moi comment fonctionne un VPN", "what did we decide about the server?",
        "je dois préparer une présentation pour lundi, aide-moi", "hoe kan ik mijn backups beter organiseren?",
        "what do you think about this idea?", "compare these two laptops for me",
        "rédige une réponse polie à ce message", "give me a plan for the weekend",
        "wat zijn mijn prioriteiten deze week?", "remember that I changed teams at work",
        "c'est quoi la différence entre un ETF et une action ?", "fix this sentence for me",
        "quel temps il va faire demain ?", "what's the weather like this weekend?",
        "hoe laat sluit de supermarkt vandaag?", "what's the latest version of Proxmox?",
    ],
    "high": [
        "should I accept the job offer or stay where I am?",
        "je pense quitter mon travail pour lancer ma boîte, qu'en penses-tu vraiment ?",
        "help me decide whether to buy or rent an apartment",
        "analyse mes finances et dis-moi si je peux me permettre ce projet",
        "moet ik verhuizen naar Brussel? help me alles afwegen",
        "I'm thinking about ending my relationship",
        "look at my whole year and tell me where I'm going wrong",
        "design the architecture for my home server migration",
        "je me sens perdu dans ma vie, je ne sais plus quoi faire",
        "ik twijfel of ik moet stoppen met mijn studie",
        "what are the risks of this investment and should I do it?",
        "j'ai une décision importante à prendre et j'ai besoin d'y voir clair",
    ],
}

THINK_HARD = re.compile(
    r"think (carefully|hard|it through)|take your time|réfléchis (bien|sérieusement)|prends (le|ton) temps"
    r"|denk (goed|er goed) na|neem je tijd", re.IGNORECASE)


class EffortClassifier:
    def __init__(self, embedder: Embedder | None):
        self.embedder = embedder
        self.examples: dict[str, list[list[float]]] | None = None

    def classify(self, text: str) -> tuple[str, str]:
        """Return (effort level, reason)."""
        words = len(text.split())
        if THINK_HARD.search(text):
            return "high", "asked to think"
        if words <= 3 and "?" not in text:
            return "low", "short"
        floor = "medium" if len(text) > 600 else "low"

        nearest = self._nearest(text)
        if nearest is None:
            return floor, "rules only (embedder down)"
        level, score = nearest
        if LEVELS.index(level) < LEVELS.index(floor):
            return floor, "long message"
        return level, f"nearest examples ({score:.2f})"

    def _nearest(self, text: str) -> tuple[str, float] | None:
        if not self.embedder:
            return None
        try:
            if self.examples is None:
                self.examples = {lvl: self.embedder.classify(ex) for lvl, ex in EXAMPLES.items()}
            query = self.embedder.classify([text])[0]
        except OSError as e:
            log.warning("effort classifier falling back to rules: %s", e)
            return None
        # Mean similarity of the three closest examples per level.
        scores = {lvl: sum(sorted((cosine(query, v) for v in vecs), reverse=True)[:3]) / 3
                  for lvl, vecs in self.examples.items()}
        level = max(scores, key=scores.get)
        return level, scores[level]


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))
