"""Small, replaceable lexical history retriever; not a semantic benchmark."""
import re


def tokens(value):
    words = re.findall(r"[a-z]+", value.lower())
    stop = {"a", "an", "the", "is", "was", "were", "to", "of", "and", "in", "at",
            "i", "you", "your", "user", "has", "had", "have", "that", "this", "it"}
    return {w.rstrip("s") for w in words if w not in stop}


class LexicalRetriever:
    name = "lexical-v1"

    def __init__(self, history):
        self.history = tuple(history)

    def search(self, user_id, queries, exclude_ids, limit=8):
        """One batched query per pass; enforce scope again at the engine boundary."""
        query_tokens = set().union(*(tokens(q) for q in queries))
        ranked = []
        for e in self.history:
            if e.user_id != user_id or e.id in exclude_ids:
                continue
            score = len(query_tokens & tokens(e.text))
            if score:
                ranked.append((score, e))
        ranked.sort(key=lambda pair: (-pair[0], pair[1].id))
        return [e for _, e in ranked[:limit]]
