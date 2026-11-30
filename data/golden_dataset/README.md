# Contradictor golden dataset (argument annotations)

This directory holds the hand-built reference data used to score the Contradictor
benchmark task: **given the arguments in a reference text, find counterarguments
in a corpus of candidate documents.**

## Corpus provenance

The corpus lives in `data/documents/*.txt`. Segments were taken from the upstream
Contradictor golden dataset
(<https://github.com/igor-sosnowicz/contradictor/tree/main/golden_dataset>),
which in turn sourced its texts from public web pages.

| Document | Role | Provenance |
| --- | --- | --- |
| `000.txt` | Reference text | Bertrand Russell, *Why I Am Not a Christian* (1927); source URL <https://users.drew.edu/~jlenz/whynot.html> (identical to upstream `golden_dataset/unannotated_examples/000.txt`). |
| `syn_01.txt` | Supporting argument | Synthetic document written for this benchmark; restates the reference's fear-basis claim. |
| `syn_06.txt` | Counterargument | Synthetic document written for this benchmark; counters the reference's science/religion claims. |
| `syn_07.txt` | Counterargument | Synthetic document written for this benchmark; counters the reference's cruelty claim. |

`005.txt`, `006.txt`, `007.txt`, `008.txt`, `013.txt`, `014.txt` and `015.txt` are
unrelated distractor documents from the upstream corpus. They are **not** part of
this golden dataset and must not appear in `argument-annotations.json`; the search
stage must retrieve the relevant documents out of the full corpus.

`documents[].text` is the argumentative body of each document, verbatim.
`000.txt` carries a trailing `source:` metadata line in the corpus file; it is
recorded in the document's `source` field rather than inside `text`, matching the
upstream annotations. For every document the body is byte-identical to the corpus
file after removing that metadata block.

## Annotation rules

1. **One entry per distinct argument.** `arguments[]` lists each argument once,
   with an integer `id` unique within the file (here `1..7`).
2. **Claims are canonical, not quotations.** `claim.text` is a concise,
   single-sentence restatement of the argument's position. It contains no quoted
   filler and is deliberately not copied verbatim from the document.
3. **Evidence is verbatim.** Every `evidence[].text` string is copied exactly from
   the corresponding document (only whitespace normalisation is permitted when
   checking). Evidence is never paraphrased.
4. **One evidence item per supporting sentence.** When an argument spans several
   sentences, each supporting sentence is a separate `evidence` item. The upstream
   loader expands an annotation entry into one `Argument` per evidence item, so
   `n` evidence items represent `n` distinct argument instances sharing a claim.
5. **Relations are counterargument pairs only.** `relations[]` contains only pairs
   where one argument contradicts another. Supporting/entailment pairs are excluded
   because pair-level metrics here measure counter-pair retrieval. Pairs within the
   same document and duplicate pairs are not allowed.
6. **Relations are undirected.** A relation is stored as `{"a": <id>, "b": <id>}`
   with the counterargument as `a` and the countered argument as `b`, but scoring
   ignores direction (see pair keys below).

### Annotated arguments

| id | Document | Claim | Evidence items |
| --- | --- | --- | --- |
| 1 | `000` | Religion is primarily rooted in fear: fear of the unknown, of defeat and of death. | 3 |
| 2 | `000` | Fear is the common root of both cruelty and religion, which explains why the two have gone hand in hand. | 2 |
| 3 | `000` | Science has advanced against the Christian religion and the Churches, and it can free humanity from its inherited craven fear. | 2 |
| 4 | `000` | People should abandon imaginary supports and allies in the sky and rely on their own efforts to improve this world. | 1 |
| 5 | `syn_07` | Religion is not inherently cruel, even though some religious institutions have supported violence. | 2 |
| 6 | `syn_06` | Science and religion have complementary roles because science cannot answer every philosophical or ethical question. | 3 |
| 7 | `syn_01` | Religion is primarily a psychological response to human insecurity rather than a source of objective truth. | 3 |

### Annotated relations (counterargument → countered argument)

| Counterargument | Countered argument | Rationale |
| --- | --- | --- |
| 5 (`syn_07`) | 2 (`000`, fear as parent of cruelty) | Denies that religion inherently produces cruelty. |
| 6 (`syn_06`) | 3 (`000`, science against the Churches) | Denies that science displaces religion / answers every important question. |
| 6 (`syn_06`) | 4 (`000`, imaginary supports) | Denies that religion is merely an imaginary support to be abandoned. |

Document 7 (`syn_01`) supports argument 1 but is intentionally not linked: only
counterargument relations belong in `relations`.

Counts after the upstream loader expands evidence items:

- 4 documents
- 7 annotation entries → **16 argument instances** (`(evidence, claim)` pairs)
- 3 undirected relations → **13 golden argument pairs** (2×2 + 3×2 + 3×1)

## Scoring definitions

Implemented in upstream `src/benchmark/benchmark.py`.

### Argument identity

An argument is the pair

```
argument_key = (evidence, claim)
```

with exact string equality on both fields. Two arguments match only when both the
evidence text and the claim text are identical. The golden set expands every
annotation entry into one key per evidence item.

### Argument-level precision, recall and F1

Let `P` be the set of argument keys appearing anywhere in the predicted pairs, and
`G` the set of golden argument keys. With `TP = |P ∩ G|`:

```
precision = TP / |P|              (0 if P is empty)
recall    = TP / |G|              (0 if G is empty)
F1        = 2 * precision * recall / (precision + recall)   (0 if precision + recall = 0)
```

### IoU for argument extraction

```
IoU = |P ∩ G| / |P ∪ G|           (0 if the union is empty)
```

### Pair keys

A predicted or golden pair `(x, y)` is keyed as an undirected, deterministically
ordered pair of argument keys:

```
pair_key = tuple(sorted((argument_key(x), argument_key(y))))
```

Both elements are `(evidence, claim)` tuples, so the sort is lexicographic over
evidence first and then claim. Direction is therefore irrelevant.

### Pair-level precision, recall and F1

Let `P_pairs` and `G_pairs` be the sets of pair keys, with `TP = |P_pairs ∩ G_pairs|`:

```
precision = TP / |P_pairs|        (0 if P_pairs is empty)
recall    = TP / |G_pairs|        (0 if G_pairs is empty)
F1        = 2 * precision * recall / (precision + recall)   (0 if precision + recall = 0)
```

### Conditioning on argument-level matching

Pair-level metrics are **conditioned on argument-level matching**. Because a pair
key is built from exact `(evidence, claim)` identities, a predicted pair can only
count as a true positive when *both* of its arguments already match golden
arguments exactly. A system that retrieves the right documents but extracts
slightly different evidence or claim text scores zero on pairs, even if its
semantic pairing is correct. Pair-level scores are therefore upper-bounded by
argument-level extraction quality and should be read together with argument-level
P/R/F1 and IoU.
