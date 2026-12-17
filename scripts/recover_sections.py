"""Offline, scope-local section search. No benchmark or scoring inputs."""

import re
from collections import Counter, defaultdict
from math import log

from supportiq.retrieval import lexical_terms

STOP = set(
    "the a in by or and are can why how what which to do that with for from if this my we is it i at on have when was be our not will does as before after of an still only there would should has no but cloudflare com example www https http".split()
)
CONDITION = re.compile(
    r"\b(if|unless|except|requires?|only|when|must|ensure|confirm|check|verify|instead|otherwise|provided|however|as long as|depends)\b",
    re.IGNORECASE,
)


def words(text):
    result = set()
    for t in lexical_terms(text):
        if t.startswith("="):
            continue
        for part in (t, *t.replace("-", ".").split(".")):
            if len(part) > 1 and part not in STOP:
                result.add(part.removesuffix("s") if len(part) > 4 else part)
    return result


class Sections:
    def __init__(self, scope):
        self.scope = scope
        self.docs = defaultdict(list)
        self.features = {}
        df = Counter()
        for key, c in scope.items():
            if key != c.chunk_id:
                raise ValueError("scope identity")
            if c.evidence.requires_additional_evidence:
                continue
            self.docs[c.document_id].append(key)
            headings = tuple(h.title for h in c.heading_path)
            head = words(" ".join(headings))
            body = words(c.text)
            self.features[key] = (head, body, headings, bool(CONDITION.search(c.text)))
            df.update(head | body)
        self.idf = {t: log((len(self.features) + 1) / (n + 1)) for t, n in df.items()}

    def recover(self, query, issued, budget):
        if len(set(issued)) != len(issued) or any(
            k not in self.features for k in issued
        ):
            raise ValueError("unissued or restricted")
        anchors = defaultdict(list)
        for rank, k in enumerate(issued, 1):
            anchors[self.scope[k].document_id].append((rank, k))
        q = words(query)
        seen = set().union(*(self.features[k][1] for k in issued))
        pool = []
        for doc, hits in anchors.items():
            authority = sum(1 / (3 + r) for r, _ in hits)
            # Let the strongest retrieved section supply local terminology when
            # the user's language differs from the source language.
            anchor = self.features[hits[0][1]]
            terms = anchor[0] | anchor[1]
            ordinals = [self.scope[a].ordinal for _, a in hits]
            for k in self.docs[doc]:
                if k in issued:
                    continue
                c = self.scope[k]
                head, body, path, conditional = self.features[k]
                near = max(
                    (1 + 0.5 * bool(path and path[:1] == self.features[a][2][:1]))
                    / max(1, abs(c.ordinal - self.scope[a].ordinal))
                    for _, a in hits
                )
                match = sum(
                    self.idf[t] * (1 + 0.75 * (t in head) + 0.5 * (t not in seen))
                    for t in sorted(q & (head | body))
                )
                # Prefer sections filling an internal gap or continuing a matched topic.
                overlap = sum(self.idf[t] for t in sorted(terms & (head | body)))
                gap = min(ordinals) < c.ordinal < max(ordinals)
                value = (
                    min(match, 16) / 4
                    + near
                    + gap
                    + conditional
                    + 0.5 * bool(head)
                    + min(overlap / 24, 1)
                ) * (0.5 + authority)
                score = value / (1 + c.estimated_tokens / 420)
                pool.append((-score, k))
        pool.sort()

        def cost(k):
            return self.scope[k].estimated_tokens

        used = sum(map(cost, issued))
        if used > budget or len(issued) > 20:
            raise ValueError("invalid initial pack")
        kept = list(issued)
        additions = []
        # Up to two weak tail replacements. Never remove the last anchor of an article.
        for neg, k in pool:
            if len(additions) == 5:
                break
            if -neg < 0.8:
                break
            trial = kept.copy()
            need = used + cost(k) - budget
            if need > 0 or len(kept) + len(additions) >= 20:
                if -neg < 2 or len(issued) - len(kept) >= 2:
                    continue
                choices = [
                    x
                    for x in reversed(kept)
                    if x not in issued[:8]
                    and cost(x) >= need
                    and sum(
                        self.scope[y].document_id == self.scope[x].document_id
                        for y in kept
                    )
                    > 1
                ]
                if not choices:
                    continue
                drop = min(
                    choices,
                    key=lambda x: (
                        len(q & (self.features[x][0] | self.features[x][1])),
                        -issued.index(x),
                    ),
                )
                trial.remove(drop)
                used -= cost(drop)
            kept = trial
            additions.append(k)
            used += cost(k)
        return tuple(kept + additions), tuple(k for _, k in pool)
