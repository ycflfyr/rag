"""Optional lexical retrieval signals for V3 experiments."""
import math
import re
from collections import Counter


def terms(text):
    words = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", text.lower())
    return [
        term for word in words
        for term in ([word] if word.isascii() else
                     [word[i:i+2] for i in range(len(word) - 1)])
    ]


class LexicalRanking:
    def __init__(self, chunks):
        self.documents = [Counter(terms(chunk.text)) for chunk in chunks]
        self.lengths = [doc.total() for doc in self.documents]
        self.average = sum(self.lengths) / max(1, len(chunks)) or 1
        frequency = Counter(term for doc in self.documents for term in doc)
        self.idf = {
            term: math.log1p((len(chunks) - count + 0.5) / (count + 0.5))
            for term, count in frequency.items()
        }
        self.sentences = [
            [set(terms(part)) for part in re.split(r"[。！？；\n]", chunk.text)]
            for chunk in chunks
        ]

    def bm25(self, query):
        tokens = sorted(set(terms(query)))
        return [
            sum(self.idf[token] * 2.2 * doc[token] /
                (doc[token] + 1.2 * (0.25 + 0.75 * length / self.average))
                for token in tokens if token in doc)
            for doc, length in zip(self.documents, self.lengths)
        ]

    def sentence_match(self, query, index):
        tokens = set(terms(query))
        return max((len(tokens & sentence) for sentence in self.sentences[index]), default=0) / max(1, len(tokens))
